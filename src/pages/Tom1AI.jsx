import React, { useEffect, useRef, useState } from 'react';
import { useAtlas } from '../context.js';
import { useMedia } from '../useMedia.js';
import { GoldButton, Icon, Lamp } from '../icons.jsx';
import { api } from '../api.js';

const ACCEPT = '.pdf,.docx,.xlsx,.csv,.txt,.md,.jpg,.jpeg,.png,.bmp,.tif,.tiff,.webp';
const EXTENSIONS = ACCEPT.split(',').map((x) => x.slice(1));
const FORMAT_HINT = 'PDF · DOCX · XLSX · CSV · JPG/PNG · OCR';
const STEPS = ['Читаем образец', 'Сверяем реквизиты', 'Собираем акты', 'Делаем ведомость', 'Проверяем'];
const OUTPUTS = [
  { id: 'acts', icon: 'file', title: 'Акты по образцу', note: 'Скрытые работы · входной контроль · ПНР · приёмка', need: 'sample' },
  { id: 'ved', icon: 'grid', title: 'Ведомость материалов', note: 'Позиции, количества, поставщики', need: 'base' },
  { id: 'protocols', icon: 'compass', title: 'Протоколы измерений', note: 'По системам и ведомости', need: 'base' },
  { id: 'input', icon: 'shield', title: 'Акт входного контроля', note: 'Оборудование и материалы по ведомости', need: 'base' },
];
const MAX_CLIENT = 60 * 1024 * 1024;

// Лампы на фото: координаты в системе сцены 1344×704 (кадр «не горят»),
// задержки дают последовательное зажигание внутри своей дуги.
const LAMPS = [
  { id: 'left-top', x: 460, y: 178, delay: 0 },      // левая дуга: образец акта
  { id: 'left-mid', x: 430, y: 205, delay: 110 },    // левая дуга: образец + основа
  { id: 'left-bot', x: 409, y: 240, delay: 220 },    // левая дуга: основа для ведомости
  { id: 'right', x: 910, y: 205, delay: 0 },         // правая дуга: правки и реквизиты
  { id: 'bottom-l1', x: 508, y: 518, delay: 0 },     // нижняя дуга: образец
  { id: 'bottom-l2', x: 541, y: 530, delay: 90 },    // нижняя дуга: реквизиты
  { id: 'bottom-r1', x: 799, y: 531, delay: 180 },   // нижняя дуга: ведомость
  { id: 'bottom-r2', x: 832, y: 516, delay: 270 },   // нижняя дуга: можно собирать / сборка
];

function transientLamps(armed = {}, ready = {}) {
  // armed — форма «в работе»: наведение/клик по «Перетащите файл…» или фокус
  // в поле зажигают локальные лампы рядом с формой ещё до выбора файла.
  // Заполненная форма уже горит своей половиной сцены — локальные лампы ей
  // больше не нужны (иначе после 01/02 горело бы больше половины).
  const aSample = !!armed.sample && !ready.sample;
  const aNotes = !!armed.notes && !ready.notes;
  const aBase = !!armed.base && !ready.base;
  return {
    'left-top': aSample,
    'left-mid': false,
    'left-bot': aBase,
    right: aNotes,
    'bottom-l1': aSample,
    'bottom-l2': aNotes,
    'bottom-r1': aBase,
    'bottom-r2': false,
  };
}

function sceneState({ files, notes, phase }) {
  const sampleReady = files.sample.length > 0;
  const baseReady = files.base.length > 0;
  const notesReady = notes.trim().length > 0 || files.notes.length > 0;
  const working = phase === 'working';
  const done = phase === 'done';
  const filled = (sampleReady ? 1 : 0) + (notesReady ? 1 : 0) + (baseReady ? 1 : 0);
  // Один заполненный шаг — половина сцены: 01/02 дают верх (3 левые + правая
  // лампа и верх свечения), 03 даёт низ (4 нижние лампы и нижнее свечение).
  // Любые два заполненных шага (и сборка/готовый комплект) — весь рисунок
  // и все 8 ламп.
  const full = working || done || filled >= 2;
  const top = full || sampleReady || notesReady;
  const bottom = full || baseReady;
  return { top, bottom, working, done, filled, full, litCount: (top ? 4 : 0) + (bottom ? 4 : 0) };
}

function extOf(name) {
  return (name.split('.').pop() || '').toLowerCase();
}
function sizeLabel(bytes) {
  if (bytes < 1024) return `${bytes} Б`;
  if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} КБ`;
  return `${(bytes / 1048576).toFixed(1)} МБ`;
}

async function fileToBase64(file) {
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = '';
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

async function packFiles(list) {
  return Promise.all(list.map(async (file) => ({ name: file.name, data: await fileToBase64(file) })));
}

function FileChips({ files, onRemove, compact = false }) {
  if (!files.length) return null;
  const shown = compact ? files.slice(0, 1) : files.slice(0, 2);
  return (
    <div className="tom1-files" aria-label="Загруженные файлы">
      {shown.map((f, i) => (
        <span className="tom1-file" key={`${f.name}-${f.size}-${i}`}>
          <Icon name="file" size={11} />
          <span title={f.name}>{f.name}</span>
          <button type="button" aria-label={`Убрать ${f.name}`} onClick={() => onRemove(i)}>×</button>
        </span>
      ))}
      {files.length > shown.length && <span className="tom1-more">+{files.length - shown.length}</span>}
    </div>
  );
}

function DropZone({ label, hint, kind, files, onAdd, onRemove, compact, onArm, onDisarm }) {
  const inputRef = useRef(null);
  const [drag, setDrag] = useState(false);
  const onChange = (e) => {
    onAdd(kind, e.target.files);
    e.target.value = '';
    onDisarm?.(kind);
  };
  const onDragEnter = () => { setDrag(true); onArm?.(kind); };
  const onDragOver = (e) => { e.preventDefault(); setDrag(true); onArm?.(kind); };
  const onDragLeave = (e) => {
    if (!e.currentTarget.contains(e.relatedTarget)) { setDrag(false); onDisarm?.(kind); }
  };
  const onDrop = (e) => {
    e.preventDefault();
    setDrag(false);
    onDisarm?.(kind);
    onAdd(kind, e.dataTransfer.files);
  };
  return (
    <div className={`tom1-drop ${drag ? 'is-drag' : ''}`} onDragEnter={onDragEnter} onDragOver={onDragOver} onDragLeave={onDragLeave} onDrop={onDrop}>
      <input ref={inputRef} className="sr-only" type="file" multiple accept={ACCEPT} aria-label={label} onChange={onChange} />
      <button type="button" className="tom1-drop-btn" onPointerDown={() => onArm?.(kind)} onFocus={() => onArm?.(kind)}
        onClick={() => { onArm?.(kind); inputRef.current?.click(); }}>
        <span className="tom1-drop-icon"><Icon name="plus" size={compact ? 16 : 14} /></span>
        <span className="tom1-drop-copy">
          <b>Перетащите файл или выберите</b>
          <small>{hint || FORMAT_HINT}</small>
        </span>
      </button>
      <FileChips files={files} onRemove={(i) => onRemove(kind, i)} compact={compact} />
    </div>
  );
}

function CardHead({ no, title, tag }) {
  return (
    <div className="tom1-card-head">
      <span className="tom1-card-no">{no}</span>
      <b>{title}</b>
      {tag && <span className="tom1-card-tag">{tag}</span>}
    </div>
  );
}

function SampleCard({ compact, files, onAdd, onRemove, onArm, onDisarm }) {
  return (
    <article className="tom1-card tom1-card--sample" onMouseEnter={() => onArm?.('sample')} onMouseLeave={() => onDisarm?.('sample')}>
      <CardHead no="01" title="1 ТОМ — АКТЫ" tag="ОБРАЗЕЦ" />
      <p className="tom1-card-lead">Объект и реквизиты из документа или фото — OCR. Структуру актов задаёт демо-шаблон.</p>
      <DropZone label="Загрузить образец акта" hint="DOCX · PDF · TXT · JPG/PNG (OCR)" kind="sample" files={files.sample} onAdd={onAdd} onRemove={onRemove} compact={compact} onArm={onArm} onDisarm={onDisarm} />
      <p className="tom1-card-foot">Скрытые работы · входной контроль · измерения · ПНР · приёмка</p>
    </article>
  );
}

function NotesCard({ compact, files, notes, setNotes, onAdd, onRemove, onArm, onDisarm }) {
  const inputRef = useRef(null);
  const armNotes = () => onArm?.('notes');
  const disarmEmpty = () => { if (!notes.trim() && !files.notes.length) onDisarm?.('notes'); };
  return (
    <article className="tom1-card tom1-card--notes" onMouseEnter={() => onArm?.('notes')} onMouseLeave={() => onDisarm?.('notes')}>
      <CardHead no="02" title="ПРАВКИ И РЕКВИЗИТЫ" tag="ТЕКСТ / ФАЙЛ" />
      <p className="tom1-card-lead">Реквизиты строками «Ключ: значение»: ФИО, должности, компании, даты, номера.</p>
      <label className="tom1-sr-label" htmlFor="tom1-notes">Правки и реквизиты для AI</label>
      <textarea id="tom1-notes" className="tom1-textarea" value={notes} onFocus={armNotes} onPointerDown={armNotes} onBlur={disarmEmpty} onChange={(e) => setNotes(e.target.value)}
        placeholder="Застройщик: ...; Подрядчик: ...; Директор: ...; Главный инженер: ...; Дата: ...; Системы: ..." />
      <div className="tom1-inline-upload">
        <input ref={inputRef} className="sr-only" type="file" multiple accept={ACCEPT} aria-label="Загрузить описание правок" onChange={(e) => { onAdd('notes', e.target.files); e.target.value = ''; onDisarm?.('notes'); }} />
        <button type="button" className="tom1-mini-btn" onPointerDown={armNotes} onFocus={armNotes} onClick={() => { armNotes(); inputRef.current?.click(); }}><Icon name="file" size={13} /> Загрузить описание файлом</button>
        <small>DOCX · PDF · TXT · фото</small>
      </div>
      <FileChips files={files.notes} onRemove={(i) => onRemove('notes', i)} compact={compact} />
    </article>
  );
}

function BaseCard({ compact, files, onAdd, onRemove, onArm, onDisarm }) {
  return (
    <article className="tom1-card tom1-card--base" onMouseEnter={() => onArm?.('base')} onMouseLeave={() => onDisarm?.('base')}>
      <CardHead no="03" title="ОСНОВА ДЛЯ ВЕДОМОСТИ" tag="СМЕТА / СПЕЦИФИКАЦИЯ" />
      <p className="tom1-card-lead">Ведомость, смета, спецификация или проект — таблицу можно загрузить фото.</p>
      <DropZone label="Загрузить ведомость, смету или спецификацию" hint="XLSX · CSV · DOCX · PDF · JPG/PNG (OCR)" kind="base" files={files.base} onAdd={onAdd} onRemove={onRemove} compact={compact} onArm={onArm} onDisarm={onDisarm} />
    </article>
  );
}

function OutputCard({ compact, files }) {
  const has = (need) => (need === 'sample' ? files.sample.length > 0 : files.base.length > 0);
  return (
    <article className="tom1-card tom1-card--out">
      <CardHead no="AI" title="ЧТО БУДЕТ В ТОМЕ" tag="4 ДОКУМЕНТА" />
      <ul className="tom1-outputs">
        {OUTPUTS.map((o) => (
          <li key={o.id} className={has(o.need) ? 'is-ready' : ''}>
            <span className="tom1-out-icon"><Icon name={o.icon} size={14} /></span>
            <span className="tom1-out-copy"><b>{o.title}</b><small>{o.note}</small></span>
            <Lamp tone={has(o.need) ? 'ok' : 'warn'} size={7} />
          </li>
        ))}
      </ul>
    </article>
  );
}

function AiBar({ compact, files, phase, step, canRun, statusText, onRun, result }) {
  const working = phase === 'working';
  const tone = phase === 'error' ? 'warn' : phase === 'done' ? 'ok' : canRun ? 'ok' : 'warn';
  return (
    <div className={`tom1-ai-bar ${compact ? 'tom1-ai-bar--compact' : ''}`}>
      <div className="tom1-ai-status" aria-live="polite">
        <Lamp tone={tone} size={8} />
        <div><b>AI-СБОРКА</b><small>{statusText}</small></div>
      </div>
      <div className="tom1-ai-steps" aria-hidden="true">
        {STEPS.map((s, i) => (
          <span key={s} className={phase === 'done' ? 'is-done' : working && i <= step ? 'is-active' : ''}><i />{s}</span>
        ))}
      </div>
      {result
        ? <GoldButton as="a" href={result.pdf} download icon="download" iconSize={15}>Скачать акты · {result.pages} стр.</GoldButton>
        : <GoldButton onClick={onRun} disabled={!canRun || working} icon={working ? 'refresh' : 'sparkle'} iconSize={15}>
            {working ? 'AI собирает…' : 'Запустить AI-сборку'}
          </GoldButton>}
    </div>
  );
}

function Scene({ files, notes, phase, armed }) {
  const ready = {
    sample: files.sample.length > 0,
    notes: notes.trim().length > 0 || files.notes.length > 0,
    base: files.base.length > 0,
  };
  const on = transientLamps(armed, ready);
  const sc = sceneState({ files, notes, phase });
  return (
    <div className={`tom1-scene${sc.working ? ' is-building' : ''}${sc.top ? ' is-top-on' : ''}${sc.bottom ? ' is-bottom-on' : ''}`} data-lit={sc.litCount}>
      <div className="tom1-scene-canvas">
        <img className="tom1-bg" src="/assets/tom1-ai-bg.webp" width="1344" height="704" alt="Командный центр AI-ИД: кольцо этапов и здание школы" draggable="false" />
        <img className={`tom1-lights tom1-lights--top${sc.top ? ' is-on' : ''}`} src="/assets/tom1-lights-top.webp"
          width="1344" height="704" alt="" aria-hidden="true" draggable="false" />
        <img className={`tom1-lights tom1-lights--bottom${sc.bottom ? ' is-on' : ''}`} src="/assets/tom1-lights-bottom.webp"
          width="1344" height="704" alt="" aria-hidden="true" draggable="false" />
        {LAMPS.map((l) => (
          <i
            key={l.id}
            aria-hidden="true"
            className={`tom1-lamp tom1-lamp--${l.id}${on[l.id] ? ' is-on' : ''}`}
            style={{
              left: `${(l.x / 1344) * 100}%`,
              top: `${(l.y / 704) * 100}%`,
              backgroundImage: `url(/assets/tom1-lamps/${l.id}.webp)`,
              '--d': `${l.delay}ms`,
            }}
          />
        ))}
      </div>
      <div className="tom1-shade" aria-hidden="true" />
    </div>
  );
}

export default function Tom1AI() {
  const compact = useMedia('(max-width: 1180px)');
  const { activeProject: p, navigate } = useAtlas();
  const [files, setFiles] = useState({ sample: [], notes: [], base: [] });
  const [notes, setNotesValue] = useState('');
  const [phase, setPhase] = useState('idle');
  const [step, setStep] = useState(-1);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const [armed, setArmed] = useState({ sample: false, notes: false, base: false });
  const [elapsed, setElapsed] = useState(0);
  const runRef = useRef(0);
  const resultRef = useRef(null);

  useEffect(() => () => { runRef.current += 1; }, []);
  // После закрытия системного диалога выбора файла (выбран или отмена)
  // снимаем «боевое» состояние формы; если файл выбран — лампу держит файл.
  useEffect(() => {
    const onWindowFocus = () => setTimeout(() => setArmed({ sample: false, notes: false, base: false }), 350);
    window.addEventListener('focus', onWindowFocus);
    return () => window.removeEventListener('focus', onWindowFocus);
  }, []);
  const arm = (kind) => setArmed((prev) => (prev[kind] ? prev : { ...prev, [kind]: true }));
  const disarm = (kind) => setArmed((prev) => (prev[kind] ? { ...prev, [kind]: false } : prev));

  const addFiles = (kind, fileList) => {
    const incoming = Array.from(fileList || []);
    const good = incoming.filter((f) => EXTENSIONS.includes(extOf(f.name)));
    const bad = incoming.filter((f) => !EXTENSIONS.includes(extOf(f.name)));
    if (good.length) {
      setFiles((prev) => {
        const current = prev[kind] || [];
        const next = [...current];
        for (const f of good) {
          if (!next.some((x) => x.name === f.name && x.size === f.size)) next.push(f);
        }
        return { ...prev, [kind]: next };
      });
    }
    setError(bad.length ? `Не поддержан формат: ${bad.slice(0, 2).map((f) => f.name).join(', ')}. Можно: ${FORMAT_HINT}` : '');
    setResult(null); setPhase('idle'); setStep(-1); runRef.current += 1;
  };
  const removeFile = (kind, index) => {
    setFiles((prev) => ({ ...prev, [kind]: (prev[kind] || []).filter((_, i) => i !== index) }));
    setResult(null); setPhase('idle'); setStep(-1); runRef.current += 1;
  };
  const setNotes = (value) => {
    setNotesValue(value);
    setResult(null); setPhase('idle'); setStep(-1); runRef.current += 1;
  };

  const canRun = files.sample.length > 0 && files.base.length > 0;
  const totalFiles = files.sample.length + files.notes.length + files.base.length;
  const statusText = phase === 'working'
    ? `${STEPS[Math.min(Math.max(step, 0), STEPS.length - 1)]}… ${elapsed} с`
    : phase === 'done'
      ? (result ? `Комплект собран: ${result.pages} стр. • документов: ${result.acts?.length || 0}` : 'Готово')
      : phase === 'error'
        ? 'Ошибка сборки — подробности ниже'
        : canRun
          ? `Файлов: ${totalFiles} — можно запускать`
          : 'Загрузите образец акта и основу для ведомости';

  async function runAi() {
    if (!canRun || phase === 'working') return;
    const token = ++runRef.current;
    const totalSize = [...files.sample, ...files.notes, ...files.base].reduce((n, f) => n + f.size, 0);
    if (totalSize > MAX_CLIENT) {
      setError('Суммарный размер файлов больше 60 МБ — уменьшите набор или сожмите PDF.');
      setPhase('error');
      return;
    }
    setError(''); setResult(null); setPhase('working'); setStep(0);
    setElapsed(0);
    const started = Date.now();
    const timer = setInterval(() => {
      if (runRef.current === token) {
        setStep((s) => Math.min(s + 1, STEPS.length - 2));
        setElapsed(Math.floor((Date.now() - started) / 1000));
      }
    }, 700);
    try {
      const [sample, noteFiles, base] = await Promise.all([
        packFiles(files.sample), packFiles(files.notes), packFiles(files.base),
      ]);
      const r = await api('/api/tom1/build', {
        method: 'POST',
        body: { sample, notes: { text: notes, files: noteFiles }, base },
      });
      if (runRef.current !== token) return;
      setResult(r); setStep(STEPS.length - 1); setPhase('done');
      setTimeout(() => resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' }), 160);
    } catch (e) {
      if (runRef.current !== token) return;
      setError(e.message || 'Не удалось собрать акты'); setPhase('error');
    } finally {
      clearInterval(timer);
    }
  }

  const backHref = `/projects/${p?.id || 'school'}`;
  const go = (to) => (e) => { if (e) e.preventDefault(); navigate(to); };

  const cards = (isCompact) => (
    <>
      <SampleCard compact={isCompact} files={files} onAdd={addFiles} onRemove={removeFile} onArm={arm} onDisarm={disarm} />
      <NotesCard compact={isCompact} files={files} notes={notes} setNotes={setNotes} onAdd={addFiles} onRemove={removeFile} onArm={arm} onDisarm={disarm} />
      <BaseCard compact={isCompact} files={files} onAdd={addFiles} onRemove={removeFile} onArm={arm} onDisarm={disarm} />
      <OutputCard compact={isCompact} files={files} />
      <AiBar compact={isCompact} files={files} phase={phase} step={step} canRun={canRun} statusText={statusText} onRun={runAi} result={result} />
    </>
  );

  return (
    <div className="tom1-page">
      <h1 className="sr-only">Том 1. Акты и ведомости — AI-сборка по образцу и ведомости</h1>

      {compact ? (
        <section className="tom1-compact" aria-label="AI-сборка Тома 1">
          <div className="tom1-compact-head">
            <span className="kicker">AI-сборка · Том 1</span>
            <h2>Акты и <em>ведомости.</em></h2>
            <p>Загрузите образец, основу или фото — AI соберёт связанный комплект.</p>
          </div>
          <div className="tom1-compact-banner">
            <Scene files={files} notes={notes} phase={phase} canRun={canRun} armed={armed} />
          </div>
          <div className="tom1-compact-panels">
            {cards(true)}
          </div>
        </section>
      ) : (
        <section className="tom1-stage" aria-label="AI-сборка Тома 1">
          <Scene files={files} notes={notes} phase={phase} canRun={canRun} armed={armed} />
          <div className="tom1-caption">
            <span>ТОМ 1</span><i>АКТЫ</i><small>AI-СБОРКА · ДЕМО</small>
          </div>
          <div className="tom1-panels">{cards(false)}</div>
        </section>
      )}

      {result && (
        <section className="tom1-result" ref={resultRef} aria-live="polite">
          <div className="tom1-result-copy">
            <span className="kicker"><Lamp tone="ok" size={8} /> комплект собран · демо</span>
            <h2>{result.pages} стр. · {result.acts?.length || 0} документов</h2>
            <p>Объект: {result.object}. Позиций ведомости: {result.items}. Исходные файлы не сохраняются на сервере.</p>
            {result.warnings?.length > 0 && (
              <ul className="tom1-warnings">
                {result.warnings.map((w, i) => <li key={i}>{w}</li>)}
              </ul>
            )}
          </div>
          <div className="tom1-result-actions">
            <GoldButton as="a" href={result.pdf} download icon="download" iconSize={16}>Скачать акты PDF</GoldButton>
            <a className="btn btn-gold" href={result.zip} download><Icon name="download" size={16} /> ZIP с отдельными PDF</a>
          </div>
          {result.quality && (
            <div className={`tom1-quality tom1-quality--${result.quality.status}`}>
              <div className="tom1-quality-head">
                <Lamp tone={result.quality.status === 'ok' ? 'ok' : 'warn'} size={8} />
                <b>Проверка качества</b>
                <span>{result.quality.status === 'ok' ? 'замечаний нет' : 'есть замечания'}</span>
                <small>{result.quality.score}%</small>
              </div>
              <ul className="tom1-quality-checks">
                {(result.quality.checks || []).map((c) => (
                  <li key={c.id} className={c.ok ? 'is-ok' : 'is-warn'}>
                    <Lamp tone={c.ok ? 'ok' : 'warn'} size={6} />
                    <b>{c.label}</b>
                    <span>{c.detail}</span>
                  </li>
                ))}
              </ul>
              {result.quality.issues?.length > 0 && (
                <ul className="tom1-quality-issues">
                  {result.quality.issues.map((issue, i) => <li key={i}>{issue}</li>)}
                </ul>
              )}
            </div>
          )}
          <details className="tom1-recognized" open={!!result.warnings?.some((w) => String(w).includes('OCR'))}>
            <summary>
              <span>Проверить распознанные данные</span>
              <small>{result.items} поз. · {[
                ['Застройщик', result.requisites?.customer],
                ['Подрядчик', result.requisites?.contractor],
                ['Проектировщик', result.requisites?.designer],
                ['Директор', result.requisites?.director],
                ['Главный инженер', result.requisites?.chief_engineer],
                ['Дата', result.requisites?.date],
                ['Договор', result.requisites?.contract],
                ['Системы', result.systems],
              ].filter(([, v]) => v && String(v).trim()).length} реквизитов</small>
            </summary>
            <div className="tom1-recognized-grid">
              <dl className="tom1-req-list">
                {[
                  ['Застройщик', result.requisites?.customer],
                  ['Подрядчик', result.requisites?.contractor],
                  ['Проектировщик', result.requisites?.designer],
                  ['Директор', result.requisites?.director],
                  ['Главный инженер', result.requisites?.chief_engineer],
                  ['Дата', result.requisites?.date],
                  ['Договор', result.requisites?.contract],
                  ['Системы', result.systems],
                ].filter(([, v]) => v && String(v).trim()).map(([k, v]) => (
                  <div key={k}><dt>{k}</dt><dd>{v}</dd></div>
                ))}
              </dl>
              <div className="tom1-recognized-items">
                <ol className="tom1-item-preview">
                  {(result.itemsPreview || []).map((it, i) => (
                    <li key={`${it.name}-${i}`}>
                      <span>{it.name}</span>
                      <b>{Number(it.qty).toLocaleString('ru-RU')} {it.unit}</b>
                    </li>
                  ))}
                </ol>
                {result.items > (result.itemsPreview?.length || 0) && (
                  <p className="tom1-recognized-more">Показаны первые {result.itemsPreview?.length} из {result.items} позиций — полный список в ведомости PDF.</p>
                )}
              </div>
            </div>
          </details>
        </section>
      )}
      {error && (
        <section className="tom1-result tom1-result--error" role="alert">
          <div className="tom1-result-copy">
            <span className="kicker"><Lamp tone="warn" size={8} /> {phase === 'error' ? 'сборка не выполнена' : 'проверьте файлы'}</span>
            <h2>{phase === 'error' ? 'Не удалось собрать акты' : 'Файл не принят'}</h2>
            <p>{error}</p>
          </div>
        </section>
      )}

      <section className="hb hb--features tom1-how">
        <div className="hb-inner">
          <div className="hb-head">
            <div>
              <span className="kicker">как это работает</span>
              <h2>Один образец — <em>весь комплект актов.</em></h2>
            </div>
            <p className="hb-lead">Демо-движок читает образец, описание и ведомость — включая фото и сканы через OCR — применяет реквизиты и собирает связанные документы без ручного переноса таблиц.</p>
          </div>
          <div className="feature-grid">
            <article className="feature-card">
              <span className="f-num">01</span>
              <div className="f-icon"><Icon name="file" size={26} /></div>
              <h3>Образец — источник реквизитов</h3>
              <p>DOCX, текстовый PDF, TXT или фото: движок извлекает объект и реквизиты (фото и сканы — OCR).</p>
              <div className="f-tag"><Lamp tone="ok" size={8} /> любой удобный формат</div>
            </article>
            <article className="feature-card feature-card--gold">
              <span className="f-num">02</span>
              <div className="f-icon"><Icon name="refresh" size={26} /></div>
              <h3>Правки — один раз</h3>
              <p>ФИО, должности, реквизиты, даты и номера — текстом или файлом (фото — OCR). Строки «Ключ: значение» применяются ко всем актам.</p>
              <div className="f-tag"><Lamp tone="warn" size={8} /> реквизиты и подписанты</div>
            </article>
            <article className="feature-card">
              <span className="f-num">03</span>
              <div className="f-icon"><Icon name="layers" size={26} /></div>
              <h3>Основа — ведомость</h3>
              <p>Смета, спецификация или проект, в том числе фото таблицы (OCR). Движок собирает ведомость, протоколы измерений и акт входного контроля.</p>
              <div className="f-tag"><Lamp tone="ok" size={8} /> связанные документы</div>
            </article>
          </div>
        </div>
      </section>

      <div className="tom1-foothold">
        <div className="tom1-footnote">
          <span><Lamp tone="warn" size={8} /> Демо-движок: акты собираются по правилам; фото и сканы распознаются OCR — проверьте ФИО, даты и номера. Исходники не сохраняются. Документы помечены «ДЕМО».</span>
          <a className="text-link" href={backHref} onClick={go(backHref)}>К объекту <Icon name="arrow" size={14} /></a>
        </div>
      </div>
    </div>
  );
}
