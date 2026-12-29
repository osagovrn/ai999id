import React, { useId } from 'react';

/**
 * Логотип «AI [знак] ИД»: между частями названия — фирменная иконка
 * (золотой скруглённый знак с галочкой), общая для шапки, меню и подвала.
 */
export function BrandMark({ className = 'brand-name' }) {
  const gid = `brand-gold-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`;
  return (
    <span className={className} aria-label="AI-ИД">
      <span aria-hidden="true">AI</span>
      <svg className="brand-mark" viewBox="0 0 32 32" aria-hidden="true" focusable="false">
        <defs>
          <linearGradient id={gid} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#f3dfb1" />
            <stop offset=".45" stopColor="#d1ab6c" />
            <stop offset="1" stopColor="#a27b44" />
          </linearGradient>
        </defs>
        <rect x="2" y="2" width="28" height="28" rx="8" fill={`url(#${gid})`} />
        <path d="M9.5 16.4 14 20.8 22.8 11.6" fill="none" stroke="#241c10" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <span aria-hidden="true">ИД</span>
    </span>
  );
}
