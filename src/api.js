import staticData from './staticData.json';

// Статический режим включается при сборке для GitHub Pages (VITE_STATIC_DEMO=1):
// каталог, методика и архив берутся из встроенного снимка данных, а тяжёлые
// онлайн-операции (OCR/PDF) честно сообщают, что им нужен сервер.
export const STATIC_DEMO = import.meta.env.VITE_STATIC_DEMO === '1';

const FALLBACK = {
  '/api/projects': staticData.projects,
  '/api/library': staticData.library,
  '/api/archive': staticData.archive,
};

export async function api(path, options = {}) {
  const opts = { ...options };
  if (opts.body && typeof opts.body !== 'string') opts.body = JSON.stringify(opts.body);
  opts.headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) };
  const method = (opts.method || 'GET').toUpperCase();
  // На GitHub Pages API нет — сразу отдаём встроенный снимок, без 404 в консоли.
  if (STATIC_DEMO && method === 'GET' && FALLBACK[path]) return FALLBACK[path];
  try {
    const res = await fetch(path, opts);
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try { const j = await res.json(); detail = j.detail || detail; } catch (_) {}
      throw new Error(detail);
    }
    return await res.json();
  } catch (err) {
    if (method === 'GET' && FALLBACK[path]) return FALLBACK[path];
    if (STATIC_DEMO) {
      throw new Error('Онлайн-сборка PDF/OCR временно недоступна в демо-версии сайта. Оставьте заявку на странице «Услуги» — подготовим исполнительную документацию под ключ.');
    }
    throw err;
  }
}
