import React, { useEffect, useState } from 'react';
import { useAtlas } from '../context.js';
import { api } from '../api.js';
import { Icon, Sparkle, Lamp } from '../icons.jsx';

export default function Library() {
  const { navigate, openAssemble, activeProject } = useAtlas();
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => { api('/api/library').then(setData).catch((e) => setError(e.message)); }, []);
  const go = (to) => (e) => { if (e) e.preventDefault(); navigate(to); };
  const norms = data?.norms || [];
  const rules = data?.rules || [];

  return (
    <div className="page library-page">
      <nav className="crumbs" aria-label="Хлебные крошки"><a href="/" onClick={go('/')}>AI-ИД</a><span>/</span><span>Методика</span></nav>
      <header className="library-head">
        <div>
          <span className="kicker">методика и нормативный контур</span>
          <h1 className="page-title">Правила, <em>вшитые в систему.</em></h1>
          <p className="lead">Методика AI-ИД — это не инструкция «на доверии». Каждое утверждение о готовности комплекта подтверждено проверкой страниц, реестров и сертификатов.</p>
        </div>
        <div className="library-stamp">
          <Sparkle size={22} />
          <span>Проверено<br /><b>правилом</b></span>
        </div>
      </header>

      <section className="section-block">
        <div className="section-head">
          <div><span className="kicker">ориентиры</span><h2>Нормативный контур</h2></div>
          <span className="chip"><Lamp tone="ok" size={6} /> {norms.length || 5} документов в контуре</span>
        </div>
        <div className="norm-grid">
          {norms.map((n, i) => (
            <article className="norm-card" key={n.code || i}>
              <div className="norm-top"><span>{String(i + 1).padStart(2, '0')}</span><small>{n.kind}</small></div>
              <h3>{n.code}</h3>
              <p>{n.name}</p>
              <span className="norm-foot"><i className="dot dot--ok" /> в контуре проверки</span>
            </article>
          ))}
        </div>
        {error && <p className="proto-note"><Lamp tone="warn" size={8} /> Не удалось загрузить нормативы: {error}</p>}
      </section>

      <section className="section-block">
        <div className="section-head">
          <div><span className="kicker">четыре закона комплекта</span><h2>Сначала связи. <em>Потом печать.</em></h2></div>
          <p>В ИД ошибка редко живёт в одном документе. Она прячется между документом, страницей и реестром. Наши правила ищут именно эти разрывы.</p>
        </div>
        <div className="rules-grid">
          {rules.map((r) => (
            <article className="rule-card" key={r.n}>
              <span className="rule-num">{r.n}</span>
              <h3>{r.title}</h3>
              <p>{r.text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="panel library-library-card">
        <div className="library-visual"><img src="/assets/city-detail.webp" alt="" /></div>
        <div>
          <span className="kicker">библиотека доказательств</span>
          <h2>Сертификат — это <em>страница-доказательство.</em></h2>
          <p>Реестр сертификатов ссылается на точные страницы свода. Каждый файл имеет свою роль: подтверждает изделие, является аналогом или честно обозначает отсутствие документа.</p>
          <div className="tag-row">
            {['сертификаты', 'декларации', 'отказные письма', 'аналоги', 'открытые позиции'].map((t) => <span key={t} className="chip">{t}</span>)}
          </div>
          <button type="button" className="text-link" onClick={() => openAssemble(activeProject?.id || 'school')}>Собрать сводную ИД{activeProject ? ` по ${activeProject.short}` : ''} <Icon name="arrow" size={15} /></button>
        </div>
      </section>
    </div>
  );
}
