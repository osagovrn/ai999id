import React from 'react';

// Акция действует до 14 января 2027 года включительно (МСК).
// После этой даты баннер автоматически скрывается.
const PROMO_UNTIL = new Date('2027-01-14T23:59:59+03:00').getTime();

export function isPromoActive(now = Date.now()) {
  return now <= PROMO_UNTIL;
}

export function PromoBar({ compact = false }) {
  if (!isPromoActive()) return null;
  return (
    <a className={`promo-bar ${compact ? 'promo-bar--compact' : ''}`} href="/services"
      aria-label="Акция: исполнительная документация под ключ до 14 января — 50 000 рублей. Открыть услуги и оставить заявку.">
      <span className="promo-label">Акция</span>
      <span className="promo-text">Исполнительная документация под ключ <b>до 14 января — 50 000 ₽</b></span>
      <span className="promo-more">Подробнее →</span>
    </a>
  );
}
