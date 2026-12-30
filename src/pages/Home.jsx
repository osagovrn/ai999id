import React, { useEffect, useState } from 'react';
import { useAtlas } from '../context.js';
import { volumeHref as volumeLink } from '../volumeLinks.js';
import { useMedia } from '../useMedia.js';
import { Icon, Sparkle, GoldButton, Lamp } from '../icons.jsx';
import { PromoBar } from '../components/PromoBar.jsx';

const SUB = {
  acts: 'АОСР, АКТЫ СКРЫТЫХ РАБОТ',
  schemes: 'ИСПОЛНИТЕЛЬНЫЕ СХЕМЫ',
  certificates: 'ПАСПОРТА И СЕРТИФИКАТЫ',
};
const STATUS_WORD = { acts: 'ПРОВЕРЕНО', schemes: 'СОГЛАСОВАНО', certificates: 'ПРОВЕРЕНО' };
const plural = (n, one, few, many) => {
  const m10 = n % 10, m100 = n % 100;
  if (m10 === 1 && m100 !== 11) return one;
  if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return few;
  return many;
};

// Лампы на городской сцене: координаты исходного макета 1344×756.
// Они пульсируют поверх вшитых в фон светильников.
const CITY_LAMPS = [
  { x: 378, y: 239, size: 72, color: 'green', delay: '-0.4s', dur: '3.8s' },
  { x: 960, y: 233, size: 72, color: 'green', delay: '-1.5s', dur: '4.4s' },
  { x: 984, y: 248, size: 58, color: 'amber', delay: '-0.9s', dur: '3.2s' },
  { x: 993, y: 578, size: 72, color: 'green', delay: '-2.1s', dur: '4.1s' },
  { x: 1022, y: 580, size: 58, color: 'amber', delay: '-1.6s', dur: '3.5s' },
];

function lampDesktopStyle(l) {
  return {
    left: `calc(${l.x - l.size / 2} * var(--u))`,
    top: `calc(${l.y - 52 - l.size / 2} * var(--u))`,
    width: `calc(${l.size} * var(--u))`,
    animationDelay: l.delay,
    animationDuration: l.dur,
  };
}
function lampCompactStyle(l) {
  // compact-city = city-mobile.webp (кроп 490×586 из сцены: x 440…930, y 170…756)
  return {
    left: `${((l.x - l.size / 2 - 440) / 490) * 100}%`,
    top: `${((l.y - l.size / 2 - 170) / 586) * 100}%`,
    width: `${(l.size / 490) * 100}%`,
    animationDelay: l.delay,
    animationDuration: l.dur,
  };
}

function CurrentField({ mobile = false }) {
  return (
    <div className={`city-current ${mobile ? 'city-current--mobile' : ''}`} aria-hidden="true">
      <i /><i /><i /><i /><i /><i />
    </div>
  );
}
function CityLamps({ mobile = false }) {
  const list = mobile ? CITY_LAMPS.filter((l) => l.x > 470 && l.x < 900 && l.y > 100 && l.y < 720) : CITY_LAMPS;
  return list.map((l, i) => (
    <span key={i} aria-hidden="true" className={`city-lamp city-lamp--${l.color}`} style={mobile ? lampCompactStyle(l) : lampDesktopStyle(l)} />
  ));
}

// координаты HUD в системе исходного макета 1344×756; шапка 52px вырезана из фона
const BOX = {
  acts: [225, 159, 160, 64],
  schemes: [966, 151, 169, 64],
  center: [557, 206, 231, 50],
  creator: [557, 470, 231, 42],
  certificates: [1005, 497, 213, 66],
  audit: [18, 578, 292, 121],
  object: [1115, 709, 206, 38],
  status: [1182, 70, 142, 31],
  zoom: [23, 703, 54, 33],
  layerbtn: [86, 703, 31, 33],
  layers: [125, 703, 179, 33],
};
function place([x, y, w, h]) {
  return {
    left: `calc(${x - 1} * var(--u))`,
    top: `calc(${y - 1 - 52} * var(--u))`,
    width: `calc(${w + 2} * var(--u))`,
    height: `calc(${h + 2} * var(--u))`,
  };
}

function Radar() {
  return (
    <svg className="cmd-radar" viewBox="0 0 100 100" aria-hidden="true">
      <g fill="none" stroke="currentColor" strokeWidth=".7" opacity=".45">
        <circle cx="50" cy="50" r="46" /><circle cx="50" cy="50" r="35" /><circle cx="50" cy="50" r="24" /><circle cx="50" cy="50" r="13" />
        <path d="M50 2v96M2 50h96M18 18l64 64M82 18 18 82" />
        <path d="M50 50 84 28" />
      </g>
      <polyline points="8,58 25,50 36,64 46,40 57,52 69,44 92,49" fill="none" stroke="currentColor" strokeWidth="1.1" opacity=".95" />
      <circle cx="46" cy="40" r="2.2" fill="currentColor" />
    </svg>
  );
}

// Сайт заработает 8 апреля 2027 года в 00:00 по Москве (UTC+3). Смещение задано
// явно, чтобы отсчёт не зависел от часового пояса устройства.
const LAUNCH_AT = new Date('2027-04-08T00:00:00+03:00').getTime();

function pad2(n) {
  return String(n).padStart(2, '0');
}

function countdown(ms) {
  const left = Math.max(0, ms);
  return {
    days: Math.floor(left / 86400000),
    hours: Math.floor(left / 3600000) % 24,
    minutes: Math.floor(left / 60000) % 60,
    seconds: Math.floor(left / 1000) % 60,
  };
}

function HomeNotice({ className = '' }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  const left = countdown(LAUNCH_AT - now);
  const launched = LAUNCH_AT - now <= 0;
  const timerLabel = launched
    ? 'Сайт запущен 8 апреля 2027 года'
    : `До запуска сайта: ${left.days} дн ${left.hours} ч ${left.minutes} мин ${left.seconds} сек`;
  return (
    <div className={`home-notice ${className}`} role="note" aria-label="Статус сайта">
      <div className="home-notice-lead">
        <span className="home-notice-dot" aria-hidden="true" />
        <span className="home-notice-main">Сайт дорабатывается и тестируется</span>
        <span className="home-notice-sep" aria-hidden="true" />
        <span className="home-notice-sub">{launched ? 'Запущен · 8 апреля 2027' : 'Заработает 8 апреля 2027'}</span>
      </div>
      <div className="home-notice-timer" role="timer" aria-label={timerLabel}>
        <span className="hn-cell"><b>{left.days}</b><i>дн</i></span>
        <span className="hn-colon" aria-hidden="true">:</span>
        <span className="hn-cell"><b>{pad2(left.hours)}</b><i>ч</i></span>
        <span className="hn-colon" aria-hidden="true">:</span>
        <span className="hn-cell"><b>{pad2(left.minutes)}</b><i>мин</i></span>
        <span className="hn-colon" aria-hidden="true">:</span>
        <span className="hn-cell"><b>{pad2(left.seconds)}</b><i>сек</i></span>
      </div>
    </div>
  );
}

const HELP_SECTIONS = ['СОТ', 'ОПС', 'СКС', 'ЛВС', 'СОУЭ', 'СКУД', 'МГН', 'ДС', 'ТВ', 'РД'];

function HomeHelp({ compact = false }) {
  return (
    <div className={`home-help ${compact ? 'home-help--compact' : ''}`} role="note"
      aria-label="Срочная помощь: телефон +7 950 767-85-75, Евгений. Разделы: СОТ, ОПС, СКС, ЛВС, СОУЭ, СКУД, МГН, ДС, ТВ, РД и другие.">
      <div className="home-help-lead">
        <span className="home-help-badge">Срочная помощь</span>
        <span className="home-help-tel">
          <span className="home-help-tel-label">тел.:</span>
          <a className="home-help-phone" href="tel:+79507678575" aria-label="Позвонить Евгению: +7 950 767-85-75">+7 950 767-85-75</a>
        </span>
        <span className="home-help-name">Евгений</span>
        <a className="home-help-more" href="/services">Услуги и цены →</a>
      </div>
      <div className="home-help-sections">
        <b>Разделы:</b>
        <span className="home-help-list">{HELP_SECTIONS.join(' · ')} · и др.</span>
      </div>
    </div>
  );
}

function CommandHero({ project: p, projects, onVolume, onAssemble, navigate }) {
  const [zoom, setZoom] = useState(1);
  const [layersOpen, setLayersOpen] = useState(false);
  useEffect(() => {
    if (!layersOpen) return undefined;
    const onKey = (e) => { if (e.key === 'Escape') setLayersOpen(false); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [layersOpen]);
  const vols = Object.fromEntries(p.volumes.map((v) => [v.id, v]));
  const openVolume = (id) => onVolume(id);
  const go = (to) => (e) => { if (e) e.preventDefault(); navigate(to); };

  return (
    <section className="command-hero" aria-label="Пульт объектов AI-ИД">
      <div className="command-stage">
        <div className="command-scene" style={{ transform: `scale(${zoom})` }}>
          <img className="command-city" src="/assets/city-command.webp" width="1344" height="704" alt="" draggable="false" />
          <div className="cmd-shade" aria-hidden="true" />
          <CurrentField />
          <CityLamps />

          <span className="cmd-status" style={place(BOX.status)}>
            <i className="hud-lamp hud-lamp--ok" /> КОНТУР: СТАТУС АКТИВЕН
          </span>

          {['acts', 'schemes', 'certificates'].map((id, i) => {
            const v = vols[id];
            return (
              <button type="button" key={id} className={`cmd-card cmd-card--${id}`} style={place(BOX[id])} onClick={() => openVolume(id)} aria-label={`Открыть ${v.name}, ${v.pages} страниц`}>
                <b>{i + 1} ТОМ — {v.name}</b>
                <span>{v.heroSub || SUB[id]}</span>
                <span>{v.pages} СТР. • {v.heroStatus || STATUS_WORD[id]}</span>
              </button>
            );
          })}

          <button type="button" className="cmd-plaque" style={place(BOX.center)} onClick={onAssemble} aria-label="Собрать сводную ИД">
            <b>СВОДНАЯ ИД</b>
            <span>ИТОГОВЫЙ КОМПЛЕКС • ГОТОВ К ВЫГРУЗКЕ</span>
          </button>
          <a className="cmd-creator" style={place(BOX.creator)} href="https://greendew.ru/" target="_blank" rel="noopener noreferrer"
            aria-label="Сайт создаёт GREENDEW — greendew.ru (откроется в новой вкладке)">
            <span>САЙТ СОЗДАЁТ:</span>
            <b>GREENDEW</b>
          </a>

          <a className="cmd-audit" href="/audit" style={place(BOX.audit)} onClick={go('/audit')}>
            <div className="cmd-audit-head"><b>AI-АУДИТ: РД / СНИП / СП</b><span><i className="hud-lamp hud-lamp--ok" /><i className="hud-lamp hud-lamp--warn" /></span></div>
            <div className="cmd-audit-lines">
              <span>СП 48.13330.2019 · {p.audit.errors === 0 ? 'ОТКЛОНЕНИЙ НЕТ' : `${p.audit.errors} ОТКЛОНЕНИЙ`}</span>
              <span>СНиП · АНАЛИЗ ЗАВЕРШЁН</span>
              <span>РАБОЧАЯ ДОКУМЕНТАЦИЯ · {p.audit.score}%</span>
              <span>ОШИБОК: {p.audit.errors} · ОТКРЫТО: {p.audit.open}</span>
            </div>
            <Radar />
          </a>

          <a className="cmd-object" href={`/projects/${p.id}`} style={place(BOX.object)} onClick={go(`/projects/${p.id}`)}>
            <Icon name="box" size="1em" /> <span>ОБЪЕКТ: {p.short} · {p.code}</span>
          </a>

          <div className="cmd-zoom" style={place(BOX.zoom)} role="group" aria-label="Масштаб города">
            <button type="button" onClick={() => setZoom(1.03)} disabled={zoom >= 1.03} aria-label="Приблизить сцену">+</button>
            <button type="button" onClick={() => setZoom(1)} disabled={zoom <= 1} aria-label="Показать сцену целиком">−</button>
          </div>
          <button type="button" className="cmd-layerbtn" style={place(BOX.layerbtn)} aria-label="Слои карты" aria-expanded={layersOpen} onClick={() => setLayersOpen((v) => !v)}>
            <Icon name="compass" size="1em" />
          </button>
          <button type="button" className="cmd-layers" style={place(BOX.layers)} aria-expanded={layersOpen} onClick={() => setLayersOpen((v) => !v)}>
            <Icon name="layers" size="1em" /> <span>СЛОИ: ТОМА / СНИП / СЕТИ</span>
          </button>
        </div>

        <div className="home-notice-stack">
          <PromoBar />
          <HomeNotice />
          <HomeHelp />
        </div>

        {layersOpen && (
          <>
            <button type="button" className="cmd-layer-catch" aria-label="Закрыть слои" onClick={() => setLayersOpen(false)} />
            <div className="cmd-layer-menu" role="dialog" aria-label="Слои карты">
              <span className="cmd-layer-title">Слои карты</span>
              <a href="/projects" onClick={go('/projects')}><span>01</span><div><b>ТОМА</b><small>{projects.length} {plural(projects.length, 'объект', 'объекта', 'объектов')} · {projects.reduce((n, x) => n + x.volumes.length, 0)} {plural(projects.reduce((n, x) => n + x.volumes.length, 0), 'том', 'тома', 'томов')}</small></div><Icon name="arrow" size={14} /></a>
              <a href="/library" onClick={go('/library')}><span>02</span><div><b>СНИП</b><small>5 нормативов · 4 правила методики</small></div><Icon name="arrow" size={14} /></a>
              <a href="/audit" onClick={go('/audit')}><span>03</span><div><b>СЕТИ</b><small>ИИ-аудит · {p.checkedPages} стр. под проверкой</small></div><Icon name="arrow" size={14} /></a>
              <p>Слои показывают, из чего собран свод. Выберите раздел, чтобы открыть детали.</p>
            </div>
          </>
        )}
      </div>
    </section>
  );
}

function CompactHero({ project: p, projects, selectedPid, onSelect, onVolume, onAssemble, navigate }) {
  const vols = p.volumes;
  const go = (to) => (e) => { if (e) e.preventDefault(); navigate(to); };
  return (
    <section className="compact-command" aria-label="Пульт объектов AI-ИД">
      <div className="compact-toolbar">
        <div className="compact-objects" role="group" aria-label="Объект в контуре">
          {projects.map((x) => (
            <button type="button" key={x.id} className={x.id === selectedPid ? 'is-active' : ''} aria-pressed={x.id === selectedPid} onClick={() => onSelect(x.id)}>
              <span>{x.index}</span>{x.short}
            </button>
          ))}
        </div>
        <a className="compact-audit" href="/audit" onClick={go('/audit')} aria-label="Открыть ИИ-аудит">
          <span className="audit-dot" aria-hidden="true" />
          <span className="ca-long">AI-АУДИТ: РД / СНИП / СП</span>
          <span className="ca-short">AI-АУДИТ</span>
        </a>
      </div>
      <div className="compact-city">
        <img src="/assets/city-mobile.webp" width="490" height="586" alt="Изометрический город комплектов исполнительной документации" />
        <CurrentField mobile />
        <CityLamps mobile />
        <button type="button" className="compact-plaque" onClick={onAssemble} aria-label="Собрать сводную ИД">
          <b>СВОДНАЯ ИД</b>
          <span>ИТОГОВЫЙ КОМПЛЕКС • ГОТОВ К ВЫГРУЗКЕ</span>
        </button>
        <a className="compact-creator" href="https://greendew.ru/" target="_blank" rel="noopener noreferrer"
          aria-label="Сайт создаёт GREENDEW — greendew.ru (откроется в новой вкладке)">
          <span>САЙТ СОЗДАЁТ:</span>
          <b>GREENDEW</b>
        </a>
        <HomeNotice className="home-notice--compact" />
      </div>
      <div className="compact-hud">
        <HomeHelp compact />
        <PromoBar compact />
        <h1>Город документов. <em>Один точный свод.</em></h1>
        <p className="compact-lead">Опись, рабочая документация и реестр сертификатов — независимые тома. Это демонстрационный пример: соберите нужный том отдельно или сшейте выбранные в сводную ИД.</p>
        <div className="compact-actions">
          <GoldButton onClick={onAssemble} icon="file" iconSize={16}>Собрать сводную ИД</GoldButton>
          <a className="btn btn-gold" href={`/projects/${p.id}`} onClick={go(`/projects/${p.id}`)}>Карточка объекта <Icon name="arrow" size={15} /></a>
        </div>
        <div className="compact-metrics">
          <div><b>{p.checkedPages}</b><span>страниц</span></div>
          <div><b>{p.audit.score}</b><span>индекс доверия</span></div>
          <div><b>{p.open}</b><span>открыто</span></div>
        </div>
        <div className="compact-vols">
          {vols.map((v) => (
            <button type="button" key={v.id} onClick={() => onVolume(v.id)}>
              <span className="cv-num">{v.order}</span>
              <span className="cv-copy"><b>{v.name}</b><small>{v.pages} стр. · {v.progress}% готово</small></span>
              <Icon name="arrow" size={16} />
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}

export default function Home() {
  const a = useAtlas();
  const { activeProject: p, projects, selectedPid, setSelectedPid, navigate, openAssemble, assembling } = a;
  const compact = useMedia('(max-width: 1180px)');
  if (!p) return null;
  const go = (to) => (e) => { if (e) e.preventDefault(); navigate(to); };
  // Тома 1, 2 и 3 ведут на светлые AI-страницы; старые страницы томов остаются техническими.
  const volumeHref = (id) => volumeLink(p.id, id);
  const totalPages = projects.reduce((n, x) => n + x.checkedPages, 0);
  const totalVolumes = projects.reduce((n, x) => n + x.volumes.length, 0);
  const goAudit = (e) => { e.preventDefault(); navigate('/audit'); };

  return (
    <div className="home">
      {compact ? (
        <CompactHero project={p} projects={projects} selectedPid={selectedPid} onSelect={setSelectedPid} onVolume={(id) => navigate(volumeHref(id))} onAssemble={() => openAssemble(p.id)} navigate={navigate} />
      ) : (
        <>
          <h1 className="sr-only">AI-ИД — исполнительная документация под ключ: независимые тома и сводная ИД</h1>
          <CommandHero project={p} projects={projects} onVolume={(id) => navigate(volumeHref(id))} onAssemble={() => openAssemble(p.id)} navigate={navigate} />
        </>
      )}

      <section className="hb hb--state">
        <div className="hb-inner">
          <div className="hb-head">
            <div>
              <span className="kicker">01 / состояние контура</span>
              <h2>Город документов — <em>под контролем.</em></h2>
            </div>
            <p className="hb-lead">{projects.length === 1 ? 'Демонстрационный комплект школы' : `${projects.length} объекта`}, {totalVolumes} {plural(totalVolumes, 'независимый том', 'независимых тома', 'независимых томов')} и {totalPages.toLocaleString('ru-RU')} {plural(totalPages, 'страница', 'страницы', 'страниц')} под аудитом. Выберите объект, откройте нужный том или соберите сводную из нескольких частей.</p>
          </div>

          <div className="state-grid">
            <div className="state-stats">
              <div><b>{projects.length}</b><span>{plural(projects.length, 'объект', 'объекта', 'объектов')} в контуре</span></div>
              <div><b>{totalVolumes}</b><span>{plural(totalVolumes, 'том', 'тома', 'томов')} в комплекте</span></div>
              <div><b>{totalPages.toLocaleString('ru-RU')}</b><span>{plural(totalPages, 'страница', 'страницы', 'страниц')} под аудитом</span></div>
              <div><b>{projects.reduce((n, x) => n + x.open, 0)}</b><span>{plural(projects.reduce((n, x) => n + x.open, 0), 'открытая позиция', 'открытые позиции', 'открытых позиций')}</span></div>
            </div>
            <div className="state-objects">
              <span className="micro">Активный объект</span>
              {projects.map((x) => (
                <button type="button" key={x.id} className={x.id === selectedPid ? 'is-active' : ''} onClick={() => setSelectedPid(x.id)}>
                  <span className="so-index">{x.index}</span>
                  <span className="so-copy"><b>{x.short}</b><small>{x.code} · {x.checkedPages} стр.</small></span>
                  <Lamp tone={x.open ? 'warn' : 'ok'} size={8} />
                </button>
              ))}
            </div>
          </div>

          <div className="state-bottom">
            <div className="state-audit">
              <div className="mini-gauge" style={{ '--score': `${p.audit.score * 3.6}deg` }}><span>{p.audit.score}</span></div>
              <div><span className="micro">ИИ-аудит · {p.short}</span><b>{p.audit.errors === 0 ? 'Критических ошибок нет' : `${p.audit.errors} ошибок`}</b><small>{p.open > 0 ? `${p.open} ${plural(p.open, 'открытая позиция', 'открытые позиции', 'открытых позиций')} · ${p.checkedPages} стр. проверено` : `Все позиции закрыты · ${p.checkedPages} стр. проверено`}</small></div>
              <button type="button" className="text-link" onClick={goAudit}>Протокол аудита <Icon name="arrow" size={15} /></button>
            </div>
            <div className="state-actions">
              <GoldButton onClick={() => openAssemble(p.id)} disabled={assembling} icon="file" iconSize={16}>Собрать сводную ИД</GoldButton>
              <button type="button" className="btn btn-gold" onClick={() => navigate('/projects')}>Все объекты <Icon name="arrow" size={15} /></button>
            </div>
          </div>
        </div>
      </section>

      <section className="hb hb--features">
        <div className="hb-inner">
          <div className="hb-head">
            <div><span className="kicker">02 / три степени свободы</span><h2>Не «сделать документы», <em>а собрать систему.</em></h2></div>
            <p className="hb-lead">Один том можно пересобрать и передать отдельно. Несколько — свести в сводную. Аудит проверяет связи между содержанием, страницами и сертификатами.</p>
          </div>
          <div className="feature-grid">
            <article className="feature-card">
              <span className="f-num">01</span>
              <div className="f-icon"><Icon name="layers" size={26} /></div>
              <h3>Том отдельно</h3>
              <p>Каждый том — самостоятельный PDF со своим титулом, реестром и пагинацией. Откройте его и скачайте, не собирая весь комплект.</p>
              <div className="f-tag"><Lamp tone="ok" size={8} /> независимый артефакт</div>
            </article>
            <article className="feature-card feature-card--gold">
              <span className="f-num">02</span>
              <div className="f-icon"><Icon name="box" size={26} /></div>
              <h3>Сводная из выбранных</h3>
              <p>Отметьте один, два или все три тома. Ядро сшьёт их в один PDF в фиксированном порядке и вернёт SHA-256 сборки.</p>
              <div className="f-tag"><Lamp tone="ok" size={8} /> реальное слияние PDF</div>
            </article>
            <article className="feature-card">
              <span className="f-num">03</span>
              <div className="f-icon"><Icon name="shield" size={26} /></div>
              <h3>ИИ-аудит связей</h3>
              <p>Содержание против страниц, реестры, нумерация, сертификаты и открытые позиции. Каждый вывод — с основанием, без «доверия на слово».</p>
              <div className="f-tag"><Lamp tone="warn" size={8} /> {p.open ? `${p.open} ${plural(p.open, 'открытая позиция', 'открытые позиции', 'открытых позиций')} в демо-аудите` : 'все позиции закрыты'}</div>
            </article>
          </div>
        </div>
      </section>

      <section className="hb hb--flow">
        <div className="hb-inner">
          <div className="hb-head">
            <div><span className="kicker">03 / маршрут исполнительной документации</span><h2>От исходника <em>до точного свода.</em></h2></div>
            <p className="hb-lead">Порядок, в котором комплект обретает целостность. На каждом шаге — проверяемое состояние, а не набор непрозрачных файлов.</p>
          </div>
          <ol className="flow">
            {[
              ['01', 'Исходники', 'Смета, ревизия проекта, ведомости и предыдущий комплект.'],
              ['02', 'Материалы', 'Сверка позиций, количеств и разделов. Только материалы — не работы.'],
              ['03', 'Сертификаты', 'Реестр Т3, аналоги, отказные письма и открытые позиции.'],
              ['04', 'Тома', 'Т1 · Т2 · Т3 — независимо и в нужной вам комплектации.'],
              ['05', 'Сводная', 'Сведение выбранных томов, аудит страниц, единый PDF и архив.'],
            ].map(([n, t, d]) => (
              <li key={n} className="flow-step"><span className="flow-num">{n}</span><h3>{t}</h3><p>{d}</p></li>
            ))}
          </ol>
        </div>
      </section>

      <section className="hb hb--objects">
        <div className="hb-inner">
          <div className="hb-head">
            <div><span className="kicker">04 / объекты в контуре</span><h2>{projects.length === 1 ? 'Один демо-комплект.' : `${projects.length} комплекта.`} <em>Один способ видеть.</em></h2></div>
          <p className="hb-lead">Школа 2026 — демонстрационный пример в одном контуре AI-ИД. Откройте объект, проверьте тома и соберите сводную, не покидая систему.</p>
          </div>
          <div className={`object-grid${projects.length === 1 ? ' object-grid--single' : ''}`}>
            {projects.map((x) => (
              <article className={`object-card ${x.id === selectedPid ? 'is-active' : ''}`} key={x.id}>
                <div className="object-card-top"><span className="oc-index">{x.index}</span><Lamp tone={x.open ? 'warn' : 'ok'} size={8} /><span className="oc-code">{x.code}</span></div>
                <h3>{x.title}</h3>
                <p>{x.headline}</p>
                <div className="oc-tags">{x.systems.map((s) => <span key={s} className="chip">{s}</span>)}</div>
                <div className="oc-meta"><span><b>{x.checkedPages}</b> стр.</span><span><b>{x.volumes.length}</b> тома</span><span><b>{x.audit.score}</b> доверие</span></div>
                <div className="oc-actions">
                  <span className="oc-status"><Lamp tone={x.open ? 'warn' : 'ok'} size={7} /> {x.open ? `${x.open} в работе` : 'готов'}</span>
                  <a href={`/projects/${x.id}`} onClick={(e) => { e.preventDefault(); setSelectedPid(x.id); navigate(`/projects/${x.id}`); }}>Открыть объект <Icon name="arrow" size={15} /></a>
                </div>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="home-cta">
        <div className="home-cta-inner">
          <div>
            <span className="kicker">следующий шаг</span>
            <h2>Собрать сводную <em>из нужных томов.</em></h2>
          <p>Выберите объект и отметьте тома. Всё остальное — дело ядра AI-ИД.</p>
          </div>
          <div className="home-cta-actions">
            <GoldButton onClick={() => openAssemble(p.id)} disabled={assembling} icon="file" iconSize={17}>Собрать сводную ИД</GoldButton>
            <a className="btn btn-gold" href="/projects" onClick={go('/projects')}>Открыть объекты <Icon name="arrow" size={15} /></a>
          </div>
        </div>
      </section>
    </div>
  );
}
