// کلاینت API. توکن دسترسی فقط در حافظه نگه‌داری می‌شود (نه localStorage)؛ توکن refresh کوکی HttpOnly است.
const BASE = '/api/v1';
let accessToken = null;
let refreshing = null;
let onAuthLost = () => {};

export class ApiError extends Error {
  constructor(status, body) {
    const e = (body && body.error) || {};
    super(e.message || 'خطا در ارتباط با سرور.');
    this.status = status;
    this.code = e.code || 'ERROR';
    this.fields = e.fields || null;
    this.correlationId = e.correlation_id || '';
  }
}

export const setAccessToken = (t) => { accessToken = t; };
export const setAuthLostHandler = (fn) => { onAuthLost = fn; };

export async function refresh() {
  if (!refreshing) {
    refreshing = (async () => {
      try {
        const res = await fetch(`${BASE}/auth/refresh`, { method: 'POST', credentials: 'same-origin' });
        if (!res.ok) { accessToken = null; return false; }
        accessToken = (await res.json()).access_token;
        return true;
      } catch { accessToken = null; return false; }
    })().finally(() => { refreshing = null; });  // درخواست‌های هم‌زمان یک تازه‌سازی را به اشتراک می‌گذارند
  }
  return refreshing;
}

async function readJson(res) {
  try { return await res.json(); } catch { return null; }
}

async function raw(method, path, { body, form, auth = true, retry = true, blob = false } = {}) {
  const headers = { Accept: 'application/json' };
  let payload;
  if (form) payload = form; // مرورگر خودش Content-Type چندبخشی را می‌گذارد
  else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body); }
  if (auth && accessToken) headers.Authorization = `Bearer ${accessToken}`;
  const res = await fetch(BASE + path, { method, headers, body: payload, credentials: 'same-origin' });
  if (res.status === 401 && auth && !path.startsWith('/auth/')) {
    if (retry && (await refresh())) return raw(method, path, { body, form, auth, retry: false, blob });
    onAuthLost();  // تازه‌سازی ناموفق یا توکن تازه هم رد شد: نشست از دست رفته است
  }
  if (!res.ok) throw new ApiError(res.status, await readJson(res));
  if (blob) return res.blob();
  if (res.status === 204) return null;
  return res.json();
}

export const qs = (params) => {
  const p = new URLSearchParams();
  Object.entries(params || {}).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') p.set(k, v); });
  const s = p.toString();
  return s ? `?${s}` : '';
};

export const api = {
  get: (path, o) => raw('GET', path, o),
  post: (path, body, o) => raw('POST', path, { ...o, body: body === undefined ? {} : body }),
  put: (path, body, o) => raw('PUT', path, { ...o, body }),
  patch: (path, body, o) => raw('PATCH', path, { ...o, body }),
  upload: (path, form, o) => raw('POST', path, { ...o, form }),
  blob: (path) => raw('GET', path, { blob: true }),
};

// بارگذاری چند فایل به‌عنوان مدرک؛ شناسه‌ها را برمی‌گرداند
export async function uploadFiles(files, kind) {
  const ids = [];
  for (const file of files) {
    const form = new FormData();
    form.append('kind', kind);
    form.append('file', file);
    ids.push((await api.upload('/documents', form)).id);
  }
  return ids;
}
