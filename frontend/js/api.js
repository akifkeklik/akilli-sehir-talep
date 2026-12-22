// Ortak yardımcılar: API istemcisi, oturum ve güvenli DOM üretimi.
// GÜVENLİK: Kullanıcıdan gelen hiçbir veri innerHTML ile basılmaz; her şey textContent
// üzerinden yazılır (XSS koruması). Ek olarak sunucu sıkı bir CSP başlığı gönderir.

const API = "/api/v1";
const TOKEN_KEY = "ast_token";
const REFRESH_KEY = "ast_refresh";
const USER_KEY = "ast_user";

export const STATUS_LABELS = { NEW: "Yeni", IN_PROGRESS: "İşlemde", RESOLVED: "Çözüldü", REJECTED: "Reddedildi" };
export const PRIORITY_LABELS = { LOW: "Düşük", MEDIUM: "Orta", HIGH: "Yüksek", URGENT: "Acil" };
export const ROLE_LABELS = { CITIZEN: "Vatandaş", STAFF: "Birim Personeli", ADMIN: "Yönetici" };

export class ApiError extends Error {
  constructor(status, body) {
    super(body?.error?.message || `İstek başarısız (${status})`);
    this.status = status;
    this.body = body;
  }
  get details() {
    return this.body?.error?.details;
  }
}

export const session = {
  get token() { return sessionStorage.getItem(TOKEN_KEY); },
  get refreshToken() { return sessionStorage.getItem(REFRESH_KEY); },
  get user() {
    try { return JSON.parse(sessionStorage.getItem(USER_KEY) || "null"); } catch { return null; }
  },
  save(tokenResponse) {
    sessionStorage.setItem(TOKEN_KEY, tokenResponse.access_token);
    sessionStorage.setItem(REFRESH_KEY, tokenResponse.refresh_token);
    sessionStorage.setItem(USER_KEY, JSON.stringify(tokenResponse.user));
  },
  clear() {
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(REFRESH_KEY);
    sessionStorage.removeItem(USER_KEY);
  },
};

// Access token 15 dakikada dolar. Bir istek 401 alırsa refresh token ile sessizce yeni token
// alınır ve istek bir kez tekrarlanır; kullanıcı oturumun yenilendiğini fark etmez.
// Aynı anda birden fazla istek 401 alırsa yalnızca tek bir yenileme isteği gönderilir.
let refreshInFlight = null;

async function refreshSession() {
  const refreshToken = session.refreshToken;
  if (!refreshToken) return false;
  refreshInFlight ??= fetch(API + "/auth/refresh", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
  })
    .then(async (response) => {
      if (!response.ok) return false;
      session.save(await response.json());
      return true;
    })
    .catch(() => false)
    .finally(() => { refreshInFlight = null; });
  return refreshInFlight;
}

export async function api(path, { method = "GET", body, auth = true, retried = false } = {}) {
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (auth && session.token) headers.Authorization = `Bearer ${session.token}`;

  const response = await fetch(API + path, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && auth) {
      if (!retried && (await refreshSession())) return api(path, { method, body, auth, retried: true });
      session.clear();
    }
    throw new ApiError(response.status, data);
  }
  return data;
}

/** Sunucuda refresh token zincirini iptal eder, sonra yereldeki oturumu siler. */
export async function logout() {
  const refreshToken = session.refreshToken;
  session.clear();
  if (!refreshToken) return;
  await fetch(API + "/auth/logout", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
  }).catch(() => {});
}

/** Güvenli element üretici: metinler daima textContent ile eklenir. */
export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on") && typeof value === "function") node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? "" : String(value));
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

export function clear(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
  return node;
}

export const statusBadge = (s) => el("span", { class: `badge st-${s}`, text: STATUS_LABELS[s] || s });
export const priorityBadge = (p) => el("span", { class: `badge pr-${p}`, text: PRIORITY_LABELS[p] || p });
export const deptBadge = (name) => el("span", { class: "badge dept", text: name });

export function formatDate(iso) {
  return new Date(iso).toLocaleString("tr-TR", { dateStyle: "medium", timeStyle: "short" });
}

export const percent = (x) => `%${Math.round(x * 100)}`;

export function showAlert(container, message, type = "error") {
  clear(container);
  if (!message) return;
  container.append(el("div", { class: `alert ${type}`, role: type === "error" ? "alert" : "status", text: message }));
}

export function errorMessage(err) {
  if (err instanceof ApiError) {
    const details = err.details;
    if (Array.isArray(details) && details.length) {
      return `${err.message} ${details.map((d) => `${d.field}: ${d.message}`).join("; ")}`;
    }
    return err.message;
  }
  return "Sunucuya ulaşılamadı. Bağlantınızı kontrol edin.";
}

export function debounce(fn, wait) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
}

export function renderTimeline(items) {
  return el(
    "ol",
    { class: "timeline" },
    items.map((item) =>
      el(
        "li",
        {},
        el("div", {}, statusBadge(item.status), " ", el("span", { class: "when", text: formatDate(item.at) })),
        item.who ? el("div", { class: "small muted", text: item.who }) : null,
        item.note ? el("div", { class: "note", text: item.note }) : null,
      ),
    ),
  );
}
