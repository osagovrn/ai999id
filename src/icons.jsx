import React from 'react';

const paths = {
  arrow: 'M4 12h15M13 6l6 6-6 6',
  arrowUp: 'M7 17 17 7M8 7h9v9',
  arrowDown: 'M12 4v15m0 0 6-6m-6 6-6-6',
  check: 'm5 12 4.5 4.5L19 7',
  download: 'M12 3v12m0 0 4.5-4.5M12 15l-4.5-4.5M4 20h16',
  file: 'M7 3h7l4 4v14H6V4a1 1 0 0 1 1-1Zm7 0v5h5M9 13h6M9 17h5',
  layers: 'm12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5',
  shield: 'M12 3 4.5 6v6c0 4.4 3.1 7.3 7.5 9 4.4-1.7 7.5-4.6 7.5-9V6L12 3Z',
  sparkle: 'M12 2.8c.6 5.5 3 7.9 8.5 8.5-5.5.6-7.9 3-8.5 8.5-.6-5.5-3-7.9-8.5-8.5 5.5-.6 7.9-3 8.5-8.5ZM19 16c.2 1.8 1 2.7 2.8 2.9-1.8.2-2.6 1.1-2.8 2.9-.2-1.8-1-2.7-2.8-2.9 1.8-.2 2.6-1.1 2.8-2.9Z',
  clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0-13v4l2.5 2',
  book: 'M4 5.5A2.5 2.5 0 0 1 6.5 3H20v16H6.5A2.5 2.5 0 0 0 4 21.5v-16Zm0 0v16M8 7h8M8 11h6',
  archive: 'M4 7h16v14H4V7Zm-2 0V4h20v3M9 11h6',
  grid: 'M4 4h7v7H4V4Zm9 0h7v7h-7V4ZM4 13h7v7H4v-7Zm9 0h7v7h-7v-7Z',
  menu: 'M4 7h16M4 12h16M4 17h16',
  close: 'm6 6 12 12M18 6 6 18',
  checkCircle: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm-4.2-9.2 2.8 2.9 5.6-6',
  alert: 'M12 8v5m0 3.5v.2M10.2 4.3 2.7 17.6A2 2 0 0 0 4.4 20.6h15.2a2 2 0 0 0 1.7-3L13.8 4.3a2.1 2.1 0 0 0-3.6 0Z',
  refresh: 'M20 7v5h-5M4 17v-5h5M6.1 8.2A7 7 0 0 1 19.4 10M4.3 14A7 7 0 0 0 17.9 15.8',
  search: 'm21 21-4.35-4.35M10.5 18a7.5 7.5 0 1 0 0-15 7.5 7.5 0 0 0 0 15Z',
  chevron: 'm9 5 7 7-7 7',
  lock: 'M7 10V7a5 5 0 0 1 10 0v3M5 10h14v11H5V10Z',
  pin: 'M12 21s7-5.1 7-11a7 7 0 1 0-14 0c0 5.9 7 11 7 11Zm0-8a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z',
  circle: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z',
  plus: 'M12 5v14M5 12h14',
  minus: 'M5 12h14',
  bell: 'M18 8.4a6 6 0 0 0-12 0c0 6.6-2.6 6.6-2.6 8.6h17.2c0-2-2.6-2-2.6-8.6ZM9.6 20.2h4.8',
  user: 'M20 21a8 8 0 0 0-16 0M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z',
  help: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm-2.8-11.6a2.9 2.9 0 1 1 4.7 2.2c-1.2.8-1.9 1.3-1.9 2.5m0 2.7v.2',
  box: 'M12 3 4 7v10l8 4 8-4V7l-8-4Zm0 0v18m8-14-8 5-8-5m8 5v9',
  info: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0-10v5m0-8.2v.2',
  compass: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20Zm4.5-14.5-2.7 6.1-6.3 2.9 2.7-6.1 6.3-2.9Z'
  ,phone: 'M5 4h4l2 5-2.5 1.5a12 12 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2Z'
  ,send: 'm22 2-7 20-4-9-9-4 20-7Z M22 2 11 13'
  ,chat: 'M21 12a8 8 0 0 1-8 8H7l-4 3V12a8 8 0 0 1 8-8h2a8 8 0 0 1 8 8Z'
  ,mail: 'M4 5h16v14H4V5Zm0 0 8 7 8-7'
};

export function Icon({ name, size = 20, strokeWidth = 1.6, className = '', fill = 'none', style }) {
  const d = paths[name] || paths.circle;
  return (
    <svg className={className} width={size} height={size} viewBox="0 0 24 24" fill={fill} aria-hidden="true" style={style}>
      <path d={d} stroke={fill === 'none' ? 'currentColor' : 'none'} fill={fill} strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Sparkle({ size = 20 }) {
  return <Icon name="sparkle" size={size} fill="currentColor" strokeWidth={0} />;
}

export function BrandMark({ size = 44, plain = false }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" className="brand-mark">
      <defs>
        <linearGradient id="bm-gold" x1="0" x2="1" y1="0" y2="1">
          <stop offset="0" stopColor="#8f6e37" />
          <stop offset=".45" stopColor="#d9ba79" />
          <stop offset=".7" stopColor="#a47d3f" />
          <stop offset="1" stopColor="#6f5227" />
        </linearGradient>
      </defs>
      {!plain && <circle cx="32" cy="32" r="29.5" fill="rgba(255,253,245,.58)" stroke="rgba(159,130,82,.28)" strokeWidth=".8" />}
      <circle cx="32" cy="32" r="24.5" fill="none" stroke="url(#bm-gold)" strokeWidth=".8" strokeDasharray="1.3 4.2" opacity=".85" />
      <path d="M32 12.5 45 50h-7.2l-2.1-6.4H20.3L18.2 50H11L24 12.5h8Z" fill="none" stroke="url(#bm-gold)" strokeWidth="2.1" strokeLinejoin="round" />
      <path d="m23.2 38.2 1.3-4.4h15L40.8 38.2H23.2Z" fill="url(#bm-gold)" opacity=".72" />
      <path d="M32 12.5 45 50M32 12.5 11 50" stroke="#5c503a" strokeOpacity=".14" strokeWidth=".7" />
    </svg>
  );
}

export function Lamp({ tone = 'ok', size = 12, className = '' }) {
  return <span className={`lamp lamp--${tone} ${className}`} style={{ width: size, height: size }} aria-hidden="true" />;
}

export function GoldButton({ children, icon = 'sparkle', iconSize = 17, as = 'button', className = '', ...props }) {
  const Tag = as;
  return (
    <Tag className={`btn btn-gold ${className}`} {...props}>
      {icon === 'sparkle' ? <Sparkle size={iconSize} /> : <Icon name={icon} size={iconSize} />}
      <span>{children}</span>
    </Tag>
  );
}
