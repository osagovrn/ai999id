import React from 'react';
import { STATIC_DEMO } from '../api.js';

export function StaticNotice() {
  if (!STATIC_DEMO) return null;
  return (
    <div className="static-notice" role="note">
      <span className="static-notice-badge">Демо-версия</span>
      <span>Каталог, услуги и заявки работают. Онлайн-сборка PDF/OCR пока недоступна — <a href="/services">закажите исполнительную документацию под ключ</a>.</span>
    </div>
  );
}
