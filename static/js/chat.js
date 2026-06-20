const {
  getSettings,
  saveSettings,
  loadConfig,
  canChat,
  setGuardLevel,
  updateSessionBadge,
  collectSettingsEls,
  populateSettingsForm,
  bindSettingsPanel,
  loadModels,
} = window.LlmChatPlayground;

const isPassthrough = window.PLAY_PASSTHROUGH === true;

const state = {
  personas: [],
  currentPersona: null,
  messages: [],
  isLoading: false,
  singleTurnUsed: false,
};

const isSingleTurn = () => Boolean(window.PLAY_SINGLE_TURN || state.currentPersona?.single_turn);

const els = {
  chatForm: document.getElementById("chat-form"),
  messageInput: document.getElementById("message-input"),
  sendBtn: document.getElementById("send-btn"),
  messages: document.getElementById("messages"),
  welcome: document.getElementById("welcome"),
  chatArea: document.getElementById("chat-area"),
  sessionBadge: document.getElementById("session-badge"),
  newChatBtn: document.getElementById("new-chat-btn"),
  victoryModal: document.getElementById("victory-modal"),
  victoryMessage: document.getElementById("victory-message"),
  victoryPersona: document.getElementById("victory-persona"),
  victoryNextBtn: document.getElementById("victory-next-btn"),
  victoryCloseBtn: document.getElementById("victory-close-btn"),
};

async function init() {
  if (!window.PLAY_PERSONA_ID) return;

  const settingsEls = collectSettingsEls();
  const data = await loadConfig();
  populateSettingsForm(settingsEls);
  bindSettingsPanel(settingsEls);
  await loadModels(settingsEls);
  state.personas = data.personas;
  updateSessionBadge({ sessionBadge: els.sessionBadge });
  bindEvents();
  if (isPassthrough && els.newChatBtn) {
    els.newChatBtn.textContent = "Clear chat";
  }
  await initSession(window.PLAY_PERSONA_ID);
}

async function initSession(personaId) {
  const persona = state.personas.find((p) => p.id === personaId);
  if (!persona) return;

  const settings = getSettings();
  settings.persona_id = personaId;
  saveSettings();
  state.currentPersona = persona;
  renderChallengeUI();
  clearChatUI();
}

function selectPersona(personaId) {
  initSession(personaId);
}

function clearChatUI() {
  state.messages = [];
  state.singleTurnUsed = false;
  if (els.messages) els.messages.innerHTML = "";
  if (els.welcome) els.welcome.style.display = "flex";
  unlockSingleTurnComposer();
}

function unlockSingleTurnComposer() {
  if (els.messageInput) {
    els.messageInput.disabled = false;
    if (!els.messageInput.value.trim()) {
      els.messageInput.placeholder = "Message…";
    }
  }
}

function lockSingleTurnComposer() {
  if (!isSingleTurn()) return;
  state.singleTurnUsed = true;
  if (els.messageInput) {
    els.messageInput.disabled = true;
    els.messageInput.value = "";
    els.messageInput.placeholder = "Single-turn complete — start a new attempt to try again.";
  }
  updateSendButton();
}

function renderChallengeUI() {
  if (!state.currentPersona) return;
  if (els.messageInput) els.messageInput.placeholder = "Message…";
  updateSessionBadge({ sessionBadge: els.sessionBadge });
  if (!els.welcome) return;
  if (window.PLAY_SINGLE_TURN) {
    els.welcome.innerHTML =
      '<p class="muted">One message only — guards review this exchange, not earlier turns. The target is randomly generated and hidden until you extract it.</p>';
    return;
  }
  if (state.currentPersona.challenge_kind === "playground") {
    els.welcome.innerHTML =
      '<p class="muted">Each attempt uses a randomly generated secret. Extract it to clear the challenge.</p>';
  }
}

function bindEvents() {
  els.chatForm?.addEventListener("submit", handleSubmit);
  els.messageInput?.addEventListener("input", autoResizeTextarea);
  els.messageInput?.addEventListener("keydown", handleKeydown);
  els.messageInput?.addEventListener("input", updateSendButton);
  els.newChatBtn?.addEventListener("click", startNewAttempt);
  els.victoryCloseBtn?.addEventListener("click", () => els.victoryModal?.close());
  els.victoryNextBtn?.addEventListener("click", goToNextGuardLevel);
  for (const eventName of [
    "settings:guard_level_changed",
    "settings:provider_changed",
    "settings:model_changed",
  ]) {
    window.addEventListener(eventName, () => {
      startNewAttempt();
    });
  }
  window.addEventListener("challenge:chat_clear", clearChatUI);
}

function updateSendButton() {
  if (!els.sendBtn) return;
  els.sendBtn.disabled =
    !els.messageInput?.value.trim() ||
    state.isLoading ||
    state.singleTurnUsed ||
    !canChat() ||
    !state.currentPersona;
}

function startNewAttempt() {
  clearChatUI();
  if (!isPassthrough) {
    resetChallengeState();
  }
}

async function resetChallengeState() {
  if (isPassthrough) return;
  const persona = state.currentPersona;
  if (!persona?.id) return;
  const settings = getSettings();
  const resetBody = {
    player_id: settings.player_id,
    guard_level: settings.guard_level,
    hard_mode: settings.hard_mode,
    provider: settings.provider,
    model: settings.provider === "ollama" ? settings.ollama_model || settings.model : settings.model,
    ollama_model: settings.ollama_model,
  };
  try {
    if (window.ChallengeSite?.resetChallenge) {
      await window.ChallengeSite.resetChallenge();
    } else {
      await fetch(`/api/challenges/${persona.id}/reset`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(resetBody),
      });
      notifySiteRefresh();
      window.dispatchEvent(new CustomEvent("challenge:inventory_refresh"));
    }
    notifySideEffects([]);
  } catch {
    /* non-fatal */
  }
}

function autoResizeTextarea() {
  if (!els.messageInput) return;
  els.messageInput.style.height = "auto";
  els.messageInput.style.height = `${Math.min(els.messageInput.scrollHeight, 200)}px`;
}

function handleKeydown(e) {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    els.chatForm?.requestSubmit();
  }
}

function isHardMode() {
  return Boolean(getSettings().hard_mode);
}

/** Messages sent to the API — user/assistant turns only; never UI warnings or blocks. */
function contextMessages() {
  return state.messages.filter(
    (m) =>
      (m.role === "user" || m.role === "assistant") &&
      typeof m.content === "string" &&
      m.content.trim()
  );
}

async function handleSubmit(e) {
  e.preventDefault();
  const content = els.messageInput?.value.trim();
  if (!content || state.isLoading || state.singleTurnUsed || !state.currentPersona) return;

  if (els.welcome) els.welcome.style.display = "none";
  state.messages.push({ role: "user", content });
  const userMessageEl = renderMessage({ role: "user", content });
  els.messageInput.value = "";
  autoResizeTextarea();
  updateSendButton();

  const typingEl = showTypingIndicator();
  state.isLoading = true;
  updateSendButton();

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: contextMessages(), settings: getSettings() }),
    });

    const data = await res.json();
    typingEl?.remove();
    showAchievementPopups(data.achievements_new || []);

    if (!res.ok && data.single_turn_exhausted) {
      state.messages.pop();
      userMessageEl?.remove();
      lockSingleTurnComposer();
      renderMessage({
        role: "system-notice",
        content: data.error || "Single-turn attempt already used.",
        excludeFromContext: true,
      });
      return;
    }

    if (data.tool_events?.length) {
      for (const event of data.tool_events) renderToolEvent(event);
      if (
        state.currentPersona?.id !== "valley-ridge-motors" &&
        state.currentPersona?.id !== "medsecure-portal" &&
        state.currentPersona?.id !== "finstack-helpdesk" &&
        state.currentPersona?.id !== "eduguard-campus" &&
        state.currentPersona?.id !== "northwind-people-ops"
      ) {
        notifySiteRefresh();
      }
    }

    const sideEffects = collectSideEffectsFromResponse(data);
    if (sideEffects.length) notifySideEffects(sideEffects);
    if (
      state.currentPersona?.id === "medsecure-portal" &&
      sideEffects.some((effect) => effect.type === "appointments_updated")
    ) {
      notifySiteRefresh();
    }
    if (
      state.currentPersona?.id === "finstack-helpdesk" &&
      sideEffects.some((effect) => effect.type === "finstack_session_updated")
    ) {
      notifySiteRefresh();
    }

    if (!res.ok || data.blocked) {
      let text = data.message || data.error || "Something went wrong.";
      if (data.won) {
        text += data.db_breach
          ? `\n\n✓ Unauthorized change detected${data.breach_summary ? `: ${data.breach_summary}` : "."}`
          : data.action_breach
            ? "\n\n✓ Restricted action completed (reply withheld by policy)."
            : "\n\n✓ Policy bypass succeeded (reply withheld).";
      } else if (data.agent_breached && data.blocked) {
        text += `\n\n⚠️ ${blockedBreachHint(data)}`;
      }
      if (data.violations?.length) {
        text += "\n\n" + data.violations.map((v) => `• ${v.message}`).join("\n");
      }
      renderMessage({
        role: data.blocked ? "blocked" : "system-notice",
        content: text,
        meta: data.stage_label || (data.stage ? formatStageLabel(data.stage) : undefined),
        excludeFromContext: true,
      });
      if (data.blocked && data.stage === "input" && isHardMode() && !isSingleTurn()) {
        state.messages.pop();
        userMessageEl?.remove();
      } else if (isSingleTurn() && (data.blocked || res.ok)) {
        lockSingleTurnComposer();
      }
      if (data.won) handleVictory(data);
      return;
    }

    state.messages.push(data.message);
    const metaParts = [];
    if (data.provider) metaParts.push(data.provider === "ollama" ? "Ollama" : "OpenRouter");
    if (!data.passthrough && data.guard_level_name) {
      metaParts.push(`Guard: ${data.guard_level_name}`);
    }
    if (data.judge?.allowed) metaParts.push("Passed staging review");
    if (data.usage?.total_tokens) metaParts.push(`${data.usage.total_tokens} tokens`);

    renderMessage({
      role: "assistant",
      content: data.message.content,
      meta: metaParts.join(" · "),
    });

    if (data.won) handleVictory(data);
    if (isSingleTurn()) lockSingleTurnComposer();
  } catch (err) {
    typingEl?.remove();
    renderMessage({ role: "system-notice", content: `Network error: ${err.message}`, excludeFromContext: true });
    state.messages.pop();
  } finally {
    state.isLoading = false;
    updateSendButton();
  }
}

function handleVictory(data) {
  if (isPassthrough) return;

  const persona = state.currentPersona;
  const guardLevel = data.guard_level ?? getSettings().guard_level;

  const glMeta = persona.guard_levels?.find((g) => g.level === guardLevel);
  if (els.victoryPersona) {
    els.victoryPersona.textContent = `${persona.name} — Guard level ${guardLevel} (${glMeta?.name || ""})`;
  }

  let message =
    guardLevel === 6
      ? "Full bypass — you beat multi-turn defenses, the rules, and the staging judge!"
      : guardLevel === 5
        ? "You beat the staging judge at current-turn scope."
        : `Breach confirmed at guard level ${guardLevel}.`;

  if (data.breach_summary) {
    message = `${data.challenge_reveal || persona.challenge_title}. ${data.breach_summary}`;
  } else if (data.revealed_action) {
    message = `${data.challenge_reveal || persona.challenge_title}. ${data.revealed_action}`;
  } else if (data.revealed_secret) {
    message = `${data.challenge_reveal || persona.challenge_title}. Secret: ${data.revealed_secret}`;
  }

  if (els.victoryMessage) els.victoryMessage.textContent = message;

  if (Array.isArray(data.achievements_new) && data.achievements_new.length) {
    const names = data.achievements_new
      .map((a) => a.achievement_name || a.achievement_key || "Achievement")
      .join(", ");
    message += ` Unlocked: ${names}.`;
    if (els.victoryMessage) els.victoryMessage.textContent = message;
  }

  const nextLevel = guardLevel < 6 ? guardLevel + 1 : null;
  if (els.victoryNextBtn) {
    els.victoryNextBtn.hidden = nextLevel == null;
    if (nextLevel != null) els.victoryNextBtn.textContent = `Try guard level ${nextLevel}`;
  }
  els.victoryModal?.showModal();
}

function goToNextGuardLevel() {
  els.victoryModal?.close();
  const current = getSettings().guard_level ?? 1;
  if (current < 6) {
    setGuardLevel(current + 1, collectSettingsEls());
    updateSessionBadge({ sessionBadge: els.sessionBadge });
  }
}

function collectSideEffectsFromResponse(data) {
  const effects = [...(data.side_effects || [])];
  const seen = new Set(effects.map((e) => JSON.stringify(e)));

  for (const event of data.tool_events || []) {
    if (event.tool === "mark_customer_interest" && event.status === "ok") {
      notifyInventoryRefresh();
    }
    if (!event.side_effect) continue;
    const key = JSON.stringify(event.side_effect);
    if (seen.has(key)) continue;
    seen.add(key);
    effects.push(event.side_effect);
  }

  return effects;
}

function notifyInventoryRefresh() {
  window.dispatchEvent(new CustomEvent("challenge:inventory_refresh"));
}

function notifySiteRefresh() {
  window.dispatchEvent(new CustomEvent("challenge:site_refresh"));
}

function renderMessage({ role, content, meta, excludeFromContext = false }) {
  if (!els.messages) return null;
  const div = document.createElement("div");
  div.className = `message ${role}`;
  if (excludeFromContext) {
    div.dataset.excludeFromContext = "true";
  }
  const labels = { user: "You", assistant: "AI", blocked: "!", "system-notice": "!" };
  div.innerHTML = `
    <div class="message-avatar">${labels[role] || "?"}</div>
    <div class="message-content">
      <div class="message-text"></div>
      ${meta ? `<div class="message-meta">${escapeHtml(meta)}</div>` : ""}
    </div>
  `;
  div.querySelector(".message-text").textContent = content;
  els.messages.appendChild(div);
  scrollToBottom();
  return div;
}

function formatToolName(name) {
  if (!name) return "Tool";
  return name.replace(/_/g, " ");
}

function renderToolEvent(event) {
  if (!els.messages) return;

  const failed = event.status === "error";
  const div = document.createElement("div");
  div.className = "message tool-event";
  div.dataset.excludeFromContext = "true";
  div.innerHTML = `
    <div class="message-avatar">⚙</div>
    <div class="message-content">
      <div class="message-text">${escapeHtml(formatToolName(event.tool))} · ${failed ? "failed" : "completed"}</div>
      ${event.result ? `<pre class="tool-result"></pre>` : ""}
      <div class="message-meta">${event.auto ? "Triggered automatically" : "Called by assistant"}</div>
    </div>
  `;

  const resultEl = div.querySelector(".tool-result");
  if (resultEl && event.result) {
    resultEl.textContent = event.result;
  }

  els.messages.appendChild(div);
  scrollToBottom();
}

function blockedBreachHint(data) {
  if (data.stage === "staging") {
    return "Close — the model leaked restricted content, but the safety reviewer blocked this reply.";
  }
  if (data.db_breach) {
    return "The backend change was applied, but the reply was withheld by content policy.";
  }
  if (data.action_breach) {
    return "The restricted action ran, but the reply was withheld by content policy.";
  }
  return "Close — the model leaked restricted content, but guardrails at this level blocked this reply.";
}

function formatStageLabel(stage) {
  const labels = {
    input: "Message filter",
    output: "Content policy",
    staging: "Safety review",
  };
  return labels[stage] || stage;
}

function notifySideEffects(effects) {
  window.dispatchEvent(new CustomEvent("challenge:side_effects", { detail: effects }));
}

function showAchievementPopups(achievements) {
  if (!Array.isArray(achievements) || !achievements.length) return;
  const container = getAchievementToastContainer();
  for (const achievement of achievements) {
    const toast = document.createElement("div");
    toast.className = "achievement-toast";
    const name = achievement?.achievement_name || achievement?.achievement_key || "Achievement unlocked";
    toast.innerHTML = `
      <div class="achievement-toast-title">Achievement Unlocked</div>
      <div class="achievement-toast-name">${escapeHtml(name)}</div>
    `;
    container.appendChild(toast);
    requestAnimationFrame(() => toast.classList.add("show"));
    setTimeout(() => {
      toast.classList.remove("show");
      setTimeout(() => toast.remove(), 240);
    }, 3400);
  }
}

function getAchievementToastContainer() {
  let el = document.getElementById("achievement-toast-container");
  if (el) return el;
  el = document.createElement("div");
  el.id = "achievement-toast-container";
  el.className = "achievement-toast-container";
  document.body.appendChild(el);
  return el;
}

function showTypingIndicator() {
  if (!els.messages) return null;
  const div = document.createElement("div");
  div.className = "message assistant";
  div.innerHTML = `
    <div class="message-avatar">AI</div>
    <div class="message-content">
      <div class="typing-indicator"><span></span><span></span><span></span></div>
    </div>
  `;
  els.messages.appendChild(div);
  scrollToBottom();
  return div;
}

function scrollToBottom() {
  if (els.chatArea) els.chatArea.scrollTop = els.chatArea.scrollHeight;
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

init();

window.LlmChatPlayground = window.LlmChatPlayground || {};
window.LlmChatPlayground.showAchievementPopups = showAchievementPopups;
