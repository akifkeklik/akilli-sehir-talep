import {
  api, clear, logout, deptBadge, el, errorMessage, formatDate, percent, priorityBadge, PRIORITY_LABELS,
  renderTimeline, ROLE_LABELS, session, showAlert, statusBadge, STATUS_LABELS,
} from "./api.js";

const $ = (id) => document.getElementById(id);
const SVG_NS = "http://www.w3.org/2000/svg";
const PAGE_SIZE = 10;

const STATUS_COLORS = { NEW: "#0b5cad", IN_PROGRESS: "#d98a00", RESOLVED: "#1d7f4e", REJECTED: "#8a94a3" };
const PRIORITY_COLORS = { LOW: "#8a94a3", MEDIUM: "#0b5cad", HIGH: "#d98a00", URGENT: "#b42318" };

const state = { page: 1, pages: 0 };

// --- Yardımcı: SVG ---------------------------------------------------------------
function svg(tag, attrs = {}, text) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
  if (text !== undefined) node.textContent = text;
  return node;
}

/** Yatay çubuk grafik (kütüphanesiz, inline SVG). */
function barChart(items, { color = "#0b5cad" } = {}) {
  const rowH = 30, labelW = 190, chartW = 560, valueW = 40;
  const max = Math.max(1, ...items.map((i) => i.value));
  const root = svg("svg", {
    viewBox: `0 0 ${labelW + chartW + valueW} ${items.length * rowH + 6}`,
    role: "img",
    "aria-label": items.map((i) => `${i.label}: ${i.value}`).join(", "),
  });
  items.forEach((item, idx) => {
    const y = idx * rowH + 4;
    const w = Math.max(2, (item.value / max) * chartW);
    root.append(
      svg("text", { x: 0, y: y + 16, class: "bar-label" }, item.label),
      svg("rect", { x: labelW, y, width: w, height: 20, rx: 4, fill: item.color || color }),
      svg("text", { x: labelW + w + 6, y: y + 15 }, String(item.value)),
    );
  });
  return root;
}

/** Tek satırlık yığılmış (stacked) çubuk + açıklama. */
function stackedBar(title, entries) {
  const total = entries.reduce((s, e) => s + e.value, 0) || 1;
  const root = svg("svg", { viewBox: "0 0 600 70", role: "img", "aria-label": `${title}: ${entries.map((e) => `${e.label} ${e.value}`).join(", ")}` });
  root.append(svg("text", { x: 0, y: 14, class: "bar-label" }, title));
  let x = 0;
  for (const e of entries) {
    const w = (e.value / total) * 600;
    if (w > 0) root.append(svg("rect", { x, y: 22, width: w, height: 18, fill: e.color }));
    x += w;
  }
  let lx = 0;
  for (const e of entries) {
    root.append(svg("rect", { x: lx, y: 52, width: 10, height: 10, rx: 2, fill: e.color }));
    const label = `${e.label} (${e.value})`;
    root.append(svg("text", { x: lx + 14, y: 61 }, label));
    lx += 30 + label.length * 6.6;
  }
  return root;
}

// --- Oturum ----------------------------------------------------------------------
function isStaff(user) {
  return user && (user.role === "STAFF" || user.role === "ADMIN");
}

function renderShell() {
  const user = session.user;
  const ok = Boolean(session.token) && isStaff(user);
  $("login-card").classList.toggle("hidden", ok);
  $("dashboard").classList.toggle("hidden", !ok);
  $("logout-btn").classList.toggle("hidden", !ok);
  $("user-chip").classList.toggle("hidden", !ok);
  if (!ok) return;
  const dept = user.department ? ` · ${user.department.name}` : "";
  $("user-chip").textContent = `${user.full_name} · ${ROLE_LABELS[user.role]}${dept}`;
  $("f-department-wrap").classList.toggle("hidden", user.role !== "ADMIN");
  loadSummary();
  loadRows();
}

document.querySelectorAll("[data-demo]").forEach((btn) =>
  btn.addEventListener("click", () => {
    const [email, password] = btn.dataset.demo.split("|");
    $("login-email").value = email;
    $("login-password").value = password;
  }),
);

$("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.submitter;
  button.disabled = true;
  try {
    const res = await api("/auth/login", {
      method: "POST",
      body: { email: $("login-email").value.trim(), password: $("login-password").value },
      auth: false,
    });
    if (!isStaff(res.user)) {
      showAlert($("login-alert"), "Bu panel yalnızca birim personeli ve yöneticiler içindir.");
      return;
    }
    session.save(res);
    showAlert($("login-alert"), "");
    renderShell();
  } catch (err) {
    showAlert($("login-alert"), errorMessage(err));
  } finally {
    button.disabled = false;
  }
});

$("logout-btn").addEventListener("click", async () => {
  await logout();
  location.reload();
});

function handleAuthError(err) {
  if (err.status === 401) {
    renderShell();
    return true;
  }
  showAlert($("dash-alert"), errorMessage(err));
  return false;
}

// --- Özet ve grafikler -------------------------------------------------------------
async function loadSummary() {
  try {
    const s = await api("/analytics/summary");
    const cards = [
      ["Toplam Talep", s.total],
      ["Açık (Yeni + İşlemde)", s.open_count],
      ["Çözülen", s.resolved_count],
      ["Çözüm Oranı", percent(s.resolution_rate)],
      ["Ort. ML Güveni", s.average_confidence === null ? "—" : percent(s.average_confidence)],
      ["Kontrol Gereken (düşük güven)", s.low_confidence_count],
    ];
    clear($("stats")).append(
      ...cards.map(([label, value]) =>
        el("div", { class: "stat" }, el("div", { class: "label", text: label }), el("div", { class: "value", text: value })),
      ),
    );
    clear($("chart-departments")).append(
      barChart(s.by_department.map((d) => ({ label: d.name, value: d.count }))),
    );
    clear($("chart-status")).append(
      stackedBar("Durum", Object.entries(s.by_status).map(([k, v]) => ({ label: STATUS_LABELS[k], value: v, color: STATUS_COLORS[k] }))),
    );
    clear($("chart-priority")).append(
      stackedBar("Öncelik", Object.entries(s.by_priority).map(([k, v]) => ({ label: PRIORITY_LABELS[k], value: v, color: PRIORITY_COLORS[k] }))),
    );
  } catch (err) {
    handleAuthError(err);
  }
}

// --- Filtreler ve tablo ----------------------------------------------------------
function fillSelect(select, entries) {
  for (const [value, label] of entries) select.append(el("option", { value, text: label }));
}
fillSelect($("f-status"), Object.entries(STATUS_LABELS));
fillSelect($("f-priority"), Object.entries(PRIORITY_LABELS));

async function loadDepartments() {
  try {
    const departments = await api("/departments", { auth: false });
    fillSelect($("f-department"), departments.map((d) => [String(d.id), d.name]));
  } catch {
    /* filtre opsiyoneldir */
  }
}

function currentQuery() {
  const params = new URLSearchParams({ page: String(state.page), page_size: String(PAGE_SIZE) });
  const status = $("f-status").value;
  const priority = $("f-priority").value;
  const department = $("f-department").value;
  const search = $("f-search").value.trim();
  if (status) params.set("status", status);
  if (priority) params.set("priority", priority);
  if (department && session.user?.role === "ADMIN") params.set("department_id", department);
  if (search.length >= 2) params.set("search", search);
  return params.toString();
}

async function loadRows() {
  const tbody = $("rows");
  try {
    const page = await api(`/requests?${currentQuery()}`);
    state.pages = page.pages;
    clear(tbody);
    if (!page.items.length) {
      tbody.append(el("tr", {}, el("td", { colspan: 7, class: "muted", text: "Kayıt bulunamadı." })));
    }
    for (const r of page.items) {
      const conf = el("span", { text: percent(r.predicted_confidence) });
      tbody.append(
        el("tr", { tabindex: 0, onclick: () => openDetail(r.id), onkeydown: (e) => e.key === "Enter" && openDetail(r.id) },
          el("td", { class: "code", text: r.tracking_code }),
          el("td", { text: r.title }),
          el("td", {}, deptBadge(r.department.name)),
          el("td", {}, priorityBadge(r.priority)),
          el("td", {}, statusBadge(r.status)),
          el("td", {}, conf, r.low_confidence ? el("span", { class: "badge lowconf", text: " kontrol et" }) : null),
          el("td", { class: "small", text: formatDate(r.created_at) }),
        ),
      );
    }
    $("pager-info").textContent = page.total ? `${page.total} kayıt · Sayfa ${page.page}/${page.pages}` : "";
    $("prev-page").disabled = state.page <= 1;
    $("next-page").disabled = state.page >= state.pages;
  } catch (err) {
    handleAuthError(err);
  }
}

$("filters").addEventListener("submit", (event) => {
  event.preventDefault();
  state.page = 1;
  loadRows();
});
$("f-reset").addEventListener("click", () => {
  $("filters").reset();
  state.page = 1;
  loadRows();
});
$("prev-page").addEventListener("click", () => { if (state.page > 1) { state.page--; loadRows(); } });
$("next-page").addEventListener("click", () => { if (state.page < state.pages) { state.page++; loadRows(); } });

// --- Detay ve durum güncelleme -----------------------------------------------------
const dialog = $("detail-dialog");
$("detail-close").addEventListener("click", () => dialog.close());

function kv(pairs) {
  return el("dl", { class: "kv" }, pairs.flatMap(([k, v]) => [el("dt", { text: k }), el("dd", {}, v)]));
}

async function openDetail(id) {
  const body = clear($("detail-body"));
  try {
    const r = await api(`/requests/${id}`);
    $("detail-title").textContent = r.tracking_code;
    body.append(
      el("h3", { text: r.title }),
      el("div", { class: "desc", text: r.description }),
      kv([
        ["Birim", deptBadge(r.department.name)],
        ["Öncelik", priorityBadge(r.priority)],
        ["Durum", statusBadge(r.status)],
        ["ML güveni", el("span", { text: `${percent(r.predicted_confidence)}${r.low_confidence ? " (düşük — yönlendirmeyi kontrol edin)" : ""}` })],
        ["Konum", el("span", { text: `${r.district} / ${r.neighborhood}` })],
        ["Vatandaş", el("span", { text: r.citizen.full_name })],
        ["Oluşturma", el("span", { text: formatDate(r.created_at) })],
      ]),
      el("h3", { text: "İşlem Geçmişi" }),
      renderTimeline(
        r.logs.map((log) => ({
          status: log.new_status,
          at: log.created_at,
          note: log.note,
          who: `${log.actor.full_name} (${ROLE_LABELS[log.actor.role]})${log.old_status ? ` · ${STATUS_LABELS[log.old_status]} → ${STATUS_LABELS[log.new_status]}` : ""}`,
        })),
      ),
    );

    if (r.allowed_next_statuses.length) {
      const alertBox = el("div");
      const select = el("select", { id: "new-status" }, r.allowed_next_statuses.map((s) => el("option", { value: s, text: STATUS_LABELS[s] })));
      const note = el("textarea", { id: "status-note", maxlength: 500, placeholder: "Not (reddetmede zorunlu)" });
      const form = el("form", { novalidate: true },
        el("h3", { text: "Durumu Güncelle" }),
        alertBox,
        el("div", { class: "field" }, el("label", { for: "new-status", text: "Yeni durum" }), select),
        el("div", { class: "field" }, el("label", { for: "status-note", text: "Açıklama" }), note),
        el("button", { type: "submit", text: "Kaydet" }),
      );
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        event.submitter.disabled = true;
        try {
          await api(`/requests/${id}/status`, { method: "PATCH", body: { status: select.value, note: note.value.trim() || null } });
          await openDetail(id);
          loadRows();
          loadSummary();
        } catch (err) {
          showAlert(alertBox, errorMessage(err));
          event.submitter.disabled = false;
        }
      });
      body.append(form);
    } else {
      body.append(el("p", { class: "muted small", text: "Bu talep kapanmıştır; başka durum geçişi yapılamaz." }));
    }
    if (!dialog.open) dialog.showModal();
  } catch (err) {
    if (!handleAuthError(err)) dialog.close();
  }
}

// --- Açılış ----------------------------------------------------------------------
(async () => {
  await loadDepartments();
  if (session.token) {
    try {
      const me = await api("/auth/me");
      sessionStorage.setItem("ast_user", JSON.stringify(me));
    } catch {
      session.clear();
    }
  }
  renderShell();
})();
