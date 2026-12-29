import React from 'react';
import { useAtlas } from '../context.js';
import { Icon, Sparkle, Lamp } from '../icons.jsx';

export default function AuditStrip({ project }) {
  const { navigate } = useAtlas();
  if (!project) return null;
  return (
    <section className="audit-strip" aria-label="Результат ИИ-аудита">
      <div className="audit-lead">
        <div className="audit-seal"><span>AI</span><Sparkle size={15} /></div>
        <div>
          <span className="eyebrow">ИИ-аудит · контур AI-ИД</span>
          <strong>Нормативная проверка комплекта</strong>
          <small>Проверено страниц: {project.checkedPages}. Документы не покидают компьютер.</small>
        </div>
      </div>
      <div className="audit-metrics">
        <div className="audit-metric"><Lamp tone="ok" size={15}/><div><small>Ошибок</small><b>{project.errors}</b></div></div>
        <div className="audit-metric"><Lamp tone="ok" size={15}/><div><small>Страниц</small><b>{project.checkedPages}<sup> / {project.checkedPages}</sup></b></div></div>
        <div className="audit-metric"><Lamp tone={project.open > 0 ? 'warn' : 'ok'} size={15}/><div><small>Открыто</small><b>{project.open}</b></div></div>
        <button className="audit-link" onClick={() => navigate('/audit')}>Протокол аудита <Icon name="arrowUp" size={16}/></button>
      </div>
    </section>
  );
}
