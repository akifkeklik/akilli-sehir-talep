import {
  api, clear, logout, debounce, deptBadge, el, errorMessage, formatDate, percent, priorityBadge,
  renderTimeline, ROLE_LABELS, session, showAlert, statusBadge,
} from "./api.js";

const $ = (id) => document.getElementById(id);

// --- Oturum durumuna göre görünüm ---------------------------------------------
function renderSession() {
  const user = session.user;
  const loggedIn = Boolean(session.token && user);
  $("auth-card").classList.toggle("hidden", loggedIn);
  $("request-card").classList.toggle("hidden", !loggedIn);
  $("my-requests-card").classList.toggle("hidden", !loggedIn);
  $("logout-btn").classList.toggle("hidden", !loggedIn);
  const chip = $("user-chip");
  chip.classList.toggle("hidden", !loggedIn);
  if (loggedIn) {
    chip.textContent = `${user.full_name} · ${ROLE_LABELS[user.role]}`;
    if (user.role !== "CITIZEN") {
      showAlert($("request-alert"), "Bu hesap personel hesabıdır. Talep oluşturmak için vatandaş hesabıyla giriş yapın; talepleri yönetmek için Personel Paneli'ni kullanın.", "info");
      $("request-form").classList.add("hidden");
      $("my-requests-card").classList.add("hidden");
    } else {
      $("request-form").classList.remove("hidden");
      loadMyRequests();
    }
  }
}

// --- Giriş / kayıt -------------------------------------------------------------
document.querySelectorAll(".tabs button").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("active", b === btn));
    $("login-form").classList.toggle("hidden", btn.dataset.tab !== "login");
    $("register-form").classList.toggle("hidden", btn.dataset.tab !== "register");
    showAlert($("auth-alert"), "");
  });
});

$("fill-demo").addEventListener("click", () => {
  $("login-email").value = "vatandas1@akillisehir.demo";
  $("login-password").value = "Vatandas123!";
});

async function login(email, password) {
  const tokenResponse = await api("/auth/login", { method: "POST", body: { email, password }, auth: false });
  session.save(tokenResponse);
  renderSession();
}

$("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.submitter;
  button.disabled = true;
  try {
    await login($("login-email").value.trim(), $("login-password").value);
  } catch (err) {
    showAlert($("auth-alert"), errorMessage(err));
  } finally {
    button.disabled = false;
  }
});

$("register-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.submitter;
  button.disabled = true;
  const body = {
    full_name: $("reg-name").value.trim(),
    email: $("reg-email").value.trim(),
    password: $("reg-password").value,
  };
  try {
    await api("/auth/register", { method: "POST", body, auth: false });
    await login(body.email, body.password);
  } catch (err) {
    showAlert($("auth-alert"), errorMessage(err));
  } finally {
    button.disabled = false;
  }
});

$("logout-btn").addEventListener("click", async () => {
  await logout();
  location.reload();
});

// --- Canlı ML tahmini ----------------------------------------------------------
let predictSeq = 0;
const predict = debounce(async () => {
  const text = `${$("req-title").value.trim()}. ${$("req-desc").value.trim()}`;
  if (text.length < 14) {
    $("prediction-body").classList.add("hidden");
    $("prediction-empty").classList.remove("hidden");
    return;
  }
  const seq = ++predictSeq;
  try {
    const p = await api("/ml/predict", { method: "POST", body: { text } });
    if (seq !== predictSeq) return; // eski yanıtı yok say
    $("prediction-empty").classList.add("hidden");
    $("prediction-body").classList.remove("hidden");
    clear($("pred-dept")).append(deptBadge(p.department.name));
    if (p.low_confidence) $("pred-dept").append(" ", el("span", { class: "badge lowconf", text: "Düşük güven" }));
    $("pred-conf").textContent = `Güven: ${percent(p.confidence)}`;
    $("pred-meter").style.width = `${Math.round(p.confidence * 100)}%`;
    clear($("pred-priority")).append(priorityBadge(p.priority));
    $("pred-source").textContent =
      p.priority_source === "rule" ? `Güvenlik kuralı: ${p.matched_rule}` : "Model tahmini";
    $("pred-alts").textContent =
      "Diğer olasılıklar: " +
      p.alternatives.slice(1).map((a) => `${a.department.name} ${percent(a.probability)}`).join(", ");
  } catch (err) {
    if (err.status === 401) renderSession();
  }
}, 500);

$("req-title").addEventListener("input", predict);
$("req-desc").addEventListener("input", predict);

// --- Talep gönderme ------------------------------------------------------------
$("request-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = $("submit-request");
  button.disabled = true;
  showAlert($("request-alert"), "");
  const body = {
    title: $("req-title").value.trim(),
    description: $("req-desc").value.trim(),
    district: $("req-district").value,
    neighborhood: $("req-neighborhood").value.trim(),
  };
  try {
    const created = await api("/requests", { method: "POST", body });
    $("request-form").reset();
    $("prediction-body").classList.add("hidden");
    $("prediction-empty").classList.remove("hidden");
    const box = clear($("request-success"));
    box.classList.remove("hidden");
    box.append(
      el("div", { class: "alert success success-card" },
        el("div", { text: "Talebiniz alındı. Takip kodunuz:" }),
        el("span", { class: "code", text: created.tracking_code }),
        el("div", {}, "Yönlendirilen birim: ", deptBadge(created.department.name), " · Öncelik: ", priorityBadge(created.priority)),
      ),
    );
    loadMyRequests();
  } catch (err) {
    showAlert($("request-alert"), errorMessage(err));
  } finally {
    button.disabled = false;
  }
});

// --- Taleplerim ----------------------------------------------------------------
async function loadMyRequests() {
  const list = $("my-requests");
  try {
    const page = await api("/requests?page_size=20");
    clear(list);
    if (!page.items.length) {
      list.append(el("li", { class: "muted", text: "Henüz talebiniz yok." }));
      return;
    }
    for (const r of page.items) {
      list.append(
        el("li", {},
          el("div", { class: "title", text: r.title }),
          el("div", { class: "meta" },
            el("span", { class: "code", text: r.tracking_code }),
            statusBadge(r.status), priorityBadge(r.priority), deptBadge(r.department.name),
            el("span", { text: formatDate(r.created_at) }),
            el("button", { class: "link", type: "button", text: "Takip et", onclick: () => track(r.tracking_code) }),
          ),
        ),
      );
    }
  } catch (err) {
    if (err.status === 401) renderSession();
  }
}
$("refresh-mine").addEventListener("click", loadMyRequests);

// --- Herkese açık takip ----------------------------------------------------------
async function track(code) {
  $("track-code").value = code;
  const box = clear($("track-result"));
  try {
    const t = await api(`/requests/track/${encodeURIComponent(code.trim())}`, { auth: false });
    box.append(
      el("h3", { text: t.title }),
      el("p", {}, deptBadge(t.department_name), " ", statusBadge(t.status), " ", priorityBadge(t.priority)),
      renderTimeline(t.timeline.map((i) => ({ status: i.status, at: i.at, note: i.note }))),
    );
  } catch (err) {
    showAlert(box, err.status === 422 ? "Takip kodu biçimi geçersiz." : errorMessage(err));
  }
}

$("track-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const code = $("track-code").value.trim();
  if (code) track(code);
});

// Sayfa açılışında oturum doğrulaması
(async () => {
  if (session.token) {
    try {
      const me = await api("/auth/me");
      sessionStorage.setItem("ast_user", JSON.stringify(me));
    } catch {
      session.clear();
    }
  }
  renderSession();
})();
