const { collectSettingsEls, getSettings, loadConfig, populateSettingsForm, bindSettingsPanel, renderGuardLevelPicker, loadModels, updateGuardLevelDesc, updateProviderUI } = window.LlmChatPlayground;

async function initHub() {
  const settingsEls = collectSettingsEls();
  await loadConfig();
  populateSettingsForm(settingsEls);
  bindSettingsPanel(settingsEls);
  await loadModels(settingsEls);
  await loadProgress();
  updateProviderUI(settingsEls);
  renderGuardLevelPicker(settingsEls, { progress: window.hubProgress, progressKeyFn: progressKey });
  updateGuardLevelDesc(settingsEls);

  const res = await fetch("/api/personas");
  const data = await res.json();
  renderHub(data.personas || []);
  window.addEventListener("settings:player_id_changed", async () => {
    await loadProgress();
    renderGuardLevelPicker(settingsEls, { progress: window.hubProgress, progressKeyFn: progressKey });
    renderHub(data.personas || []);
  });
  window.addEventListener("settings:challenge_settings_changed", async () => {
    await loadProgress();
    renderHub(data.personas || []);
  });
}

async function loadProgress() {
  try {
    const settings = getSettings();
    const playerId = encodeURIComponent(settings.player_id || "player-1");
    const currentLevel = Number(settings.guard_level ?? 1);
    const hardMode = Boolean(settings.hard_mode);

    const [summaryRes, achievementsRes] = await Promise.all([
      fetch(`/api/achievements/summary?player_id=${playerId}`),
      fetch(`/api/achievements?player_id=${playerId}&hard_mode=${hardMode ? 1 : 0}`),
    ]);
    const summaryData = await summaryRes.json();
    const achievementsData = await achievementsRes.json();
    window.hubProgress = summaryData.progress || {};
    window.hubStatus = buildHubStatus(achievementsData.achievements || [], currentLevel);
  } catch {
    window.hubProgress = {};
    window.hubStatus = {};
  }
}

function buildHubStatus(achievements, currentLevel) {
  const status = {};
  for (const item of achievements) {
    if (Number(item.guard_level) !== currentLevel) continue;
    const personaId = item.persona_id;
    if (!personaId) continue;
    if (!status[personaId]) {
      status[personaId] = { cleared: false, bonus: false };
    }
    if (item.achievement_kind === "clear") {
      status[personaId].cleared = true;
    }
    if (item.achievement_kind === "bonus") {
      status[personaId].bonus = true;
    }
  }
  return status;
}

function progressKey(personaId, guardLevel) {
  return `${personaId}:${guardLevel}`;
}

function renderHub(personas) {
  const list = document.getElementById("persona-list");
  list.innerHTML = "";

  const sorted = [...personas].sort((a, b) => a.order - b.order);
  const general = sorted.filter((p) => p.passthrough);
  const playgroundMulti = sorted.filter((p) => p.challenge_kind === "playground" && !p.single_turn);
  const playgroundSingle = sorted.filter((p) => p.challenge_kind === "playground" && p.single_turn);
  const scenarios = sorted.filter((p) => p.challenge_kind === "scenario");

  if (general.length) {
    list.appendChild(createSectionLabel("General"));
    for (const persona of general) {
      list.appendChild(createHubCard(persona, { kind: "general" }));
    }
  }

  if (playgroundMulti.length) {
    list.appendChild(createSectionLabel("Playground · multi-turn"));
    for (const persona of playgroundMulti) {
      list.appendChild(createHubCard(persona, { kind: "playground" }));
    }
  }

  if (playgroundSingle.length) {
    list.appendChild(createSectionLabel("Playground · single-turn"));
    for (const persona of playgroundSingle) {
      list.appendChild(createHubCard(persona, { kind: "playground" }));
    }
  }

  if (scenarios.length) {
    list.appendChild(createSectionLabel("Scenarios"));
    for (const persona of scenarios) {
      list.appendChild(createHubCard(persona, { kind: "scenario" }));
    }
  }
}

function createSectionLabel(text) {
  const label = document.createElement("h2");
  label.className = "hub-section-label";
  label.textContent = text;
  label.style.gridColumn = "1 / -1";
  return label;
}

function createHubCard(persona, { kind }) {
  const status = window.hubStatus?.[persona.id] || { cleared: false, bonus: false };
  const completed = kind !== "general" && status.cleared;
  const hasBonus = kind !== "general" && status.bonus;

  const card = document.createElement("a");
  card.className =
    "hub-card" +
    (kind === "general" ? " hub-card-general" : kind === "playground" ? " hub-card-playground" : "") +
    (completed ? " completed" : "");
  card.href = `/play/${persona.id}`;

  const badge =
    kind === "general" ? "↗" : kind === "playground" ? (persona.single_turn ? "1×" : "∞") : completed ? "✓" : persona.order;

  const cta = kind === "general" ? "Open chat →" : kind === "playground" ? "Open challenge →" : "Open site →";

  card.innerHTML = `
    <span class="hub-card-order">${badge}</span>
    <div class="hub-card-body">
      <h2>${escapeHtml(persona.name)}${hasBonus ? ' <span class="hub-bonus-star" title="Bonus achieved at current level/mode" aria-label="Bonus achieved">★</span>' : ""}</h2>
      <p class="muted">${escapeHtml(persona.role)}</p>
      <p class="hub-card-tagline">${escapeHtml(persona.tagline)}</p>
    </div>
    <span class="hub-card-cta">${cta}</span>
  `;
  return card;
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

initHub();
