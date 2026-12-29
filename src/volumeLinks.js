// Единая точка маршрутов томов: Том 1, Том 2 и Том 3 открывают светлые
// AI-страницы; старые тёмные страницы томов остаются техническими.
export function volumeHref(pid, vid) {
  if (vid === 'acts') return '/tom1';
  if (vid === 'schemes') return '/tom2';
  if (vid === 'certificates') return '/tom3';
  return `/projects/${pid}/volumes/${vid}`;
}
