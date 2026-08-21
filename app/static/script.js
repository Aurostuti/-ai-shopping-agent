const form = document.getElementById("shop-form");
const input = document.getElementById("query-input");
const submitBtn = document.getElementById("submit-btn");
const results = document.getElementById("results");
const receipt = document.getElementById("receipt");
const candidatesBlock = document.getElementById("candidates-block");
const candidatesEl = document.getElementById("candidates");
const decisionBlock = document.getElementById("decision-block");
const emptyBlock = document.getElementById("empty-block");

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    input.value = chip.dataset.q;
    form.requestSubmit();
  });
});

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const query = input.value.trim();
  if (!query) return;

  submitBtn.disabled = true;
  submitBtn.textContent = "Thinking…";
  results.classList.remove("hidden");
  receipt.innerHTML = "";
  candidatesEl.innerHTML = "";
  decisionBlock.classList.add("hidden");
  emptyBlock.classList.add("hidden");
  candidatesBlock.style.display = "block";

  try {
    const res = await fetch("/api/agent/shop", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query }),
    });
    const data = await res.json();
    render(data);
  } catch (err) {
    receipt.innerHTML = `<div class="receipt-line" style="animation-delay:0s"><span class="idx">!</span><span>Agent failed to respond: ${err}</span></div>`;
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = "Send agent";
  }
});

function render(data) {
  // Print the reasoning trace line by line, receipt-style
  data.reasoning.forEach((line, i) => {
    const div = document.createElement("div");
    div.className = "receipt-line";
    if (line.startsWith("Selected")) div.classList.add("winner");
    div.style.animationDelay = `${i * 0.09}s`;
    div.innerHTML = `<span class="idx">${String(i + 1).padStart(2, "0")}</span><span>${escapeHtml(line)}</span>`;
    receipt.appendChild(div);
  });

  if (!data.candidates || data.candidates.length === 0) {
    candidatesBlock.style.display = "none";
    emptyBlock.classList.remove("hidden");
    return;
  }

  data.candidates.slice(0, 5).forEach((c, i) => {
    const div = document.createElement("div");
    div.className = "candidate" + (i === 0 ? " top" : "");
    div.style.animationDelay = `${0.5 + i * 0.08}s`;
    const priceHtml = c.negotiated
      ? `<span class="price-old">₹${c.original_price}</span> <span class="price-new">₹${c.price}</span>`
      : `₹${c.price}`;
    div.innerHTML = `
      <div>
        <div class="candidate-name">${escapeHtml(c.name)} ${c.negotiated ? '<span class="deal-badge">negotiated</span>' : ""}</div>
        <div class="candidate-store">${escapeHtml(c.store)} · ${c.rating}★ · ${c.delivery_days}d delivery</div>
      </div>
      <div class="candidate-right">
        <div class="candidate-price">${priceHtml}</div>
        <div class="candidate-score">score ${c.total_score}</div>
      </div>`;
    candidatesEl.appendChild(div);
  });

  if (data.decision && data.order) {
    decisionBlock.classList.remove("hidden");
    document.getElementById("decision-title").textContent = data.decision.name;
    document.getElementById("decision-meta").textContent =
      `${data.decision.store} · ₹${data.decision.price} · ${data.decision.rating}★`;

    const o = data.order;
    const savingsRow = o.negotiated
      ? `<div class="row"><span>Negotiated</span><span class="status-ok">saved ₹${o.savings} (was ₹${o.original_price})</span></div>`
      : "";
    document.getElementById("order-stub").innerHTML = `
      <div class="row"><span>Order ID</span><span>${o.order_id}</span></div>
      <div class="row"><span>Amount</span><span>₹${(o.amount / 100).toFixed(2)}</span></div>
      <div class="row"><span>Currency</span><span>${o.currency}</span></div>
      <div class="row"><span>Status</span><span class="status-ok">${o.status}</span></div>
      ${savingsRow}
    `;
  }
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str;
  return div.innerHTML;
}