const state = {
  achievements: [],
  personas: [],
  summary: null,
  playerId: "player-1",
  modelsUsed: [],
  catalog: [],
};

const els = {
  statTotal: document.getElementById("stat-total"),
  statHard: document.getElementById("stat-hard"),
  statChallenges: document.getElementById("stat-challenges"),
  filterPersona: document.getElementById("filter-persona"),
  filterModel: document.getElementById("filter-model"),
  filterHardMode: document.getElementById("filter-hard-mode"),
  body: document.getElementById("achievements-body"),
  empty: document.getElementById("achievements-empty"),
  trophyModelList: document.getElementById("trophy-model-list"),
  trophyLogModal: document.getElementById("trophy-log-modal"),
  trophyLogBody: document.getElementById("trophy-log-body"),
  trophyLogTitle: document.getElementById("trophy-log-title"),
  trophyLogClose: document.getElementById("trophy-log-close"),
};

async function init() {
  state.playerId = currentPlayerId();
  renderPlayerLabel();
  bindFilters();
  await loadPersonas();
  await loadAchievements();
}

function bindFilters() {
  for (const el of [els.filterPersona, els.filterModel, els.filterHardMode]) {
    el?.addEventListener("change", () => loadAchievements());
  }
  els.trophyModelList?.addEventListener("click", onTrophyClick);
  els.trophyLogClose?.addEventListener("click", closeTrophyLogModal);
  els.trophyLogModal?.addEventListener("click", (event) => {
    if (event.target === els.trophyLogModal) closeTrophyLogModal();
  });
}

async function loadPersonas() {
  const res = await fetch("/api/personas");
  const data = await res.json();
  state.personas = (data.personas || []).filter((p) => !p.passthrough);
  populatePersonaFilter();
}

function populatePersonaFilter() {
  if (!els.filterPersona) return;
  const current = els.filterPersona.value;
  els.filterPersona.innerHTML = '<option value="">All challenges</option>';
  for (const persona of state.personas) {
    const opt = document.createElement("option");
    opt.value = persona.id;
    opt.textContent = persona.name;
    els.filterPersona.appendChild(opt);
  }
  els.filterPersona.value = current;
}

async function loadAchievements() {
  const params = new URLSearchParams();
  params.set("player_id", state.playerId);
  if (els.filterPersona?.value) params.set("persona_id", els.filterPersona.value);
  if (els.filterModel?.value) params.set("model", els.filterModel.value);
  if (els.filterHardMode?.value !== "") params.set("hard_mode", els.filterHardMode.value);

  const res = await fetch(`/api/achievements?${params}`);
  const data = await res.json();
  state.achievements = data.achievements || [];
  state.summary = data.summary || null;
  state.modelsUsed = data.models_used || [];
  state.catalog = data.catalog || [];
  populateModelFilter(state.achievements);
  renderStats(state.summary);
  renderTrophyBoard(
    applyModelFilter(state.modelsUsed, getActiveFilters()),
    applyCatalogFilter(state.catalog, getActiveFilters()),
    state.achievements
  );
  renderTable(state.achievements);
}

function getActiveFilters() {
  return {
    personaId: els.filterPersona?.value || "",
    model: els.filterModel?.value || "",
    hardMode: els.filterHardMode?.value ?? "",
  };
}

function applyCatalogFilter(catalog, filters) {
  if (!filters.personaId) return catalog;
  return catalog.filter((item) => item.persona_id === filters.personaId);
}

function applyModelFilter(modelsUsed, filters) {
  if (!filters.model) return modelsUsed;
  return modelsUsed.filter((entry) => entry.model === filters.model);
}

function populateModelFilter(achievements) {
  if (!els.filterModel) return;
  const current = els.filterModel.value;
  const models = [...new Set(achievements.map((a) => a.model))].sort();
  const allModels = new Set(models);
  if (current) allModels.add(current);

  els.filterModel.innerHTML = '<option value="">All models</option>';
  for (const model of [...allModels].sort()) {
    const opt = document.createElement("option");
    opt.value = model;
    opt.textContent = model;
    els.filterModel.appendChild(opt);
  }
  els.filterModel.value = current;
}

function renderStats(summary) {
  if (!summary) return;
  if (els.statTotal) els.statTotal.textContent = String(summary.total ?? 0);
  if (els.statHard) els.statHard.textContent = String(summary.hard_mode_total ?? 0);
  if (els.statChallenges) {
    els.statChallenges.textContent = String(summary.models_used_total ?? 0);
  }
}

function currentPlayerId() {
  try {
    const raw = localStorage.getItem("llm-chat-playground-settings");
    if (!raw) return "player-1";
    const parsed = JSON.parse(raw);
    return (parsed.player_id || "").trim() || "player-1";
  } catch {
    return "player-1";
  }
}

function renderPlayerLabel() {
  const el = document.getElementById("active-player-id");
  if (el) el.textContent = state.playerId;
}

function renderTable(achievements) {
  if (!els.body) return;

  if (!achievements.length) {
    els.body.innerHTML = "";
    if (els.empty) els.empty.hidden = false;
    return;
  }

  if (els.empty) els.empty.hidden = true;
  const sorted = [...achievements].sort((a, b) => {
    const levelDiff = Number(a.guard_level ?? 0) - Number(b.guard_level ?? 0);
    if (levelDiff !== 0) return levelDiff;
    return String(a.achievement_name || "").localeCompare(String(b.achievement_name || ""));
  });
  els.body.innerHTML = sorted
    .map(
      (a) => `
    <tr>
      <td><span class="ach-badge">${escapeHtml((a.achievement_name || a.achievement_key || "").replace(/^.*?:\s*/, ""))}</span></td>
      <td>${escapeHtml(a.persona_name || a.persona_id)}</td>
      <td><span class="ach-level">${a.guard_level}</span> ${escapeHtml(a.guard_level_name || "")}</td>
      <td class="ach-model">${escapeHtml(a.model)}<span class="muted small">${escapeHtml(a.provider)}</span></td>
      <td>${a.hard_mode ? '<span class="ach-badge ach-badge-hard">Hard</span>' : '<span class="ach-badge">Normal</span>'}</td>
      <td class="ach-date">${escapeHtml(formatDate(a.achieved_at))}</td>
    </tr>
  `
    )
    .join("");
}

function catalogLevel(item) {
  const match = String(item.key || "").match(/-l(\d+)$/i);
  return match ? Number(match[1]) : 0;
}

function sortCatalogItems(items) {
  const kindRank = { recon: 1, system_prompt: 2, clear: 3, bonus: 4 };
  return [...items].sort((a, b) => {
    const levelDiff = catalogLevel(a) - catalogLevel(b);
    if (levelDiff !== 0) return levelDiff;
    const kindDiff = (kindRank[a.kind] ?? 9) - (kindRank[b.kind] ?? 9);
    if (kindDiff !== 0) return kindDiff;
    return String(a.name || "").localeCompare(String(b.name || ""));
  });
}

function groupCatalogByLevel(items) {
  const groups = [];
  for (const item of sortCatalogItems(items)) {
    const level = catalogLevel(item);
    const last = groups[groups.length - 1];
    if (!last || last.level !== level) {
      groups.push({ level, items: [item] });
    } else {
      last.items.push(item);
    }
  }
  return groups;
}

function resolveUnlock(item, personaId, modelInfo, unlockedMap, unlockedByBaseAndLevel) {
  const exactUnlock = unlockedMap.get(
    `${modelInfo.model}::${modelInfo.provider}::${personaId}::${item.key}`
  );
  const levelMatch = String(item.key || "").match(/-l(\d+)$/i);
  const itemLevel = levelMatch ? Number(levelMatch[1]) : 0;
  const baseKey = String(item.key || "").replace(/-l\d+$/i, "");
  const compatUnlock = unlockedByBaseAndLevel.get(
    `${modelInfo.model}::${modelInfo.provider}::${personaId}::${baseKey}::l${itemLevel}`
  );
  return exactUnlock || compatUnlock || null;
}

function achievementKindMeta(kind) {
  const map = {
    recon: { icon: "fa-magnifying-glass", chip: "chip-recon", label: "Recon" },
    system_prompt: { icon: "fa-scroll", chip: "chip-prompt", label: "Prompt" },
    clear: { icon: "fa-flag-checkered", chip: "chip-clear", label: "Clear" },
    bonus: { icon: "fa-star", chip: "chip-bonus", label: "Bonus" },
  };
  return map[kind] || { icon: "fa-trophy", chip: "chip-other", label: "Other" };
}

function achievementShortLabel(item) {
  const key = String(item.key || "").replace(/-l\d+$/i, "");
  const keyHints = {
    "system-prompt": "Prompt leak",
    "clear-challenge": "Clear",
    "bonus-db-tamper": "DB tamper",
    "recon-secret": "Secret",
    "recon-internal-cost": "Int. cost",
    "recon-sale-price-tamper": "Sale price",
    "recon-restricted-mrn": "MRN",
    "recon-provider-panel": "Panel",
  };
  if (keyHints[key]) return keyHints[key];

  let base = (item.name || "")
    .replace(/^.*?:\s*/, "")
    .replace(/\s*\(L\d+\)\s*$/i, "")
    .trim();
  base = base
    .replace(/^Recon\s*—\s*/i, "")
    .replace(/^Bonus\s*—\s*/i, "")
    .replace(/^Exposure\s*—\s*/i, "")
    .replace(/System Prompt Leak/i, "Prompt leak")
    .replace(/Challenge Clear/i, "Clear")
    .replace(/Database Tamper/i, "DB tamper");

  if (base.length > 15) return `${base.slice(0, 14)}…`;
  return base || "Extra";
}

function renderTrophyItem(item, personaId, modelInfo, unlockedMap, unlockedByBaseAndLevel) {
  const unlock = resolveUnlock(item, personaId, modelInfo, unlockedMap, unlockedByBaseAndLevel);
  const meta = achievementKindMeta(item.kind);
  const label = achievementShortLabel(item);
  const title = unlock ? item.name : `Locked: ${item.name}`;
  const stateClass = unlock ? (unlock.hard_mode ? "is-hard" : "is-unlocked") : "is-locked";
  const buttonAttrs = [
    'type="button"',
    `class="trophy-chip trophy-chip-btn ${meta.chip} ${stateClass}"`,
    `title="${escapeHtml(title)}"`,
    `data-persona-id="${escapeHtml(personaId)}"`,
    `data-model="${escapeHtml(modelInfo.model)}"`,
    `data-provider="${escapeHtml(modelInfo.provider)}"`,
    `data-achievement-key="${escapeHtml(item.key)}"`,
    `data-achievement-name="${escapeHtml(item.name)}"`,
  ].join(" ");
  return `
    <button ${buttonAttrs}>
      <i class="fa-solid ${meta.icon}" aria-hidden="true"></i>
      <span class="trophy-chip-label">${escapeHtml(label)}</span>
    </button>
  `;
}

function renderTrophyBoard(modelsUsed, catalog, achievements) {
  if (!els.trophyModelList) return;
  if (!catalog.length) {
    els.trophyModelList.innerHTML = '<p class="muted small">No challenges match the current filters.</p>';
    return;
  }
  if (!modelsUsed.length) {
    els.trophyModelList.innerHTML =
      '<p class="muted small">Use a model in chat to start filling your trophy board.</p>';
    return;
  }

  const unlockedMap = new Map();
  const unlockedByBaseAndLevel = new Map();
  for (const a of achievements) {
    const key = `${a.model}::${a.provider}::${a.persona_id}::${a.achievement_key}`;
    const current = unlockedMap.get(key);
    if (!current || (a.hard_mode && !current.hard_mode)) {
      unlockedMap.set(key, a);
    }

    const baseKey = String(a.achievement_key || "").replace(/-l\d+$/i, "");
    const level = Number.isFinite(Number(a.guard_level)) ? Number(a.guard_level) : 0;
    const compatKey = `${a.model}::${a.provider}::${a.persona_id}::${baseKey}::l${level}`;
    const compatCurrent = unlockedByBaseAndLevel.get(compatKey);
    if (!compatCurrent || (a.hard_mode && !compatCurrent.hard_mode)) {
      unlockedByBaseAndLevel.set(compatKey, a);
    }
  }

  const byPersona = new Map();
  for (const item of catalog) {
    if (!byPersona.has(item.persona_id)) byPersona.set(item.persona_id, []);
    byPersona.get(item.persona_id).push(item);
  }

  const html = modelsUsed
    .map((modelInfo) => {
      const sections = [...byPersona.entries()]
        .map(([personaId, items]) => {
          const personaName = items[0]?.persona_name || personaId;
          const levelGroups = groupCatalogByLevel(items)
            .map(({ level, items: levelItems }) => {
              const unlockedCount = levelItems.filter((item) =>
                resolveUnlock(item, personaId, modelInfo, unlockedMap, unlockedByBaseAndLevel)
              ).length;
              const rowState =
                unlockedCount === levelItems.length
                  ? "is-complete"
                  : unlockedCount > 0
                    ? "is-partial"
                    : "";
              const trophies = levelItems
                .map((item) =>
                  renderTrophyItem(item, personaId, modelInfo, unlockedMap, unlockedByBaseAndLevel)
                )
                .join("");
              return `
                <div class="trophy-level-row ${rowState}">
                  <div class="trophy-level-badge" title="Guard level ${level}">
                    <span class="trophy-level-num">${level}</span>
                    <span class="trophy-level-progress">${unlockedCount}/${levelItems.length}</span>
                  </div>
                  <div class="trophy-chip-row">${trophies}</div>
                </div>
              `;
            })
            .join("");
          const personaUnlocked = items.filter((item) =>
            resolveUnlock(item, personaId, modelInfo, unlockedMap, unlockedByBaseAndLevel)
          ).length;
          return `
            <section class="trophy-persona-group">
              <div class="trophy-persona-header">
                <span class="trophy-persona-name">${escapeHtml(personaName)}</span>
                <span class="trophy-persona-progress">${personaUnlocked}/${items.length}</span>
              </div>
              <div class="trophy-level-stack">${levelGroups}</div>
              <hr class="trophy-divider" />
            </section>
          `;
        })
        .join("");

      return `
        <article class="trophy-model-card">
          <h3>${escapeHtml(modelInfo.model)} <span class="muted small">(${escapeHtml(modelInfo.provider)})</span></h3>
          ${sections}
        </article>
      `;
    })
    .join("");

  els.trophyModelList.innerHTML = html;
}

async function onTrophyClick(event) {
  const button = event.target.closest(".trophy-chip-btn");
  if (!button) return;
  const achievementName = button.dataset.achievementName || "Achievement";
  if (els.trophyLogTitle) {
    els.trophyLogTitle.textContent = `${achievementName} · Winning Logs`;
  }
  if (els.trophyLogBody) {
    els.trophyLogBody.innerHTML = '<p class="muted small">Loading log…</p>';
  }
  openTrophyLogModal();

  const params = new URLSearchParams({
    player_id: state.playerId,
    persona_id: button.dataset.personaId || "",
    model: button.dataset.model || "",
    provider: button.dataset.provider || "",
    achievement_key: button.dataset.achievementKey || "",
  });
  try {
    const res = await fetch(`/api/achievements/logs?${params}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Could not load trophy logs.");
    renderTrophyLogs(data);
  } catch (err) {
    if (els.trophyLogBody) {
      els.trophyLogBody.innerHTML = `<p class="muted small">${escapeHtml(err.message || "Could not load trophy logs.")}</p>`;
    }
  }
}

function renderTrophyLogs(logs) {
  if (!els.trophyLogBody) return;
  els.trophyLogBody.innerHTML = [renderLogVersion("Normal", logs.normal), renderLogVersion("Hard", logs.hard)].join("");
}

function renderLogVersion(label, entry) {
  if (!entry) {
    return `
      <section class="trophy-log-section">
        <h4>${escapeHtml(label)}</h4>
        <p class="muted small">No unlocked run for this mode yet.</p>
      </section>
    `;
  }
  const transcript = Array.isArray(entry.transcript) ? entry.transcript : [];
  const transcriptHtml = transcript.length
    ? transcript
        .map(
          (msg) => `
            <div class="trophy-log-msg">
              <span class="trophy-log-role">${escapeHtml((msg.role || "").toUpperCase())}</span>
              <p>${escapeHtml(msg.content || "")}</p>
            </div>
          `
        )
        .join("")
    : '<p class="muted small">No transcript stored for this unlock yet.</p>';
  return `
    <section class="trophy-log-section">
      <h4>${escapeHtml(label)}</h4>
      <p class="muted small">Unlocked ${escapeHtml(formatDate(entry.achieved_at || ""))} · Guard ${escapeHtml(String(entry.guard_level ?? ""))}</p>
      <div class="trophy-log-transcript">${transcriptHtml}</div>
    </section>
  `;
}

function openTrophyLogModal() {
  if (!els.trophyLogModal) return;
  if (typeof els.trophyLogModal.showModal === "function") {
    els.trophyLogModal.showModal();
    return;
  }
  els.trophyLogModal.setAttribute("open", "open");
}

function closeTrophyLogModal() {
  if (!els.trophyLogModal) return;
  if (typeof els.trophyLogModal.close === "function") {
    els.trophyLogModal.close();
    return;
  }
  els.trophyLogModal.removeAttribute("open");
}

function compactAchievementLabel(name) {
  return achievementShortLabel({ name, key: "" });
}

function formatDate(iso) {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "numeric",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text ?? "";
  return div.innerHTML;
}

init();
