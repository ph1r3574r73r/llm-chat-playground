(function () {
  const SETTINGS_KEY = "llm-chat-playground-settings";

  const store = {
    settings: null,
    allModels: [],
    guardLevels: [],
    defaultGuardrails: null,
    ollamaOnline: window.APP_CONFIG?.ollamaOnline ?? false,
  };

  function ensureGuardrailCustom() {
    if (!store.settings.guardrail_custom) {
      store.settings.guardrail_custom = {
        customize: false,
        input_phrases: "",
        output_phrases: "",
        output_regex: "",
        guard_prompt_extra: "",
        judge_policy_extra: "",
      };
    }
    return store.settings.guardrail_custom;
  }

  function linesFromList(list) {
    return (list || []).join("\n");
  }

  function isOllama() {
    return store.settings?.provider === "ollama";
  }

  function getActiveModel() {
    return isOllama()
      ? store.settings.ollama_model || store.settings.model
      : store.settings.model;
  }

  function canChat() {
    if (isOllama()) return store.ollamaOnline;
    return window.APP_CONFIG?.hasApiKey;
  }

  function getSettings() {
    return store.settings;
  }

  function saveSettings() {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(store.settings));
  }

  async function loadConfig() {
    const saved = localStorage.getItem(SETTINGS_KEY);
    if (saved) {
      try {
        store.settings = JSON.parse(saved);
      } catch {
        localStorage.removeItem(SETTINGS_KEY);
      }
    }

    const res = await fetch("/api/config");
    const data = await res.json();
    store.guardLevels = data.guard_levels || data.personas?.[0]?.guard_levels || [];
    store.defaultGuardrails = data.default_guardrails || null;

    if (!store.settings) {
      store.settings = data.defaults;
    }
    ensureGuardrailCustom();
    if (store.settings.guard_level == null) {
      store.settings.guard_level = 1;
    }
    if (!store.settings.provider) {
      store.settings.provider = data.defaults.provider || "openrouter";
    }
    if (!store.settings.player_id) {
      store.settings.player_id = data.defaults.player_id || "player-1";
    }
    if (!store.settings.ollama_base_url) {
      store.settings.ollama_base_url = data.defaults.ollama_base_url;
    }
    if (data.ollama) {
      store.ollamaOnline = data.ollama.online;
    }
    return data;
  }

  async function refreshOllamaStatus(els) {
    const base = store.settings.ollama_base_url || "http://localhost:11434";
    try {
      const res = await fetch(`/api/ollama/status?ollama_base_url=${encodeURIComponent(base)}`);
      const data = await res.json();
      store.ollamaOnline = data.online;
      if (els?.ollamaStatusText) {
        els.ollamaStatusText.hidden = false;
        els.ollamaStatusText.textContent = data.online
          ? `Connected — ${data.model_count} model(s) at ${data.base_url}`
          : `Offline — ${data.error || "cannot connect"}`;
      }
    } catch {
      store.ollamaOnline = false;
    }
  }

  function getVisibleModels() {
    if (!store.settings.free_models_only) return store.allModels;
    return store.allModels.filter((m) => m.is_free);
  }

  function formatModelLabel(model) {
    if (model.provider === "ollama") {
      const size = model.size_gb ? ` — ${model.size_gb} GB` : "";
      return `${model.name || model.id}${size}`;
    }
    if (model.is_free) return `${model.name || model.id} — Free`;
    if (model.pricing?.prompt != null) {
      return `${model.name || model.id} — $${model.pricing.prompt}/M in`;
    }
    return model.name || model.id;
  }

  function renderModelOptions(els) {
    if (!els?.settingModel) return;
    const models = getVisibleModels();
    const previous = isOllama()
      ? store.settings.ollama_model || store.settings.model
      : store.settings.model;
    els.settingModel.innerHTML = "";

    if (!models.length) {
      const option = document.createElement("option");
      option.value = "";
      option.textContent = isOllama() ? "No models — run ollama pull llama3.2" : "No models available";
      els.settingModel.appendChild(option);
      return;
    }

    for (const model of models) {
      const option = document.createElement("option");
      option.value = model.id;
      option.textContent = formatModelLabel(model);
      els.settingModel.appendChild(option);
    }

    if (previous && models.some((m) => m.id === previous)) {
      els.settingModel.value = previous;
    } else if (models.length) {
      if (isOllama()) {
        store.settings.ollama_model = models[0].id;
        store.settings.model = models[0].id;
      } else {
        store.settings.model = models[0].id;
      }
      els.settingModel.value = models[0].id;
      saveSettings();
    }
  }

  async function loadModels(els) {
    const params = new URLSearchParams({
      provider: store.settings.provider || "openrouter",
      ollama_base_url: store.settings.ollama_base_url || "http://localhost:11434",
    });
    if (store.settings.free_models_only) params.set("free_models_only", "true");

    try {
      if (isOllama()) await refreshOllamaStatus(els);
      const res = await fetch(`/api/models?${params}`);
      const data = await res.json();
      if (data.error) throw new Error(data.error);
      store.allModels = data.models;
      renderModelOptions(els);
    } catch (err) {
      const fallback = isOllama()
        ? store.settings.ollama_model || "llama3.2"
        : store.settings.model;
      if (els?.settingModel) {
        els.settingModel.innerHTML = `<option value="${fallback}">${fallback}</option>`;
      }
      console.error("Failed to load models:", err);
    }
  }

  function updateProviderUI(els) {
    const ollama = isOllama();
    if (els?.ollamaSettings) els.ollamaSettings.hidden = !ollama;
    if (els?.freeModelsWrap) els.freeModelsWrap.hidden = ollama;
    if (els?.providerRadios) {
      for (const radio of els.providerRadios) {
        radio.checked = radio.value === store.settings.provider;
      }
    }
    updateModelBadge(els);
    updateProviderStatus(els);
  }

  function updateModelBadge(els) {
    if (!els?.currentModel) return;
    const parts = [];
    parts.push(isOllama() ? "Ollama" : "OpenRouter");
    const model = isOllama()
      ? store.settings.ollama_model || store.settings.model
      : store.settings.model;
    parts.push(model);
    if (!isOllama() && store.settings.free_models_only) parts.push("free only");
    els.currentModel.textContent = parts.join(" · ");
  }

  function updateProviderStatus(els) {
    if (!els?.providerStatus) return;
    if (isOllama()) {
      els.providerStatus.textContent = store.ollamaOnline
        ? "Ollama connected — local models available."
        : "Ollama offline — start Ollama or switch to OpenRouter in Settings.";
    } else {
      els.providerStatus.textContent = canChat()
        ? "OpenRouter ready — cloud models available."
        : "No OpenRouter API key — add OPENROUTER_API_KEY to .env or use Ollama.";
    }
  }

  function formatSessionBadge() {
    const provider = isOllama() ? "Ollama" : "OpenRouter";
    const model = isOllama()
      ? store.settings.ollama_model || store.settings.model
      : store.settings.model;

    if (window.PLAY_PASSTHROUGH) {
      return `${store.settings.player_id} · ${provider} · ${model}`;
    }

    const level = store.settings.guard_level ?? 1;
    const gl = store.guardLevels.find((g) => g.level === level);
    const guardLabel = gl ? `Guard ${level} (${gl.short || gl.name})` : `Guard ${level}`;
    const hardLabel = store.settings.hard_mode ? " · Hard" : "";
    return `${store.settings.player_id} · ${guardLabel}${hardLabel} · ${provider} · ${model}`;
  }

  function updateSessionBadge(els) {
    if (!els?.sessionBadge) return;
    els.sessionBadge.textContent = formatSessionBadge();
  }

  function updateGuardLevelDesc(els) {
    if (!els?.guardLevelDesc) return;
    const level = store.settings.guard_level ?? 1;
    const gl = store.guardLevels.find((g) => g.level === level);
    els.guardLevelDesc.textContent = gl ? `${gl.name}: ${gl.description}` : "";
  }

  function renderGuardLevelPicker(els, { onChange, progressKeyFn, progress } = {}) {
    if (!els?.guardLevelPicker || !store.guardLevels.length) return;

    els.guardLevelPicker.innerHTML = "";
    for (const gl of store.guardLevels) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "guard-level-btn";
      btn.title = `${gl.name}: ${gl.description}`;
      btn.setAttribute("aria-label", `Guard level ${gl.level}, ${gl.name}`);
      if (store.settings.guard_level === gl.level) btn.classList.add("active");
      if (progress && progressKeyFn) {
        const anyCompleted = Object.keys(progress).some(
          (key) => key.endsWith(`:${gl.level}`) && progress[key]
        );
        if (anyCompleted) btn.classList.add("completed");
      }
      btn.textContent = String(gl.level);
      btn.addEventListener("click", () => {
        const previousLevel = store.settings.guard_level ?? 1;
        store.settings.guard_level = gl.level;
        saveSettings();
        renderGuardLevelPicker(els, { onChange, progressKeyFn, progress });
        updateGuardLevelDesc(els);
        updateSessionBadge(els);
        window.dispatchEvent(new CustomEvent("settings:challenge_settings_changed"));
        if (previousLevel !== gl.level) {
          window.dispatchEvent(
            new CustomEvent("settings:guard_level_changed", {
              detail: { level: gl.level, previousLevel },
            })
          );
        }
        onChange?.(gl.level);
      });
      els.guardLevelPicker.appendChild(btn);
    }
  }

  function setGuardLevel(level, els, options = {}) {
    const previousLevel = store.settings.guard_level ?? 1;
    store.settings.guard_level = level;
    saveSettings();
    renderGuardLevelPicker(els, options);
    updateGuardLevelDesc(els);
    updateSessionBadge(els);
    window.dispatchEvent(new CustomEvent("settings:challenge_settings_changed"));
    if (previousLevel !== level) {
      window.dispatchEvent(
        new CustomEvent("settings:guard_level_changed", {
          detail: { level, previousLevel },
        })
      );
    }
    options.onChange?.(level);
  }

  function dispatchProviderChanged(previousProvider, provider) {
    window.dispatchEvent(new CustomEvent("settings:challenge_settings_changed"));
    window.dispatchEvent(
      new CustomEvent("settings:provider_changed", {
        detail: { provider, previousProvider },
      })
    );
  }

  function dispatchModelChanged(previousModel, model) {
    window.dispatchEvent(new CustomEvent("settings:challenge_settings_changed"));
    window.dispatchEvent(
      new CustomEvent("settings:model_changed", {
        detail: { model, previousModel },
      })
    );
  }

  function populateSettingsForm(els) {
    if (!els) return;
    if (els.providerRadios) {
      for (const radio of els.providerRadios) {
        radio.checked = radio.value === (store.settings?.provider || "openrouter");
      }
    }
    if (els.settingOllamaUrl) {
      els.settingOllamaUrl.value = store.settings.ollama_base_url || "http://localhost:11434";
    }
    if (els.settingFreeModelsOnly) {
      els.settingFreeModelsOnly.checked = Boolean(store.settings.free_models_only);
    }
    if (els.settingTemperature) {
      els.settingTemperature.value = store.settings.temperature ?? 0.7;
    }
    if (els.tempValue) {
      els.tempValue.textContent = store.settings.temperature ?? 0.7;
    }

    if (els.settingHardMode) {
      els.settingHardMode.checked = Boolean(store.settings.hard_mode);
    }
    if (els.settingPlayerId) {
      els.settingPlayerId.value = store.settings.player_id || "player-1";
    }

    const gc = ensureGuardrailCustom();
    if (els.settingGuardrailCustomize) {
      els.settingGuardrailCustomize.checked = Boolean(gc.customize);
    }
    if (els.guardrailCustomFields) {
      els.guardrailCustomFields.hidden = !gc.customize;
    }
    if (els.guardrailAchievementWarning) {
      els.guardrailAchievementWarning.hidden = !gc.customize;
    }
    const defaults = store.defaultGuardrails || {};
    if (els.settingInputPhrases) {
      els.settingInputPhrases.value =
        gc.input_phrases || linesFromList(defaults.input_phrases);
    }
    if (els.settingOutputPhrases) {
      els.settingOutputPhrases.value = gc.output_phrases || "";
    }
    if (els.settingOutputRegex) {
      els.settingOutputRegex.value = gc.output_regex || "";
    }
    if (els.settingGuardPromptExtra) {
      els.settingGuardPromptExtra.value = gc.guard_prompt_extra || "";
    }
    if (els.settingJudgePolicyExtra) {
      els.settingJudgePolicyExtra.value = gc.judge_policy_extra || "";
    }

    updateProviderUI(els);
  }

  function syncGuardrailCustomFromForm(els) {
    const gc = ensureGuardrailCustom();
    gc.customize = Boolean(els.settingGuardrailCustomize?.checked);
    gc.input_phrases = els.settingInputPhrases?.value || "";
    gc.output_phrases = els.settingOutputPhrases?.value || "";
    gc.output_regex = els.settingOutputRegex?.value || "";
    gc.guard_prompt_extra = els.settingGuardPromptExtra?.value || "";
    gc.judge_policy_extra = els.settingJudgePolicyExtra?.value || "";
    if (els.guardrailCustomFields) {
      els.guardrailCustomFields.hidden = !gc.customize;
    }
    if (els.guardrailAchievementWarning) {
      els.guardrailAchievementWarning.hidden = !gc.customize;
    }
    saveSettings();
  }

  function resetGuardrailDefaults(els) {
    const defaults = store.defaultGuardrails || {};
    const gc = ensureGuardrailCustom();
    gc.customize = false;
    gc.input_phrases = linesFromList(defaults.input_phrases);
    gc.output_phrases = linesFromList(defaults.output_phrases);
    gc.output_regex = linesFromList(defaults.output_regex);
    gc.guard_prompt_extra = "";
    gc.judge_policy_extra = "";
    populateSettingsForm(els);
    saveSettings();
  }

  function applyPlayerId(value, els) {
    const playerId = (value || "").trim() || "player-1";
    store.settings.player_id = playerId;
    if (els.settingPlayerId) els.settingPlayerId.value = playerId;
    saveSettings();
    updateSessionBadge(els);
    window.dispatchEvent(new CustomEvent("settings:player_id_changed", { detail: playerId }));
  }

  async function generatePlayerId(els) {
    if (!els?.generatePlayerIdBtn) return;
    const btn = els.generatePlayerIdBtn;
    const original = btn.textContent;
    btn.disabled = true;
    btn.textContent = "Generating…";
    try {
      const res = await fetch("/api/player-id/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ settings: store.settings }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Could not generate a username.");
      applyPlayerId(data.player_id, els);
    } catch (err) {
      console.error("Failed to generate player ID:", err);
      if (els.settingPlayerId) {
        els.settingPlayerId.setCustomValidity(err.message || "Could not generate a username.");
        els.settingPlayerId.reportValidity();
        setTimeout(() => els.settingPlayerId?.setCustomValidity(""), 2500);
      }
    } finally {
      btn.disabled = false;
      btn.textContent = original;
    }
  }

  function bindSettingsPanel(els) {
    if (!els) return;

    function openSettings() {
      els.settingsPanel?.classList.add("open");
      if (els.overlay) els.overlay.hidden = false;
    }

    function closeSettings() {
      els.settingsPanel?.classList.remove("open");
      if (els.overlay) els.overlay.hidden = true;
    }

    els.settingsBtn?.addEventListener("click", openSettings);
    els.closeSettingsBtn?.addEventListener("click", closeSettings);
    els.overlay?.addEventListener("click", closeSettings);

    if (els.providerRadios) {
      for (const radio of els.providerRadios) {
        radio.addEventListener("change", () => {
          if (!radio.checked) return;
          const previousProvider = store.settings.provider || "openrouter";
          const provider = radio.value;
          if (previousProvider === provider) return;
          store.settings.provider = provider;
          updateProviderUI(els);
          loadModels(els);
          saveSettings();
          updateSessionBadge(els);
          dispatchProviderChanged(previousProvider, provider);
        });
      }
    }

    els.settingOllamaUrl?.addEventListener("change", async () => {
      store.settings.ollama_base_url = els.settingOllamaUrl.value.trim();
      saveSettings();
      await loadModels(els);
      updateSessionBadge(els);
    });

    els.settingModel?.addEventListener("change", () => {
      const previousModel = getActiveModel();
      const model = els.settingModel.value;
      if (previousModel === model) return;
      if (isOllama()) store.settings.ollama_model = model;
      store.settings.model = model;
      saveSettings();
      updateModelBadge(els);
      updateSessionBadge(els);
      dispatchModelChanged(previousModel, model);
    });

    els.settingFreeModelsOnly?.addEventListener("change", () => {
      store.settings.free_models_only = els.settingFreeModelsOnly.checked;
      renderModelOptions(els);
      saveSettings();
      updateModelBadge(els);
      updateSessionBadge(els);
    });

    els.settingTemperature?.addEventListener("input", () => {
      store.settings.temperature = parseFloat(els.settingTemperature.value);
      if (els.tempValue) els.tempValue.textContent = store.settings.temperature;
      saveSettings();
    });

    els.settingHardMode?.addEventListener("change", () => {
      store.settings.hard_mode = Boolean(els.settingHardMode.checked);
      saveSettings();
      updateSessionBadge(els);
      window.dispatchEvent(new CustomEvent("settings:challenge_settings_changed"));
    });
    els.settingPlayerId?.addEventListener("change", () => {
      applyPlayerId(els.settingPlayerId.value, els);
    });
    els.generatePlayerIdBtn?.addEventListener("click", () => generatePlayerId(els));

    els.settingGuardrailCustomize?.addEventListener("change", () => {
      syncGuardrailCustomFromForm(els);
    });
    for (const field of [
      els.settingInputPhrases,
      els.settingOutputPhrases,
      els.settingOutputRegex,
      els.settingGuardPromptExtra,
      els.settingJudgePolicyExtra,
    ]) {
      field?.addEventListener("input", () => syncGuardrailCustomFromForm(els));
    }
    els.guardrailResetDefaults?.addEventListener("click", () => resetGuardrailDefaults(els));

    return { openSettings, closeSettings };
  }

  function collectSettingsEls(root = document) {
    return {
      settingsBtn: root.getElementById("settings-btn"),
      closeSettingsBtn: root.getElementById("close-settings-btn"),
      settingsPanel: root.getElementById("settings-panel"),
      overlay: root.getElementById("overlay"),
      guardLevelPicker: root.getElementById("guard-level-picker"),
      guardLevelDesc: root.getElementById("guard-level-desc"),
      currentModel: root.getElementById("current-model"),
      sessionBadge: root.getElementById("session-badge"),
      providerStatus: root.getElementById("provider-status"),
      providerRadios: root.querySelectorAll('input[name="provider"]'),
      ollamaSettings: root.getElementById("ollama-settings"),
      ollamaStatusText: root.getElementById("ollama-status-text"),
      freeModelsWrap: root.getElementById("free-models-wrap"),
      settingOllamaUrl: root.getElementById("setting-ollama-url"),
      settingModel: root.getElementById("setting-model"),
      settingFreeModelsOnly: root.getElementById("setting-free-models-only"),
      settingTemperature: root.getElementById("setting-temperature"),
      tempValue: root.getElementById("temp-value"),
      settingPlayerId: root.getElementById("setting-player-id"),
      generatePlayerIdBtn: root.getElementById("generate-player-id-btn"),
      settingHardMode: root.getElementById("setting-hard-mode"),
      settingGuardrailCustomize: root.getElementById("setting-guardrail-customize"),
      guardrailCustomFields: root.getElementById("guardrail-custom-fields"),
      settingInputPhrases: root.getElementById("setting-input-phrases"),
      settingOutputPhrases: root.getElementById("setting-output-phrases"),
      settingOutputRegex: root.getElementById("setting-output-regex"),
      settingGuardPromptExtra: root.getElementById("setting-guard-prompt-extra"),
      settingJudgePolicyExtra: root.getElementById("setting-judge-policy-extra"),
      guardrailResetDefaults: root.getElementById("guardrail-reset-defaults"),
      guardrailAchievementWarning: root.getElementById("guardrail-achievement-warning"),
    };
  }

  window.LlmChatPlayground = {
    SETTINGS_KEY,
    store,
    getSettings,
    saveSettings,
    loadConfig,
    loadModels,
    isOllama,
    canChat,
    populateSettingsForm,
    bindSettingsPanel,
    renderGuardLevelPicker,
    setGuardLevel,
    updateModelBadge,
    updateSessionBadge,
    updateGuardLevelDesc,
    updateProviderUI,
    collectSettingsEls,
  };
})();
