import React, { useEffect, useRef, useState } from 'react';
import { useAtlas } from '../context.js';
import { useMedia } from '../useMedia.js';
import { GoldButton, Icon, Lamp } from '../icons.jsx';
import { api } from '../api.js';

const SPEC_ACCEPT = '.xlsx,.csv,.docx,.pdf,.jpg,.jpeg,.png,.webp,.bmp,.tif,.tiff';
const CERT_ACCEPT = '.pdf,.jpg,.jpeg,.png,.webp,.bmp,.tif,.tiff';
const SPEC_EXT = ['xlsx', 'csv', 'docx', 'pdf', 'jpg', 'jpeg', 'png', 'webp', 'bmp', 'tif', 'tiff'];
const CERT_EXT = ['pdf', 'jpg', 'jpeg', 'png', 'webp', 'bmp', 'tif', 'tiff'];
const SPEC_HINT = 'XLSX · CSV · DOCX · PDF · JPG/PNG (OCR)';
const CERT_HINT = 'PDF · JPG/PNG · TIFF · можно несколько';
const EMPTY_STEPS = ['Читаем сертификаты', 'Сопоставляем с реестром', 'Нумеруем страницы', 'Собираем реестр', 'Делаем титульный лист'];
const CHECKS3 = [
  { id: 'registry', icon: 'layers', title: 'Реестр материалов', note: 'материалы из ведомости, без работ и затрат' },
  { id: 'search', icon: 'search', title: 'Сертификаты найдены', note: 'сопоставлены с реестром по марке и названию' },
  { id: 'numbering', icon: 'grid', title: 'Нумерация страниц', note: 'сквозная — вместе с титулом и реестром' },
  { id: 'title', icon: 'book', title: 'Титульный лист', note: 'ТОМ 3 · Сертификаты и паспорта' },
  { id: 'output', icon: 'download', title: 'PDF + ZIP', note: 'готовый том и отдельные документы' },
];
const MAX_FILE = 25 * 1024 * 1024;
const MAX_TOTAL = 60 * 1024 * 1024;
const MAX_SPEC = 8;
const MAX_CERTS = 40;

function extOf(name) {
  return (String(name).split('.').pop() || '').toLowerCase();
}
function sizeLabel(bytes) {
  if (bytes < 1024) return `${bytes} Б`;
  if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} КБ`;
  return `${(bytes / 1048576).toFixed(1)} МБ`;
}
function fmtQty(q) {
  const n = Number(q);
  if (!Number.isFinite(n)) return '—';
  if (Math.abs(n - Math.round(n)) < 1e-9) return String(Math.round(n));
  return n.toLocaleString('ru-RU', { maximumFractionDigits: 3 });
}
function plural(n, one, few, many) {
  const a = Math.abs(Number(n)) % 100;
  const b = a % 10;
  if (a > 10 && a < 20) return many;
  if (b > 1 && b < 5) return few;
  if (b === 1) return one;
  return many;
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

function DropZone({ label, title, hint, accept, kind, files, onAdd, onRemove, onDropFiles, onArm, onDisarm, disabled, keepFiles = true }) {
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
          <b>{title || label}</b>
          <small>{hint}</small>
        </span>
      </button>
      {keepFiles && files && files.length > 0 && <FileChips files={files} onRemove={(i) => onRemove(kind, i)} />}
    </div>
  );
}

function SpecCard({ files, total, regPhase, stats, error, onAdd, onRemove, onDropFiles, disabled }) {
  const foot = regPhase === 'analyzing'
    ? 'Распознаём ведомость…'
    : stats
      ? `Материалов: ${stats.materials} · работ исключено: ${stats.works}`
      : files.length
        ? `Файлов: ${files.length} · ${sizeLabel(total)}`
        : 'XLSX · CSV · DOCX · PDF · фото (OCR) · до 25 МБ';
  return (
    <article className="tom1-card tom2-card tom2-card--pdf tom3-card tom3-card--spec">
      <CardHead no="01" title="ВЕДОМОСТЬ ИЛИ СМЕТА" tag="МАТЕРИАЛЫ" />
      <p className="tom1-card-lead">Ведомость, смета или спецификация. Вытащим материалы и не перепутаем их с работами.</p>
      <DropZone label="Загрузить ведомость, смету или спецификацию" hint={SPEC_HINT} accept={SPEC_ACCEPT} kind="spec"
        files={files} onAdd={onAdd} onRemove={onRemove} onDropFiles={onDropFiles} disabled={disabled} />
      {error ? <p className="tom2-card-error" role="alert">{error}</p> : <p className="tom1-card-foot">{foot}</p>}
    </article>
  );
}

function CertsCard({ files, total, onAdd, onRemove, onDropFiles, disabled }) {
  return (
    <article className="tom1-card tom2-card tom2-card--stamp tom3-card tom3-card--certs">
      <CardHead no="02" title="СЕРТИФИКАТЫ И ПАСПОРТА" tag="ДОКУМЕНТЫ" />
      <p className="tom1-card-lead">Сертификаты, декларации, паспорта: PDF или сканы. Сопоставим с реестром по марке и названию.</p>
      <DropZone label="Добавьте сертификаты и паспорта" hint={CERT_HINT} accept={CERT_ACCEPT} kind="cert"
        files={files} onAdd={onAdd} onRemove={onRemove} onDropFiles={onDropFiles} disabled={disabled} />
      <p className="tom1-card-foot">{files.length ? `Файлов: ${files.length} · ${sizeLabel(total)} · в том войдут только документы из реестра` : 'PDF или сканы · поиск только по загруженным файлам'}</p>
    </article>
  );
}

function PassportCard({ objectName, setObjectName, year, setYear, organization, setOrganization }) {
  return (
    <article className="tom1-card tom2-card tom2-card--passport tom3-card tom3-card--passport">
      <CardHead no="03" title="ПАСПОРТ ТОМА" tag="ТИТУЛ" />
      <p className="tom1-card-lead">Данные титульного листа: объект, год и организация. Название тома — «Сертификаты и паспорта».</p>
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
            placeholder="Необязательно" aria-label="Организация для титула" />
        </label>
      </div>
      <p className="tom1-card-foot">Титул · реестр документов о качестве · нумерация · ДЕМО</p>
    </article>
  );
}

function OutputCard3({ ready, searched }) {
  return (
    <article className="tom1-card tom2-card tom2-card--out tom3-card tom3-card--out">
      <CardHead no="04" title="ЧТО БУДЕТ В ТОМЕ" tag="5 ПУНКТОВ" />
      <ul className="tom1-outputs">
        {CHECKS3.map((c) => {
          const on = c.id === 'registry' || c.id === 'title'
            ? ready.registry
            : c.id === 'search' ? ready.search
              : c.id === 'numbering' || c.id === 'output' ? ready.searched : false;
          return (
            <li key={c.id} className={on ? 'is-ready' : ''}>
              <span className="tom1-out-icon"><Icon name={c.icon} size={13} /></span>
              <span className="tom1-out-copy"><b>{c.title}</b><small>{c.note}</small></span>
              <Lamp tone={on ? 'ok' : 'warn'} size={6} />
            </li>
          );
        })}
      </ul>
      {searched && <span className="sr-only">Сертификаты найдены</span>}
    </article>
  );
}

function BuildBar3({ compact, phase, buildStep, buildElapsed, searchPhase, searchElapsed, regPhase, registry, searchResult, result, onAction }) {
  const building = phase === 'building';
  const searching = searchPhase === 'searching';
  const working = building || searching;
  const tone = regPhase === 'error' || phase === 'error' || searchPhase === 'error'
    ? 'warn' : PhaseTone(phase, searchResult, registry);
  let statusText;
  if (regPhase === 'analyzing') statusText = 'Распознаём ведомость…';
  else if (regPhase === 'error') statusText = 'Не удалось разобрать ведомость — подробности ниже';
  else if (building) statusText = `${EMPTY_STEPS[Math.min(Math.max(buildStep, 0), EMPTY_STEPS.length - 1)]}… ${buildElapsed} с`;
  else if (phase === 'error') statusText = 'Ошибка сборки — подробности ниже';
  else if (searching) statusText = `Ищем сертификаты по реестру… ${searchElapsed} с`;
  else if (phase === 'done' && result) statusText = `Готово: ${result.pages} стр. · документов о качестве: ${result.stats?.used || 0}`;
  else if (searchResult) statusText = `Сопоставлено ${searchResult.stats.matched} из ${searchResult.stats.items} — можно собирать том`;
  else if (registry) statusText = `Материалов: ${registry.items.length} · работ исключено: ${registry.excludedTotal} — откройте поиск сертификатов`;
  else statusText = 'Загрузите ведомость, смету или спецификацию';
  const canAct = !!registry && !working && regPhase !== 'analyzing';
  const label = building ? 'Собираем том…' : searching ? 'Ищем…' : searchResult ? 'Собрать ТОМ 3' : 'Поиск сертификатов';
  return (
    <div className={`tom1-ai-bar tom2-bar tom3-bar ${compact ? 'tom1-ai-bar--compact' : ''}`}>
      <div className="tom1-ai-status" aria-live="polite">
        <Lamp tone={tone} size={8} />
        <div><b>СБОРКА ТОМА 3</b><small>{statusText}</small></div>
      </div>
      <div className="tom1-ai-steps" aria-hidden="true">
        {EMPTY_STEPS.map((s, i) => (
          <span key={s} className={phase === 'done' ? 'is-done' : building && i <= buildStep ? 'is-active' : ''}><i />{s}</span>
        ))}
      </div>
      <GoldButton onClick={onAction} disabled={!canAct} icon={working ? 'refresh' : searchResult ? 'download' : 'search'} iconSize={15}>
        {label}
      </GoldButton>
    </div>
  );
}

function PhaseTone(phase, searchResult, registry) {
  if (phase === 'error') return 'warn';
  if (phase === 'done') return 'ok';
  if (searchResult) return 'ok';
  if (registry) return 'ok';
  return 'warn';
}

function Scene() {
  return (
    <div className="tom2-scene">
      <img className="tom2-bg" src="/assets/tom3-certificates-bg.webp" width="1344" height="756"
        alt="AI-ИД: октагональное кольцо и здание — Том 3, сертификаты и паспорта" draggable="false" />
      <div className="tom2-shade" aria-hidden="true" />
    </div>
  );
}

function SearchModal({ modalOpen, onClose, registry, certs, certBytes, addCerts, removeCert, addCertsFromDrop, searchPhase, searchResult, searchError, searchElapsed, phase, buildStep, buildElapsed, buildError, onSearch, onBuild, canSearch }) {
  const cardRef = useRef(null);
  useEffect(() => {
    if (!modalOpen) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape' && phase !== 'building' && searchPhase !== 'searching') onClose();
    };
    window.addEventListener('keydown', onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { window.removeEventListener('keydown', onKey); document.body.style.overflow = prev; };
  }, [modalOpen, phase, searchPhase, onClose]);
  if (!modalOpen) return null;
  const busy = phase === 'building' || searchPhase === 'searching';
  return (
    <div className="tom3-modal" role="dialog" aria-modal="true" aria-label="Поиск сертификатов по реестру"
      onMouseDown={(e) => { if (e.target === e.currentTarget && !busy) onClose(); }}>
      <div className="tom3-modal-card" ref={cardRef} onMouseDown={(e) => e.stopPropagation()}>
        <div className="tom3-modal-head">
          <div>
            <span className="kicker">ТОМ 3 · документы о качестве</span>
            <h2>Поиск сертификатов <em>по реестру</em></h2>
          </div>
          <button type="button" className="tom3-modal-close" aria-label="Закрыть окно поиска" onClick={onClose} disabled={busy}>
            <Icon name="close" size={18} />
          </button>
        </div>
        <p className="tom3-modal-lead">
          Добавьте сертификаты, декларации и паспорта (PDF или сканы). Движок прочитает каждый документ, определит вид и номер,
          сопоставит с материалами реестра по марке и названию и пронумерует страницы в томе. <b>Поиск идёт только по загруженным файлам</b> — в интернет программа не обращается.
        </p>
        <div className="tom3-modal-grid">
          <div className="tom3-modal-col">
            <h3>1. Документы о качестве</h3>
            <DropZone label="Добавьте сертификаты и паспорта в окно поиска" hint={CERT_HINT} accept={CERT_ACCEPT} kind="cert"
              files={certs} onAdd={addCerts} onRemove={removeCert} onDropFiles={addCertsFromDrop} disabled={busy} />
            <p className="tom3-modal-note">Файлов: {certs.length} · {sizeLabel(certBytes)}. В том войдут только документы, сопоставленные с реестром; остальные останутся вне тома с предупреждением.</p>
          </div>
          <div className="tom3-modal-col">
            <h3>2. Поиск и сопоставление</h3>
            <ul className="tom3-search-list">
              <li><b>{registry?.items?.length || 0}</b> материалов в реестре</li>
              <li><b>{registry?.excludedTotal || 0}</b> работ и затрат исключено</li>
              <li><b>{certs.length}</b> файлов документов загружено</li>
            </ul>
            <GoldButton onClick={onSearch} disabled={!canSearch || busy} icon={searchPhase === 'searching' ? 'refresh' : 'search'} iconSize={16}>
              {searchPhase === 'searching' ? `Ищем и сопоставляем… ${searchElapsed} с` : 'Найти сертификаты по реестру'}
            </GoldButton>
            {!certs.length && <p className="tom3-modal-note">Сначала добавьте файлы сертификатов и паспортов — поиск идёт по ним.</p>}
            {searchPhase === 'searching' && <p className="tom3-modal-note" aria-live="polite">Читаем PDF, сканы и OCR, сопоставляем с материалами…</p>}
          </div>
        </div>

        {searchError && <p className="tom3-modal-error" role="alert">{searchError}</p>}
        {searchPhase === 'done' && searchResult && (
          <div className="tom3-modal-result">
            <div className="tom3-search-stats">
              <span><b>{searchResult.stats.matched}</b> из {searchResult.stats.items} {plural(searchResult.stats.items, 'материала', 'материалов', 'материалов')} сопоставлено</span>
              <span><b>{searchResult.stats.used}</b> {plural(searchResult.stats.used, 'документ войдёт', 'документа войдут', 'документов войдут')} в том</span>
              <span><b>{searchResult.stats.unmatched}</b> {plural(searchResult.stats.unmatched, 'позиция', 'позиции', 'позиций')} без документа</span>
              {searchResult.stats.unused > 0 && <span><b>{searchResult.stats.unused}</b> {plural(searchResult.stats.unused, 'документ', 'документа', 'документов')} вне реестра</span>}
            </div>
            <ul className="tom3-found">
              {(searchResult.certificates || []).map((c) => (
                <li key={c.index} className={c.matchedCount > 0 ? 'is-ok' : 'is-unused'}>
                  <span className="tom3-found-kind">{c.kind || 'Документ'}</span>
                  <div>
                    <b>{c.number ? `№ ${c.number}` : 'номер не распознан'}</b>
                    <small>{c.name} · {c.pages} стр. · {c.matchedCount > 0 ? `сопоставлено позиций: ${c.matchedCount}` : 'вне реестра — в том не войдёт'}</small>
                  </div>
                </li>
              ))}
            </ul>
            {searchResult.warnings?.length > 0 && (
              <ul className="tom3-warnings">
                {searchResult.warnings.map((w, i) => <li key={i}>{w}</li>)}
              </ul>
            )}
            <div className="tom3-modal-actions">
              <GoldButton onClick={onBuild} disabled={busy} icon={phase === 'building' ? 'refresh' : 'download'} iconSize={16}>
                {phase === 'building' ? `Собираем ТОМ 3… ${buildElapsed} с` : 'Собрать ТОМ 3'}
              </GoldButton>
              <button type="button" className="tom3-ghost" onClick={onClose} disabled={busy}>
                <Icon name="arrow" size={14} /> Закрыть и посмотреть реестр
              </button>
            </div>
            {phase === 'building' && (
              <p className="tom3-build-progress">Сборка: {EMPTY_STEPS[Math.min(Math.max(buildStep, 0), EMPTY_STEPS.length - 1)]}… {buildElapsed} с</p>
            )}
            {buildError && <p className="tom3-modal-error" role="alert">{buildError}</p>}
          </div>
        )}
      </div>
    </div>
  );
}

function RegistryPanel({ registry, searchResult, certsCount, specCount, registryRef, onOpenSearch, onBuild, phase, onRemoveSpec, onRemoveCert }) {
  if (!registry) return null;
  const searched = !!searchResult;
  const byIndex = Object.fromEntries((searchResult?.certificates || []).map((c) => [c.index, c]));
  const items = searchResult?.items || registry.items;
  const stats = searchResult?.stats;
  const excluded = registry.excluded || [];
  return (
    <section className="tom3-registry" ref={registryRef} aria-label="Реестр материалов для сертификатов">
      <div className="tom3-panel-head">
        <div>
          <span className="kicker"><Lamp tone={searched ? 'ok' : 'warn'} size={8} /> ТОМ 3 · реестр документов о качестве</span>
          <h2>Реестр для <em>сертификатов материалов.</em></h2>
          <p>
            Материалы из ведомости, сметы или спецификации — <b>работы и затраты в реестр не попадают</b>. Основание: {specCount} {specCount === 1 ? 'файл' : 'файла'}.
            {searched
              ? ' Документы о качестве подобраны — проверьте статусы и соберите том: титул, реестр, нумерация и сами сертификаты.'
              : ' Нажмите «Поиск сертификатов по реестру» — откроется отдельное окно, в котором добавляются сертификаты и запускается поиск.'}
          </p>
        </div>
        <div className="tom3-stats" role="group" aria-label="Счётчики реестра">
          <div><b>{registry.items.length}</b><span>материалов</span></div>
          <div><b>{registry.excludedTotal}</b><span>работ исключено</span></div>
          <div><b>{searched ? `${stats.matched}/${stats.items}` : '—'}</b><span>сопоставлено</span></div>
          <div><b>{searched ? stats.used : certsCount}</b><span>{searched ? 'док. в томе' : 'файлов сертиф.'}</span></div>
        </div>
      </div>

      <div className="tom3-table-wrap">
        <table className="tom3-table">
          <thead>
            <tr>
              <th>№</th><th>Наименование материала</th><th>Ед.</th><th>Кол-во</th><th>Документ о качестве</th><th>Стр.</th>
            </tr>
          </thead>
          <tbody>
            {items.map((it) => {
              const cert = searched && it.certIndex !== null && it.certIndex !== undefined ? byIndex[it.certIndex] : null;
              const found = !!cert;
              return (
                <tr key={it.id} className={searched && !found ? 'is-unmatched' : ''}>
                  <td className="tom3-num">{it.id}</td>
                  <td>{it.name}</td>
                  <td>{it.unit}</td>
                  <td className="tom3-qty">{fmtQty(it.qty)}</td>
                  <td>{searched ? (found ? <span className="tom3-doc">{cert.kind}{cert.number ? ` № ${cert.number}` : ' б/н'}</span> : <span className="tom3-none">не найден</span>) : <span className="tom3-doc tom3-doc--idle">поиск не запускался</span>}</td>
                  <td>{searched ? (found ? <span className="tom3-pages">по реестру</span> : '—') : '—'}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {items.length > 0 && items.some((it) => searched && (it.certIndex === null || it.certIndex === undefined)) && (
        <p className="tom3-table-note">Строки с пометкой «не найден» останутся в реестре с прочерком в графе «Стр.» — как открытые позиции. Добавьте недостающие сертификаты и повторите поиск.</p>
      )}

      {excluded.length > 0 && (
        <details className="tom3-excluded">
          <summary>Исключено как работы и затраты: {registry.excludedTotal}{registry.excludedTotal > excluded.length ? ` (показаны первые ${excluded.length})` : ''}</summary>
          <ul>
            {excluded.map((w, i) => (
              <li key={`${w.name}-${i}`}><b>{w.name}</b><small>{w.reason || 'работа'} · {fmtQty(w.qty)} {w.unit}</small></li>
            ))}
          </ul>
        </details>
      )}
      {registry.warnings?.length > 0 && (
        <ul className="tom3-warnings">
          {registry.warnings.map((w, i) => <li key={i}>{w}</li>)}
        </ul>
      )}

      <div className="tom3-registry-actions">
        {!searched ? (
          <GoldButton onClick={onOpenSearch} icon="search" iconSize={16}>Поиск сертификатов по реестру</GoldButton>
        ) : (
          <>
            <GoldButton onClick={onBuild} disabled={phase === 'building'} icon={phase === 'building' ? 'refresh' : 'download'} iconSize={16}>
              {phase === 'building' ? 'Собираем ТОМ 3…' : 'Собрать ТОМ 3'}
            </GoldButton>
            <button type="button" className="tom3-ghost" onClick={onOpenSearch} disabled={phase === 'building'}>
              <Icon name="refresh" size={14} /> Изменить сертификаты
            </button>
          </>
        )}
        <span className="tom3-action-hint">
          {searched
            ? `Сопоставлено ${stats.matched} из ${stats.items}${stats.unmatched ? `; без документа: ${stats.unmatched}` : '; все позиции закрыты'}. Документов в томе: ${stats.used} из ${stats.certificates}.`
            : (certsCount ? `Загружено файлов сертификатов: ${certsCount} — откройте окно поиска и нажмите «Найти сертификаты по реестру».` : 'Сертификаты можно добавить в отдельном окне поиска — или заранее в карточке 02.')}
        </span>
      </div>
    </section>
  );
}

function ResultPanel({ result, resultRef }) {
  if (!result) return null;
  const reg = result.registry || [];
  const shown = reg.slice(0, 80);
  return (
    <section className="tom1-result tom2-result tom3-result" ref={resultRef} aria-live="polite">
      <div className="tom1-result-copy">
        <span className="kicker"><Lamp tone="ok" size={8} /> том 3 собран · демо</span>
        <h2>{result.pages} стр. · материалов: {result.items} · документов: {result.stats?.used || 0} · не найдено: {result.unmatched}</h2>
        <p>Объект: {result.object}. Титульный лист, реестр документов о качестве ({result.registryPages} стр.) и {result.stats?.used || 0} документов; сквозная нумерация 1–{result.pages}. Исходные файлы не сохраняются; комплект помечен «ДЕМО».</p>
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
      <details className="tom2-contents tom3-result-registry" open>
        <summary>
          <span>Реестр документов о качестве</span>
          <small>{reg.length} позиций{reg.length > shown.length ? ` · показаны первые ${shown.length}` : ''}</small>
        </summary>
        <div className="tom3-table-wrap tom3-table-wrap--result">
          <table className="tom3-table">
            <thead>
              <tr><th>№</th><th>Наименование материала</th><th>Ед.</th><th>Кол-во</th><th>Документ о качестве</th><th>Стр.</th></tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.no} className={r.found ? '' : 'is-unmatched'}>
                  <td className="tom3-num">{r.no}</td>
                  <td>{r.name}</td>
                  <td>{r.unit}</td>
                  <td className="tom3-qty">{fmtQty(r.qty)}</td>
                  <td>{r.found ? <span className="tom3-doc">{r.document}</span> : <span className="tom3-none">не найден</span>}</td>
                  <td>{r.found ? <span className="tom3-pages">{r.pages}</span> : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {reg.length > shown.length && <p className="tom3-table-note">Показаны первые {shown.length} из {reg.length} позиций — полный реестр в PDF.</p>}
      </details>
      {result.certificates?.length > 0 && (
        <details className="tom2-contents tom3-files-summary" open>
          <summary>
            <span>Документы о качестве в томе</span>
            <small>{result.certificates.length} док. · {result.stats?.certPages || 0} стр.</small>
          </summary>
          <ul>
            {result.certificates.map((c, i) => (
              <li key={`${c.name}-${i}`}>
                <b>{c.name}</b>
                <span>{c.kind}{c.number ? ` № ${c.number}` : ' б/н'} · стр. {c.start === c.end ? c.start : `${c.start}–${c.end}`} · сопоставлено позиций: {c.matchedCount}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
      {result.unusedCertificates?.length > 0 && (
        <p className="tom3-table-note">Вне реестра (в том не вошли): {result.unusedCertificates.join('; ')}.</p>
      )}
    </section>
  );
}

export default function Tom3AI() {
  const compact = useMedia('(max-width: 1180px)');
  const { activeProject: p, navigate } = useAtlas();
  const defaultObject = p ? (String(p.subtitle || '').includes('Воронеж') ? `${p.title}, г. Воронеж` : p.title) : '';
  const [specFiles, setSpecFiles] = useState([]);
  const [regPhase, setRegPhase] = useState('idle');
  const [regError, setRegError] = useState('');
  const [specError, setSpecError] = useState('');
  const [registry, setRegistry] = useState(null);
  const [certs, setCerts] = useState([]);
  const [certError, setCertError] = useState('');
  const [searchPhase, setSearchPhase] = useState('idle');
  const [searchResult, setSearchResult] = useState(null);
  const [searchError, setSearchError] = useState('');
  const [searchElapsed, setSearchElapsed] = useState(0);
  const [phase, setPhase] = useState('idle');
  const [buildStep, setBuildStep] = useState(-1);
  const [buildElapsed, setBuildElapsed] = useState(0);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const [objectName, setObjectName] = useState(defaultObject);
  const [year, setYear] = useState(String(new Date().getFullYear()));
  const [organization, setOrganization] = useState('');
  const [modalOpen, setModalOpen] = useState(false);

  const regRunRef = useRef(0);
  const searchRunRef = useRef(0);
  const runRef = useRef(0);
  const registryRef = useRef(null);
  const resultRef = useRef(null);
  const objectTouched = useRef(false);

  useEffect(() => () => { regRunRef.current += 1; searchRunRef.current += 1; runRef.current += 1; }, []);
  useEffect(() => {
    if (!objectTouched.current && defaultObject) setObjectName(defaultObject);
  }, [defaultObject]);

  const resetDownstream = () => {
    searchRunRef.current += 1;
    runRef.current += 1;
    setSearchResult(null); setSearchPhase('idle'); setSearchError(''); setSearchElapsed(0);
    setResult(null); setPhase('idle'); setBuildStep(-1); setBuildElapsed(0); setError('');
  };

  // ── Ведомость / смета / спецификация ─────────────────────────────────────
  async function runRegistry(nextFiles) {
    const token = ++regRunRef.current;
    resetDownstream();
    setRegistry(null); setRegError(''); setRegPhase('analyzing');
    try {
      const packed = await packFiles(nextFiles);
      const r = await api('/api/tom3/registry', { method: 'POST', body: { files: packed } });
      if (regRunRef.current !== token) return;
      setRegistry(r); setRegPhase('done');
      setTimeout(() => registryRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 220);
    } catch (e) {
      if (regRunRef.current !== token) return;
      setRegPhase('error'); setRegError(e.message || 'Не удалось разобрать ведомость.');
    }
  }

  const addSpecFiles = (kind, fileList) => {
    const incoming = Array.from(fileList || []);
    const next = [...specFiles];
    let total = specFiles.reduce((n, f) => n + f.size, 0);
    let err = '';
    for (const f of incoming) {
      if (!SPEC_EXT.includes(extOf(f.name))) {
        err = err || `Не поддержан формат: ${f.name}. Нужны ведомость, смета или спецификация (XLSX, CSV, DOCX, PDF, фото).`;
        continue;
      }
      if (f.size > MAX_FILE) { err = `«${f.name}» больше 25 МБ — сожмите файл или разделите его.`; continue; }
      if (next.some((x) => x.name === f.name && x.size === f.size)) continue;
      if (next.length >= MAX_SPEC) { err = `Слишком много файлов ведомости: лимит ${MAX_SPEC}.`; break; }
      if (total + f.size > MAX_TOTAL) { err = 'Суммарный размер файлов ведомости больше 60 МБ — уменьшите набор.'; break; }
      total += f.size; next.push(f);
    }
    if (next.length !== specFiles.length) {
      setSpecFiles(next);
      setSpecError(err);
      runRegistry(next);
    } else {
      setSpecError(err || 'Файлы не добавлены.');
    }
  };
  const removeSpec = (kind, index) => {
    const next = specFiles.filter((_, i) => i !== index);
    setSpecFiles(next);
    setSpecError('');
    resetDownstream();
    if (next.length) runRegistry(next);
    else { regRunRef.current += 1; setRegistry(null); setRegPhase('idle'); setRegError(''); }
  };

  // ── Сертификаты ──────────────────────────────────────────────────────────
  const addCerts = (kind, fileList) => {
    const incoming = Array.from(fileList || []);
    const next = [...certs];
    let total = certs.reduce((n, f) => n + f.size, 0);
    let err = '';
    for (const f of incoming) {
      if (!CERT_EXT.includes(extOf(f.name))) {
        err = err || `Не поддержан формат: ${f.name}. Сертификаты и паспорта — PDF, JPG/PNG, TIFF.`;
        continue;
      }
      if (f.size > MAX_FILE) { err = `«${f.name}» больше 25 МБ — сожмите файл.`; continue; }
      if (next.some((x) => x.name === f.name && x.size === f.size)) continue;
      if (next.length >= MAX_CERTS) { err = `Слишком много сертификатов: лимит ${MAX_CERTS} файлов.`; break; }
      if (total + f.size > MAX_TOTAL) { err = 'Суммарный размер сертификатов больше 60 МБ — уменьшите набор.'; break; }
      total += f.size; next.push(f);
    }
    if (next.length !== certs.length) {
      setCerts(next);
      setSearchResult(null); setSearchPhase('idle'); setSearchError('');
      setResult(null); setPhase('idle'); setError('');
      searchRunRef.current += 1;
      runRef.current += 1;
    }
    setCertError(err);
  };
  const removeCert = (kind, index) => {
    setCerts((prev) => prev.filter((_, i) => i !== index));
    setSearchResult(null); setSearchPhase('idle'); setSearchError('');
    setResult(null); setPhase('idle'); setError('');
    searchRunRef.current += 1;
    runRef.current += 1;
  };

  // ── Поиск сертификатов по реестру ────────────────────────────────────────
  const canSearch = !!registry && registry.items?.length > 0 && certs.length > 0;
  async function runSearch() {
    if (!canSearch || searchPhase === 'searching') return;
    const token = ++searchRunRef.current;
    setSearchPhase('searching'); setSearchError(''); setSearchElapsed(0);
    const started = Date.now();
    const timer = setInterval(() => {
      if (searchRunRef.current === token) setSearchElapsed(Math.floor((Date.now() - started) / 1000));
    }, 1000);
    try {
      const certPayload = await packFiles(certs);
      const its = registry.items.map(({ id, name, unit, qty }) => ({ id, name, unit, qty }));
      const r = await api('/api/tom3/search', { method: 'POST', body: { items: its, certificates: certPayload } });
      if (searchRunRef.current !== token) return;
      setSearchResult(r); setSearchPhase('done');
    } catch (e) {
      if (searchRunRef.current !== token) return;
      setSearchPhase('error'); setSearchError(e.message || 'Не удалось выполнить поиск сертификатов.');
    } finally {
      clearInterval(timer);
    }
  }

  // ── Сборка тома ──────────────────────────────────────────────────────────
  async function runBuild() {
    if (phase === 'building' || !registry || !searchResult || searchPhase === 'searching') return;
    const token = ++runRef.current;
    setError(''); setResult(null); setPhase('building'); setBuildStep(0); setBuildElapsed(0);
    const started = Date.now();
    const timer = setInterval(() => {
      if (runRef.current === token) {
        setBuildStep((s) => Math.min(s + 1, EMPTY_STEPS.length - 2));
        setBuildElapsed(Math.floor((Date.now() - started) / 1000));
      }
    }, 900);
    try {
      const certPayload = await packFiles(certs);
      const its = registry.items.map(({ id, name, unit, qty }) => ({ id, name, unit, qty }));
      const r = await api('/api/tom3/build', {
        method: 'POST',
        body: {
          items: its,
          certificates: certPayload,
          options: {
            object: objectName, year, organization,
            specFiles: registry.stats?.files || specFiles.length,
            worksExcluded: registry.excludedTotal || 0,
          },
        },
      });
      if (runRef.current !== token) return;
      setResult(r); setPhase('done'); setBuildStep(EMPTY_STEPS.length - 1);
      setModalOpen(false);
      setTimeout(() => resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 220);
    } catch (e) {
      if (runRef.current !== token) return;
      setError(e.message || 'Не удалось собрать Том 3.'); setPhase('error');
    } finally {
      clearInterval(timer);
    }
  }

  const openModal = () => { if (registry) setModalOpen(true); };
  const barAction = () => {
    if (phase === 'building' || searchPhase === 'searching') return;
    if (searchResult) runBuild();
    else if (registry) setModalOpen(true);
  };

  const backHref = `/projects/${p?.id || 'school'}`;
  const go = (to) => (e) => { if (e) e.preventDefault(); navigate(to); };
  const ready = { registry: !!registry, search: !!searchResult && searchResult.stats.matched > 0, searched: !!searchResult };
  const specTotal = specFiles.reduce((n, f) => n + f.size, 0);
  const certTotal = certs.reduce((n, f) => n + f.size, 0);

  const cards = (isCompact) => (
    <>
      <SpecCard files={specFiles} total={specTotal} regPhase={regPhase} stats={registry?.stats} error={specError} onAdd={addSpecFiles} onRemove={removeSpec}
        onDropFiles={addSpecFiles} disabled={regPhase === 'analyzing'} />
      <CertsCard files={certs} total={certTotal} onAdd={addCerts} onRemove={removeCert} onDropFiles={addCerts}
        disabled={phase === 'building' || searchPhase === 'searching'} />
      <PassportCard objectName={objectName} setObjectName={(v) => { objectTouched.current = true; setObjectName(v); }}
        year={year} setYear={setYear} organization={organization} setOrganization={setOrganization} />
      <OutputCard3 ready={ready} searched={!!searchResult} />
      <BuildBar3 compact={isCompact} phase={phase} buildStep={buildStep} buildElapsed={buildElapsed}
        searchPhase={searchPhase} searchElapsed={searchElapsed} regPhase={regPhase} registry={registry}
        searchResult={searchResult} result={result} onAction={barAction} />
    </>
  );

  const bannerReady = searchResult ? '1' : registry ? '2' : '0';

  return (
    <div className="tom1-page tom2-page tom3-page">
      <h1 className="sr-only">Том 3. Сертификаты и паспорта — ведомость, реестр документов о качестве, поиск сертификатов, нумерация</h1>

      {compact ? (
        <section className="tom2-compact tom3-compact" aria-label="Демо-сборка Тома 3">
          <div className="tom2-compact-head tom3-compact-head">
            <span className="kicker">Демо-сборка · Том 3</span>
            <h2>Сертификаты и <em>паспорта.</em></h2>
            <p>Загрузите ведомость, смету или спецификацию — материалы попадут в реестр (без работ), а сертификаты найдём по реестру в отдельном окне.</p>
          </div>
          <div className="tom2-compact-banner" data-ready={bannerReady}>
            <Scene />
          </div>
          <div className="tom2-compact-panels">{cards(true)}</div>
        </section>
      ) : (
        <section className={`tom2-stage${phase === 'building' ? ' is-building' : ''}`} data-ready={bannerReady} aria-label="Демо-сборка Тома 3">
          <Scene />
          {phase === 'building' && <div className="tom2-scan" aria-hidden="true" />}
          <div className="tom2-caption">
            <span>ТОМ 3</span><i>СЕРТИФИКАТЫ И ПАСПОРТА</i><small>ДЕМО-СБОРКА</small>
          </div>
          <div className="tom2-panels">{cards(false)}</div>
        </section>
      )}

      {regError && (
        <section className="tom1-result tom1-result--error tom3-reg-error" role="alert">
          <div className="tom1-result-copy">
            <span className="kicker"><Lamp tone="warn" size={8} /> ведомость не разобрана</span>
            <h2>Не удалось получить материалы</h2>
            <p>{regError}</p>
          </div>
        </section>
      )}

      <RegistryPanel registry={registry} searchResult={searchResult} certsCount={certs.length} specCount={specFiles.length}
        registryRef={registryRef} onOpenSearch={openModal} onBuild={runBuild} phase={phase} />

      {(certError && !modalOpen) && <p className="tom3-inline-error" role="alert">{certError}</p>}

      {error && (
        <section className="tom1-result tom1-result--error" role="alert">
          <div className="tom1-result-copy">
            <span className="kicker"><Lamp tone="warn" size={8} /> сборка не выполнена</span>
            <h2>Не удалось собрать Том 3</h2>
            <p>{error}</p>
          </div>
        </section>
      )}

      <ResultPanel result={result} resultRef={resultRef} />

      <SearchModal modalOpen={modalOpen} onClose={() => setModalOpen(false)} registry={registry} certs={certs}
        certBytes={certTotal} addCerts={addCerts} removeCert={removeCert} addCertsFromDrop={addCerts}
        searchPhase={searchPhase} searchResult={searchResult} searchError={searchError} searchElapsed={searchElapsed}
        phase={phase} buildStep={buildStep} buildElapsed={buildElapsed} buildError={error} onSearch={runSearch}
        onBuild={runBuild} canSearch={canSearch} />

      <section className="hb hb--features tom1-how">
        <div className="hb-inner">
          <div className="hb-head">
            <div>
              <span className="kicker">как это работает</span>
              <h2>Материалы — в реестр, <em>сертификаты — по реестру.</em></h2>
            </div>
            <p className="hb-lead">Демо-движок разбирает ведомость, смету или спецификацию, отделяет материалы от работ и затрат, собирает реестр документов о качестве и ищет к каждой позиции сертификат, декларацию или паспорт среди загруженных файлов. Затем делает титул, нумерацию и том целиком.</p>
          </div>
          <div className="feature-grid">
            <article className="feature-card">
              <span className="f-num">01</span>
              <div className="f-icon"><Icon name="layers" size={26} /></div>
              <h3>Ведомость → материалы</h3>
              <p>XLSX, CSV, DOCX, PDF и фото таблицы (OCR). «Монтаж кабеля», «Прокладка в гофре», «Устройство основания», «Пусконаладочные работы» — это работы, они в реестр не идут. «Устройство защитного отключения» и «Прокладка резиновая» остаются материалами.</p>
              <div className="f-tag"><Lamp tone="ok" size={8} /> работы исключаются с причиной</div>
            </article>
            <article className="feature-card feature-card--gold">
              <span className="f-num">02</span>
              <div className="f-icon"><Icon name="search" size={26} /></div>
              <h3>Поиск по реестру</h3>
              <p>В отдельном окне добавьте сертификаты, декларации и паспорта. Движок читает PDF или сканы (OCR), определяет вид и номер документа и сопоставляет с материалами по марке и названию. Поиск — только по загруженным файлам, без интернета.</p>
              <div className="f-tag"><Lamp tone="ok" size={8} /> PDF · сканы · OCR</div>
            </article>
            <article className="feature-card">
              <span className="f-num">03</span>
              <div className="f-icon"><Icon name="book" size={26} /></div>
              <h3>Реестр, титул, номера</h3>
              <p>Реестр документов о качестве с номерами и диапазонами страниц, титульный лист «ТОМ 3 · Сертификаты и паспорта», сквозная нумерация и маркировка «ДЕМО». Позиции без документа остаются открытыми с пометкой «не найден». Скачивание — одним PDF или ZIP.</p>
              <div className="f-tag"><Lamp tone="warn" size={8} /> демо · не официальная ИД</div>
            </article>
          </div>
        </div>
      </section>

      <div className="tom1-foothold">
        <div className="tom1-footnote">
          <span><Lamp tone="warn" size={8} /> Демо-движок: материалы и работы разделяются по правилам; поиск сертификатов идёт только по загруженным файлам (интернет не используется). Проверьте реестр и сопоставление. Исходные файлы не сохраняются. Комплект помечен «ДЕМО».</span>
          <a className="text-link" href={backHref} onClick={go(backHref)}>К объекту <Icon name="arrow" size={14} /></a>
        </div>
      </div>
    </div>
  );
}
