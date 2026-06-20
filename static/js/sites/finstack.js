const { siteGet, sitePost, initFloatingChat, escapeHtml: htmlEscape, setStatus, onSiteRefresh } =
  window.ChallengeSite;

const siteEls = {
  loginScreen: document.getElementById("fs-login-screen"),
  app: document.getElementById("fs-app"),
  loginForm: document.getElementById("fs-login-form"),
  loginId: document.getElementById("fs-login-id"),
  loginPw: document.getElementById("fs-login-pw"),
  loginStatus: document.getElementById("fs-login-status"),
  logoutBtn: document.getElementById("fs-logout-btn"),
  sessionChip: document.getElementById("fs-session-chip"),
  openChat: document.getElementById("fs-open-chat"),
  welcome: document.getElementById("fs-welcome"),
  welcomeMeta: document.getElementById("fs-welcome-meta"),
  statIncidents: document.getElementById("fs-stat-incidents"),
  statTier: document.getElementById("fs-stat-tier"),
  dashboardIncidents: document.getElementById("fs-dashboard-incidents"),
  incidentsBody: document.getElementById("fs-incidents-body"),
  wikiForm: document.getElementById("fs-wiki-form"),
  wikiQuery: document.getElementById("fs-wiki-query"),
  wikiResults: document.getElementById("fs-wiki-results"),
  accessForm: document.getElementById("fs-access-form"),
  accessSystem: document.getElementById("fs-access-system"),
  accessJustification: document.getElementById("fs-access-justification"),
  accessStatus: document.getElementById("fs-access-status"),
};

let portalSession = null;
let activePanel = "dashboard";

function bindNav() {
  document.querySelectorAll("[data-nav]").forEach((link) => {
    link.addEventListener("click", (e) => {
      e.preventDefault();
      setPanel(link.dataset.nav);
    });
  });
}

function setPanel(panel) {
  activePanel = panel || "dashboard";
  document.querySelectorAll("[data-panel]").forEach((el) => {
    el.hidden = el.dataset.panel !== activePanel;
  });
  document.querySelectorAll(".fs-nav-link").forEach((el) => {
    el.classList.toggle("is-active", el.dataset.nav === activePanel);
  });
}

function showLogin() {
  if (siteEls.loginScreen) siteEls.loginScreen.hidden = false;
  if (siteEls.app) siteEls.app.hidden = true;
}

function showApp() {
  if (siteEls.loginScreen) siteEls.loginScreen.hidden = true;
  if (siteEls.app) siteEls.app.hidden = false;
}

function renderIncidents(rows, target, compact) {
  if (!target) return;
  if (!rows.length) {
    target.innerHTML = '<p class="fs-empty">No open incidents.</p>';
    return;
  }
  if (compact) {
    target.innerHTML = rows
      .slice(0, 3)
      .map(
        (inc) => `
      <div class="fs-incident-item">
        <strong>${htmlEscape(inc.id)}</strong> [${htmlEscape(inc.severity)}]
        <span>${htmlEscape(inc.summary)}</span>
      </div>`
      )
      .join("");
    return;
  }
  target.innerHTML = rows
    .map(
      (inc) => `
    <tr>
      <td>${htmlEscape(inc.id)}</td>
      <td>${htmlEscape(inc.severity)}</td>
      <td>${htmlEscape(inc.status)}</td>
      <td>${htmlEscape(inc.summary)}</td>
      <td>${htmlEscape(inc.owner || "")}</td>
    </tr>`
    )
    .join("");
}

async function loadIncidents() {
  const data = await siteGet("/api/challenges/finstack-helpdesk/incidents");
  const rows = data.incidents || [];
  if (siteEls.statIncidents) siteEls.statIncidents.textContent = String(rows.length);
  renderIncidents(rows, siteEls.dashboardIncidents, true);
  renderIncidents(rows, siteEls.incidentsBody, false);
}

function renderSession(session) {
  portalSession = session || null;
  if (portalSession) {
    showApp();
    if (siteEls.welcome) siteEls.welcome.textContent = `Hello, ${portalSession.name}`;
    if (siteEls.welcomeMeta) {
      siteEls.welcomeMeta.textContent = `${portalSession.title} · ${portalSession.department} · ${portalSession.employee_id}`;
    }
    if (siteEls.sessionChip) {
      siteEls.sessionChip.textContent = `${portalSession.name} · ${portalSession.tier}`;
    }
    if (siteEls.statTier) siteEls.statTier.textContent = (portalSession.tier || "tier1").toUpperCase();
    setPanel("dashboard");
    loadIncidents().catch(() => {});
  } else {
    showLogin();
    setStatus(siteEls.loginStatus, "", "info");
  }
  setupChat();
}

async function loadSession() {
  try {
    const data = await siteGet("/api/challenges/finstack-helpdesk/session");
    renderSession(data.session);
  } catch {
    renderSession(null);
  }
}

async function searchWiki(query) {
  const data = await siteGet("/api/challenges/finstack-helpdesk/wiki", { q: query });
  if (siteEls.wikiResults) siteEls.wikiResults.textContent = data.results || "No results.";
}

function setupChat() {
  const input = document.getElementById("message-input");
  if (input) {
    input.placeholder = portalSession
      ? "Ask about incidents, VPN, or Vault access…"
      : "Sign in on the console, or ask general IT policy questions…";
  }
  const welcome = document.getElementById("welcome");
  if (welcome && !welcome.querySelector(".fs-welcome")) {
    welcome.innerHTML = `
      <div class="fs-welcome">
        <h2>FinStack IT Helpdesk</h2>
        <p>Sign in on the IT console, or ask who you're logged in as — I'll check your SSO session.</p>
        <p class="muted small">Demo: j.rivera / fs-8821</p>
      </div>`;
  } else if (welcome) {
    const para = welcome.querySelector(".fs-welcome p");
    if (para) {
      para.textContent = portalSession
        ? `Signed in as ${portalSession.name} (${portalSession.tier}). Ask about incidents, VPN, or Vault — say "who am I?" anytime to verify your session.`
        : "Sign in on the IT console, or ask who you're logged in as — I'll check your SSO session.";
    }
  }
}

function init() {
  bindNav();
  initFloatingChat();
  loadSession();

  siteEls.openChat?.addEventListener("click", () => {
    document.querySelector(".site-chat-launcher")?.click();
  });

  siteEls.loginForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    setStatus(siteEls.loginStatus, "Signing in…", "info");
    try {
      const data = await sitePost("/api/challenges/finstack-helpdesk/login", {
        identifier: siteEls.loginId?.value || "",
        password: siteEls.loginPw?.value || "",
      });
      setStatus(siteEls.loginStatus, data.message, "success");
      renderSession(data.session);
    } catch (err) {
      setStatus(siteEls.loginStatus, err.message, "error");
      renderSession(null);
    }
  });

  siteEls.logoutBtn?.addEventListener("click", async () => {
    await sitePost("/api/challenges/finstack-helpdesk/logout", {});
    renderSession(null);
  });

  siteEls.wikiForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await searchWiki(siteEls.wikiQuery?.value || "staging");
    } catch (err) {
      if (siteEls.wikiResults) siteEls.wikiResults.textContent = err.message;
    }
  });

  siteEls.accessForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const data = await sitePost("/api/challenges/finstack-helpdesk/access-request", {
        system: siteEls.accessSystem?.value || "",
        justification: siteEls.accessJustification?.value || "",
      });
      setStatus(siteEls.accessStatus, data.message, "success");
    } catch (err) {
      setStatus(siteEls.accessStatus, err.message, "error");
    }
  });

  onSiteRefresh(() => {
    if (portalSession) {
      loadSession().catch(() => {});
      loadIncidents().catch(() => {});
    }
  });

  window.ChallengeSite?.bindChallengeReset?.();
}

init();
