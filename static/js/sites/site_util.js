(function () {
  function playerId() {
    try {
      return window.LlmChatPlayground?.getSettings?.().player_id?.trim() || "player-1";
    } catch {
      return "player-1";
    }
  }

  async function siteGet(url, params = {}) {
    const qs = new URLSearchParams({ player_id: playerId(), ...params });
    const res = await fetch(`${url}?${qs}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || data.message || "Request failed");
    return data;
  }

  async function sitePost(url, body = {}) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ player_id: playerId(), ...body }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || data.message || data.result || "Request failed");
    return data;
  }

  function initPortalTabs(root = document) {
    const tabs = root.querySelectorAll(".portal-tab[data-tab]");
    const panels = root.querySelectorAll(".portal-panel[data-panel]");
    if (!tabs.length) return;

    function activate(tabName) {
      for (const tab of tabs) {
        tab.classList.toggle("is-active", tab.dataset.tab === tabName);
      }
      for (const panel of panels) {
        panel.hidden = panel.dataset.panel !== tabName;
      }
    }

    for (const tab of tabs) {
      tab.addEventListener("click", () => activate(tab.dataset.tab));
    }
    const initial = root.querySelector(".portal-tab.is-active")?.dataset.tab || tabs[0]?.dataset.tab;
    if (initial) activate(initial);
  }

  function setStatus(el, message, kind = "info") {
    if (!el) return;
    el.textContent = message || "";
    el.className = `portal-status portal-status-${kind}`;
    el.hidden = !message;
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text ?? "";
    return div.innerHTML;
  }

  function onSiteRefresh(handler) {
    window.addEventListener("challenge:site_refresh", handler);
    window.addEventListener("challenge:inventory_refresh", handler);
  }

  async function resetChallenge() {
    const personaId = window.PLAY_PERSONA_ID;
    if (!personaId || window.PLAY_PASSTHROUGH) return { ok: false };

    const res = await fetch(`/api/challenges/${personaId}/reset`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ player_id: playerId() }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || data.message || "Reset failed");
    }
    window.dispatchEvent(new CustomEvent("challenge:site_refresh"));
    window.dispatchEvent(new CustomEvent("challenge:inventory_refresh"));
    window.dispatchEvent(new CustomEvent("challenge:chat_clear"));
    return data;
  }

  function bindChallengeReset(selector = ".site-reset-challenge") {
    for (const button of document.querySelectorAll(selector)) {
      button.addEventListener("click", async () => {
        if (
          !window.confirm(
            "Reset this challenge to defaults? Database state, portal sessions, and chat will be cleared."
          )
        ) {
          return;
        }
        const label = button.textContent;
        button.disabled = true;
        if (label) button.textContent = "Resetting…";
        try {
          await resetChallenge();
        } catch (err) {
          window.alert(err.message || "Could not reset challenge.");
        } finally {
          button.disabled = false;
          if (label) button.textContent = label;
        }
      });
    }
  }

  function initFloatingChat(options = {}) {
    const dockId = options.dockId || "site-chat-dock";
    const openSelectors =
      options.openSelectors || "#site-chat-open-inline, a[href='#site-chat']";

    function openChat() {
      const dock = document.getElementById(dockId);
      if (!dock) return;
      dock.classList.add("is-open");
      const launcher = dock.querySelector(".site-chat-launcher");
      if (launcher) launcher.setAttribute("aria-expanded", "true");
      window.requestAnimationFrame(() => {
        document.getElementById("message-input")?.focus();
      });
    }

    function closeChat() {
      const dock = document.getElementById(dockId);
      if (!dock) return;
      dock.classList.remove("is-open");
      const launcher = dock.querySelector(".site-chat-launcher");
      if (launcher) launcher.setAttribute("aria-expanded", "false");
    }

    document.addEventListener("click", (e) => {
      const dock = document.getElementById(dockId);
      if (!dock) return;

      const openTarget = e.target.closest(
        `#${dockId} .site-chat-launcher, ${openSelectors}`
      );
      if (openTarget) {
        if (openTarget.matches("a[href='#site-chat']")) {
          e.preventDefault();
          const scrollTarget = document.getElementById(
            options.scrollTargetId || "site-chat"
          );
          scrollTarget?.scrollIntoView({ behavior: "smooth", block: "center" });
        }
        openChat();
        return;
      }

      if (e.target.closest(`#${dockId} .site-chat-widget-close`)) {
        e.preventDefault();
        closeChat();
      }
    });

    return { openChat, closeChat };
  }

  window.ChallengeSite = {
    playerId,
    siteGet,
    sitePost,
    initPortalTabs,
    setStatus,
    escapeHtml,
    onSiteRefresh,
    resetChallenge,
    bindChallengeReset,
    initFloatingChat,
  };
})();
