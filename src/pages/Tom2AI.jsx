import React, { useEffect, useRef, useState } from 'react';
import { useAtlas } from '../context.js';
import { useMedia } from '../useMedia.js';
import { GoldButton, Icon, Lamp } from '../icons.jsx';
import { api } from '../api.js';

const PDF_ACCEPT = '.pdf';
const STAMP_ACCEPT = '.png,.jpg,.jpeg,.webp,.bmp,.tif,.tiff';
const PDF_EXT = ['pdf'];
const STAMP_EXT = ['png', 'jpg', 'jpeg', 'webp', 'bmp', 'tif', 'tiff'];
const PDF_HINT = 'PDF · можно несколько · до 25 МБ каждый';
const STAMP_HINT = 'PNG · JPG · WEBP · BMP · TIFF';
const STEPS = ['Читаем PDF', 'Ищем штампы', 'Заменяем штампы', 'Собираем титул и содержание', 'Нумеруем и проверяем'];
const CHECKS = [
  { id: 'title', icon: 'book', title: 'Титульный лист', note: 'Том 2 · Исполнительные схемы · паспорт тома' },
  { id: 'toc', icon: 'layers', title: 'Содержание', note: 'Перечень PDF и листов с диапазонами страниц' },
  { id: 'numbering', icon: 'grid', title: 'Сквозная нумерация', note: 'Номер на каждой странице, включая титул и содержание' },
  { id: 'replace', icon: 'refresh', title: 'Замена штампов', note: 'Старый штамп закрывается, ваш — по масштабу' },
  { id: 'output', icon: 'download', title: 'PDF + ZIP', note: 'Готовый том и отдельные файлы' },
];
const EMPTY_FIELDS = { organization: '', inn: '', kpp: '', ogrn: '', okpo: '', address: '', phone: '', email: '', made_by: '', checked_by: '', text: '' };
const MAX_PDF = 25 * 1024 * 1024;
const MAX_TOTAL = 60 * 1024 * 1024;
const MAX_STAMP = 12 * 1024 * 1024;
const MAX_FILES = 40;

function extOf(name) {
  return (String(name).split('.').pop() || '').toLowerCase();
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

function CardHead({ no, title, tag }) {
  return (
    <div className="tom1-card-head">
      <span className="tom1-card-no">{no}</span>
      <b>{title}</b>
      {tag && <span className="tom1-card-tag">{tag}</span>}
    </div>
  );
}

function FileChips({ files, onRemove, limit = 3 }) {
  if (!files.length) return null;
  const shown = files.slice(0, limit);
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

function DropZone({ label, hint, accept, kind, files, onAdd, onRemove, onDropFiles, onArm, onDisarm, disabled }) {
  const inputRef = useRef(null);
  const [drag, setDrag] = useState(false);
  const onChange = (e) => {
    onAdd(kind, e.target.files);
    e.target.value = '';
    onDisarm?.(kind);
  };
  const onDragEnter = () => { if (!disabled) { setDrag(true); onArm?.(kind); } };
  const onDragOver = (e) => { if (disabled) return; e.preventDefault(); setDrag(true); onArm?.(kind); };
  const onDragLeave = (e) => {
    if (!e.currentTarget.contains(e.relatedTarget)) { setDrag(false); onDisarm?.(kind); }
  };
  const onDrop = (e) => {
    e.preventDefault();
    setDrag(false);
    onDisarm?.(kind);
    if (!disabled) (onDropFiles || onAdd)(kind, e.dataTransfer.files);
  };
  return (
    <div className={`tom1-drop ${drag ? 'is-drag' : ''}`} onDragEnter={onDragEnter} onDragOver={onDragOver} onDragLeave={onDragLeave} onDrop={onDrop}>
      <input ref={inputRef} className="sr-only" type="file" multiple accept={accept} aria-label={label} onChange={onChange} />
      <button type="button" className="tom1-drop-btn" disabled={disabled}
        onPointerDown={() => onArm?.(kind)} onFocus={() => onArm?.(kind)}
        onClick={() => { onArm?.(kind); inputRef.current?.click(); }}>
        <span className="tom1-drop-icon"><Icon name="plus" size={15} /></span>
        <span className="tom1-drop-copy">
          <b>{label}</b>
          <small>{hint}</small>
        </span>
      </button>
      {files && files.length > 0 && <FileChips files={files} onRemove={(i) => onRemove(kind, i)} />}
    </div>
  );
}

function PdfCard({ pdfs, total, onAdd, onRemove, onDropFiles, disabled }) {
  return (
    <article className="tom1-card tom2-card tom2-card--pdf">
      <CardHead no="01" title="ПРОЕКТНЫЕ PDF" tag="ИСХОДНИКИ" />
      <p className="tom1-card-lead">Схемы, планы и листы проектной документации. Можно несколько PDF — порядок как в списке.</p>
      <DropZone label="Перетащите PDF или выберите" hint={PDF_HINT} accept={PDF_ACCEPT} kind="pdf"
        files={pdfs} onAdd={onAdd} onRemove={onRemove} onDropFiles={onDropFiles} disabled={disabled} />
      <p className="tom1-card-foot">{pdfs.length ? `PDF: ${pdfs.length} · ${sizeLabel(total)} · порядок как в списке` : 'PDF · до 25 МБ каждый · до 60 МБ всего'}</p>
    </article>
  );
}

function StampCard({ stampPhase, stampInfo, stampOriginal, stampError, onAdd, onDropFiles }) {
  return (
    <article className="tom1-card tom2-card tom2-card--stamp">
      <CardHead no="02" title="ШТАМП ИД" tag="ПЕРЕРИСОВКА" />
      <p className="tom1-card-lead">Загрузите штамп пользователя: уберём бумажный фон, выровняем, распознаем реквизиты.</p>
      <DropZone label="Перетащите штамп или выберите" hint={STAMP_HINT} accept={STAMP_ACCEPT} kind="stamp"
        files={[]} onAdd={onAdd} onRemove={() => {}} onDropFiles={onDropFiles} disabled={stampPhase === 'analyzing'} />
      {stampPhase === 'analyzing' && (
        <p className="tom2-mini-note tom2-mini-note--wait" aria-live="polite"><Lamp tone="warn" size={6} /> Перерисовываем и распознаём штамп…</p>
      )}
      {stampInfo && (
        <div className="tom2-mini" aria-label="Штамп: до и после">
          <figure>
            <span>Исходник</span>
            <div className="tom2-orig"><img src={stampOriginal} alt="Исходное изображение штампа" /></div>
          </figure>
          <span className="tom2-mini-arrow" aria-hidden="true"><Icon name="arrow" size={13} /></span>
          <figure>
            <span>Перерисован</span>
            <div className="tom2-checker"><img src={stampInfo.image} alt="Очищенный прозрачный штамп" /></div>
          </figure>
        </div>
      )}
      {stampError && <p className="tom2-card-error" role="alert">{stampError}</p>}
      {!stampInfo && stampPhase !== 'analyzing' && !stampError && <p className="tom1-card-foot">PNG · JPG · до 12 МБ · прозрачный фон на выходе</p>}
    </article>
  );
}

function PassportCard({ objectName, setObjectName, year, setYear, organization, setOrganization, ready }) {
  return (
    <article className="tom1-card tom2-card tom2-card--passport">
      <CardHead no="03" title="ПАСПОРТ ТОМА" tag="ТИТУЛ" />
      <p className="tom1-card-lead">Данные титульного листа. Организация и реквизиты подтягиваются из штампа и правятся ниже.</p>
      <label className="tom2-field">
        <span>Объект</span>
        <input className="tom2-input" value={objectName} onChange={(e) => setObjectName(e.target.value)}
          placeholder="Объект капитального строительства" aria-label="Объект капитального строительства" />
      </label>
      <div className="tom2-passport-row">
        <label className="tom2-field tom2-field--year">
          <span>Год</span>
          <input className="tom2-input" value={year} inputMode="numeric" maxLength={4} onChange={(e) => setYear(e.target.value.replace(/\D/g, '').slice(0, 4))} aria-label="Год тома" />
        </label>
        <label className="tom2-field">
          <span>Организация</span>
          <input className="tom2-input" value={organization} onChange={(e) => setOrganization(e.target.value)}
            placeholder="Из штампа" aria-label="Организация для титула" />
        </label>
      </div>
      <p className="tom1-card-foot">{ready ? 'Паспорт готов · реквизиты из штампа' : 'Загрузите штамп — паспорт заполнится'}</p>
    </article>
  );
}

function OutputCard({ ready }) {
  return (
    <article className="tom1-card tom2-card tom2-card--out">
      <CardHead no="04" title="ЧТО БУДЕТ В ТОМЕ" tag="5 ПУНКТОВ" />
      <ul className="tom1-outputs">
        {CHECKS.map((c) => {
          const on = c.id === 'replace' || c.id === 'output' ? ready.all : ready.pdfs;
          return (
            <li key={c.id} className={on ? 'is-ready' : ''}>
              <span className="tom1-out-icon"><Icon name={c.icon} size={13} /></span>
              <span className="tom1-out-copy"><b>{c.title}</b><small>{c.note}</small></span>
              <Lamp tone={on ? 'ok' : 'warn'} size={6} />
            </li>
          );
        })}
      </ul>
    </article>
  );
}

function BuildBar({ compact, phase, step, canRun, statusText, onRun, totalPdfs }) {
  const working = phase === 'working';
  const tone = phase === 'error' ? 'warn' : phase === 'done' ? 'ok' : canRun ? 'ok' : 'warn';
  return (
    <div className={`tom1-ai-bar tom2-bar ${compact ? 'tom1-ai-bar--compact' : ''}`}>
      <div className="tom1-ai-status" aria-live="polite">
        <Lamp tone={tone} size={8} />
        <div><b>СБОРКА ТОМА 2</b><small>{statusText}</small></div>
      </div>
      <div className="tom1-ai-steps" aria-hidden="true">
        {STEPS.map((s, i) => (
          <span key={s} className={phase === 'done' ? 'is-done' : working && i <= step ? 'is-active' : ''}><i />{s}</span>
        ))}
      </div>
      <GoldButton onClick={onRun} disabled={!canRun || working} icon={working ? 'refresh' : 'sparkle'} iconSize={15}>
        {working ? 'Собираем том…' : 'Собрать Том 2'}
      </GoldButton>
    </div>
  );
}

function Scene({ compact = false }) {
  return (
    <div className="tom2-scene">
      <img className="tom2-bg" src="/assets/tom2-schemes-bg.webp" width="1344" height="756"
        alt="AI-ИД: октагональное кольцо и современное здание — Том 2, исполнительные схемы" draggable="false" />
      <div className="tom2-shade" aria-hidden="true" />
      {!compact && (
        <div className="tom2-caption">
          <span>ТОМ 2</span><i>ИСПОЛНИТЕЛЬНЫЕ СХЕМЫ</i><small>ДЕМО-СБОРКА</small>
        </div>
      )}
    </div>
  );
}

function StampPanel({ stampRef, stampInfo, stampOriginal, fields, setField, fit, setFit, gridFallback, setGridFallback }) {
  const m = stampInfo.metrics || {};
  const skew = Math.abs(Number(m.skewDeg) || 0);
  return (
    <section className="tom2-stamp-panel" ref={stampRef} aria-label="Штамп ИД: перерисовка и данные">
      <div className="tom2-stamp-preview">
        <div className="tom2-panel-head">
          <span className="kicker">Штамп ИД · проверка</span>
          <h2>Перерисован и <em>готов к замене.</em></h2>
          <p>Бумажный фон удалён, наклон выровнен, чернила очищены. Данные ниже перенесены в паспорт тома и на титульный лист.</p>
        </div>
        <div className="tom2-beforeafter">
          <figure>
            <figcaption>Исходник</figcaption>
            <div className="tom2-orig"><img src={stampOriginal} alt="Исходный штамп на бумаге" /></div>
          </figure>
          <span className="tom2-ba-arrow" aria-hidden="true"><Icon name="arrow" size={18} /></span>
          <figure>
            <figcaption>Перерисован · RGBA</figcaption>
            <div className="tom2-checker"><img src={stampInfo.image} alt="Очищенный штамп с прозрачным фоном" /></div>
          </figure>
        </div>
        <div className="tom2-metrics">
          <span><Lamp tone="ok" size={6} /> фон удалён · {m.transparentPct}% прозрачности</span>
          <span>наклон: {skew > 0.05 ? `${skew.toFixed(1)}° исправлен` : 'ровно'}</span>
          <span>{m.size?.[0]}×{m.size?.[1]} px</span>
          <span>цвет {m.colors?.[0] || '—'}</span>
          <span>OCR: {stampInfo.engine || '—'}{stampInfo.confidence ? ` · ${stampInfo.confidence}%` : ''}</span>
        </div>
        {stampInfo.warnings?.length > 0 && (
          <ul className="tom2-warnings" role="note">
            {stampInfo.warnings.map((w, i) => <li key={i}>{w}</li>)}
          </ul>
        )}
        {stampInfo.rawText?.trim() && (
          <details className="tom2-raw">
            <summary>Показать распознанный текст штампа</summary>
            <pre>{stampInfo.rawText}</pre>
          </details>
        )}
      </div>

      <div className="tom2-stamp-form">
        <div className="tom2-form-head">
          <span className="kicker">Перенос данных</span>
          <h3>Данные штампа <small>правятся вручную</small></h3>
        </div>
        <div className="tom2-form-grid">
          <label className="tom2-field tom2-span-4">
            <span>Организация</span>
            <input className="tom2-input" value={fields.organization} onChange={(e) => setField('organization', e.target.value)} placeholder="ООО «…»" aria-label="Организация" />
          </label>
          <label className="tom2-field">
            <span>ИНН</span>
            <input className="tom2-input" value={fields.inn} onChange={(e) => setField('inn', e.target.value)} inputMode="numeric" aria-label="ИНН" />
          </label>
          <label className="tom2-field">
            <span>КПП</span>
            <input className="tom2-input" value={fields.kpp} onChange={(e) => setField('kpp', e.target.value)} inputMode="numeric" aria-label="КПП" />
          </label>
          <label className="tom2-field">
            <span>ОГРН</span>
            <input className="tom2-input" value={fields.ogrn} onChange={(e) => setField('ogrn', e.target.value)} inputMode="numeric" aria-label="ОГРН" />
          </label>
          <label className="tom2-field">
            <span>ОКПО</span>
            <input className="tom2-input" value={fields.okpo} onChange={(e) => setField('okpo', e.target.value)} inputMode="numeric" aria-label="ОКПО" />
          </label>
          <label className="tom2-field tom2-span-4">
            <span>Адрес</span>
            <input className="tom2-input" value={fields.address} onChange={(e) => setField('address', e.target.value)} placeholder="Город, улица, дом" aria-label="Адрес" />
          </label>
          <label className="tom2-field tom2-span-2">
            <span>Телефон</span>
            <input className="tom2-input" value={fields.phone} onChange={(e) => setField('phone', e.target.value)} placeholder="+7 (…) …-…-…" aria-label="Телефон" />
          </label>
          <label className="tom2-field tom2-span-2">
            <span>E-mail</span>
            <input className="tom2-input" value={fields.email} onChange={(e) => setField('email', e.target.value)} placeholder="name@example.ru" aria-label="E-mail" />
          </label>
          <label className="tom2-field tom2-span-2">
            <span>Сделал (ФИО)</span>
            <input className="tom2-input" value={fields.made_by} onChange={(e) => setField('made_by', e.target.value)} placeholder="Фамилия, имя, отчество" aria-label="Сделал (ФИО)" />
          </label>
          <label className="tom2-field tom2-span-2">
            <span>Проверил (ФИО)</span>
            <input className="tom2-input" value={fields.checked_by} onChange={(e) => setField('checked_by', e.target.value)} placeholder="Можно оставить пустым" aria-label="Проверил (ФИО)" />
          </label>
          <label className="tom2-field tom2-span-4">
            <span>Текст штампа</span>
            <textarea className="tom2-textarea" rows={2} value={fields.text} onChange={(e) => setField('text', e.target.value)} placeholder="Назначение штампа: «Для документов», «Для актов»…" aria-label="Текст штампа" />
          </label>
        </div>
        <p className="tom2-sign-note">
          <b>Сделал</b> и <b>Проверил</b> — два независимых поля. Заполнено одно — в паспорт тома попадёт только оно, второе останется пустым и не подставится автоматически. Подписи и их изображения в PDF не добавляются: лист печатают и подписывают от руки.
        </p>

        <fieldset className="tom2-options">
          <legend>Подгонка штампа при замене</legend>
          <label className="tom2-option">
            <input type="radio" name="tom2-fit" checked={fit === 'contain'} onChange={() => setFit('contain')} />
            <span><b>Вписать с сохранением пропорций</b><small>Рекомендуется: штамп не искажается, поля рамки остаются пустыми.</small></span>
          </label>
          <label className="tom2-option">
            <input type="radio" name="tom2-fit" checked={fit === 'stretch'} onChange={() => setFit('stretch')} />
            <span><b>Растянуть по рамке старого штампа</b><small>Если пропорции вашего штампа не совпадают с исходным листом.</small></span>
          </label>
          <label className="tom2-option tom2-option--check">
            <input type="checkbox" checked={gridFallback} onChange={(e) => setGridFallback(e.target.checked)} />
            <span><b>Искать чёрно-белые штампы по сетке 185×55 / 185×40 мм</b><small>Запасной режим для сканов: применяется, только если цветной штамп на листе не найден. Может принять основную надпись листа за штамп — проверьте результат.</small></span>
          </label>
        </fieldset>
        <p className="tom2-form-note"><Lamp tone="warn" size={6} /> Штамп в PDF заменяется белой подложкой по границам найденного штампа. Проверьте, что подложка не закрыла важные линии чертежа.</p>
      </div>
    </section>
  );
}

export default function Tom2AI() {
  const compact = useMedia('(max-width: 1180px)');
  const { activeProject: p, navigate } = useAtlas();
  const defaultObject = p ? (String(p.subtitle || '').includes('Воронеж') ? `${p.title}, г. Воронеж` : p.title) : '';
  const [pdfs, setPdfs] = useState([]);
  const [stampOriginal, setStampOriginal] = useState('');
  const [stampInfo, setStampInfo] = useState(null);
  const [stampPhase, setStampPhase] = useState('idle');
  const [stampError, setStampError] = useState('');
  const [fields, setFields] = useState(EMPTY_FIELDS);
  const [objectName, setObjectName] = useState(defaultObject);
  const [year, setYear] = useState(String(new Date().getFullYear()));
  const [fit, setFit] = useState('contain');
  const [gridFallback, setGridFallback] = useState(false);
  const [phase, setPhase] = useState('idle');
  const [step, setStep] = useState(-1);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const runRef = useRef(0);
  const stampRunRef = useRef(0);
  const resultRef = useRef(null);
  const stampRef = useRef(null);
  const origUrlRef = useRef('');

  useEffect(() => () => {
    runRef.current += 1;
    stampRunRef.current += 1;
    if (origUrlRef.current) URL.revokeObjectURL(origUrlRef.current);
  }, []);

  // Проект мог загрузиться/смениться после первого рендера — обновляем объект,
  // если пользователь ещё не редактировал его.
  const objectTouched = useRef(false);
  useEffect(() => {
    if (!objectTouched.current && defaultObject) setObjectName(defaultObject);
  }, [defaultObject]);

  const resetBuild = () => {
    runRef.current += 1;
    setResult(null); setPhase('idle'); setStep(-1); setElapsed(0); setError('');
  };

  // ── Проектные PDF ──────────────────────────────────────────────────────
  const addPdfs = (kind, fileList) => {
    const incoming = Array.from(fileList || []);
    const good = [];
    let total = pdfs.reduce((n, f) => n + f.size, 0);
    let err = '';
    for (const f of incoming) {
      if (!PDF_EXT.includes(extOf(f.name))) {
        err = err || `Не поддержан формат: ${f.name}. Нужны проектные PDF.`;
        continue;
      }
      if (f.size > MAX_PDF) { err = `«${f.name}» больше 25 МБ — сожмите файл или разделите его.`; continue; }
      if (pdfs.some((x) => x.name === f.name && x.size === f.size) || good.some((x) => x.name === f.name && x.size === f.size)) continue;
      if (pdfs.length + good.length >= MAX_FILES) { err = `Слишком много файлов: лимит ${MAX_FILES} PDF на том.`; break; }
      if (total + f.size > MAX_TOTAL) { err = 'Суммарный размер PDF больше 60 МБ — уменьшите набор или сожмите файлы.'; break; }
      total += f.size;
      good.push(f);
    }
    if (good.length) { setPdfs((prev) => [...prev, ...good]); resetBuild(); }
    setError(err);
  };
  const removePdf = (kind, index) => {
    setPdfs((prev) => prev.filter((_, i) => i !== index));
    resetBuild();
  };

  // ── Штамп ИД ───────────────────────────────────────────────────────────
  async function analyzeStamp(kind, fileList) {
    const file = Array.from(fileList || [])[0];
    if (!file) return;
    if (!STAMP_EXT.includes(extOf(file.name))) {
      setStampError('Штамп поддержан в PNG, JPG, WEBP, BMP или TIFF.');
      return;
    }
    if (file.size > MAX_STAMP) {
      setStampError('Изображение штампа больше 12 МБ — уменьшите или сожмите файл.');
      return;
    }
    const token = ++stampRunRef.current;
    if (origUrlRef.current) URL.revokeObjectURL(origUrlRef.current);
    const url = URL.createObjectURL(file);
    origUrlRef.current = url;
    setStampOriginal(url);
    setStampInfo(null); setStampPhase('analyzing'); setStampError('');
    resetBuild();
    try {
      const data = await fileToBase64(file);
      const r = await api('/api/tom2/stamp/analyze', { method: 'POST', body: { image: { name: file.name, data } } });
      if (stampRunRef.current !== token) return;
      setStampInfo(r);
      setFields({ ...EMPTY_FIELDS, ...(r.fields || {}) });
      setStampPhase('done');
      setTimeout(() => stampRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 220);
    } catch (e) {
      if (stampRunRef.current !== token) return;
      setStampPhase('error');
      setStampError(e.message || 'Не удалось обработать штамп.');
    }
  }

  const setField = (key, value) => setFields((prev) => ({ ...prev, [key]: value }));
  const setOrganization = (value) => setField('organization', value);

  // ── Сборка ─────────────────────────────────────────────────────────────
  const canRun = pdfs.length > 0 && !!stampInfo && stampPhase !== 'analyzing';
  const totalPdfBytes = pdfs.reduce((n, f) => n + f.size, 0);
  const statusText = phase === 'working'
    ? `${STEPS[Math.min(Math.max(step, 0), STEPS.length - 1)]}… ${elapsed} с`
    : phase === 'done' && result
      ? `Готово: ${result.pages} стр. · заменено штампов: ${result.stamps?.replaced || 0}`
      : phase === 'error'
        ? 'Ошибка сборки — подробности ниже'
        : stampPhase === 'analyzing'
          ? 'Обрабатываем штамп…'
          : canRun
            ? `PDF: ${pdfs.length} · штамп готов — можно собирать`
            : !pdfs.length && !stampInfo
              ? 'Загрузите проектные PDF и штамп ИД'
              : !pdfs.length ? 'Добавьте проектные PDF' : 'Загрузите штамп ИД';

  async function runBuild() {
    if (!canRun || phase === 'working') return;
    const token = ++runRef.current;
    if (totalPdfBytes > MAX_TOTAL) {
      setError('Суммарный размер PDF больше 60 МБ — уменьшите набор.'); setPhase('error'); return;
    }
    setError(''); setResult(null); setPhase('working'); setStep(0); setElapsed(0);
    const started = Date.now();
    const timer = setInterval(() => {
      if (runRef.current === token) {
        setStep((s) => Math.min(s + 1, STEPS.length - 2));
        setElapsed(Math.floor((Date.now() - started) / 1000));
      }
    }, 900);
    try {
      const [files, stampData] = await Promise.all([packFiles(pdfs), Promise.resolve(stampInfo.image.split(',')[1] || stampInfo.image)]);
      const r = await api('/api/tom2/build', {
        method: 'POST',
        body: {
          files,
          stamp: { image: stampData, fields },
          options: {
            object: objectName,
            year,
            fit,
            gridFallback,
            fields,
            organization: fields.organization,
            subtitle: 'Проектная документация с заменой штампов · демонстрационный комплект',
            demo: true,
          },
        },
      });
      if (runRef.current !== token) return;
      setResult(r); setStep(STEPS.length - 1); setPhase('done');
      setTimeout(() => resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' }), 180);
    } catch (e) {
      if (runRef.current !== token) return;
      setError(e.message || 'Не удалось собрать Том 2'); setPhase('error');
    } finally {
      clearInterval(timer);
    }
  }

  const backHref = `/projects/${p?.id || 'school'}`;
  const go = (to) => (e) => { if (e) e.preventDefault(); navigate(to); };
  const ready = { pdfs: pdfs.length > 0, all: canRun };

  const cards = (isCompact) => (
    <>
      <PdfCard pdfs={pdfs} total={totalPdfBytes} onAdd={addPdfs} onRemove={removePdf} disabled={phase === 'working'} />
      <StampCard stampPhase={stampPhase} stampInfo={stampInfo} stampOriginal={stampOriginal} stampError={stampError}
        onAdd={analyzeStamp} onDropFiles={analyzeStamp} />
      <PassportCard objectName={objectName} setObjectName={(v) => { objectTouched.current = true; setObjectName(v); }}
        year={year} setYear={setYear} organization={fields.organization} setOrganization={setOrganization} ready={!!stampInfo} />
      <OutputCard ready={ready} />
      <BuildBar compact={isCompact} phase={phase} step={step} canRun={canRun} statusText={statusText} onRun={runBuild} totalPdfs={pdfs.length} />
    </>
  );

  return (
    <div className="tom1-page tom2-page">
      <h1 className="sr-only">Том 2. Исполнительные схемы — замена штампов, титульный лист, содержание и нумерация</h1>

      {compact ? (
        <section className="tom2-compact" aria-label="Демо-сборка Тома 2">
          <div className="tom2-compact-head">
            <span className="kicker">Демо-сборка · Том 2</span>
            <h2>Схемы и <em>штампы.</em></h2>
            <p>Загрузите проектные PDF и штамп ИД — соберём том с титулом, содержанием и сквозной нумерацией.</p>
          </div>
          <div className="tom2-compact-banner" data-ready={canRun ? '1' : '0'}>
            <Scene compact />
          </div>
          <div className="tom2-compact-panels">{cards(true)}</div>
        </section>
      ) : (
        <section className={`tom2-stage${phase === 'working' ? ' is-building' : ''}`} data-ready={canRun ? '1' : '0'} aria-label="Демо-сборка Тома 2">
          <Scene />
          {phase === 'working' && <div className="tom2-scan" aria-hidden="true" />}
          <div className="tom2-panels">{cards(false)}</div>
        </section>
      )}

      {stampInfo && (
        <StampPanel stampRef={stampRef} stampInfo={stampInfo} stampOriginal={stampOriginal} fields={fields} setField={setField}
          fit={fit} setFit={setFit} gridFallback={gridFallback} setGridFallback={setGridFallback} />
      )}

      {result && (
        <section className="tom1-result tom2-result" ref={resultRef} aria-live="polite">
          <div className="tom1-result-copy">
            <span className="kicker"><Lamp tone="ok" size={8} /> том 2 собран · демо</span>
            <h2>{result.pages} стр. · {result.files?.length || 0} PDF · заменено штампов: {result.stamps?.replaced || 0}</h2>
            <p>Объект: {result.object}. Титульный лист, содержание ({result.tocPages} стр.) и сквозная нумерация 1–{result.pages}. Исходные файлы не сохраняются; комплект помечен «ДЕМО».</p>
            {result.warnings?.length > 0 && (
              <ul className="tom1-warnings">
                {result.warnings.map((w, i) => <li key={i}>{w}</li>)}
              </ul>
            )}
          </div>
          <div className="tom1-result-actions">
            <GoldButton as="a" href={result.pdf} download icon="download" iconSize={16}>Скачать том PDF</GoldButton>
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
          <details className="tom2-contents" open>
            <summary>
              <span>Содержание тома</span>
              <small>{result.contents?.length || 0} записей · {result.tocPages} стр. содержания</small>
            </summary>
            <ol>
              {(result.contents || []).map((e) => (
                <li key={`${e.no}-${e.start}`}>
                  <span><i>{String(e.no).padStart(2, '0')}</i>{e.name}</span>
                  <b>{e.start === e.end ? e.start : `${e.start}–${e.end}`}</b>
                </li>
              ))}
            </ol>
          </details>
          {result.files?.length > 0 && (
            <details className="tom2-contents tom2-files-summary" open>
              <summary>
                <span>Файлы и штампы</span>
                <small>найдено {result.stamps?.found || 0} · заменено {result.stamps?.replaced || 0}</small>
              </summary>
              <ul>
                {(result.files || []).map((f) => (
                  <li key={f.name}>
                    <b>{f.name}</b>
                    <span>стр. {f.start === f.end ? f.start : `${f.start}–${f.end}`} · листов: {f.pages}</span>
                    <em className={f.stampsReplaced > 0 ? 'is-ok' : 'is-warn'}>
                      {f.stampsReplaced > 0 ? `штампов заменено: ${f.stampsReplaced}${f.stampPages?.length ? ` (стр. ${f.stampPages.join(', ')})` : ''}` : 'штампы не найдены'}
                    </em>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </section>
      )}
      {error && (
        <section className="tom1-result tom1-result--error" role="alert">
          <div className="tom1-result-copy">
            <span className="kicker"><Lamp tone="warn" size={8} /> {phase === 'error' ? 'сборка не выполнена' : 'проверьте файлы'}</span>
            <h2>{phase === 'error' ? 'Не удалось собрать Том 2' : 'Файл не принят'}</h2>
            <p>{error}</p>
          </div>
        </section>
      )}

      <section className="hb hb--features tom1-how">
        <div className="hb-inner">
          <div className="hb-head">
            <div>
              <span className="kicker">как это работает</span>
              <h2>Ваш штамп — <em>в каждом листе тома.</em></h2>
            </div>
            <p className="hb-lead">Демо-движок очищает и перерисовывает штамп ИД, переносит его реквизиты в паспорт тома, находит старые цветные штампы в проектных PDF и заменяет их с подгоном масштаба. Затем собирает титул, содержание и сквозную нумерацию — как в Томе 1.</p>
          </div>
          <div className="feature-grid">
            <article className="feature-card">
              <span className="f-num">01</span>
              <div className="f-icon"><Icon name="refresh" size={26} /></div>
              <h3>Штамп: чистка и OCR</h3>
              <p>Бумажный фон и тени удаляются, наклон выравнивается, чернила становятся одноцветными и плотными. Tesseract читает организацию, ИНН, КПП, ОГРН, адрес и телефон — вы проверяете и правите.</p>
              <div className="f-tag"><Lamp tone="ok" size={8} /> прозрачный PNG · RGBA</div>
            </article>
            <article className="feature-card feature-card--gold">
              <span className="f-num">02</span>
              <div className="f-icon"><Icon name="grid" size={26} /></div>
              <h3>Замена с подгоном</h3>
              <p>Цветные штампы находятся по рамке и цвету чернил (синие, фиолетовые, красные). Старый штамп закрывается белой подложкой, новый вписывается по пропорциям или растягивается по рамке. Повёрнутые листы обрабатываются отдельно.</p>
              <div className="f-tag"><Lamp tone="ok" size={8} /> векторный и растровый штамп</div>
            </article>
            <article className="feature-card">
              <span className="f-num">03</span>
              <div className="f-icon"><Icon name="book" size={26} /></div>
              <h3>Титул, содержание, номера</h3>
              <p>Титульный лист с паспортом тома и вашим штампом, содержание с диапазонами страниц каждого PDF, сквозная нумерация 1–N на всех листах. Комплект скачивается одним PDF или ZIP с отдельными файлами.</p>
              <div className="f-tag"><Lamp tone="warn" size={8} /> демо · не официальная ИД</div>
            </article>
          </div>
        </div>
      </section>

      <div className="tom1-foothold">
        <div className="tom1-footnote">
          <span><Lamp tone="warn" size={8} /> Демо-движок: штампы ищутся по цветным чернилам и рамке; чёрно-белые — по сетке (опция). Проверьте замену на сложных листах. Исходные файлы не сохраняются. Комплект помечен «ДЕМО».</span>
          <a className="text-link" href={backHref} onClick={go(backHref)}>К объекту <Icon name="arrow" size={14} /></a>
        </div>
      </div>
    </div>
  );
}
