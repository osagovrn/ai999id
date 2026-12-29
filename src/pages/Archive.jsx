import React, { useEffect, useState } from 'react';
import { useAtlas } from '../context.js';
import { api } from '../api.js';
import { Icon, Sparkle, Lamp } from '../icons.jsx';

export default function Archive() {
  const { navigate, projects, archiveTick } = useAtlas();
  const [data, setData] = useState({ builds: [], seed: [] });
  const [error, setError] = useState('');
  useEffect(() => { api('/api/archive').then(setData).catch((e) => setError(e.message)); }, [archiveTick]);
  const builds = data.builds || [];
  const seed = data.seed || [];
  const combined = [...builds, ...seed];
  const go = (to) => (e) => { if (e) e.preventDefault(); navigate(to); };

  return (
    <div className="page archive-page">
      <nav className="crumbs" aria-label="Хлебные крошки"><a href="/" onClick={go('/')}>AI-ИД</a><span>/</span><span>Архив</span></nav>
      <header className="page-head">
        <div className="head-row">
          <div>
            <span className="kicker">архив сборок</span>
            <h1 className="page-title">Собранное <em>не теряется.</em></h1>
            <p className="lead">Здесь остаются базовые комплекты и каждая сводная, собранная из независимых томов в этом контуре. Отдельный том скачивается со своей страницы тома.</p>
          </div>
          <div className="summary-strip summary-strip--archive">
            <div><b>{builds.length}</b><span>{builds.length === 1 ? 'новая сборка' : 'новых сборок'}</span></div>
            <div><b>{projects.length}</b><span>{projects.length === 1 ? 'объект' : 'объекта'}</span></div>
          </div>
        </div>
      </header>

      <div className="archive-wrap">
        <div className="archive-head"><span>дата</span><span>объект / состав</span><span>формат</span><span>страниц</span><span>файл</span></div>
        {combined.map((b, i) => {
          const pid = b.projectId || 'school';
          const isSeed = !!b.seed;
          const proj = projects.find((p) => p.id === pid);
          const labels = isSeed ? (proj?.volumes.map((v) => v.name) || []) : (b.volumesLabels || []);
          const dateParts = (b.createdAt || '').split(' · ');
          const kind = b.kind === 'full' || !b.kind ? 'ТОМ 1–3' : (b.kind === 'single' ? 'один том' : 'часть');
          return (
            <article className="ar-row" key={b.id || i}>
              <div className="ar-date"><span>{isSeed ? 'база' : dateParts[0]}</span><small>{isSeed ? 'готовый комплект' : (dateParts[1] || 'сводная ИД')}</small></div>
              <div className="ar-title">
                <span className={`ar-mark ${isSeed ? 'ar-mark--seed' : ''}`}>{isSeed ? <Sparkle size={14} /> : <Icon name="download" size={14} />}</span>
                <div><b>{b.projectShort || proj?.short}</b><small>{labels.join(' · ')}</small></div>
              </div>
              <div className="ar-kind">{kind}</div>
              <div className="ar-pages"><b>{b.pages}</b><small>стр.</small></div>
              <div className="ar-action">
                <span className="ar-lamp"><Lamp tone="ok" size={7} />{isSeed ? 'готов' : 'собран'}</span>
                <a href={b.url || `/api/projects/${pid}/download`} download><Icon name="download" size={16} /><span>PDF</span></a>
              </div>
            </article>
          );
        })}
        {error && <div className="empty"><h3>Архив недоступен</h3><p>{error}</p></div>}
      </div>

      <div className="archive-note"><Sparkle size={15} /><span>Новые сборки создаются из ваших PDF на сервере AI-ИД. Файлы не отправляются во внешние сервисы; последние 12 сборок хранятся в <code>runtime/builds</code>.</span></div>
    </div>
  );
}
