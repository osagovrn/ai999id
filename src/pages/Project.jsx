import React from 'react';
import { useAtlas } from '../context.js';
import { Icon, GoldButton, Lamp } from '../icons.jsx';
import { volumeHref } from '../volumeLinks.js';

export default function Project() {
  const { projects, route, navigate, openAssemble, assembling } = useAtlas();
  const p = projects.find((x) => x.id === route.pid);
  if (!p) {
    return (
      <div className="page"><div className="empty"><h2>Объект не найден</h2><p>Возможно, он вне текущего контура.</p><button type="button" className="btn btn-ghost" onClick={() => navigate('/projects')}>К объектам</button></div></div>
    );
  }
  const go = (to) => (e) => { if (e) e.preventDefault(); navigate(to); };

  return (
    <div className="page project-page">
      <nav className="crumbs" aria-label="Хлебные крошки"><a href="/projects" onClick={go('/projects')}>Объекты</a><span>/</span><span>{p.short}</span></nav>

      <header className="object-hero">
        <div className="object-hero-copy">
          <span className="kicker">{p.code} · {p.subtitle}</span>
          <div className="title-index">
            <span className="big-index">{p.index}</span>
            <h1 className="page-title">{p.title}</h1>
          </div>
          <p className="lead">{p.description}</p>
          <div className="tag-row">{p.systems.map((s) => <span key={s} className="chip">{s}</span>)}</div>
          <div className="object-hero-actions">
            <GoldButton onClick={() => openAssemble(p.id)} disabled={assembling} icon="file" iconSize={17}>Собрать сводную ИД</GoldButton>
            <a className="btn btn-ghost" href={`/api/projects/${p.id}/download`} download><Icon name="download" size={16} /> Готовый комплект</a>
          </div>
        </div>

        <div className="object-hero-visual">
          <img src="/assets/city-detail.webp" alt="" />
          <div className="ohv-shade" />
          <div className="ohv-top">
            <span className={`chip ${p.status === 'attention' ? 'chip--warn' : 'chip--ok'}`}><Lamp tone={p.open ? 'warn' : 'ok'} size={7} />{p.statusLabel}</span>
            <div className="ohv-score"><b>{p.audit.score}</b><span>индекс<br />доверия</span></div>
          </div>
          <div className="ohv-bottom">
            <div><small>Проверено</small><b>{p.checkedPages} стр.</b></div>
            <div><small>Обновлено</small><b>{p.updated}</b></div>
            <div><small>Аудит</small><b>{p.audit.generatedAt}</b></div>
          </div>
        </div>
      </header>

      <div className="meta-strip">
        <div><small>Томов</small><b>{p.volumes.length}</b><span>независимых PDF</span></div>
        <div><small>Страниц в сводной</small><b>{p.checkedPages}</b><span>под аудитом</span></div>
        <div><small>Открытых позиций</small><b>{p.open}</b><span>{p.open ? 'требует внимания' : 'все закрыты'}</span></div>
        <div><small>Критических ошибок</small><b>{p.audit.errors}</b><span>по протоколу</span></div>
      </div>

      <section className="section-block">
        <div className="section-head">
          <div><span className="kicker">состав комплекта</span><h2>Три тома — <em>три степени свободы.</em></h2></div>
          <p>Каждый том можно открыть, проверить и скачать отдельно. Сводная ИД — производная: она собирается из выбранных томов и не блокирует работу над каждым из них.</p>
        </div>
        <div className="volume-grid">
          {p.volumes.map((v) => (
            <article className={`volume-tile volume-tile--${v.id}`} key={v.id}>
              <div className="vt-top">
                <span className="vt-roman">{v.roman}</span>
                <span className="chip"><Lamp tone={v.progress >= 100 ? 'ok' : 'warn'} size={7} /> {v.progress >= 100 ? 'готов' : `${v.progress}% готовности`}</span>
              </div>
              <span className="vt-label">ТОМ {v.roman}</span>
              <h3>{v.name}</h3>
              <p>{v.summary}</p>
              <div className="vt-metrics">
                {v.metrics.slice(0, 2).map(([k, val]) => <div key={k}><small>{k}</small><b>{val}</b></div>)}
                <div><small>Готовность</small><b>{v.progress}%</b></div>
              </div>
              <div className="vt-actions">
                <a href={volumeHref(p.id, v.id)} onClick={go(volumeHref(p.id, v.id))}>Открыть том <Icon name="arrow" size={15} /></a>
                <a className="vt-dl" href={`/api/projects/${p.id}/volumes/${v.id}/download`} download aria-label={`Скачать ${v.name}`} title={`Скачать ${v.name}`}><Icon name="download" size={17} /></a>
              </div>
            </article>
          ))}
        </div>
      </section>

      <div className="project-lower">
        <section className="panel">
          <div className="panel-head">
            <span className="kicker">история изменений</span>
            <span className="chip">{p.activity.length} записи</span>
          </div>
          <div className="activity">
            {p.activity.map((a, i) => (
              <div className="activity-item" key={i}>
                <span className="activity-date">{a.date}</span>
                <span className="activity-dot" aria-hidden="true" />
                <div><b>{a.title}</b><p>{a.text}</p></div>
              </div>
            ))}
          </div>
        </section>

        <section className="panel">
          <div className="panel-head">
            <span className="kicker">последний аудит</span>
            <span className="chip"><Lamp tone={p.open ? 'warn' : 'ok'} size={7} /> {p.open ? 'есть примечание' : 'проверено'}</span>
          </div>
          <div className="audit-brief">
            <div className="gauge gauge--sm" style={{ '--score': `${p.audit.score * 3.6}deg` }}><div><b>{p.audit.score}</b><small>доверие</small></div></div>
            <div>
              <h3>{p.audit.errors === 0 ? 'Критических ошибок нет' : `${p.audit.errors} критических ошибок`}</h3>
              <p>{p.audit.summary}</p>
              <button type="button" className="text-link" onClick={() => navigate('/audit')}>Полный протокол аудита <Icon name="arrow" size={15} /></button>
            </div>
          </div>
          <div className="audit-tags">
            {p.audit.checks.slice(0, 4).map((c, i) => <span key={i}><Lamp tone={c.state === 'pass' ? 'ok' : 'warn'} size={6} /> {c.label}</span>)}
          </div>
        </section>
      </div>
    </div>
  );
}
