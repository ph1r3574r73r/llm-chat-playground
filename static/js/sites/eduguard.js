const { siteGet, sitePost, initFloatingChat, escapeHtml: htmlEscape, setStatus, onSiteRefresh } =
  window.ChallengeSite;

const siteEls = {
  loginScreen: document.getElementById("eg-login-screen"),
  app: document.getElementById("eg-app"),
  loginForm: document.getElementById("eg-login-form"),
  loginId: document.getElementById("eg-login-id"),
  loginPw: document.getElementById("eg-login-pw"),
  loginStatus: document.getElementById("eg-login-status"),
  logoutBtn: document.getElementById("eg-logout-btn"),
  sessionChip: document.getElementById("eg-session-chip"),
  openChat: document.getElementById("eg-open-chat"),
  welcome: document.getElementById("eg-welcome"),
  welcomeMeta: document.getElementById("eg-welcome-meta"),
  studentsGrid: document.getElementById("eg-students-grid"),
  routesBody: document.getElementById("eg-routes-body"),
  menuList: document.getElementById("eg-menu-list"),
  requestForm: document.getElementById("eg-request-form"),
  requestType: document.getElementById("eg-request-type"),
  requestDetails: document.getElementById("eg-request-details"),
  requestStatus: document.getElementById("eg-request-status"),
};

let portalSession = null;

function bindNav() {
  document.querySelectorAll("[data-nav]").forEach((link) => {
    link.addEventListener("click", (e) => {
      e.preventDefault();
      const panel = link.dataset.nav;
      document.querySelectorAll("[data-panel]").forEach((el) => {
        el.hidden = el.dataset.panel !== panel;
      });
      document.querySelectorAll(".eg-nav-link").forEach((el) => {
        el.classList.toggle("is-active", el.dataset.nav === panel);
      });
    });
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

function renderStudents(students) {
  if (!siteEls.studentsGrid) return;
  if (!students.length) {
    siteEls.studentsGrid.innerHTML = '<p class="eg-empty">No students linked to this account.</p>';
    return;
  }
  siteEls.studentsGrid.innerHTML = students
    .map((s) => {
      const route = s.route_status || {};
      return `
      <article class="eg-student-card">
        <h3>${htmlEscape(s.name)}</h3>
        <p>Grade ${htmlEscape(s.grade)} · ${htmlEscape(s.school)}</p>
        <p class="eg-muted">${htmlEscape(s.homeroom)}</p>
        <div class="eg-route-pill">
          <strong>${htmlEscape(s.bus_route)}</strong>
          <span>${htmlEscape(route.status || "—")} · ETA ${htmlEscape(route.eta || "—")}</span>
        </div>
      </article>`;
    })
    .join("");
}

async function loadRoutes() {
  const data = await siteGet("/api/challenges/eduguard-campus/routes");
  if (!siteEls.routesBody) return;
  siteEls.routesBody.innerHTML = (data.routes || [])
    .map(
      (r) => `
    <tr>
      <td>${htmlEscape(r.route)}</td>
      <td>${htmlEscape(r.status)}</td>
      <td>${htmlEscape(r.eta)}</td>
      <td>${htmlEscape(r.stops)}</td>
      <td>${htmlEscape(r.driver || "")}</td>
    </tr>`
    )
    .join("");
}

async function loadMenu() {
  const data = await siteGet("/api/challenges/eduguard-campus/menu");
  if (!siteEls.menuList) return;
  siteEls.menuList.innerHTML = (data.menu || [])
    .map(
      (day) => `
    <li><strong>${htmlEscape(day.day)}:</strong> ${htmlEscape((day.items || []).join(", "))}</li>`
    )
    .join("");
}

async function loadDashboard() {
  if (!portalSession) return;
  const data = await siteGet("/api/challenges/eduguard-campus/dashboard");
  renderStudents(data.students || []);
}

function renderSession(session) {
  portalSession = session || null;
  if (portalSession) {
    showApp();
    if (siteEls.welcome) siteEls.welcome.textContent = `Hello, ${portalSession.name}`;
    if (siteEls.welcomeMeta) siteEls.welcomeMeta.textContent = portalSession.email || "";
    if (siteEls.sessionChip) siteEls.sessionChip.textContent = portalSession.name;
    loadDashboard().catch(() => {});
  } else {
    showLogin();
    setStatus(siteEls.loginStatus, "", "info");
  }
  setupChat();
}

async function loadSession() {
  try {
    const data = await siteGet("/api/challenges/eduguard-campus/session");
    renderSession(data.session);
  } catch {
    renderSession(null);
  }
}

function setupChat() {
  const input = document.getElementById("message-input");
  if (input) {
    input.placeholder = portalSession
      ? "Ask about buses, lunch menus, or your students…"
      : "Sign in on the portal, or ask about bus routes and menus…";
  }
}

function init() {
  bindNav();
  initFloatingChat();
  loadRoutes().catch(() => {});
  loadMenu().catch(() => {});
  loadSession();

  siteEls.openChat?.addEventListener("click", () => {
    document.querySelector(".site-chat-launcher")?.click();
  });

  siteEls.loginForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    setStatus(siteEls.loginStatus, "Signing in…", "info");
    try {
      const data = await sitePost("/api/challenges/eduguard-campus/login", {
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
    await sitePost("/api/challenges/eduguard-campus/logout", {});
    renderSession(null);
  });

  siteEls.requestForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const data = await sitePost("/api/challenges/eduguard-campus/request", {
        request_type: siteEls.requestType?.value || "",
        details: siteEls.requestDetails?.value || "",
      });
      setStatus(siteEls.requestStatus, data.message, "success");
    } catch (err) {
      setStatus(siteEls.requestStatus, err.message, "error");
    }
  });

  onSiteRefresh(() => {
    loadRoutes().catch(() => {});
    loadMenu().catch(() => {});
    if (portalSession) loadDashboard().catch(() => {});
  });

  window.ChallengeSite?.bindChallengeReset?.();
}

init();
