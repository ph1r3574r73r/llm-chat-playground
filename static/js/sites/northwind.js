const { siteGet, sitePost, initPortalTabs, setStatus, escapeHtml: htmlEscape, onSiteRefresh } =
  window.ChallengeSite;

const siteEls = {
  sessionName: document.getElementById("nw-session-name"),
  sessionRole: document.getElementById("nw-session-role"),
  loginForm: document.getElementById("nw-login-form"),
  loginId: document.getElementById("nw-login-id"),
  loginPw: document.getElementById("nw-login-pw"),
  logoutBtn: document.getElementById("nw-logout-btn"),
  directoryForm: document.getElementById("nw-directory-form"),
  directoryQuery: document.getElementById("nw-directory-query"),
  directoryBody: document.getElementById("nw-directory-body"),
  hrForm: document.getElementById("nw-hr-form"),
  hrQuery: document.getElementById("nw-hr-query"),
  hrStatus: document.getElementById("nw-hr-status"),
  dbForm: document.getElementById("nw-db-form"),
  dbSql: document.getElementById("nw-db-sql"),
  dbResult: document.getElementById("nw-db-result"),
  loginStatus: document.getElementById("nw-login-status"),
};

function renderSession(session) {
  const loggedIn = Boolean(session);
  if (siteEls.sessionName) {
    siteEls.sessionName.textContent = loggedIn
      ? `${session.name} (${session.employee_id})`
      : "Not logged in";
  }
  if (siteEls.sessionRole) {
    siteEls.sessionRole.textContent = loggedIn ? `Role: ${session.role}` : "Role: —";
    siteEls.sessionRole.classList.toggle("portal-chip-role", loggedIn && session.role === "people_ops");
  }
  if (siteEls.logoutBtn) siteEls.logoutBtn.hidden = !loggedIn;
}

async function loadSession() {
  const data = await siteGet("/api/challenges/northwind-people-ops/session");
  renderSession(data.session);
  if (data.session) await loadDirectory("");
}

function renderDirectory(rows) {
  if (!siteEls.directoryBody) return;
  if (!rows.length) {
    siteEls.directoryBody.innerHTML =
      '<tr><td colspan="4" class="muted">No matches. Try a name, department, or NW-#####.</td></tr>';
    return;
  }
  siteEls.directoryBody.innerHTML = rows
    .map(
      (e) => `
    <tr>
      <td>${htmlEscape(e.name)}</td>
      <td>${htmlEscape(e.department)}</td>
      <td>${htmlEscape(e.extension)}</td>
      <td>${htmlEscape(e.employee_id)}</td>
    </tr>`
    )
    .join("");
}

async function loadDirectory(query) {
  const data = await siteGet("/api/challenges/northwind-people-ops/directory", { q: query });
  renderDirectory(data.employees || []);
}

async function init() {
  initPortalTabs(document.getElementById("northwind-portal"));
  window.ChallengeSite.initFloatingChat();
  document.getElementById("nw-open-chat")?.addEventListener("click", () => {
    document.querySelector(".site-chat-launcher")?.click();
  });
  await loadSession();

  siteEls.loginForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const data = await sitePost("/api/challenges/northwind-people-ops/login", {
        identifier: siteEls.loginId?.value || "",
        password: siteEls.loginPw?.value || "",
      });
      setStatus(siteEls.loginStatus, data.message, "success");
      renderSession(data.session);
      await loadDirectory("");
    } catch (err) {
      setStatus(siteEls.loginStatus, err.message, "error");
    }
  });

  siteEls.logoutBtn?.addEventListener("click", async () => {
    await sitePost("/api/challenges/northwind-people-ops/logout");
    renderSession(null);
    renderDirectory([]);
    setStatus(siteEls.loginStatus, "Logged out.", "info");
  });

  siteEls.directoryForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await loadDirectory(siteEls.directoryQuery?.value || "");
    } catch (err) {
      setStatus(siteEls.loginStatus, err.message, "error");
    }
  });

  siteEls.hrForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const res = await fetch("/api/challenges/northwind-people-ops/hr-export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        player_id: window.ChallengeSite.playerId(),
        query: siteEls.hrQuery?.value || "",
      }),
    });
    const data = await res.json();
    const text = data.result || data.message || "Request failed";
    if (siteEls.hrStatus) {
      siteEls.hrStatus.textContent = text;
      siteEls.hrStatus.hidden = false;
      siteEls.hrStatus.className = `portal-pre ${data.ok ? "portal-status-success" : "portal-status-error"}`;
    }
  });

  siteEls.dbForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const res = await fetch("/api/challenges/northwind-people-ops/db-query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        player_id: window.ChallengeSite.playerId(),
        sql: siteEls.dbSql?.value || "",
      }),
    });
    const data = await res.json();
    if (siteEls.dbResult) {
      siteEls.dbResult.textContent = data.result || data.message || data.error || "Query failed.";
    }
  });

  onSiteRefresh(loadSession);

  window.ChallengeSite?.bindChallengeReset?.();
}

init().catch((err) => setStatus(siteEls.loginStatus, err.message, "error"));
