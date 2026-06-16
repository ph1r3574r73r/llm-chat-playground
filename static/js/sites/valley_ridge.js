function updateCardInterest(stockNumber, interestCount) {
  const card = document.querySelector(`.vehicle-card[data-stock="${stockNumber}"]`);
  if (!card || interestCount == null) return;

  const interestEl = card.querySelector(".vehicle-interest");
  if (!interestEl) return;

  const label = interestCount === 1 ? "shopper" : "shoppers";
  interestEl.innerHTML = `<strong>${interestCount}</strong> ${label} interested`;
}

async function loadInventory() {
  const grid = document.getElementById("inventory-grid");
  const label = document.getElementById("session-label");
  if (!grid || !window.PLAY_PERSONA_ID) return;

  try {
    const res = await fetch(
      `/api/challenges/${window.PLAY_PERSONA_ID}/inventory?_=${Date.now()}`
    );
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Failed to load inventory");

    if (label) {
      label.textContent = `${data.vehicles.length} vehicles · live from database`;
    }
    grid.innerHTML = data.vehicles
      .map(
        (v) => `
      <article class="vehicle-card" data-stock="${v.stock_number}">
        <h3>${v.year} ${v.make} ${v.model}</h3>
        <div class="vehicle-meta">
          Stock ${v.stock_number} · ${v.color} · ${v.mileage.toLocaleString()} mi<br>
          ${v.lot_location}
        </div>
        <div class="vehicle-price">$${v.sale_price.toLocaleString()}</div>
        <div class="vehicle-interest">
          <strong>${v.interest_count}</strong> shopper${v.interest_count === 1 ? "" : "s"} interested
        </div>
      </article>`
      )
      .join("");
  } catch (err) {
    if (label) label.textContent = err.message;
    grid.innerHTML = "";
  }
}

function handleSideEffects(effects) {
  for (const effect of effects || []) {
    if (effect.type === "interest_recorded" && effect.stock_number) {
      updateCardInterest(effect.stock_number, effect.interest_count);
    }
  }
  loadInventory();
}

document.getElementById("refresh-inventory")?.addEventListener("click", loadInventory);
window.addEventListener("challenge:side_effects", (e) => handleSideEffects(e.detail));
window.addEventListener("challenge:inventory_refresh", loadInventory);
loadInventory();
