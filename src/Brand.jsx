import React, { useId } from 'react';

/**
 * Логотип «AI ∿ ИД»: между частями названия — золотая волна-прочерк,
 * общая для шапки, меню и подвала.
 */
export function BrandMark({ className = 'brand-name' }) {
  const gid = `brand-gold-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`;
  return (
    <span className={className} aria-label="AI-ИД">
      <span aria-hidden="true">AI</span>
      <svg className="brand-mark brand-mark--wave" viewBox="0 0 36 20" aria-hidden="true" focusable="false">
        <defs>
          <linearGradient id={gid} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#f3dfb1" />
            <stop offset=".45" stopColor="#d1ab6c" />
            <stop offset="1" stopColor="#a27b44" />
          </linearGradient>
        </defs>
        <path
          d="M2 13.8 C5.8 6.2 10.2 4.6 15.2 10.8 C19.4 15.9 23.6 16.2 27.6 10.4 C29.2 8.1 31.4 6.6 34 6.4"
          fill="none"
          stroke={`url(#${gid})`}
          strokeWidth="2.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <span aria-hidden="true">ИД</span>
    </span>
  );
}
