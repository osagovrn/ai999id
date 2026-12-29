// © 2026 AI-ИД. Все права защищены.
// Готовит dist к публикации на GitHub Pages: для каждого SPA-маршрута создаёт
// свою папку с index.html и персональными title/description/canonical/OG.
// Это даёт прямые ссылки со статусом 200 (а не 404.html) и нормальные мета-теги.
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const DIST = join(ROOT, 'dist');
const SITE = (process.env.VITE_SITE_URL || 'https://ai999id.ru').replace(/\/+$/, '');
const template = readFileSync(join(DIST, 'index.html'), 'utf8');
const data = JSON.parse(readFileSync(join(ROOT, 'src', 'staticData.json'), 'utf8'));
const project = data.projects.projects[0];

const PAGES = {
  '': {
    title: 'AI-ИД — исполнительная документация под ключ',
    desc: 'AI-ИД — командный центр исполнительной документации: акты скрытых работ, исполнительные схемы, сертификаты и паспорта, ИИ-аудит и сборка томов. Демо-комплект школы в Воронеже.',
  },
  'services': {
    title: 'Услуги и стоимость исполнительной документации — AI-ИД',
    desc: 'Исполнительная документация под ключ — 50 000 ₽ за объект. Бесплатная консультация и аудит документов. Исправления по вине заказчика — 1 000 ₽ за каждое. Требования к исходным данным и заявка на сайте.',
  },
  'privacy': {
    title: 'Политика обработки персональных данных — AI-ИД',
    desc: 'Политика обработки персональных данных сайта AI-ИД: какие данные собираются через форму заявки, цели обработки, срок хранения и отзыв согласия.',
  },
  'projects': {
    title: 'Объекты и тома исполнительной документации — AI-ИД',
    desc: 'Объекты AI-ИД: школа на 2000 мест в Воронеже — тома 1–3, демо-акты, исполнительные схемы, сертификаты и паспорта, ИИ-аудит и сборка сводной ИД.',
  },
  'tom1': {
    title: 'Том 1. Акты и ведомости — AI-сборка | AI-ИД',
    desc: 'Загрузите образец акта, реквизиты и ведомость — AI-ИД соберёт акты скрытых работ, акты измерений, протоколы и ведомость материалов в PDF и ZIP. OCR фото и сканов, проверка качества.',
  },
  'tom2': {
    title: 'Том 2. Исполнительные схемы — замена штампов | AI-ИД',
    desc: 'Загрузите проектные PDF и штамп ИД: AI-ИД очистит и распознает штамп, заменит старые штампы, сделает титульный лист, содержание и сквозную нумерацию. Демо-сборка.',
  },
  'tom3': {
    title: 'Том 3. Сертификаты и паспорта по реестру | AI-ИД',
    desc: 'Ведомость, смета или спецификация → материалы без работ → реестр документов о качестве → поиск сертификатов и паспортов среди загруженных файлов, титул, нумерация и том PDF/ZIP.',
  },
  'audit': {
    title: 'ИИ-аудит исполнительной документации — AI-ИД',
    desc: 'Демо-аудит комплекта ИД: комплектность томов и страниц, реестры, сертификаты и открытые позиции. Индекс доверия, шесть проверок и отчёт по объекту.',
  },
  'library': {
    title: 'Методика и нормативы исполнительной документации — AI-ИД',
    desc: 'Нормативы и правила ведения ИД: ГОСТ Р 51872-2019, СП 48.13330.2019, СП 70.13330.2012, РД 11-02-2006, ГОСТ 34428-2018 и правила реестров.',
  },
  'archive': {
    title: 'Архив сборок исполнительной документации — AI-ИД',
    desc: 'История собранных комплектов ИД: независимые тома 1–3, сводные PDF, скачивание и проверка состава. Демо-архив AI-ИД.',
  },
  [`projects/${project.id}`]: {
    title: `${project.short} — объект ИД | AI-ИД`,
    desc: String(project.description || '').slice(0, 300),
  },
  [`projects/${project.id}/volumes/acts`]: {
    title: `Акты и ведомости — Том 1 · ${project.short} | AI-ИД`,
    desc: 'Техническая страница тома. Основная AI-страница тома — /tom1.',
    robots: 'noindex, follow', canonical: '/tom1',
  },
  [`projects/${project.id}/volumes/schemes`]: {
    title: `Исполнительные схемы — Том 2 · ${project.short} | AI-ИД`,
    desc: 'Техническая страница тома. Основная AI-страница тома — /tom2.',
    robots: 'noindex, follow', canonical: '/tom2',
  },
  [`projects/${project.id}/volumes/certificates`]: {
    title: `Сертификаты и паспорта — Том 3 · ${project.short} | AI-ИД`,
    desc: 'Техническая страница тома. Основная AI-страница тома — /tom3.',
    robots: 'noindex, follow', canonical: '/tom3',
  },
};

const esc = (v) => String(v).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const defaultRobots = 'index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1';

function render(route, meta) {
  const path = '/' + route;
  const canonical = SITE + (meta.canonical || (path === '/' ? '/' : path));
  const url = SITE + (path === '/' ? '/' : path);
  const title = esc(meta.title);
  const desc = esc(meta.desc);
  const robots = esc(meta.robots || defaultRobots);
  let t = template;
  t = t.replace(/<title>[^<]*<\/title>/, `<title>${title}</title>`);
  const metaRe = (name) => new RegExp(`<meta name="${name}" content="[^"]*"\\s*/?>`);
  t = t.replace(metaRe('description'), `<meta name="description" content="${desc}" />`);
  t = t.replace(metaRe('robots'), `<meta name="robots" content="${robots}" />`);
  t = t.replace(/<meta property="og:title" content="[^"]*"\s*\/?>/, `<meta property="og:title" content="${title}" />`);
  t = t.replace(/<meta property="og:description" content="[^"]*"\s*\/?>/, `<meta property="og:description" content="${desc}" />`);
  t = t.replace(/<meta property="og:url" content="[^"]*"\s*\/?>/, `<meta property="og:url" content="${esc(url)}" />`);
  t = t.replace(/<meta property="og:image" content="[^"]*"\s*\/?>/, `<meta property="og:image" content="${esc(SITE + '/og-image.jpg')}" />`);
  t = t.replace(/<meta name="twitter:title" content="[^"]*"\s*\/?>/, `<meta name="twitter:title" content="${title}" />`);
  t = t.replace(/<meta name="twitter:description" content="[^"]*"\s*\/?>/, `<meta name="twitter:description" content="${desc}" />`);
  t = t.replace(/<meta name="twitter:image" content="[^"]*"\s*\/?>/, `<meta name="twitter:image" content="${esc(SITE + '/og-image.jpg')}" />`);
  t = t.replace(/<link rel="canonical" href="[^"]*"\s*\/?>/, '');
  t = t.replace(/(<meta name="robots" content="[^"]*"\s*\/?>)/, `$1\n    <link rel="canonical" href="${esc(canonical)}" />`);
  const ld = {
    '@context': 'https://schema.org',
    '@graph': [
      { '@type': 'WebSite', '@id': SITE + '/#website', url: SITE + '/', name: 'AI-ИД', inLanguage: 'ru-RU', publisher: { '@id': SITE + '/#org' } },
      { '@type': 'Organization', '@id': SITE + '/#org', name: 'AI-ИД', url: SITE + '/', logo: { '@type': 'ImageObject', url: SITE + '/icons/icon-512.png', width: 512, height: 512 }, contactPoint: [{ '@type': 'ContactPoint', telephone: '+7-950-767-85-75', contactType: 'customer service', areaServed: 'RU', availableLanguage: 'Russian' }] },
      { '@type': 'WebPage', '@id': url + '#webpage', url, name: meta.title, description: meta.desc, isPartOf: { '@id': SITE + '/#website' }, about: { '@id': SITE + '/#org' }, inLanguage: 'ru-RU' },
    ],
  };
  const json = JSON.stringify(ld).replace(/<\//g, '<\\/');
  if (!t.includes('application/ld+json')) t = t.replace('</head>', `    <script type="application/ld+json">${json}</script>\n  </head>`);
  return t;
}

for (const [route, meta] of Object.entries(PAGES)) {
  const targetDir = route ? join(DIST, route) : DIST;
  mkdirSync(targetDir, { recursive: true });
  writeFileSync(join(targetDir, 'index.html'), render(route, meta), 'utf8');
}

// 404.html: SPA-заглушка для неизвестных адресов; поисковикам — noindex.
const notFound = render('404', {
  title: 'Страница не найдена — AI-ИД',
  desc: 'Запрошенная страница не найдена на сайте AI-ИД.',
  robots: 'noindex, follow',
});
writeFileSync(join(DIST, '404.html'), notFound, 'utf8');

// robots.txt и sitemap.xml для статического хостинга (на FastAPI они динамические).
const agents = ['Yandex', 'YandexBot', 'YandexImages', 'Googlebot', 'Googlebot-Image', 'Google-Extended',
  'GPTBot', 'OAI-SearchBot', 'ChatGPT-User', 'ClaudeBot', 'Claude-User', 'Claude-SearchBot',
  'PerplexityBot', 'Perplexity-User', 'CCBot', 'Bytespider', 'Amazonbot', 'Applebot',
  'Applebot-Extended', 'meta-externalagent', 'cohere-ai', 'Scrapy', 'DataForSeoBot', 'PetalBot'];
const robotsLines = ['# AI-ИД — сайт открыт для индексации: Яндекс, Google, ИИ-поиск и ассистенты.',
  '# Разрешено индексирование и цитирование со ссылкой на сайт; API закрыт от обхода.', '',
  'User-agent: *', 'Allow: /', 'Disallow: /api/', ''];
for (const agent of agents) robotsLines.push(`User-agent: ${agent}`, 'Allow: /', 'Disallow: /api/', '');
robotsLines.push(`Sitemap: ${SITE}/sitemap.xml`, '');
writeFileSync(join(DIST, 'robots.txt'), robotsLines.join('\n'), 'utf8');

const today = new Date().toISOString().slice(0, 10);
const priority = { '': '1.0', services: '1.0', projects: '0.9', tom1: '0.9', tom2: '0.9', tom3: '0.9', 'projects/school': '0.8', audit: '0.7', library: '0.7', archive: '0.6', privacy: '0.2' };
const sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'];
for (const [route, meta] of Object.entries(PAGES)) {
  if (meta.robots || meta.canonical) continue;
  const loc = SITE + (route ? '/' + route : '/');
  sm.push(`  <url><loc>${loc.replace(/&/g, '&amp;')}</loc><lastmod>${today}</lastmod><changefreq>weekly</changefreq><priority>${priority[route] || '0.5'}</priority></url>`);
}
sm.push('</urlset>', '');
writeFileSync(join(DIST, 'sitemap.xml'), sm.join('\n'), 'utf8');
console.log(`[pages-routes] создано маршрутов: ${Object.keys(PAGES).length}, 404.html, сайт ${SITE}`);
