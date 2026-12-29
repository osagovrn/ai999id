import React, { useEffect, useState } from 'react';
import { useAtlas } from '../context.js';
import { api } from '../api.js';
import { Icon, GoldButton, Lamp } from '../icons.jsx';

const STATE_LABEL = { pass: 'норма', attention: 'открыто', warn: 'к сведению' };

export default function Audit() {
  const { activeProject: p, projects, selectedPid, setSelectedPid, navigate } = useAtlas();
  const [audit, setAudit] = useState(null);
  const [phase, setPhase] = useState('idle');
  useEffect(() => { setAudit(p?.audit || null); setPhase('idle'); }, [p]);
  if (!p) return null;
  const a = audit || p.audit;
  const passed = a.checks.filter((x) => x.state === 'pass').length;
  const go = (to) => (e) => { if (e) e.preventDefault(); navigate(to); };

  async function rerun() {
    setPhase('working');
    await new Promise((r) => setTimeout(r, 1500));
    try { const r = await api(`/api/projects/${p.id}/audit/run`, { method: 'POST' }); setAudit(r.audit); setPhase('done'); }
    catch (e) { setPhase('error'); }
  }

  return (
    <div className="page audit-page">
      <nav className="crumbs" aria-label="Хлебные крошки"><a href="/" onClick={go('/')}>AI-ИД</a><span>/</span><span>ИИ-аудит</span></nav>
      <header className="audit-head">
        <div>
          <span className="kicker">ии-аудит исполнительной документации</span>
          <h1 className="page-title">Не «на глаз», <em>а по связям.</em></h1>
          <p className="lead">Ядро сверяет содержание с фактическими страницами PDF: структуру томов, нумерацию, дроби, реестры, сертификаты и подписанные поля. Каждый вывод — с основанием.</p>
        </div>
        <div className="audit-tabs">
          <span className="micro">Объект проверки</span>
          <div>
            {projects.map((x) => (
              <button type="button" key={x.id} className={x.id === selectedPid ? 'is-active' : ''} onClick={() => setSelectedPid(x.id)}>
                <span>{x.index}</span>{x.short}<Lamp tone={x.open ? 'warn' : 'ok'} size={6} />
              </button>
            ))}
          </div>
        </div>
      </header>

      <div className="audit-grid">
        <aside className="panel audit-score">
          <div className="gauge" style={{ '--score': `${a.score * 3.6}deg` }}><div><b>{a.score}</b><small>индекс доверия</small></div></div>
          <span className="kicker">паспорт проверки</span>
          <h2>{p.title}</h2>
          <p>{a.summary}</p>
          <div className="audit-stats">
            <div><span><i className="dot dot--ok" />пройдено</span><b>{passed}</b></div>
            <div><span><i className="dot dot--warn" />открыто</span><b>{p.open}</b></div>
            <div><span><i className="dot dot--ok" />ошибок</span><b>{p.audit.errors}</b></div>
          </div>
          <div className="audit-actions">
            <GoldButton onClick={rerun} disabled={phase === 'working'} icon={phase === 'done' ? 'check' : 'refresh'} iconSize={16}>
              {phase === 'working' ? 'Сканируем связи…' : phase === 'done' ? 'Аудит завершён' : 'Запустить аудит заново'}
            </GoldButton>
          <small>{phase === 'working' ? `Проверяем ${p.checkedPages} стр. и все реестры…` : `${a.generatedAt} · контур AI-ИД`}</small>
          </div>
          <div className="audit-lamps">
            <div><Lamp tone="ok" size={10} /><span><b>Структура</b><small>тома и титулы</small></span></div>
            <div><Lamp tone="ok" size={10} /><span><b>Страницы</b><small>содержание ↔ номера</small></span></div>
            <div><Lamp tone="ok" size={10} /><span><b>Сертификаты</b><small>реестр ↔ свод</small></span></div>
            <div><Lamp tone={p.open ? 'warn' : 'ok'} size={10} /><span><b>Открытые</b><small>{p.open ? `${p.open} требует внимания` : 'все закрыты'}</small></span></div>
          </div>
        </aside>

        <section className="panel audit-checks">
          <div className="panel-head">
            <div><span className="kicker">протокол проверки</span><h2>Журнал нормативного аудита</h2></div>
            <span className="chip"><Lamp tone={p.open ? 'warn' : 'ok'} size={6} />{p.audit.errors === 0 ? 'ошибок нет' : `${p.audit.errors} ошибок`} · {a.checks.length} проверок</span>
          </div>
          <div className="checks">
            {a.checks.map((c, i) => (
              <article className={`check check--${c.state}`} key={i}>
                <span className="check-i">{String(i + 1).padStart(2, '0')}</span>
                <span className="check-icon"><Icon name={c.state === 'pass' ? 'checkCircle' : c.state === 'attention' ? 'alert' : 'info'} size={20} /></span>
                <div className="check-copy"><h3>{c.label}</h3><p>{c.note}</p></div>
                <div className="check-result"><b>{c.result}</b><small><Lamp tone={c.state === 'pass' ? 'ok' : 'warn'} size={6} />{STATE_LABEL[c.state] || c.state}</small></div>
              </article>
            ))}
          </div>
        </section>
      </div>

      <section className="section-block audit-how">
        <div className="section-head">
          <div><span className="kicker">как это устроено</span><h2>Три контура, которые <em>не дают ошибиться.</em></h2></div>
        </div>
        <div className="feature-grid feature-grid--audit">
          <article className="feature-card"><span className="f-num">01</span><h3>Детерминированное ядро</h3><p>Проверяет факты: суммы страниц, номера, реестры, разрывы и дубли. Результат воспроизводим и не зависит от настроения модели.</p></article>
          <article className="feature-card"><span className="f-num">02</span><h3>Семантический слой</h3><p>Сопоставляет наименования позиций, сертификатов и актов, отдельно помечает аналоги и отсутствующие документы.</p></article>
          <article className="feature-card"><span className="f-num">03</span><h3>Человеческое решение</h3><p>ИИ не скрывает пробелы: если сертификат не приложен, позиция остаётся открытой с пометкой и вопросом поставщику.</p></article>
        </div>
        <p className="proto-note"><Lamp tone="warn" size={8} /> Прототип: протокол подготовлен по фактическим PDF; кнопка «Запустить аудит заново» обновляет его отметку времени и журнал запусков. Полноценный семантический LLM-слой ещё не подключён.</p>
      </section>
    </div>
  );
}
