"""
Agentic Commerce core: a small, transparent decision-making agent.

The agent takes a free-text shopping request, figures out what the
shopper actually wants (category, budget, priority), searches a
multi-store catalog, scores every candidate with a weighted model,
NEGOTIATES with the top stores (each store is its own seller-agent
with its own discount flexibility), re-scores using the negotiated
prices, picks a winner, and produces a human-readable reasoning trace
before simulating checkout.

No external LLM API is required -- the "agentic" part is the
autonomous, multi-step pipeline (understand -> search -> compare ->
negotiate -> decide -> act), not a single model call. This keeps the
demo fast, free to run, and fully explainable.
"""

import json
import re
import time
import uuid
from pathlib import Path
from typing import Optional

DATA_PATH = Path(__file__).parent / "data" / "products.json"

CATEGORY_KEYWORDS = {
    "mouse": ["mouse", "mice"],
    "earbuds": ["earbud", "earbuds", "earphone", "earphones", "buds"],
    "backpack": ["backpack", "bag", "rucksack"],
    "smartwatch": ["smartwatch", "watch"],
    "shoes": ["shoe", "shoes", "sneaker", "sneakers", "footwear"],
}

PRIORITY_KEYWORDS = {
    "price": ["cheap", "cheapest", "budget", "affordable", "low price", "lowest price"],
    "rating": ["best rated", "top rated", "highest rated", "best rating", "top quality", "best"],
    "delivery": ["fast delivery", "quick delivery", "fastest", "urgent", "asap", "soonest"],
}

# Each store is its own seller-agent with its own negotiation ceiling --
# how much discount it is willing to grant when the buyer-agent asks.
# A flexibility of 0 means the store holds a fixed price.
STORE_FLEXIBILITY = {
    "NovaMart": 0.08,
    "ByteBazaar": 0.05,
    "QuickCart": 0.00,   # fixed-price store, will not negotiate
    "GearHouse": 0.10,
}

BUYER_ASK_PCT = 0.10       # what the buyer-agent opens with
NEGOTIATE_TOP_N = 3        # only worth the seller-agents' time to negotiate with the top few


def load_catalog() -> list[dict]:
    with open(DATA_PATH, "r") as f:
        return json.load(f)


def parse_intent(query: str, budget: Optional[float] = None) -> dict:
    """Extract category, budget ceiling, and priority weighting from free text."""
    q = query.lower()

    category = None
    for cat, kws in CATEGORY_KEYWORDS.items():
        if any(kw in q for kw in kws):
            category = cat
            break

    if budget is None:
        m = re.search(r"(?:under|below|less than|within)\s*(?:rs\.?|₹|inr)?\s*(\d+)", q)
        if not m:
            m = re.search(r"(?:rs\.?|₹|inr)\s*(\d+)", q)
        if m:
            budget = float(m.group(1))

    priority = "balanced"
    for p, kws in PRIORITY_KEYWORDS.items():
        if any(kw in q for kw in kws):
            priority = p
            break

    return {"category": category, "budget": budget, "priority": priority, "raw_query": query}


def weights_for_priority(priority: str) -> dict:
    presets = {
        "price": {"price": 0.6, "rating": 0.25, "delivery": 0.15},
        "rating": {"price": 0.15, "rating": 0.65, "delivery": 0.20},
        "delivery": {"price": 0.20, "rating": 0.25, "delivery": 0.55},
        "balanced": {"price": 0.35, "rating": 0.40, "delivery": 0.25},
    }
    return presets.get(priority, presets["balanced"])


def _norm_inv(val, lo, hi):  # lower is better (price, delivery)
    if hi == lo:
        return 1.0
    return 1 - (val - lo) / (hi - lo)


def _norm(val, lo, hi):  # higher is better (rating)
    if hi == lo:
        return 1.0
    return (val - lo) / (hi - lo)


def score_candidates(candidates: list[dict], weights: dict) -> tuple[list[dict], dict]:
    """Score candidates and also return the normalization bounds, so a later
    negotiation step can re-score a single candidate on the same scale."""
    if not candidates:
        return [], {}

    prices = [c["price"] for c in candidates]
    ratings = [c["rating"] for c in candidates]
    deliveries = [c["delivery_days"] for c in candidates]

    bounds = {
        "p_min": min(prices), "p_max": max(prices),
        "r_min": min(ratings), "r_max": max(ratings),
        "d_min": min(deliveries), "d_max": max(deliveries),
    }

    scored = [_score_one(c, weights, bounds) for c in candidates]
    scored.sort(key=lambda x: x["total_score"], reverse=True)
    return scored, bounds


def _score_one(c: dict, weights: dict, bounds: dict) -> dict:
    price_score = _norm_inv(c["price"], bounds["p_min"], bounds["p_max"])
    rating_score = _norm(c["rating"], bounds["r_min"], bounds["r_max"])
    delivery_score = _norm_inv(c["delivery_days"], bounds["d_min"], bounds["d_max"])

    total = (
        weights["price"] * price_score
        + weights["rating"] * rating_score
        + weights["delivery"] * delivery_score
    )
    return {
        **c,
        "score_breakdown": {
            "price_score": round(price_score, 3),
            "rating_score": round(rating_score, 3),
            "delivery_score": round(delivery_score, 3),
        },
        "total_score": round(total, 4),
    }


def negotiate(scored: list[dict], weights: dict, bounds: dict, trace: list[str]) -> list[dict]:
    """Buyer-agent asks the top N store-agents for a discount. Each store
    decides independently, based on its own flexibility, how much (if any)
    discount it is willing to grant. Candidates are re-scored on any granted
    price and the list is re-sorted."""
    if not scored:
        return scored

    trace.append(f"Negotiation phase: buyer-agent contacting top {min(NEGOTIATE_TOP_N, len(scored))} store(s), opening ask of {int(BUYER_ASK_PCT*100)}% off")

    updated = []
    for c in scored:
        if c not in scored[:NEGOTIATE_TOP_N]:
            updated.append(c)
            continue

        store = c["store"]
        flexibility = STORE_FLEXIBILITY.get(store, 0.0)
        trace.append(f'Buyer-agent -> {store}: "Can you do {int(BUYER_ASK_PCT*100)}% off {c["name"]}?"')

        if flexibility <= 0:
            trace.append(f'{store} (seller-agent) -> Buyer-agent: "Price is fixed, no discount available"')
            updated.append(c)
            continue

        granted_pct = min(BUYER_ASK_PCT, flexibility)
        new_price = round(c["price"] * (1 - granted_pct))
        savings = c["price"] - new_price
        trace.append(
            f'{store} (seller-agent) -> Buyer-agent: "Best I can do is {int(granted_pct*100)}% off -> ₹{new_price}"'
        )

        negotiated = dict(c)
        negotiated["original_price"] = c["price"]
        negotiated["price"] = new_price
        negotiated["negotiated"] = True
        negotiated["discount_pct"] = granted_pct
        negotiated["savings"] = savings
        negotiated = _score_one(negotiated, weights, bounds)
        negotiated["negotiated"] = True
        negotiated["original_price"] = c["price"]
        negotiated["discount_pct"] = granted_pct
        negotiated["savings"] = savings

        trace.append(
            f'Recalculated score for "{c["name"]}" with negotiated price ₹{new_price} -> '
            f'{negotiated["total_score"]} (was {c["total_score"]})'
        )
        updated.append(negotiated)

    updated.sort(key=lambda x: x["total_score"], reverse=True)
    return updated


def build_reasoning_trace(intent: dict, all_candidates: list[dict], initial_scored: list[dict]) -> list[str]:
    trace = []
    trace.append(f'Received request: "{intent["raw_query"]}"')

    if intent["category"]:
        trace.append(f'Detected product category: "{intent["category"]}"')
    else:
        trace.append("Could not detect a specific category -- searching across all categories")

    if intent["budget"]:
        trace.append(f'Detected budget ceiling: ₹{int(intent["budget"])}')

    trace.append(f'Detected priority signal: "{intent["priority"]}" -> weighting scores accordingly')
    trace.append(f"Searched catalog across all connected stores, found {len(all_candidates)} matching product(s)")

    if intent["budget"]:
        dropped = len(all_candidates) - len(initial_scored)
        if dropped > 0:
            trace.append(f"Filtered out {dropped} product(s) above the ₹{int(intent['budget'])} budget")

    if initial_scored:
        w = weights_for_priority(intent["priority"])
        trace.append(
            f"Scoring weights used -> price: {w['price']*100:.0f}%, "
            f"rating: {w['rating']*100:.0f}%, delivery speed: {w['delivery']*100:.0f}%"
        )
        for c in initial_scored[:4]:
            trace.append(
                f'Evaluated "{c["name"]}" ({c["store"]}) -> '
                f'₹{c["price"]}, {c["rating"]}★ ({c["reviews"]} reviews), '
                f'{c["delivery_days"]}-day delivery -> score {c["total_score"]}'
            )
    else:
        trace.append("No products matched the request after filtering -- stopping before checkout")

    return trace


def simulate_checkout(product: dict) -> dict:
    """Mimic a Razorpay-style order object, without touching any real payment API."""
    order_id = f"order_SIM{uuid.uuid4().hex[:14].upper()}"
    return {
        "order_id": order_id,
        "amount": int(product["price"] * 100),  # paise, Razorpay-style
        "currency": "INR",
        "status": "simulated_success",
        "product_id": product["id"],
        "product_name": product["name"],
        "store": product["store"],
        "negotiated": product.get("negotiated", False),
        "original_price": product.get("original_price"),
        "savings": product.get("savings", 0),
        "created_at": int(time.time()),
        "note": "This is a simulated order for demo purposes -- no real payment was made.",
    }


def run_agent(query: str, budget: Optional[float] = None) -> dict:
    catalog = load_catalog()
    intent = parse_intent(query, budget)

    if intent["category"]:
        candidates = [p for p in catalog if p["category"] == intent["category"] and p["in_stock"]]
    else:
        candidates = [p for p in catalog if p["in_stock"]]

    if intent["budget"]:
        candidates = [p for p in candidates if p["price"] <= intent["budget"]]

    weights = weights_for_priority(intent["priority"])
    initial_scored, bounds = score_candidates(candidates, weights)

    trace = build_reasoning_trace(intent, candidates, initial_scored)

    final_scored = initial_scored
    if initial_scored:
        final_scored = negotiate(initial_scored, weights, bounds, trace)
        winner = final_scored[0]
        if winner.get("negotiated"):
            trace.append(
                f'Selected "{winner["name"]}" from {winner["store"]} as the best match after negotiation '
                f'(final score: {winner["total_score"]}, saved ₹{winner["savings"]})'
            )
        else:
            trace.append(
                f'Selected "{winner["name"]}" from {winner["store"]} as the best match '
                f"(highest weighted score: {winner['total_score']})"
            )

    result = {
        "intent": intent,
        "weights": weights,
        "candidates": final_scored,
        "reasoning": trace,
        "decision": None,
        "order": None,
    }

    if final_scored:
        winner = final_scored[0]
        result["decision"] = winner
        result["order"] = simulate_checkout(winner)

    return result