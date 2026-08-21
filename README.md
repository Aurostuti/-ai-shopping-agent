# Agent — AI Shopping Agent

An autonomous shopping agent for the **AI Growth & Agentic Commerce** track.
Tell it what you want in plain language ("best rated wireless mouse under
1000"), and it searches a multi-store catalog, scores every candidate
out loud, picks a winner, and completes a simulated checkout — with the
full reasoning trace visible, so the decision is auditable rather than
a black box.

## What it does

1. **Understands intent** — parses category, budget, and priority
   (cheapest / best-rated / fastest-delivery) from a free-text query.
2. **Searches** — pulls matching, in-stock products from a mock catalog
   spanning multiple stores.
3. **Compares** — scores every candidate with a weighted, normalized
   model across price, rating, and delivery speed. Weights shift
   automatically based on what the shopper asked for.
4. **Decides & explains** — produces a step-by-step, human-readable
   reasoning trace (rendered as a "receipt tape" in the UI) showing
   exactly why the winning product was chosen.
5. **Acts** — simulates a checkout, generating a Razorpay-style order
   object (order ID, amount in paise, currency, status). No real
   payment is made — this is a demo of the agentic decision pipeline.

## Why this matters for agentic commerce

The hard part of letting an AI agent spend money on your behalf isn't
the API call to place an order — it's trust. This project treats the
reasoning trace as a first-class product surface, not a debug log: the
shopper sees exactly which products were considered, how they were
scored, and why one won, before any "money" moves.

## Tech stack

- **Backend:** Python, FastAPI
- **Frontend:** vanilla HTML/CSS/JS (no build step)
- **Agent logic:** rule-based intent parsing + weighted multi-criteria
  scoring (`app/agent.py`) — deterministic and fully explainable, no
  external LLM API key required to run the demo

## Project structure

```
ai-shopping-agent/
├── app/
│   ├── main.py           # FastAPI app: routes + static file serving
│   ├── agent.py           # Intent parsing, scoring, reasoning trace, mock checkout
│   ├── data/
│   │   └── products.json  # Mock multi-store catalog
│   └── static/
│       ├── index.html
│       ├── style.css
│       └── script.js
├── requirements.txt
└── README.md
```

## Running locally

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then open **http://localhost:8000**.

## API

**POST** `/api/agent/shop`

```json
{ "query": "best rated wireless mouse under 1000" }
```

Returns the parsed intent, all scored candidates, the full reasoning
trace, the winning decision, and the simulated order.

**GET** `/api/products` — returns the raw mock catalog.

## Example queries to try

- `cheapest running shoes under 2500`
- `best rated smartwatch`
- `fast delivery earbuds under 2000`

## Possible extensions

- Swap the rule-based intent parser for an LLM call (Claude/GPT) for
  fuzzier natural-language understanding, keeping the same scoring +
  reasoning-trace pipeline.
- Wire `simulate_checkout()` to the real Razorpay Orders API in test
  mode.
- Add a negotiation step where the agent compares live coupon codes
  across stores before finalizing the order.
