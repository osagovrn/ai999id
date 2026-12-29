// © 2026 AI-ИД. Все права защищены.
// Копирование кода, дизайна и материалов без письменного разрешения правообладателя запрещено.
//
// Postbuild-защита сборки:
//   • добавляет баннер об авторских правах в начало всех JS/CSS-ассетов;
//   • удаляет карты исходников (.map), если они вдруг появились;
//   • падает с ошибкой, если .map остались в dist.
// Это не «защита от копирования» (клиентский код всегда виден браузеру),
// а гигиена публикации: без исходников и с явным уведомлением об авторских правах.
import { readdirSync, readFileSync, writeFileSync, unlinkSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const dist = join(root, 'dist');
const assets = join(dist, 'assets');
const BANNER = '/*! © 2026 AI-ИД. Все права защищены. Копирование кода, дизайна и материалов без письменного разрешения правообладателя запрещено. */\n';

function walk(dir) {
  const out = [];
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) out.push(...walk(p));
    else out.push(p);
  }
  return out;
}

let js = 0;
let css = 0;
let removedMaps = 0;
for (const p of walk(dist)) {
  if (p.toLowerCase().endsWith('.map')) {
    unlinkSync(p);
    removedMaps += 1;
    continue;
  }
  if (!p.startsWith(assets)) continue;
  if (p.endsWith('.js')) {
    const src = readFileSync(p, 'utf8');
    if (!src.startsWith('/*! © 2026 AI-ИД')) writeFileSync(p, BANNER + src, 'utf8');
    js += 1;
  } else if (p.endsWith('.css')) {
    const src = readFileSync(p, 'utf8');
    if (!src.startsWith('/*! © 2026 AI-ИД')) writeFileSync(p, BANNER + src, 'utf8');
    css += 1;
  }
}

const left = walk(dist).filter((p) => p.toLowerCase().endsWith('.map'));
if (left.length) {
  console.error('[harden-build] В dist остались карты исходников:', left);
  process.exit(1);
}
console.log(`[harden-build] баннер авторских прав: ${js} JS, ${css} CSS; удалено карт: ${removedMaps}; .map в dist: 0`);
