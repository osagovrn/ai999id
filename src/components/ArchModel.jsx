import React from 'react';

// Небольшая изометрическая архитектурная модель. Это векторная стилизация,
// а не фотография: геометрия, материал и свет собраны кодом.
const CX = 260, CY = 190, U = 16.4, K = 0.52;

function P(x, y, z = 0) {
  return [CX + (x - y) * U, CY + (x + y) * U * K - z * U];
}
const ps = (...points) => points.map(p => p.join(',')).join(' ');

function WindowStripY({ x, y, w, d, height, t0, t1, z0 = 0.42, z1 = 0.78 }) {
  return <polygon points={ps(
    P(x + t0 * w, y + d + 0.002, z1 * height),
    P(x + t1 * w, y + d + 0.002, z1 * height),
    P(x + t1 * w, y + d + 0.002, z0 * height),
    P(x + t0 * w, y + d + 0.002, z0 * height)
  )} fill="url(#glass)" opacity=".82" />;
}
function WindowStripX({ x, y, w, d, height, t0, t1, z0 = 0.42, z1 = 0.78 }) {
  return <polygon points={ps(
    P(x + w + 0.002, y + t0 * d, z1 * height),
    P(x + w + 0.002, y + t1 * d, z1 * height),
    P(x + w + 0.002, y + t1 * d, z0 * height),
    P(x + w + 0.002, y + t0 * d, z0 * height)
  )} fill="url(#glass)" opacity=".82" />;
}

function Block({ x, y, w, d, h, z = 0, cols = 4, top = false, accent = false, crown = false }) {
  const [ax, ay] = P(x, y, z + h);
  const [bx, by] = P(x + w, y, z + h);
  const [cx, cy] = P(x + w, y + d, z + h);
  const [dx, dy] = P(x, y + d, z + h);
  const [a0x, a0y] = P(x, y, z);
  const [b0x, b0y] = P(x + w, y, z);
  const [c0x, c0y] = P(x + w, y + d, z);
  const [d0x, d0y] = P(x, y + d, z);
  const edgeTop = `M${ax} ${ay} L${bx} ${by} L${cx} ${cy} L${dx} ${dy} Z`;
  const windowsY = [], windowsX = [];
  if (h >= 1.2) {
    const n = cols;
    for (let i = 0; i < n; i++) {
      const t0 = 0.12 + i * (0.76 / n), t1 = t0 + (0.76 / n) * 0.56;
      windowsY.push(<WindowStripY key={'y'+i} x={x} y={y} w={w} d={d} height={h} t0={t0} t1={t1} />);
      windowsX.push(<WindowStripX key={'x'+i} x={x} y={y} w={w} d={d} height={h} t0={t0} t1={t1} />);
    }
  }
  return (
    <g>
      {/* левая (южная) грань */}
      <polygon points={ps([d0x,d0y],[c0x,c0y],[cx,cy],[dx,dy])} fill="url(#stone-left)" />
      {/* правая грань */}
      <polygon points={ps([c0x,c0y],[b0x,b0y],[bx,by],[cx,cy])} fill="url(#stone-right)" />
      {windowsY}
      {windowsX}
      {/* едва заметные монтажные швы камня */}
      {h >= 1.8 && [0.34, 0.68].map((q, i) => (
        <g key={i}>
          <polyline points={ps([P(x,y+d,z+q*h)][0], P(x+w,y+d,z+q*h))} fill="none" stroke="#7e715b" strokeWidth=".42" opacity=".24" />
          <polyline points={ps(P(x+w,y,z+q*h), P(x+w,y+d,z+q*h))} fill="none" stroke="#6f634f" strokeWidth=".42" opacity=".22" />
        </g>
      ))}
      {/* золотой кант кровли */}
      <polygon points={ps([ax,ay],[bx,by],[cx,cy],[dx,dy])} fill="url(#stone-top)" stroke="url(#gold-edge)" strokeWidth=".95" />
      {top && (
        <polyline points={ps([ax,ay],[bx,by],[cx,cy],[dx,dy],[ax,ay])} fill="none" stroke="#d9bb77" strokeWidth="1.8" opacity=".86" />
      )}
      {accent && (
        <>
          <polyline points={ps([ax,ay],[bx,by],[cx,cy])} fill="none" stroke="#f2db9c" strokeWidth="1.5" opacity=".94" />
          <polyline points={ps([ax,ay],[dx,dy])} fill="none" stroke="#6e5b3b" strokeWidth=".7" opacity=".5" />
        </>
      )}
      {crown && (
        <>
          <polyline points={ps(P(x+0.15,y+0.15,z+h),P(x+w-0.15,y+0.15,z+h),P(x+w-0.15,y+d-0.15,z+h),P(x+0.15,y+d-0.15,z+h),P(x+0.15,y+0.15,z+h))}
            fill="none" stroke="#dfc27e" strokeWidth=".8" opacity=".9" />
          <line x1={cx} y1={cy-2} x2={cx} y2={cy-20} stroke="#d2af68" strokeWidth="1.8" strokeLinecap="round" />
          <circle cx={cx} cy={cy-22} r="2.5" fill="#e8cf90" />
        </>
      )}
    </g>
  );
}

const BLOCKS = [
  // дальний план
  { x:-5.9, y:-2.6, w:3.0, d:2.6, h:2.5, cols:3, z:.22 },
  { x:2.0,  y:-4.2, w:3.3, d:2.6, h:2.85, cols:4, z:.22 },
  { x:-1.5, y:-4.7, w:3.0, d:2.9, h:5.35, cols:4, z:.22, top:true, crown:true },
  { x:-.7,  y:-3.9, w:1.45, d:1.45, h:.75, z:5.57, accent:true },
  // средний объём
  { x:-2.25, y:-.4, w:4.6, d:2.8, h:2.2, cols:5, z:.22, top:true },
  // боковые павильоны
  { x:-5.4, y:.4, w:3.2, d:2.9, h:1.85, cols:4, z:.22 },
  { x:2.35, y:.1, w:3.25, d:2.9, h:1.95, cols:4, z:.22 },
  // входная группа
  { x:-1.85, y:3.45, w:3.65, d:1.25, h:1.25, cols:4, z:.22, accent:true },
  { x:-2.35, y:4.55, w:4.65, d:1.15, h:.38, cols:1, z:.22, accent:true },
];

export default function ArchModel() {
  return (
    <svg className="arch-model" width="520" height="360" viewBox="0 0 520 360" role="img" aria-label="Изометрическая архитектурная модель комплекса зданий из травертина с золотыми элементами">
      <defs>
        <linearGradient id="stone-top" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#fffaf0" /><stop offset=".55" stopColor="#f0e5d2" /><stop offset="1" stopColor="#e1d3ba" />
        </linearGradient>
        <linearGradient id="stone-left" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#c7b99e" /><stop offset="1" stopColor="#a99b84" />
        </linearGradient>
        <linearGradient id="stone-right" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#e5d9c2" /><stop offset="1" stopColor="#c9b99f" />
        </linearGradient>
        <linearGradient id="gold-edge" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#7d5d2e" /><stop offset=".4" stopColor="#f3e2b0" /><stop offset=".7" stopColor="#b48d4d" /><stop offset="1" stopColor="#6e5129" />
        </linearGradient>
        <linearGradient id="glass" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#77776a" /><stop offset=".5" stopColor="#575c55" /><stop offset="1" stopColor="#3e443f" />
        </linearGradient>
        <filter id="blur-shadow" x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="12" />
        </filter>
      </defs>
      {/* тень на подложке */}
      <ellipse cx="260" cy="287" rx="212" ry="46" fill="#76664b" opacity=".26" filter="url(#blur-shadow)" />
      <ellipse cx="260" cy="279" rx="165" ry="21" fill="#918266" opacity=".25" filter="url(#blur-shadow)" />
      {/* стилобат — тонкие ступени из камня */}
      <g opacity=".9">
        {[0,1,2].map(i => (
          <polygon key={i} points={ps(P(-7-i*.25,-5.5+i*.25,0.2-i*.13), P(7+i*.25,-5.5+i*.25,0.2-i*.13), P(7+i*.25,6.0-.1*i,0.2-i*.13), P(-7-i*.25,6.0-.1*i,0.2-i*.13))}
            fill={i===0 ? '#f0e5d3' : '#d6c7ab'} stroke="#b5a487" strokeWidth=".55" />
        ))}
      </g>
      {/* лёгкая разметка осей на плане */}
      <g stroke="#9e8a67" strokeWidth=".55" opacity=".25" fill="none">
        <line x1="72" y1="266" x2="450" y2="266" />
        <line x1="662" y1="266" x2="658" y2="266" />
        <circle cx="260" cy="275" r="208" strokeDasharray="1 6" />
      </g>
      <g>
        {BLOCKS.map((b, i) => <Block key={i} {...b} />)}
      </g>
      {/* пара золотых огней в центре ансамбля */}
      <g>
        <circle cx="260" cy="273" r="4.2" fill="#f6d687" opacity=".92" />
        <circle cx="260" cy="273" r="11" fill="#f4d480" opacity=".18" />
        <circle cx="238" cy="270" r="2.1" fill="#dcb561" opacity=".9" />
        <circle cx="284" cy="270" r="2.1" fill="#dcb561" opacity=".9" />
      </g>
    </svg>
  );
}
