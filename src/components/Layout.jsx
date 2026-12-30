import React, { useEffect, useState } from 'react';
import { useAtlas } from '../context.js';
import { Icon, Sparkle, GoldButton, Lamp } from '../icons.jsx';
import { BrandMark } from '../Brand.jsx';

const NAV = [
  ['/', 'Пульт', 'home'],
  ['/projects', 'Объекты', 'projects'],
  ['/services', 'Услуги и стоимость', 'services'],
  ['/audit', 'ИИ-аудит', 'audit'],
  ['/library', 'Методика', 'library'],
  ['/archive', 'Архив', 'archive'],
];

function isActiveNav(route, key) {
  if (key === 'projects') return ['projects', 'project', 'volume'].includes(route.name);
  return route.name === key;
}

export function Header() {
  const a = useAtlas();
  const { route, navigate, activeProject, projects, selectedPid, setSelectedPid, openAssemble, assembling } = a;
  const [menu, setMenu] = useState(false);
  const home = route.name === 'home';
  useEffect(() => { setMenu(false); }, [route.key]);
  useEffect(() => {
    if (!menu) return undefined;
    const onKey = (e) => { if (e.key === 'Escape') setMenu(false); };
    window.addEventListener('keydown', onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { window.removeEventListener('keydown', onKey); document.body.style.overflow = prev; };
  }, [menu]);
  const go = (to) => (e) => { e.preventDefault(); setMenu(false); navigate(to); };
  const pid = activeProject?.id || selectedPid;

  return (
    <>
      <header className={`site-header ${home ? 'site-header--home' : ''}`}>
        <div className="header-inner">
          <div className="header-left">
            <button type="button" className="menu-btn" aria-label="Открыть меню" aria-expanded={menu} onClick={() => setMenu(true)}>
              <Icon name="menu" size={home ? 24 : 22} />
            </button>
            <a className="brand" href="/" onClick={go('/')} aria-label="AI-ИД — на главную">
              <BrandMark className="brand-name" />
              <span className="brand-sub">исполнительная документация</span>
            </a>
          </div>

          <a className="audit-pill" href="/audit" onClick={go('/audit')}>
            <span className="audit-dot" aria-hidden="true" />
            <span>AI-АУДИТ: РД / СНИП / СП</span>
          </a>

          <div className="header-right">
            <GoldButton className="header-cta" icon="file" iconSize={home ? 17 : 16} onClick={() => openAssemble(pid)} disabled={assembling || !activeProject}>
              {assembling ? 'Сборка…' : 'Собрать сводную ИД'}
            </GoldButton>
            <span className="header-divider" aria-hidden="true" />
            <button type="button" className="icon-btn" aria-label="Методика и нормы" title="Методика и нормы" onClick={() => navigate('/library')}>
              <Icon name="help" size={21} />
            </button>
            <button type="button" className="icon-btn" aria-label="Архив сборок" title="Архив сборок" onClick={() => navigate('/archive')}>
              <Icon name="bell" size={21} />
            </button>
            <button type="button" className="icon-btn icon-btn--profile" aria-label="Объекты" title="Объекты" onClick={() => navigate('/projects')}>
              <Icon name="user" size={21} />
            </button>
          </div>
        </div>
      </header>

      {menu && (
        <div className="drawer-layer">
          <button type="button" className="drawer-scrim" aria-label="Закрыть меню" onClick={() => setMenu(false)} />
          <aside className="drawer" role="dialog" aria-modal="true" aria-label="Меню сайта">
            <div className="drawer-head">
              <div>
                <BrandMark className="drawer-brand" />
                <span className="drawer-sub">исполнительная документация</span>
              </div>
              <button type="button" className="icon-btn drawer-close" onClick={() => setMenu(false)} aria-label="Закрыть меню">
                <Icon name="close" size={20} />
              </button>
            </div>

            <div>
              <span className="drawer-eyebrow">Навигация</span>
              <nav className="drawer-nav">
                {NAV.map(([to, label, key], i) => (
                  <a key={key} href={to} className={`${isActiveNav(route, key) ? 'is-active' : ''}${key === 'services' ? ' nav-blink' : ''}`} onClick={go(to)}>
                    <span>{String(i + 1).padStart(2, '0')}</span>
                    <b>{label}</b>
                    <Icon name="arrow" size={17} />
                  </a>
                ))}
              </nav>
            </div>

            <div>
              <span className="drawer-eyebrow">Объект в контуре</span>
              <div className="drawer-projects">
                {projects.map((p) => (
                  <button type="button" key={p.id} className={p.id === selectedPid ? 'is-active' : ''} onClick={() => setSelectedPid(p.id)}>
                    <span className="dp-index">{p.index}</span>
                    <span className="dp-copy"><b>{p.short}</b><small>{p.code} · {p.checkedPages} стр.</small></span>
                    <Lamp tone={p.open ? 'warn' : 'ok'} size={8} />
                  </button>
                ))}
              </div>
            </div>

            <div className="drawer-cta">
              <GoldButton icon="file" onClick={() => { setMenu(false); openAssemble(pid); }} disabled={assembling || !activeProject}>{assembling ? 'Сборка…' : 'Собрать сводную ИД'}</GoldButton>
            </div>
            <div className="drawer-foot"><Lamp tone="ok" size={8} /> Онлайн-контур AI-ИД · документы обрабатываются на сервере</div>
          </aside>
        </div>
      )}
    </>
  );
}

export function Footer() {
  const { navigate } = useAtlas();
  const go = (to) => (e) => { e.preventDefault(); navigate(to); };
  return (
    <footer className="site-footer">
      <div className="footer-inner">
        <div className="footer-brand">
          <BrandMark className="footer-name" />
          <p>Исполнительная документация как точная система.</p>
          <span className="footer-status"><Lamp tone="ok" size={7} /> <a href="https://ai999id.ru/" target="_blank" rel="noopener noreferrer">Онлайн-контур · ai999id.ru</a></span>
        </div>
        <div className="footer-col">
          <span className="footer-col-title">Пульт</span>
          <a href="/" onClick={go('/')}>Командный центр</a>
          <a href="/services" onClick={go('/services')} className="footer-blink">Услуги и стоимость</a>
          <a href="/projects" onClick={go('/projects')}>Объекты</a>
          <a href="/audit" onClick={go('/audit')}>ИИ-аудит</a>
        </div>
        <div className="footer-col">
          <span className="footer-col-title">Знание</span>
          <a href="/library" onClick={go('/library')}>Методика и нормы</a>
          <a href="/archive" onClick={go('/archive')}>Архив сборок</a>
        </div>
        <div className="footer-col">
          <span className="footer-col-title">Контур</span>
          <span>Документы не передаются третьим лицам</span>
          <span>PDF собираются на сервере AI-ИД</span>
          <span>Демо-пример · школа 2026</span>
          <a href="mailto:yvwvy@ya.ru">yvwvy@ya.ru</a>
        </div>
      </div>
      <div className="footer-bottom">
        <span>© 2026 AI-ИД · Все права защищены</span>
        <a className="dev-badge dev-badge--creator" href="https://greendew.ru/" target="_blank" rel="noopener noreferrer"
          aria-label="Сайт создаёт GREENDEW — greendew.ru (откроется в новой вкладке)">
          <span>САЙТ СОЗДАЁТ:</span>
          <b>GREENDEW</b>
          <Icon name="arrowUp" size={12} />
        </a>
        <span>Собрать систему, а не набор файлов</span>
      </div>
    </footer>
  );
}

export function AssembleOverlay() {
  const { assemble, closeAssemble, navigate, runAssemble, toggleVolume, assembling } = useAtlas();
  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') closeAssemble(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [closeAssemble]);
  if (!assemble) return null;
  const { status, project, build, error, selected = [] } = assemble;
  const close = (e) => { if (!e || e.target === e.currentTarget) closeAssemble(); };
  const totalSelectedPages = project?.volumes?.filter((v) => selected.includes(v.id)).reduce((n, v) => n + v.pages, 0) || 0;

  return (
    <div className="ov" role="dialog" aria-modal="true" aria-label="Сборка сводной ИД" onMouseDown={close}>
      <div className={`ov-dialog ov-dialog--${status}`}>
        {status === 'select' && (
          <div className="ov-body asm-select">
            <div className="ov-top">
              <span className="kicker">Сведение независимых томов</span>
              <button type="button" className="icon-btn ov-close" onClick={closeAssemble} aria-label="Закрыть"><Icon name="close" size={19} /></button>
            </div>
            <h2 className="ov-title">Какие тома свести <em>в сводную?</em></h2>
            <p className="ov-lead">{project?.short} · выберите один, два или все три тома. Каждый из них остаётся самостоятельным PDF; сводная собирается из выбранных частей в порядке 1 → 2 → 3.</p>
            <div className="asm-picks" role="group" aria-label="Тома для сводной">
              {project?.volumes?.map((v) => {
                const on = selected.includes(v.id);
                return (
                  <label key={v.id} className={`asm-pick ${on ? 'is-on' : ''}`}>
                    <input type="checkbox" checked={on} onChange={() => toggleVolume(v.id)} />
                    <span className="asm-check" aria-hidden="true"><Icon name="check" size={13} /></span>
                    <span className="asm-num">{v.roman}</span>
                    <span className="asm-copy"><b>{v.name}</b><small>{v.pages} стр. · {v.progress}% готово</small></span>
                    <Lamp tone={on ? 'ok' : 'warn'} size={8} />
                  </label>
                );
              })}
            </div>
            <div className="asm-total"><span>В сводной будет</span><b>{totalSelectedPages} <i>стр.</i></b></div>
            <div className="ov-actions">
              <GoldButton onClick={runAssemble} disabled={assembling || selected.length === 0} icon="sparkle" iconSize={16}>{assembling ? 'Собираем…' : 'Собрать сводную'}</GoldButton>
              <button type="button" className="btn btn-ghost" onClick={closeAssemble}>Отмена</button>
            </div>
            <p className="ov-note">Порядок фиксирован: том 1 → том 2 → том 3. Можно собрать сводную даже из одного тома.</p>
          </div>
        )}

        {status === 'working' && (
          <div className="ov-body asm-working">
            <div className="orbit"><span className="orbit-core"><Sparkle size={24} /></span><i /><i /><i /></div>
            <span className="kicker">Сведение независимых томов</span>
            <h2 className="ov-title">Собираем сводную <em>ИД</em></h2>
            <p className="ov-lead">{project?.short} · {project?.volumes?.filter((v) => selected.includes(v.id)).map((v) => v.name).join(' + ')}</p>
            <div className="asm-progress"><span /><small>Проверяем структуру, сшиваем страницы, сохраняем Python-ядром</small></div>
            <div className="asm-steps">
              {project?.volumes?.filter((v) => selected.includes(v.id)).map((v) => <span key={v.id}><Lamp tone="ok" size={8} /> {v.name} · {v.pages} стр.</span>)}
            </div>
          </div>
        )}

        {status === 'done' && build && (
          <div className="ov-body asm-done">
            <div className="ov-top">
              <span className="kicker"><Lamp tone="ok" size={8} /> Сводная собрана и проверена</span>
              <button type="button" className="icon-btn ov-close" onClick={closeAssemble} aria-label="Закрыть"><Icon name="close" size={19} /></button>
            </div>
            <h2 className="ov-title">Один точный <em>свод.</em></h2>
            <p className="ov-lead">{build.projectShort} · {build.volumesLabels.join(' + ')}. Документы сшиты в один PDF независимым ядром.</p>
            <div className="asm-grid">
              <div><small>Страниц</small><b>{build.pages}</b></div>
              <div><small>Размер</small><b>{build.sizeMB} <i>МБ</i></b></div>
              <div><small>Время</small><b>{build.durationSec} <i>сек</i></b></div>
              <div><small>Томов</small><b>{build.volumes.length}</b></div>
            </div>
            <div className="asm-hash"><span>SHA-256</span><code>{build.sha256.slice(0, 16)}…{build.sha256.slice(-8)}</code></div>
            <div className="ov-actions">
              <GoldButton as="a" href={build.url} download icon="download" iconSize={16}>Скачать сводную PDF</GoldButton>
              <button type="button" className="btn btn-ghost" onClick={() => { closeAssemble(); navigate('/archive'); }}>Открыть архив <Icon name="arrow" size={15} /></button>
            </div>
            <p className="ov-note">Сборка сохранена в локальном архиве · {build.createdAt}</p>
          </div>
        )}

        {status === 'error' && (
          <div className="ov-body asm-error">
            <div className="ov-top">
              <span className="kicker">Сборка не выполнена</span>
              <button type="button" className="icon-btn ov-close" onClick={closeAssemble} aria-label="Закрыть"><Icon name="close" size={19} /></button>
            </div>
            <h2 className="ov-title">Не удалось сверить <em>тома.</em></h2>
            <p className="ov-lead">{error}</p>
            <div className="ov-actions">
              <button type="button" className="btn btn-ghost" onClick={closeAssemble}>Вернуться на пульт <Icon name="arrow" size={15} /></button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
