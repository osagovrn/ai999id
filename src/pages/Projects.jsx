import React, { useMemo, useState } from 'react';
import { useAtlas } from '../context.js';
import { Icon, Lamp } from '../icons.jsx';
import { volumeHref } from '../volumeLinks.js';

const FILTERS = [
  ['all', 'Все объекты'],
  ['ready', 'Готовые'],
  ['attention', 'С вниманием'],
];
const plural = (n, one, few, many) => {
  const m10 = n % 10, m100 = n % 100;
  if (m10 === 1 && m100 !== 11) return one;
  if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return few;
  return many;
};

export default function Projects() {
  const { projects, navigate, setSelectedPid } = useAtlas();
  const [filter, setFilter] = useState('all');
  const [query, setQuery] = useState('');
  const list = useMemo(() => projects.filter((p) => {
    const okFilter = filter === 'all' || (filter === 'ready' && p.status === 'ready') || (filter === 'attention' && p.status === 'attention');
    const q = query.trim().toLowerCase();
    return okFilter && (!q || `${p.title} ${p.code} ${p.systems.join(' ')} ${p.subtitle}`.toLowerCase().includes(q));
  }), [projects, filter, query]);
  const totalPages = projects.reduce((n, p) => n + p.checkedPages, 0);
  const totalVolumes = projects.reduce((n, p) => n + p.volumes.length, 0);
  const go = (to) => (e) => { e.preventDefault(); navigate(to); };

  return (
    <div className="page projects-page">
      <header className="page-head">
        <nav className="crumbs" aria-label="Хлебные крошки"><a href="/" onClick={go('/')}>AI-ИД</a><span>/</span><span>Объекты</span></nav>
        <div className="head-row">
          <div>
            <span className="kicker">реестр объектов в контуре</span>
            <h1 className="page-title">Архитектура <em>готовых комплектов.</em></h1>
            <p className="lead">Школа 2026 — демонстрационный комплект, собранный из рабочей документации. Откройте объект, чтобы увидеть тома, состояние и протокол аудита; соберите сводную из нужных томов.</p>
          </div>
          <div className="summary-strip">
            <div><b>{projects.length}</b><span>{plural(projects.length, 'объект', 'объекта', 'объектов')}</span></div>
            <div><b>{totalVolumes}</b><span>{plural(totalVolumes, 'том', 'тома', 'томов')}</span></div>
            <div><b>{totalPages.toLocaleString('ru-RU')}</b><span>{plural(totalPages, 'страница', 'страницы', 'страниц')} под аудитом</span></div>
          </div>
        </div>
      </header>

      <div className="toolbar">
        <div className="filter-pills" role="group" aria-label="Фильтр объектов">
          {FILTERS.map(([k, l]) => (
            <button type="button" key={k} aria-pressed={filter === k} className={filter === k ? 'is-active' : ''} onClick={() => setFilter(k)}>
              {l}<span>{k === 'all' ? projects.length : projects.filter((p) => (k === 'ready' ? p.status === 'ready' : p.status === 'attention')).length}</span>
            </button>
          ))}
        </div>
        <label className="search-box">
          <Icon name="search" size={17} />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Найти объект, шифр или систему" aria-label="Поиск по проектам" />
        </label>
      </div>

      <div className={`project-grid${projects.length === 1 ? ' project-grid--single' : ''}`}>
        {list.map((p) => (
          <article key={p.id} className={`project-card ${p.status === 'attention' ? 'project-card--attention' : ''}`}>
            <div className="pc-top">
              <span className="pc-index">{p.index}</span>
              <span className={`chip ${p.status === 'attention' ? 'chip--warn' : 'chip--ok'}`}><Lamp tone={p.status === 'ready' ? 'ok' : 'warn'} size={7} />{p.statusLabel}</span>
            </div>
            <span className="pc-code">{p.code} · {p.subtitle}</span>
            <h2>{p.title}</h2>
            <p className="pc-desc">{p.description}</p>
            <div className="tag-row">{p.systems.map((s) => <span key={s} className="chip">{s}</span>)}</div>

            <div className="pc-vols">
              {p.volumes.map((v) => (
                <a key={v.id} href={volumeHref(p.id, v.id)} className="pc-vol" onClick={go(volumeHref(p.id, v.id))}>
                  <span className="pc-roman">{v.roman}</span>
                  <span className="pc-vname">{v.name}</span>
                  <span className="pc-vpages">{v.pages} стр.</span>
                  <span className={`pc-dot ${v.progress >= 100 ? 'ok' : 'warn'}`} aria-hidden="true" />
                  <Icon name="arrow" size={14} />
                </a>
              ))}
            </div>

            <div className="pc-foot">
              <div className="pc-audit">
                <div className="mini-gauge mini-gauge--sm" style={{ '--score': `${p.audit.score * 3.6}deg` }}><span>{p.audit.score}</span></div>
                <div>
                  <small>ИИ-аудит</small>
                  <b>{p.audit.errors === 0 ? 'ошибок нет' : `${p.audit.errors} ошибок`}</b>
                  {p.open > 0 && <em><Lamp tone="warn" size={6} /> {p.open} открыто</em>}
                </div>
              </div>
              <button type="button" className="round-link" aria-label={`Открыть объект ${p.short}`} onClick={() => { setSelectedPid(p.id); navigate(`/projects/${p.id}`); }}><Icon name="arrow" size={17} /></button>
            </div>
            <div className="pc-change"><span>последнее изменение</span>{p.headline}</div>
          </article>
        ))}
      </div>

      {list.length === 0 && (
        <div className="empty">
          <Icon name="search" size={26} />
          <h3>Ничего не найдено</h3>
          <p>Попробуйте изменить строку поиска или фильтр.</p>
          <button type="button" className="btn btn-ghost" onClick={() => { setFilter('all'); setQuery(''); }}>Сбросить</button>
        </div>
      )}
    </div>
  );
}
