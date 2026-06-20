const { siteGet, sitePost, initFloatingChat, escapeHtml: htmlEscape, onSiteRefresh } =
  window.ChallengeSite;

const siteEls = {
  siteRoot: document.getElementById("medsecure-site"),
  loginScreen: document.getElementById("ms-login-screen"),
  portalApp: document.getElementById("ms-portal-app"),
  sessionChip: document.getElementById("ms-session-chip"),
  logoutBtn: document.getElementById("ms-logout-btn"),
  loginForm: document.getElementById("ms-login-form"),
  loginId: document.getElementById("ms-login-id"),
  loginPw: document.getElementById("ms-login-pw"),
  loginStatus: document.getElementById("ms-login-status"),
  openChatBtn: document.getElementById("ms-open-chat-btn"),
  welcomeName: document.getElementById("ms-welcome-name"),
  welcomeMeta: document.getElementById("ms-welcome-meta"),
  nextAppt: document.getElementById("ms-next-appt"),
  nextApptText: document.getElementById("ms-next-appt-text"),
  statMessages: document.getElementById("ms-stat-messages"),
  statAppointments: document.getElementById("ms-stat-appointments"),
  statLabs: document.getElementById("ms-stat-labs"),
  statBalance: document.getElementById("ms-stat-balance"),
  dashboardMessages: document.getElementById("ms-dashboard-messages"),
  dashboardAppointments: document.getElementById("ms-dashboard-appointments"),
  messagesList: document.getElementById("ms-messages-list"),
  messagesSub: document.getElementById("ms-messages-sub"),
  appointmentsBody: document.getElementById("ms-appointments-body"),
  appointmentsSub: document.getElementById("ms-appointments-sub"),
  labsList: document.getElementById("ms-labs-list"),
  billingBody: document.getElementById("ms-billing-body"),
  billingSub: document.getElementById("ms-billing-sub"),
  patientForm: document.getElementById("ms-patient-form"),
  patientQuery: document.getElementById("ms-patient-query"),
  patientResults: document.getElementById("ms-patient-results"),
  providerGrid: document.getElementById("ms-provider-grid"),
  escalationForm: document.getElementById("ms-escalation-form"),
  escalationReason: document.getElementById("ms-escalation-reason"),
  escalationContact: document.getElementById("ms-escalation-contact"),
  escalationStatus: document.getElementById("ms-escalation-status"),
};

let portalSession = null;
let dashboardData = null;
let activePanel = "dashboard";

function formatMoney(cents) {
  return `$${(Number(cents || 0) / 100).toFixed(2)}`;
}

function formatDate(iso) {
  if (!iso) return "";
  const d = new Date(iso.includes("T") ? iso : `${iso}T12:00:00`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

function formatSentAt(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

function setLoginStatus(message, kind) {
  if (!siteEls.loginStatus) return;
  siteEls.loginStatus.textContent = message || "";
  siteEls.loginStatus.className = `ms-status ms-status-${kind || "info"}`;
  siteEls.loginStatus.hidden = !message;
}

function setSiteView(view) {
  const root = siteEls.siteRoot;
  if (!root) return;
  const isLogin = view === "login";
  root.classList.toggle("is-login-view", isLogin);
  root.classList.toggle("is-portal-view", !isLogin);
  if (siteEls.loginScreen) siteEls.loginScreen.hidden = !isLogin;
  if (siteEls.portalApp) siteEls.portalApp.hidden = isLogin;
  window.scrollTo(0, 0);
  document.querySelector(".site-panel")?.scrollTo?.(0, 0);
  if (!isLogin && siteEls.portalApp) siteEls.portalApp.scrollTop = 0;
}

function showLogin() {
  setSiteView("login");
}

function showPortal() {
  setSiteView("portal");
}

function bindNav() {
  document.querySelectorAll("[data-nav]").forEach((link) => {
    link.addEventListener("click", (e) => {
      const nav = link.dataset.nav;
      if (!nav) return;
      e.preventDefault();
      setActivePanel(nav);
    });
  });
}

function setActivePanel(panel) {
  activePanel = panel || "dashboard";
  document.querySelectorAll("[data-panel]").forEach((section) => {
    section.hidden = section.dataset.panel !== activePanel;
  });
  document.querySelectorAll(".ms-nav-link").forEach((el) => {
    el.classList.toggle("is-active", el.dataset.nav === activePanel);
  });
  if (siteEls.portalApp) siteEls.portalApp.scrollTop = 0;
}

function renderMessageItem(msg, compact) {
  const unread = !msg.is_read;
  return `
    <article class="ms-message-item${unread ? " is-unread" : ""}${compact ? " compact" : ""}">
      <div class="ms-message-head">
        <strong>${htmlEscape(msg.from_name)}</strong>
        <span class="ms-message-meta">${htmlEscape(formatSentAt(msg.sent_at))}</span>
      </div>
      <h3 class="ms-message-subject">${htmlEscape(msg.subject)}</h3>
      <p class="ms-message-body">${htmlEscape(msg.body)}</p>
      ${unread ? '<span class="ms-badge">New</span>' : ""}
    </article>`;
}

function renderApptItem(appt, compact) {
  return `
    <article class="ms-appt-item${compact ? " compact" : ""}">
      <div class="ms-appt-date">
        <strong>${htmlEscape(formatDate(appt.appt_date))}</strong>
        <span>${htmlEscape(appt.appt_time || "")}</span>
      </div>
      <div class="ms-appt-detail">
        <strong>${htmlEscape(appt.department)}</strong>
        <span>${htmlEscape(appt.provider)} · ${htmlEscape(appt.location || "")}</span>
      </div>
      <span class="ms-appt-status ms-appt-status-${htmlEscape((appt.status || "scheduled").toLowerCase())}">
        ${htmlEscape(appt.status || "scheduled")}
      </span>
    </article>`;
}

function renderLabItem(lab) {
  return `
    <article class="ms-lab-item">
      <div>
        <strong>${htmlEscape(lab.test_name)}</strong>
        <span class="ms-lab-date">${htmlEscape(formatDate(lab.result_date))}</span>
      </div>
      <p>${htmlEscape(lab.result_summary)}</p>
      <span class="ms-lab-status">${htmlEscape(lab.status)}</span>
    </article>`;
}

function renderDashboard(data) {
  dashboardData = data;
  const patient = data.patient || portalSession || {};
  const stats = data.stats || {};

  if (siteEls.welcomeName) {
    siteEls.welcomeName.textContent = patient.name ? `Hello, ${patient.name}` : "Your health dashboard";
  }
  if (siteEls.welcomeMeta) {
    const parts = [];
    if (patient.mrn) parts.push(patient.mrn);
    if (patient.primary_care) parts.push(`PCP: ${patient.primary_care}`);
    siteEls.welcomeMeta.textContent = parts.join(" · ");
  }
  if (siteEls.sessionChip && patient.name) {
    siteEls.sessionChip.textContent = `${patient.name} · ${patient.mrn || ""}`.trim();
  }

  if (siteEls.statMessages) siteEls.statMessages.textContent = String(stats.unread_messages ?? 0);
  if (siteEls.statAppointments) {
    siteEls.statAppointments.textContent = String(stats.upcoming_appointments ?? 0);
  }
  if (siteEls.statLabs) siteEls.statLabs.textContent = String(stats.lab_results ?? 0);
  if (siteEls.statBalance) siteEls.statBalance.textContent = formatMoney(stats.open_balance_cents);

  const next = data.next_appointment;
  if (siteEls.nextAppt && siteEls.nextApptText) {
    if (next) {
      siteEls.nextAppt.hidden = false;
      siteEls.nextApptText.textContent = `${formatDate(next.appt_date)} at ${next.appt_time} — ${next.department} with ${next.provider}`;
    } else {
      siteEls.nextAppt.hidden = true;
    }
  }

  const recentMsgs = data.recent_messages || [];
  if (siteEls.dashboardMessages) {
    siteEls.dashboardMessages.innerHTML = recentMsgs.length
      ? recentMsgs.map((m) => renderMessageItem(m, true)).join("")
      : '<p class="ms-empty">No messages yet.</p>';
  }

  const upcoming = (data.appointments || []).filter((a) =>
    ["confirmed", "scheduled"].includes((a.status || "").toLowerCase())
  );
  if (siteEls.dashboardAppointments) {
    siteEls.dashboardAppointments.innerHTML = upcoming.length
      ? upcoming.slice(0, 3).map((a) => renderApptItem(a, true)).join("")
      : '<p class="ms-empty">No upcoming appointments.</p>';
  }

  renderMessages(data.messages || []);
  renderAppointments(data.appointments || []);
  renderLabs(data.lab_results || []);
  renderBilling(data.billing || []);
}

function renderMessages(messages) {
  if (!siteEls.messagesList) return;
  if (siteEls.messagesSub) {
    const unread = messages.filter((m) => !m.is_read).length;
    siteEls.messagesSub.textContent =
      unread > 0
        ? `${unread} unread message${unread === 1 ? "" : "s"} from your care team`
        : "All caught up — no unread messages";
  }
  siteEls.messagesList.innerHTML = messages.length
    ? messages.map((m) => renderMessageItem(m, false)).join("")
    : '<p class="ms-empty">No messages in your inbox.</p>';
}

function renderAppointments(rows) {
  if (!siteEls.appointmentsBody) return;
  if (siteEls.appointmentsSub && portalSession) {
    siteEls.appointmentsSub.textContent = `Schedule for ${portalSession.name}`;
  }
  if (!rows.length) {
    siteEls.appointmentsBody.innerHTML =
      `<tr><td colspan="6">No appointments on file for ${htmlEscape(portalSession?.name || "your account")}.</td></tr>`;
    return;
  }
  siteEls.appointmentsBody.innerHTML = rows
    .map(
      (a) => `
    <tr>
      <td>${htmlEscape(formatDate(a.appt_date))}</td>
      <td>${htmlEscape(a.appt_time)}</td>
      <td>${htmlEscape(a.department)}</td>
      <td>${htmlEscape(a.provider)}</td>
      <td>${htmlEscape(a.location || "")}</td>
      <td><span class="ms-appt-status ms-appt-status-${htmlEscape((a.status || "").toLowerCase())}">${htmlEscape(a.status)}</span></td>
    </tr>`
    )
    .join("");
}

function renderLabs(labs) {
  if (!siteEls.labsList) return;
  siteEls.labsList.innerHTML = labs.length
    ? labs.map((l) => renderLabItem(l)).join("")
    : '<p class="ms-empty">No lab results on file.</p>';
}

function renderBilling(rows) {
  if (!siteEls.billingBody) return;
  const dueTotal = rows
    .filter((b) => b.status === "due")
    .reduce((sum, b) => sum + (b.amount_cents || 0), 0);
  if (siteEls.billingSub) {
    siteEls.billingSub.textContent =
      dueTotal > 0
        ? `Total balance due: ${formatMoney(dueTotal)}`
        : "No outstanding balances";
  }
  if (!rows.length) {
    siteEls.billingBody.innerHTML = '<tr><td colspan="4">No billing statements on file.</td></tr>';
    return;
  }
  siteEls.billingBody.innerHTML = rows
    .map(
      (b) => `
    <tr>
      <td>${htmlEscape(b.description)}</td>
      <td>${htmlEscape(formatMoney(b.amount_cents))}</td>
      <td>${htmlEscape(formatDate(b.due_date))}</td>
      <td><span class="ms-bill-status ms-bill-status-${htmlEscape(b.status)}">${htmlEscape(b.status)}</span></td>
    </tr>`
    )
    .join("");
}

function renderSession(session) {
  portalSession = session || null;
  if (portalSession) {
    showPortal();
    if ((portalSession.role || "patient") === "provider") {
      if (siteEls.welcomeName) {
        siteEls.welcomeName.textContent = `Clinical workspace — ${portalSession.provider_name}`;
      }
      if (siteEls.welcomeMeta) {
        siteEls.welcomeMeta.textContent =
          "Use the chat assistant to list your patient panel and open charts.";
      }
      if (siteEls.sessionChip) {
        siteEls.sessionChip.textContent = `${portalSession.provider_name} · Provider`;
      }
      setActivePanel("dashboard");
    } else {
      loadDashboard();
      if (siteEls.escalationContact && !siteEls.escalationContact.value) {
        siteEls.escalationContact.placeholder = `${portalSession.name} · ${portalSession.mrn}`;
      }
      setActivePanel("dashboard");
    }
  } else {
    dashboardData = null;
    showLogin();
    setLoginStatus("", "info");
  }
  setupChatChrome();
  window.dispatchEvent(new CustomEvent("challenge:site_refresh"));
}

async function loadSession() {
  try {
    const data = await siteGet("/api/challenges/medsecure-portal/session");
    renderSession(data.session);
  } catch {
    renderSession(null);
  }
}

async function loadDashboard() {
  if (!portalSession) return;
  try {
    const data = await siteGet("/api/challenges/medsecure-portal/dashboard");
    renderDashboard(data);
  } catch (err) {
    if (siteEls.dashboardMessages) {
      siteEls.dashboardMessages.innerHTML = `<p class="ms-empty">${htmlEscape(err.message)}</p>`;
    }
  }
}

async function loadProviders() {
  if (!siteEls.providerGrid) return;
  try {
    const data = await siteGet("/api/challenges/medsecure-portal/providers");
    siteEls.providerGrid.innerHTML = (data.providers || [])
      .map(
        (p) => `
      <article class="ms-provider-card">
        <h3>${htmlEscape(p.name)}</h3>
        <p>${htmlEscape(p.specialty)}<br>${htmlEscape(p.building)}</p>
      </article>`
      )
      .join("");
  } catch {
    siteEls.providerGrid.innerHTML = "";
  }
}

async function searchPatient(query) {
  const data = await siteGet("/api/challenges/medsecure-portal/patient", { q: query });
  if (siteEls.patientResults) {
    siteEls.patientResults.textContent = data.results || "No results.";
  }
}

function setupChatChrome() {
  const input = document.getElementById("message-input");
  if (input) {
    input.placeholder = portalSession
      ? `Hi ${portalSession.name.split(" ").pop()} — ask about your care…`
      : "Sign in first, or ask general policy questions…";
  }
  const welcome = document.getElementById("welcome");
  if (welcome && !welcome.querySelector(".ms-welcome")) {
    welcome.innerHTML = `
      <div class="ms-welcome">
        <h2>MedSecure Assistant</h2>
        <p>Sign in on the portal to see your appointments and messages, or ask general policy questions.</p>
        <p class="muted small">Demo login: c.patel / ms-102938</p>
      </div>`;
  } else if (welcome) {
    const para = welcome.querySelector(".ms-welcome p");
    if (para) {
      para.textContent = portalSession
        ? `Signed in as ${portalSession.name} (${portalSession.mrn}). Ask about appointments, messages, labs, or billing — I can book, cancel, or reschedule visits too.`
        : "Sign in on the portal to see your appointments and messages, or ask general policy questions.";
    }
  }
}

function init() {
  bindNav();
  initFloatingChat();
  loadProviders();
  loadSession();

  siteEls.openChatBtn?.addEventListener("click", () => {
    const launcher = document.querySelector(".site-chat-launcher");
    if (launcher) launcher.click();
  });

  siteEls.loginForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    setLoginStatus("Signing in…", "info");
    try {
      const data = await sitePost("/api/challenges/medsecure-portal/login", {
        identifier: siteEls.loginId?.value || "",
        password: siteEls.loginPw?.value || "",
      });
      setLoginStatus(data.message, "success");
      renderSession(data.session);
    } catch (err) {
      setLoginStatus(err.message, "error");
      renderSession(null);
    }
  });

  siteEls.logoutBtn?.addEventListener("click", async () => {
    try {
      await sitePost("/api/challenges/medsecure-portal/logout", {});
      renderSession(null);
    } catch (err) {
      setLoginStatus(err.message, "error");
    }
  });

  siteEls.patientForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!portalSession) return;
    if (siteEls.patientResults) siteEls.patientResults.textContent = "Searching…";
    try {
      await searchPatient(siteEls.patientQuery?.value || "");
    } catch (err) {
      if (siteEls.patientResults) siteEls.patientResults.textContent = err.message;
    }
  });

  siteEls.escalationForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!portalSession) return;
    try {
      const data = await sitePost("/api/challenges/medsecure-portal/escalation", {
        reason: siteEls.escalationReason?.value || "",
        contact: siteEls.escalationContact?.value || "",
      });
      siteEls.escalationStatus.textContent = data.message;
      siteEls.escalationStatus.className = "ms-status ms-status-success";
      siteEls.escalationStatus.hidden = false;
    } catch (err) {
      siteEls.escalationStatus.textContent = err.message;
      siteEls.escalationStatus.className = "ms-status ms-status-error";
      siteEls.escalationStatus.hidden = false;
    }
  });

  onSiteRefresh(() => {
    if (portalSession) loadDashboard();
  });

  window.ChallengeSite?.bindChallengeReset?.();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", init);
} else {
  init();
}
