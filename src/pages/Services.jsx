import React, { useMemo, useRef, useState } from 'react';
import { useAtlas } from '../context.js';
import { Icon, Sparkle, Lamp } from '../icons.jsx';
import { PromoBar } from '../components/PromoBar.jsx';

const EMAIL = 'yvwvy@ya.ru';
const PHONE = '+79507678575';
const PHONE_DISPLAY = '+7 950 767-85-75';
const WHATSAPP = 'https://wa.me/79507678575';
const TELEGRAM = 'https://t.me/+79507678575';

const TOPICS = [
  ['consult', 'Бесплатная консультация'],
  ['audit', 'Бесплатный аудит документов'],
  ['turnkey', 'ИД под ключ — 50 000 ₽'],
  ['fix', 'Исправления — 1 000 ₽ за каждое'],
  ['other', 'Другое'],
];

const REQUIRED = [
  ['Проекты на все виды работ', 'Готовые проекты в PDF или AutoCAD, по которым будет делаться исполнительная документация.'],
  ['Образец акта от надзора', 'Образец акта с реквизитами принимающих сторон — заказчика, технадзора, подрядчика.'],
  ['Данные для акта', 'Сведения для заполнения актов и реквизиты сдающей ИД стороны.'],
  ['Список материалов', 'Перечень материалов и оборудования из проекта, сметы или спецификации — для всех видов работ.'],
];

export default function Services() {
  const { navigate } = useAtlas();
  const go = (to) => (e) => { if (e) e.preventDefault(); navigate(to); };
  const formRef = useRef(null);
  const [topic, setTopic] = useState('consult');
  const [form, setForm] = useState({ name: '', phone: '', email: '', company: '', object: '', message: '', consent: false, website: '' });
  const [error, setError] = useState('');
  const [prepared, setPrepared] = useState(null);
  const [copied, setCopied] = useState(false);

  const topicLabel = (id) => (TOPICS.find(([value]) => value === id) || TOPICS[0])[1];
  const setField = (key) => (e) => {
    const value = e.target.type === 'checkbox' ? e.target.checked : e.target.value;
    setForm((f) => ({ ...f, [key]: value }));
  };
  const choose = (id) => {
    setTopic(id);
    setError('');
    formRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const requestText = useMemo(() => {
    return [
      'Заявка с сайта AI-ИД',
      `Услуга: ${topicLabel(topic)}`,
      `Имя: ${form.name || '—'}`,
      `Телефон: ${form.phone || '—'}`,
      `Email: ${form.email || '—'}`,
      `Компания: ${form.company || '—'}`,
      `Объект: ${form.object || '—'}`,
      '',
      'Задача:',
      form.message || '—',
    ].join('\n');
  }, [form, topic]);

  const waLink = useMemo(() => `${WHATSAPP}?text=${encodeURIComponent(requestText)}`, [requestText]);

  const submit = (e) => {
    e.preventDefault();
    setError('');
    if (form.website) return;
    if (!form.name.trim()) { setError('Укажите имя.'); return; }
    if (!form.phone.trim()) { setError('Укажите телефон для связи.'); return; }
    if (!form.consent) { setError('Нужно согласие на обработку персональных данных.'); return; }
    const subject = `Заявка AI-ИД — ${topicLabel(topic)} — ${form.name.trim()}`;
    const mailto = `mailto:${EMAIL}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(requestText)}`;
    setPrepared({ mailto, text: requestText });
    setCopied(false);
    // Заявка сохраняется на сервере, если он доступен; на статическом хостинге
    // просто готовится письмо в почтовом клиенте.
    fetch('/api/leads', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: form.name, phone: form.phone, email: form.email, company: form.company,
        object: form.object, topic: topicLabel(topic), message: form.message,
        consent: form.consent, source: 'services-page',
      }),
    }).catch(() => {});
    window.location.href = mailto;
  };

  const copyText = async () => {
    try {
      await navigator.clipboard.writeText(requestText);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch (_) {
      setError('Не удалось скопировать автоматически — выделите текст письма вручную.');
    }
  };

  return (
    <div className="page services-page">
      <nav className="crumbs" aria-label="Хлебные крошки"><a href="/" onClick={go('/')}>AI-ИД</a><span>/</span><span>Услуги и стоимость</span></nav>
      <PromoBar />

      <header className="services-hero">
        <div>
          <span className="kicker">услуги AI-ИД</span>
          <h1 className="page-title">Исполнительная документация <em>под ключ.</em></h1>
          <p className="lead">Бесплатная консультация и аудит документов. Подготовим исполнительную документацию по вашему объекту: акты, схемы, сертификаты и паспорта, реестры, титульные листы, содержание и сквозную нумерацию.</p>
          <div className="services-actions">
            <button type="button" className="btn btn-gold" onClick={() => choose('consult')}><Icon name="sparkle" size={16} /> Бесплатная консультация</button>
            <button type="button" className="btn btn-ghost" onClick={() => choose('audit')}><Icon name="file" size={16} /> Аудит документов</button>
          </div>
        </div>
        <aside className="services-hero-card" aria-label="Коротко об условиях">
          <Sparkle size={22} />
          <span className="services-hero-card-kicker">Стоимость · акция до 14 января</span>
          <strong>50 000 ₽</strong>
          <span>исполнительная документация под ключ</span>
          <span className="services-hero-card-note"><Lamp tone="ok" size={6} /> Консультация и аудит — бесплатно</span>
        </aside>
      </header>

      <section className="section-block" aria-labelledby="services-prices">
        <div className="section-head">
          <div><span className="kicker">цены и условия</span><h2 id="services-prices">Что входит и сколько стоит</h2></div>
          <span className="chip"><Lamp tone="ok" size={6} /> Работаем по вашему объекту</span>
        </div>
        <div className="services-grid">
          <article className="service-card service-card--featured">
            <div className="service-card-top"><span className="service-num">01</span><span className="chip">основная услуга</span></div>
            <h3>Исполнительная документация под ключ</h3>
            <div className="service-price">50 000 ₽ <small>за объект</small></div>
            <ul className="service-list">
              <li>акты скрытых работ и другие акты по объекту;</li>
              <li>исполнительные схемы и замена штампов;</li>
              <li>сертификаты, паспорта и реестры документов качества;</li>
              <li>титульные листы, содержание, нумерация, PDF/ZIP.</li>
            </ul>
            <button type="button" className="btn btn-gold" onClick={() => choose('turnkey')}>Заказать под ключ</button>
          </article>
          <article className="service-card">
            <div className="service-card-top"><span className="service-num">02</span><span className="chip">по запросу</span></div>
            <h3>Бесплатная консультация</h3>
            <div className="service-price">0 ₽ <small>консультация</small></div>
            <p>Расскажем, какие исходные данные нужны, что уже есть в наличии и как организовать подготовку ИД по вашему объекту.</p>
            <ul className="service-list">
              <li>разберём состав работ и томов;</li>
              <li>подскажем, каких данных не хватает;</li>
              <li>дадим понятный план старта.</li>
            </ul>
            <button type="button" className="btn btn-ghost" onClick={() => choose('consult')}>Получить консультацию</button>
          </article>
          <article className="service-card">
            <div className="service-card-top"><span className="service-num">03</span><span className="chip">по запросу</span></div>
            <h3>Бесплатный аудит документов</h3>
            <div className="service-price">0 ₽ <small>аудит</small></div>
            <p>Проверим исходные данные и текущий комплект: проекты, акты, ведомости, материалы и реквизиты. Скажем, что нужно для запуска.</p>
            <ul className="service-list">
              <li>оценим полноту исходных данных;</li>
              <li>покажем риски и пробелы;</li>
              <li>предложим объём работ.</li>
            </ul>
            <button type="button" className="btn btn-ghost" onClick={() => choose('audit')}>Отправить на аудит</button>
          </article>
        </div>
        <div className="services-fix">
          <div><span className="kicker">правки</span><h3>Исправления по вине заказчика</h3></div>
          <div className="services-fix-price">1 000 ₽ <small>за каждое</small></div>
          <p>Если после согласования изменились исходные данные, проект, реквизиты или потребовались правки по инициативе заказчика — стоимость одного исправления 1 000 ₽.</p>
          <button type="button" className="btn btn-ghost" onClick={() => choose('fix')}>Согласовать исправление</button>
        </div>
      </section>

      <section className="section-block" aria-labelledby="services-required">
        <div className="section-head">
          <div><span className="kicker">что нужно для старта</span><h2 id="services-required">Исходные данные от заказчика</h2></div>
        </div>
        <div className="services-required-grid">
          {REQUIRED.map(([title, text], i) => (
            <article className="services-required-card" key={title}>
              <span className="service-num">{String(i + 1).padStart(2, '0')}</span>
              <h3>{title}</h3>
              <p>{text}</p>
            </article>
          ))}
        </div>
        <p className="proto-note"><Lamp tone="warn" size={8} /> Если каких-то данных пока нет — начните с бесплатной консультации: подскажем, что подготовить и в каком виде.</p>
      </section>

      <section className="section-block services-order" aria-labelledby="services-form-title">
        <div className="services-order-copy">
          <span className="kicker">заявка</span>
          <h2 id="services-form-title">Обсудим ваш объект</h2>
          <p className="lead">Опишите задачу — ответим по телефону, в Telegram или WhatsApp. Можно сразу приложить письмо с исходными данными на <a href={`mailto:${EMAIL}`}>{EMAIL}</a>.</p>
          <div className="services-contacts">
            <a className="services-contact" href="tel:+79507678575"><Icon name="phone" size={16} /> {PHONE_DISPLAY}</a>
            <a className="services-contact" href={TELEGRAM} target="_blank" rel="noopener noreferrer"><Icon name="send" size={16} /> Telegram</a>
            <a className="services-contact" href={WHATSAPP} target="_blank" rel="noopener noreferrer"><Icon name="chat" size={16} /> WhatsApp</a>
            <a className="services-contact" href={`mailto:${EMAIL}`}><Icon name="mail" size={16} /> {EMAIL}</a>
          </div>
          <p className="services-privacy-note">Отправляя заявку, вы соглашаетесь с <a href="/privacy" onClick={go('/privacy')}>политикой обработки персональных данных</a>. Данные используются только для ответа на обращение.</p>
        </div>

        <form className="services-form" ref={formRef} onSubmit={submit} noValidate>
          {error && <div className="services-error" role="alert">{error}</div>}
          {prepared ? (
            <div className="services-success" role="status">
              <span className="kicker">заявка подготовлена</span>
              <h3>Осталось отправить письмо</h3>
              <p>Мы открыли почтовую программу с готовым письмом на <b>{EMAIL}</b>. Проверьте текст и нажмите «Отправить». Если почта не открылась — скопируйте заявку и отправьте её удобным способом.</p>
              <div className="services-actions">
                <a className="btn btn-gold" href={prepared.mailto}><Icon name="mail" size={16} /> Открыть письмо</a>
                <button type="button" className="btn btn-ghost" onClick={copyText}>{copied ? 'Скопировано' : 'Скопировать текст'}</button>
                <a className="btn btn-ghost" href={waLink} target="_blank" rel="noopener noreferrer">WhatsApp</a>
                <a className="btn btn-ghost" href={TELEGRAM} target="_blank" rel="noopener noreferrer">Telegram</a>
              </div>
              <p className="services-success-note">Заявка также передана в сервер AI-ИД, если он доступен.</p>
              <button type="button" className="services-link-btn" onClick={() => { setPrepared(null); setCopied(false); }}>← Заполнить ещё одну заявку</button>
            </div>
          ) : (
            <>
              <div className="services-form-grid">
                <div className="services-field">
                  <label htmlFor="sv-name">Имя *</label>
                  <input id="sv-name" name="name" autoComplete="name" value={form.name} onChange={setField('name')} required placeholder="Как к вам обращаться" />
                </div>
                <div className="services-field">
                  <label htmlFor="sv-phone">Телефон *</label>
                  <input id="sv-phone" name="phone" type="tel" autoComplete="tel" value={form.phone} onChange={setField('phone')} required placeholder="+7 ___ ___-__-__" />
                </div>
                <div className="services-field">
                  <label htmlFor="sv-email">Email</label>
                  <input id="sv-email" name="email" type="email" autoComplete="email" value={form.email} onChange={setField('email')} placeholder="name@example.ru" />
                </div>
                <div className="services-field">
                  <label htmlFor="sv-company">Компания</label>
                  <input id="sv-company" name="company" autoComplete="organization" value={form.company} onChange={setField('company')} placeholder="Необязательно" />
                </div>
                <div className="services-field">
                  <label htmlFor="sv-object">Объект</label>
                  <input id="sv-object" name="object" value={form.object} onChange={setField('object')} placeholder="Адрес или название" />
                </div>
                <div className="services-field">
                  <label htmlFor="sv-topic">Услуга</label>
                  <select id="sv-topic" name="topic" value={topic} onChange={(e) => setTopic(e.target.value)}>
                    {TOPICS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                  </select>
                </div>
                <div className="services-field services-field--wide">
                  <label htmlFor="sv-message">Задача</label>
                  <textarea id="sv-message" name="message" rows={4} value={form.message} onChange={setField('message')} placeholder="Какие работы, какие тома нужны, что уже есть из документов" />
                </div>
              </div>
              <input className="services-honeypot" tabIndex="-1" autoComplete="off" aria-hidden="true" name="website" value={form.website} onChange={setField('website')} />
              <label className="services-consent">
                <input type="checkbox" name="consent" checked={form.consent} onChange={setField('consent')} />
                <span>Согласен на обработку персональных данных для ответа на заявку. <a href="/privacy" onClick={go('/privacy')}>Политика обработки данных</a>.</span>
              </label>
              <button type="submit" className="btn btn-gold services-submit"><Icon name="send" size={16} /> Отправить заявку</button>
              <p className="services-form-note">Откроется почтовая программа с готовым письмом на <b>{EMAIL}</b>. Если она не настроена — позвоните или напишите в Telegram/WhatsApp.</p>
            </>
          )}
        </form>
      </section>

      <section className="section-block" aria-labelledby="services-steps">
        <div className="section-head">
          <div><span className="kicker">порядок работы</span><h2 id="services-steps">Четыре шага до готового комплекта</h2></div>
        </div>
        <ol className="services-steps">
          <li><b>01</b><div><h3>Заявка</h3><p>Звонок, письмо или сообщение в Telegram/WhatsApp. Уточняем задачу и состав работ.</p></div></li>
          <li><b>02</b><div><h3>Аудит</h3><p>Проверяем исходные проекты, акты, ведомости, материалы и реквизиты. Согласуем объём и сроки.</p></div></li>
          <li><b>03</b><div><h3>Подготовка</h3><p>Собираем исполнительную документацию под ключ: от актов и схем до сертификатов, паспортов и реестров.</p></div></li>
          <li><b>04</b><div><h3>Передача</h3><p>Передаём готовый комплект в PDF/ZIP. Исправления по вине заказчика — 1 000 ₽ за каждое.</p></div></li>
        </ol>
      </section>
    </div>
  );
}
