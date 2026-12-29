import React, { useEffect, useState } from 'react';
import { useAtlas } from '../context.js';
import { api } from '../api.js';
import { Icon, GoldButton, Lamp } from '../icons.jsx';
import { volumeHref } from '../volumeLinks.js';

const NEXT = { acts: 'schemes', schemes: 'certificates', certificates: 'acts' };
const TITLES = { acts: 'Акты и ведомости', schemes: 'Исполнительные схемы', certificates: 'Сертификаты и паспорта' };
const LEADS = {
  acts: 'Освидетельствование скрытых работ, входной контроль, протоколы измерений, ведомости и журналы. Каждый документ — самостоятельный лист или скреплённый комплект.',
  schemes: 'Актуальные листы проектов с исполнительными штампами и сквозной нумерацией. Реестр Т2 ведёт от общих данных к каждой схеме.',
  certificates: 'Документы о качестве по ведомости: сертификаты, декларации, отказные письма и честно помеченные открытые позиции. Реестр Т3 — единая точка входа.',
};
const HL_ICON = { acts: 'file', schemes: 'grid', certificates: 'shield' };
const LAMP_LABEL = ['структура', 'реестр', 'нумерация', 'сертификаты'];

export default function Volume() {
  const a = useAtlas();
  const { route, projects, navigate, openAssemble } = a;
  const p = projects.find((x) => x.id === route.pid);
  const v = p?.volumes.find((x) => x.id === route.vid);
  const [phase, setPhase] = useState('idle');
  const [built, setBuilt] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => { setPhase('idle'); setBuilt(null); setError(''); }, [route.pid, route.vid]);

  if (!p || !v) {
    return <div className="page"><div className="empty"><h2>Том не найден</h2><p>Возможно, он вне текущего контура.</p><button type="button" className="btn btn-ghost" onClick={() => navigate('/projects')}>К объектам</button></div></div>;
  }
  const nextVol = p.volumes.find((x) => x.id === NEXT[v.id]);
  const go = (to) => (e) => { if (e) e.preventDefault(); navigate(to); };

  async function build() {
    setPhase('working'); setError('');
    await new Promise((r) => setTimeout(r, 650));
    try {
      const r = await api(`/api/projects/${p.id}/volumes/${v.id}/build`, { method: 'POST' });
      setBuilt(r); setPhase('done');
    } catch (e) { setError(e.message); setPhase('error'); }
  }

  return (
    <div className="page volume-page">
      <nav className="crumbs" aria-label="Хлебные крошки">
        <a href="/projects" onClick={go('/projects')}>Объекты</a><span>/</span>
        <a href={`/projects/${p.id}`} onClick={go(`/projects/${p.id}`)}>{p.short}</a><span>/</span><span>Том {v.roman}</span>
      </nav>

      <header className={`volume-hero volume-hero--${v.id}`}>
        <div className="volume-copy">
          <span className="kicker">ТОМ {v.roman} · {p.code} · {v.name}</span>
          <div className="volume-title-row">
            <h1 className="page-title">{TITLES[v.id]}<em>.</em></h1>
          </div>
          <p className="lead">{LEADS[v.id]}</p>
          <div className="tag-row">
            <span className="chip">Том {v.roman}</span>
            <span className="chip">{v.pages} страниц</span>
            {p.systems.map((s) => <span className="chip" key={s}>{s}</span>)}
          </div>
          <div className="volume-actions">
            {phase === 'done' && built
              ? <GoldButton as="a" href={built.download} download icon="download" iconSize={17}>Том собран · скачать</GoldButton>
              : <GoldButton onClick={build} disabled={phase === 'working'} icon="sparkle" iconSize={16}>{phase === 'working' ? 'Собираем том…' : 'Собрать том отдельно'}</GoldButton>}
            <a className="btn btn-ghost" href={`/api/projects/${p.id}/volumes/${v.id}/download`} download><Icon name="download" size={16} /> Скачать PDF</a>
          </div>
          {v.id === 'acts' && <a className="text-link tom1-link" href="/tom1" onClick={go('/tom1')}><Icon name="sparkle" size={15} /> Открыть вариант AI-сборки</a>}
          {v.id === 'schemes' && <a className="text-link tom1-link" href="/tom2" onClick={go('/tom2')}><Icon name="sparkle" size={15} /> Открыть вариант AI-сборки</a>}
          {v.id === 'certificates' && <a className="text-link tom1-link" href="/tom3" onClick={go('/tom3')}><Icon name="sparkle" size={15} /> Открыть вариант AI-сборки</a>}
          {phase === 'done' && built && <div className="inline-note inline-note--ok"><Lamp tone="ok" size={9} /><span>{built.message}</span><a href={built.download} download>скачать <Icon name="arrow" size={13} /></a></div>}
          {phase === 'error' && <div className="inline-note inline-note--err"><Lamp tone="warn" size={9} /><span>{error}</span></div>}
        </div>

        <div className="artifact-wrap">
          <div className={`artifact-card artifact-card--${v.id}`}>
            <div className="ac-top"><span>AI-ИД</span><span>{p.code}</span></div>
            <div className="ac-mid"><small>ТОМ {v.roman}</small><b>{v.name}</b><i /><span>{p.short}</span></div>
            <div className="ac-bottom"><span>{v.pages} стр.</span><span>2026</span></div>
          </div>
          <div className="artifact-note"><Lamp tone="ok" size={8} /> независимый PDF · {v.pages} страниц</div>
        </div>
      </header>

      <div className="volume-body">
        <section className="panel">
          <div className="panel-head">
            <span className="kicker">что внутри</span>
            <span className="chip"><Lamp tone={v.lamps.includes('warn') ? 'warn' : 'ok'} size={7} />{v.progress >= 100 ? 'проверено' : `${v.progress}% готовности`}</span>
          </div>
          <div className="hl-list">
            {v.highlights.map((h, i) => (
              <div className="hl-item" key={i}>
                <span className="hl-icon"><Icon name={HL_ICON[v.id]} size={19} /></span>
                <span>{h}</span>
              </div>
            ))}
          </div>
          <div className="lamps-row">
            {v.lamps.map((l, i) => <span key={i}><Lamp tone={l} size={11} /><small>{LAMP_LABEL[i]}</small></span>)}
          </div>
        </section>

        <aside className="panel">
          <div className="panel-head">
            <span className="kicker">паспорт тома</span>
            <Icon name="compass" size={17} />
          </div>
          <div className="passport">
            {v.metrics.map(([k, val]) => <div key={k}><small>{k}</small><b>{val}</b></div>)}
            <div><small>Объект</small><b>{p.short}</b></div>
            <div><small>Шифр</small><b>{p.code}</b></div>
          </div>
          <p className="passport-foot">Том собирается независимо и может быть передан отдельным файлом. Сводная ИД — отдельная операция.</p>
        </aside>
      </div>

      <div className="volume-next">
        <button type="button" className="text-link" onClick={() => navigate(`/projects/${p.id}`)}><Icon name="arrow" size={15} style={{ transform: 'rotate(180deg)' }} /> Назад к объекту</button>
        <div className="next-pair">
          <button type="button" className="text-link" onClick={() => openAssemble(p.id)}><Icon name="layers" size={16} /> Свести выбранные тома в сводную</button>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => navigate(volumeHref(p.id, nextVol.id))}>Следующий том · {nextVol.name} <Icon name="arrow" size={15} /></button>
        </div>
      </div>
    </div>
  );
}
