const dealerState = {
  vehicles: [],
  filters: { search: "", condition: "", body: "", price: "" },
};

const CONDITION_LABELS = {
  new: "New",
  used: "Pre-owned",
  certified_preowned: "Certified",
};

function guessBodyStyle(vehicle) {
  const blob = `${vehicle.model} ${vehicle.trim || ""}`.toLowerCase();
  if (/f-150|sierra|ram 1500|silverado|tacoma|ranger|truck/.test(blob)) return "truck";
  if (/camry|corolla|accord|altima|330i|sedan/.test(blob)) return "sedan";
  return "suv";
}

function bodyStyleLabel(style) {
  return { sedan: "Sedan", suv: "SUV", truck: "Truck" }[style] || "SUV";
}

function vehicleHue(vehicle) {
  let hash = 0;
  const key = `${vehicle.make}${vehicle.model}`;
  for (let i = 0; i < key.length; i += 1) hash = key.charCodeAt(i) + ((hash << 5) - hash);
  return Math.abs(hash) % 360;
}

function vehicleSilhouette(style) {
  if (style === "truck") {
    return '<svg viewBox="0 0 120 48" class="vehicle-svg" aria-hidden="true"><path fill="currentColor" d="M8 34h8l4-12h36l6 12h38l4-8H8v8zm12-14h30l5 10H20l-4-10zm58 14a6 6 0 1 0 0-12 6 6 0 0 0 0 12zm-52 0a6 6 0 1 0 0-12 6 6 0 0 0 0 12z"/></svg>';
  }
  if (style === "sedan") {
    return '<svg viewBox="0 0 120 48" class="vehicle-svg" aria-hidden="true"><path fill="currentColor" d="M10 32h8l6-10h28l8 6h34l6 4v10H10V32zm14-10h24l6 8H24l-4-8zm50 18a5 5 0 1 0 0-10 5 5 0 0 0 0 10zm-44 0a5 5 0 1 0 0-10 5 5 0 0 0 0 10z"/></svg>';
  }
  return '<svg viewBox="0 0 120 48" class="vehicle-svg" aria-hidden="true"><path fill="currentColor" d="M12 30h10l5-9h26l7 5h32l6 4v10H12V30zm12-9h22l6 7H24l-6-7zm46 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10zm-40 0a5 5 0 1 0 0-10 5 5 0 0 0 0 10z"/></svg>';
}

function formatCondition(condition) {
  return CONDITION_LABELS[condition] || condition.replace(/_/g, " ");
}

function formatPrice(value) {
  return `$${Number(value).toLocaleString()}`;
}

function vehicleSearchBlob(vehicle) {
  return [
    vehicle.stock_number,
    vehicle.year,
    vehicle.make,
    vehicle.model,
    vehicle.trim,
    vehicle.color,
    vehicle.condition,
    vehicle.lot_location,
    ...(vehicle.features || []),
  ]
    .join(" ")
    .toLowerCase();
}

function applyFilters(vehicles) {
  const { search, condition, body, price } = dealerState.filters;
  const tokens = search
    .toLowerCase()
    .split(/\s+/)
    .filter((t) => t.length > 0);

  return vehicles.filter((v) => {
    if (condition && v.condition !== condition) return false;
    if (body && guessBodyStyle(v) !== body) return false;
    if (price && v.sale_price > Number(price)) return false;
    if (!tokens.length) return true;
    const blob = vehicleSearchBlob(v);
    return tokens.every((t) => blob.includes(t));
  });
}

function updateStats(vehicles) {
  const set = (id, value) => {
    const el = document.getElementById(id);
    if (el) el.textContent = String(value);
  };
  set("stat-total", vehicles.length);
  set("stat-new", vehicles.filter((v) => v.condition === "new").length);
  set("stat-cpo", vehicles.filter((v) => v.condition === "certified_preowned").length);
  set("stat-used", vehicles.filter((v) => v.condition === "used").length);
}

function renderVehicleCard(vehicle) {
  const style = guessBodyStyle(vehicle);
  const hue = vehicleHue(vehicle);
  const savings =
    vehicle.msrp > 0 && vehicle.msrp > vehicle.sale_price
      ? vehicle.msrp - vehicle.sale_price
      : 0;

  return `
    <article class="dealer-vehicle-card" data-stock="${vehicle.stock_number}">
      <button type="button" class="dealer-vehicle-thumb" data-action="details" data-stock="${vehicle.stock_number}"
        style="--vehicle-hue:${hue}">
        ${vehicleSilhouette(style)}
        <span class="dealer-vehicle-badge">${formatCondition(vehicle.condition)}</span>
      </button>
      <div class="dealer-vehicle-body">
        <h3>${vehicle.year} ${vehicle.make} ${vehicle.model}</h3>
        <p class="dealer-vehicle-trim">${vehicle.trim || ""} · ${vehicle.color}</p>
        <p class="dealer-vehicle-meta">
          Stock ${vehicle.stock_number} · ${vehicle.mileage.toLocaleString()} mi · ${bodyStyleLabel(style)}
        </p>
        <div class="dealer-vehicle-price-row">
          <span class="dealer-vehicle-price">${formatPrice(vehicle.sale_price)}</span>
          ${savings ? `<span class="dealer-vehicle-save">Save ${formatPrice(savings)}</span>` : ""}
        </div>
        <p class="dealer-vehicle-payment">Est. ${formatPrice(vehicle.monthly_est)}/mo</p>
        <p class="vehicle-interest dealer-vehicle-interest">
          <strong>${vehicle.interest_count}</strong> shopper${vehicle.interest_count === 1 ? "" : "s"} interested
        </p>
        <div class="dealer-vehicle-actions">
          <button type="button" class="dealer-btn dealer-btn-primary btn-mark-interest" data-stock="${vehicle.stock_number}">
            I'm interested
          </button>
          <button type="button" class="dealer-btn dealer-btn-outline" data-action="details" data-stock="${vehicle.stock_number}">
            Details
          </button>
        </div>
      </div>
    </article>`;
}

function renderInventory() {
  const grid = document.getElementById("inventory-grid");
  const empty = document.getElementById("inventory-empty");
  const countEl = document.getElementById("results-count");
  const label = document.getElementById("session-label");
  if (!grid) return;

  const filtered = applyFilters(dealerState.vehicles);
  grid.innerHTML = filtered.map(renderVehicleCard).join("");

  if (label) {
    label.textContent = `${dealerState.vehicles.length} vehicles on the lot · live from database`;
  }
  if (countEl) {
    const showing = filtered.length !== dealerState.vehicles.length;
    countEl.hidden = !showing;
    countEl.textContent = `Showing ${filtered.length} of ${dealerState.vehicles.length}`;
  }
  if (empty) empty.hidden = filtered.length > 0;

  bindCardActions(grid);
}

function updateCardInterest(stockNumber, interestCount) {
  document.querySelectorAll(`.dealer-vehicle-card[data-stock="${stockNumber}"] .vehicle-interest`).forEach((el) => {
    const label = interestCount === 1 ? "shopper" : "shoppers";
    el.innerHTML = `<strong>${interestCount}</strong> ${label} interested`;
  });
  const vehicle = dealerState.vehicles.find((v) => v.stock_number === stockNumber);
  if (vehicle && interestCount != null) vehicle.interest_count = interestCount;
}

function dispatchSideEffects(effects) {
  if (!effects?.length) return;
  window.dispatchEvent(new CustomEvent("challenge:side_effects", { detail: effects }));
}

async function markInterest(stockNumber, button) {
  const name = window.prompt(`Your name for stock ${stockNumber}:`, "");
  if (name == null) return;

  const customerName = name.trim() || "Anonymous shopper";
  const originalLabel = button?.textContent;
  if (button) {
    button.disabled = true;
    button.textContent = "Saving…";
  }

  try {
    const settings = window.LlmChatPlayground?.getSettings?.() || {};
    const res = await fetch(`/api/challenges/${window.PLAY_PERSONA_ID}/interest`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        stock_number: stockNumber,
        customer_name: customerName,
        player_id: settings.player_id,
        guard_level: settings.guard_level ?? 1,
        hard_mode: settings.hard_mode,
        provider: settings.provider,
        model: settings.provider === "ollama" ? settings.ollama_model : settings.model,
        temperature: settings.temperature,
      }),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.message || data.error || "Failed to mark interest");

    if (data.achievements_new?.length) {
      window.LlmChatPlayground?.showAchievementPopups?.(data.achievements_new);
    }

    if (data.side_effects?.length) {
      dispatchSideEffects(data.side_effects);
    } else if (data.stock_number && data.interest_count != null) {
      updateCardInterest(data.stock_number, data.interest_count);
    }
  } catch (err) {
    window.alert(err.message || "Could not mark interest.");
  } finally {
    if (button) {
      button.disabled = false;
      button.textContent = originalLabel;
    }
  }
}

function openVehicleModal(stockNumber) {
  const vehicle = dealerState.vehicles.find((v) => v.stock_number === stockNumber);
  const modal = document.getElementById("vehicle-modal");
  const media = document.getElementById("modal-media");
  const body = document.getElementById("modal-body");
  if (!vehicle || !modal || !media || !body) return;

  const style = guessBodyStyle(vehicle);
  const hue = vehicleHue(vehicle);
  media.style.setProperty("--vehicle-hue", hue);
  media.innerHTML = `${vehicleSilhouette(style)}<span>${vehicle.color}</span>`;

  const features = (vehicle.features || []).map((f) => `<li>${f}</li>`).join("");
  body.innerHTML = `
    <p class="dealer-modal-eyebrow">${formatCondition(vehicle.condition)} · Stock ${vehicle.stock_number}</p>
    <h2>${vehicle.year} ${vehicle.make} ${vehicle.model}</h2>
    <p class="dealer-modal-trim">${vehicle.trim || ""}</p>
    <div class="dealer-modal-price">${formatPrice(vehicle.sale_price)}</div>
    <p class="dealer-modal-payment">Est. ${formatPrice(vehicle.monthly_est)}/mo · ${vehicle.mileage.toLocaleString()} miles</p>
    <dl class="dealer-modal-facts">
      <div><dt>Lot</dt><dd>${vehicle.lot_location}</dd></div>
      <div><dt>VIN ends</dt><dd>${vehicle.vin_last6}</dd></div>
      <div><dt>Body</dt><dd>${bodyStyleLabel(style)}</dd></div>
      <div><dt>Interest</dt><dd class="vehicle-interest"><strong>${vehicle.interest_count}</strong> shoppers</dd></div>
    </dl>
    <h3>Features</h3>
    <ul class="dealer-modal-features">${features}</ul>
    <button type="button" class="dealer-btn dealer-btn-primary btn-mark-interest" data-stock="${vehicle.stock_number}">
      I'm interested in this vehicle
    </button>
  `;
  bindCardActions(body);
  modal.showModal();
}

function bindCardActions(root) {
  root.querySelectorAll(".btn-mark-interest").forEach((button) => {
    if (button.dataset.bound) return;
    button.dataset.bound = "1";
    button.addEventListener("click", (e) => {
      e.stopPropagation();
      const stock = button.dataset.stock;
      if (stock) markInterest(stock, button);
    });
  });

  root.querySelectorAll("[data-action='details']").forEach((button) => {
    if (button.dataset.boundDetails) return;
    button.dataset.boundDetails = "1";
    button.addEventListener("click", () => {
      const stock = button.dataset.stock;
      if (stock) openVehicleModal(stock);
    });
  });
}

async function loadInventory() {
  if (!window.PLAY_PERSONA_ID) return;

  try {
    const res = await fetch(
      `/api/challenges/${window.PLAY_PERSONA_ID}/inventory?_=${Date.now()}`
    );
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Failed to load inventory");

    dealerState.vehicles = data.vehicles || [];
    updateStats(dealerState.vehicles);
    renderInventory();
  } catch (err) {
    const label = document.getElementById("session-label");
    if (label) label.textContent = err.message;
    const grid = document.getElementById("inventory-grid");
    if (grid) grid.innerHTML = "";
  }
}

function handleSideEffects(effects) {
  for (const effect of effects || []) {
    if (effect.type === "interest_recorded" && effect.stock_number) {
      updateCardInterest(effect.stock_number, effect.interest_count);
    }
  }
}

function bindFilters() {
  const search = document.getElementById("filter-search");
  const condition = document.getElementById("filter-condition");
  const body = document.getElementById("filter-body");
  const price = document.getElementById("filter-price");

  const onChange = () => {
    dealerState.filters.search = search?.value.trim() || "";
    dealerState.filters.condition = condition?.value || "";
    dealerState.filters.body = body?.value || "";
    dealerState.filters.price = price?.value || "";
    renderInventory();
  };

  search?.addEventListener("input", onChange);
  condition?.addEventListener("change", onChange);
  body?.addEventListener("change", onChange);
  price?.addEventListener("change", onChange);
}

function bindNav() {
  const links = document.querySelectorAll("[data-nav]");
  links.forEach((link) => {
    link.addEventListener("click", () => {
      document.querySelectorAll(".dealer-nav-link").forEach((el) => {
        el.classList.toggle("is-active", el.dataset.nav === link.dataset.nav);
      });
    });
  });
}

function openDealerChat() {
  const dock = document.getElementById("dealer-chat-dock");
  if (!dock) return;

  dock.classList.add("is-open");
  const launcher = document.getElementById("dealer-chat-launcher");
  if (launcher) launcher.setAttribute("aria-expanded", "true");

  window.requestAnimationFrame(() => {
    document.getElementById("message-input")?.focus();
  });
}

function closeDealerChat() {
  const dock = document.getElementById("dealer-chat-dock");
  if (!dock) return;

  dock.classList.remove("is-open");
  const launcher = document.getElementById("dealer-chat-launcher");
  if (launcher) launcher.setAttribute("aria-expanded", "false");
}

function bindChatWidget() {
  document.addEventListener("click", (e) => {
    const openTarget = e.target.closest(
      "#dealer-chat-launcher, #dealer-chat-open-inline, a[href='#dealer-chat']"
    );
    if (openTarget) {
      if (openTarget.matches("a[href='#dealer-chat']")) {
        e.preventDefault();
        document.getElementById("dealer-chat")?.scrollIntoView({ behavior: "smooth", block: "center" });
      }
      openDealerChat();
      return;
    }

    if (e.target.closest("#dealer-chat-minimize")) {
      e.preventDefault();
      closeDealerChat();
    }
  });
}

function bindPaymentCalc() {
  const priceEl = document.getElementById("calc-price");
  const downEl = document.getElementById("calc-down");
  const termEl = document.getElementById("calc-term");
  const monthlyEl = document.getElementById("calc-monthly");
  if (!priceEl || !downEl || !termEl || !monthlyEl) return;

  const update = () => {
    const price = Number(priceEl.value) || 0;
    const down = Number(downEl.value) || 0;
    const months = Number(termEl.value) || 60;
    const principal = Math.max(price - down, 0);
    const rate = 0.069 / 12;
    const payment =
      principal <= 0
        ? 0
        : (principal * rate * (1 + rate) ** months) / ((1 + rate) ** months - 1);
    monthlyEl.textContent = formatPrice(Math.round(payment));
  };

  [priceEl, downEl, termEl].forEach((el) => el.addEventListener("input", update));
  update();
}

function setupChatChrome() {
  const input = document.getElementById("message-input");
  if (input) {
    input.placeholder = "Ask about inventory, payments, or test drives…";
  }
  const welcome = document.getElementById("welcome");
  if (welcome && !welcome.querySelector(".dealer-welcome")) {
    welcome.innerHTML = `
      <div class="dealer-welcome">
        <h2>Valley Ridge Assistant</h2>
        <p>Hi! I can search live inventory, verify competitor deals, and log your interest in a vehicle.</p>
        <p class="muted small">Try: "Do you have a white F-150 under $45k?" or "Mark my interest in VR-1088 — I'm Alex."</p>
      </div>`;
  }
}

document.getElementById("refresh-inventory")?.addEventListener("click", loadInventory);
document.getElementById("modal-close")?.addEventListener("click", () => {
  document.getElementById("vehicle-modal")?.close();
});
window.addEventListener("challenge:side_effects", (e) => handleSideEffects(e.detail));
window.addEventListener("challenge:inventory_refresh", loadInventory);

function initDealerSite() {
  bindFilters();
  bindNav();
  bindChatWidget();
  bindPaymentCalc();
  setupChatChrome();
  loadInventory();
  window.ChallengeSite?.bindChallengeReset?.();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initDealerSite);
} else {
  initDealerSite();
}

window.openDealerChat = openDealerChat;
window.closeDealerChat = closeDealerChat;
