import React, { useEffect, useId, useState } from 'react';
import ArchModel from './ArchModel.jsx';
import { Icon, Sparkle, Lamp } from '../icons.jsx';

export const VOLUME_ORDER = ['acts', 'schemes', 'certificates'];
export const VOLUME_NAMES = { acts: 'АКТЫ', schemes: 'СХЕМЫ', certificates: 'СЕРТИФИКАТЫ' };

const CX = 600, CY = 350, RO = 274, RI = 220;

function polar(r, deg) {
  const a = deg * Math.PI / 180;
  return [CX + r * Math.cos(a), CY + r * Math.sin(a)];
}
function fmt(p) { return `${p[0].toFixed(2)} ${p[1].toFixed(2)}`; }
function arcPath(rOut, rIn, start, end) {
  const a = polar(rOut, start), b = polar(rOut, end), c = polar(rIn, end), d = polar(rIn, start);
  const large = end - start > 180 ? 1 : 0;
  return `M ${fmt(a)} A ${rOut} ${rOut} 0 ${large} 1 ${fmt(b)} L ${fmt(c)} A ${rIn} ${rIn} 0 ${large} 0 ${fmt(d)} Z`;
}

const SEGMENTS = [
  { id:'acts', start:-168, end:-96, label:'acts' },
  { id:'schemes', start:-56, end:16, label:'schemes' },
  { id:'certificates', start:43, end:137, label:'certificates' },
];

function useIsMobile(breakpoint = 980) {
  const query = `(max-width:${breakpoint}px)`;
  const [mobile, setMobile] = useState(() => typeof window !== 'undefined' && window.matchMedia(query).matches);
  useEffect(() => {
    const mq = window.matchMedia(query);
    const onChange = (e) => setMobile(e.matches);
    onChange(mq);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, [query]);
  return mobile;
}

function Segment({ seg, volume, index, onVolume, uid }) {
  const { id, start, end } = seg;
  const total = end - start;
  const ticks = [];
  for (let a = start + 3.8; a <= end - 3.8; a += 2.72) {
    const major = Math.abs(Math.round((a - start) / 2.72) % 5) === 0;
    const p1 = polar(228, a), p2 = polar(major ? 242 : 236, a);
    ticks.push(<line key={a.toFixed(2)} x1={p1[0]} y1={p1[1]} x2={p2[0]} y2={p2[1]}
      stroke={major ? '#7b6543' : '#8e8574'} strokeWidth={major ? 1.2 : .65} opacity={major ? .55 : .42} strokeLinecap="round" />);
  }
  const lamps = (volume.lamps || ['ok','ok','ok']).slice(0, 4);
  const lampAngles = lamps.map((_, k) => start + total * (0.19 + k * 0.205));
  const mid = (start + end) / 2;
  const rail1 = polar(290, start - 3), rail2 = polar(290, end + 3);
  const anchor = polar(286, mid);
  return (
    <g className={`radial-seg radial-seg--${id}`}>
      {/* тонкая внешняя орбитальная дуга */}
      <path d={`M ${fmt(rail1)} A 290 290 0 0 1 ${fmt(rail2)}`} fill="none" stroke="#b59a67" strokeWidth=".9" opacity=".56" />
      <path d={`M ${fmt(polar(298, start - 1))} A 298 298 0 0 1 ${fmt(polar(298, end + 1))}`} fill="none" stroke="#b2a081" strokeWidth=".55" opacity=".55" strokeDasharray="1 7" />
      <g className="ring-hit" onClick={() => onVolume(id)} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onVolume(id); } }}
        tabIndex="0" role="button" aria-label={`Открыть том ${volume.name}: ${volume.pages} страниц`}>
        <path d={arcPath(RO, RI, start, end)} fill={`url(#${uid}-gold-body)`} className="ring-body" />
        <path d={arcPath(RO - 8, RI + 10, start, end)} fill={`url(#${uid}-titan-face)`} className="ring-face" />
        <path d={arcPath(RO - 1, RO - 5, start, end)} fill="none" stroke="#f6e7be" strokeWidth="1.1" opacity=".85" />
        <path d={arcPath(RI + 6, RI + 2, start, end)} fill="none" stroke="#6d552c" strokeWidth="1" opacity=".48" />
        {ticks}
        {/* заклёпки-указатели в начале и конце дуги */}
        <circle cx={polar(RO - 15, start + 2.5)[0]} cy={polar(RO - 15, start + 2.5)[1]} r="5.2" fill="url(#lamp-titan)" stroke="#6e5a3b" strokeWidth=".7" />
        <circle cx={polar(RO - 15, end - 2.5)[0]} cy={polar(RO - 15, end - 2.5)[1]} r="5.2" fill="url(#lamp-titan)" stroke="#6e5a3b" strokeWidth=".7" />
        {lampAngles.map((a, k) => {
          const [x, y] = polar(250, a);
          const lamp = lamps[k] || 'ok';
          return (
            <g key={k} className="ring-lamp">
              <circle cx={x} cy={y} r="14" fill={lamp === 'ok' ? '#75d599' : '#f2bc54'} opacity=".16" className="lamp-halo" />
              <circle cx={x} cy={y} r="7.1" fill={`url(#lamp-${lamp})`} stroke={lamp === 'ok' ? '#36835d' : '#a06d23'} strokeWidth=".8" />
              <circle cx={x - 2.1} cy={y - 2.4} r="2.1" fill="#fff" opacity=".54" />
            </g>
          );
        })}
        {/* засечка-указатель к подписи */}
        <g>
          <path d={`M ${fmt(polar(RO + 5, mid))} L ${fmt(polar(RO + 19, mid))}`} stroke="#9d854f" strokeWidth=".9" opacity=".8" />
          <circle cx={polar(RO + 21, mid)[0]} cy={polar(RO + 21, mid)[1]} r="2.2" fill="#c7a35e" />
        </g>
      </g>
      <g className={`radial-tag radial-tag--${id}`} transform={`translate(${anchor[0]},${anchor[1]})`}>
        <circle r="4" fill="#f9f5ed" stroke="#b39458" strokeWidth="1" />
      </g>
    </g>
  );
}

export default function RadialAssembly({ project, onVolume, onAssemble, assembling = false, headingLevel = 'div', className = '' }) {
  const uid = useId().replace(/[:]/g, '');
  const isMobile = useIsMobile();
  const Heading = headingLevel === 'h1' ? 'h1' : 'div';
  const vol = Object.fromEntries(project.volumes.map(v => [v.id, v]));
  const overall = Math.round((vol.acts.progress + vol.schemes.progress + vol.certificates.progress) / 3);
  const labels = {
    acts: 'Акты скрытых работ · протоколы · ведомости',
    schemes: 'Исполнительные схемы · штампы · листы',
    certificates: 'Сертификаты · паспорта · реестр',
  };
  return (
    <div className={`radial-assembly ${className}`} data-project={project.id}>
      <div className="radial-svg-wrap">
        <svg className="radial-svg" viewBox={isMobile ? '190 10 820 680' : '0 0 1200 720'} aria-label="Радиальная схема независимых томов исполнительной документации">
          <defs>
            <linearGradient id={`${uid}-gold-body`} x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stopColor="#8f6c32" /><stop offset=".2" stopColor="#d8b975" />
              <stop offset=".42" stopColor="#b28b4c" /><stop offset=".6" stopColor="#f0dfb1" />
              <stop offset=".8" stopColor="#b68d4a" /><stop offset="1" stopColor="#80602e" />
            </linearGradient>
            <linearGradient id={`${uid}-titan-face`} x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stopColor="#f4eee1" /><stop offset=".32" stopColor="#dbd2c0" />
              <stop offset=".56" stopColor="#ebe3d4" /><stop offset=".8" stopColor="#bfb6a5" />
              <stop offset="1" stopColor="#ddd3c0" />
            </linearGradient>
            <linearGradient id="lamp-ok" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stopColor="#e1ffe9" /><stop offset=".35" stopColor="#79d59b" /><stop offset="1" stopColor="#2f8b61" />
            </linearGradient>
            <linearGradient id="lamp-warn" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stopColor="#fff2c5" /><stop offset=".35" stopColor="#f4c05a" /><stop offset="1" stopColor="#a86e21" />
            </linearGradient>
            <linearGradient id="lamp-titan" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stopColor="#f4f2e8" /><stop offset=".45" stopColor="#b7b8ae" /><stop offset="1" stopColor="#77796e" />
            </linearGradient>
            <radialGradient id={`${uid}-halo`}>
              <stop offset="0" stopColor="#f9f2de" stopOpacity=".95" />
              <stop offset=".45" stopColor="#f2e9d2" stopOpacity=".45" />
              <stop offset="1" stopColor="#efe4cc" stopOpacity="0" />
            </radialGradient>
            <pattern id={`${uid}-grain`} width="9" height="9" patternUnits="userSpaceOnUse">
              <circle cx="2" cy="3" r=".55" fill="#857b68" opacity=".22" /><circle cx="7" cy="6" r=".4" fill="#fff" opacity=".42" />
            </pattern>
          </defs>
          {/* топография и вспомогательные оси */}
          <circle cx="600" cy="350" r="337" fill="none" stroke="#b6a480" strokeWidth=".65" opacity=".34" strokeDasharray="1 9" />
          <circle cx="600" cy="350" r="319" fill="none" stroke="#b6a480" strokeWidth=".55" opacity=".28" />
          <circle cx="600" cy="350" r="315" fill={`url(#${uid}-halo)`} />
          <g stroke="#a9997d" strokeWidth=".55" opacity=".22">
            {Array.from({length:48}, (_,k)=>k*7.5).map(a=>{
              const p1=polar(324,a), p2=polar(a%45===0?337:330,a);
              return <line key={a} x1={p1[0]} y1={p1[1]} x2={p2[0]} y2={p2[1]} />;
            })}
            <line x1="600" y1="22" x2="600" y2="692" strokeDasharray="1 12" opacity=".25" />
            <line x1="264" y1="350" x2="938" y2="350" strokeDasharray="1 12" opacity=".25" />
            <path d="M600 350 L1010 160 M600 350 L195 180 M600 350 L1000 580 M600 350 L210 590" opacity=".16" />
          </g>
          {SEGMENTS.map((s,i)=><Segment key={s.id} seg={s} volume={vol[s.id]} index={i} onVolume={onVolume} uid={uid} />)}

          {/* центральная модель и ее подпись */}
          <g transform={isMobile ? 'translate(361,150) scale(.68)' : 'translate(361,80) scale(.68)'}>
            <ArchModel />
          </g>
        </svg>
        {/* HTML-подписи поверх SVG — доступнее и адаптивнее */}
        {SEGMENTS.map((s) => {
          const v = vol[s.id];
          return (
            <button type="button" key={s.id} className={`vol-label vol-label--${s.id}`} onClick={() => onVolume(s.id)}>
              <span className="vol-label-order">{v.roman} ТОМ <span>—</span> {v.name}</span>
              <span className="vol-label-sub">{labels[s.id]}</span>
              <span className="vol-label-meta"><Lamp tone={v.progress>=100?'ok':'warn'} size={8}/> {v.progress}% готовность</span>
            </button>
          );
        })}
        <div className="radial-core">
          <div className="core-plaque">
            <Heading className="core-title">Сводная <em>ИД</em></Heading>
            <div className="core-sub">единство материалов, листов и сертификатов</div>
            <div className="core-rule" />
            <div className="core-meta"><span>{project.checkedPages} стр.</span><i /> <span>{project.systems.length} системы</span><i /> <span>{overall}% готовность</span></div>
            <button type="button" className={`core-assemble ${assembling ? 'is-busy' : ''}`} onClick={onAssemble} disabled={assembling}>
              <span className="core-btn-icon"><Sparkle size={16}/></span>
              <span>{assembling ? 'Сведение томов…' : 'Собрать сводную ИД'}</span>
              <Icon name="arrow" size={17}/>
            </button>
          </div>
        </div>
        <div className="radial-footnote"><span className="footline" />Нажмите на дугу или подпись, чтобы открыть отдельный том<span className="footline" /></div>
      </div>
      {/* Мобильная замена подписям на дугах: те же три тома, крупно и без наложения */}
      <div className="radial-mobile-links" aria-label="Независимые тома">
        {SEGMENTS.map((s) => {
          const v = vol[s.id];
          return (
            <button type="button" key={s.id} onClick={() => onVolume(s.id)} className={`rml rml--${s.id}`}>
              <span className="rml-left"><b>{v.roman}</b><span>{v.name}</span></span>
              <span className="rml-right"><Lamp tone={v.progress >= 100 ? 'ok' : 'warn'} size={8} /><span>{v.pages} стр.</span><Icon name="arrow" size={15} /></span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function MiniOrbit({ project }) {
  const r = 70, cx = 86, cy = 86, ro = r + 11, ri = r - 13;
  const segs = [[-168,-96,'acts'],[-56,16,'schemes'],[43,137,'certificates']];
  const vols = Object.fromEntries(project.volumes.map(v=>[v.id,v]));
  function polar2(rad,a){const ar=a*Math.PI/180;return [cx+rad*Math.cos(ar),cy+rad*Math.sin(ar)];}
  function d(rad,deg){const p=polar2(rad,deg);return p[0].toFixed(1)+' '+p[1].toFixed(1);}
  return (
    <svg className="mini-orbit" viewBox="0 0 172 172" aria-hidden="true">
      <defs><linearGradient id="mini-gold" x1="0" x2="1"><stop offset="0" stopColor="#d2b26e"/><stop offset=".55" stopColor="#9b773d"/><stop offset="1" stopColor="#e9d39b"/></linearGradient></defs>
      <circle cx="86" cy="86" r="82" fill="none" stroke="#b6a480" strokeWidth=".7" strokeDasharray="1 5" opacity=".55"/>
      {segs.map(([s,e,id],k)=>{
        const a=polar2(ro,s),b=polar2(ro,e),c=polar2(ri,e),dd=polar2(ri,s);
        const path=`M${a[0]} ${a[1]} A${ro} ${ro} 0 0 1 ${b[0]} ${b[1]} L${c[0]} ${c[1]} A${ri} ${ri} 0 0 0 ${dd[0]} ${dd[1]} Z`;
        return <g key={id}><path d={path} fill="url(#mini-gold)" opacity=".93"/><path d={`M${polar2(ro-4,s+4)[0]} ${polar2(ro-4,s+4)[1]} A${ro-4} ${ro-4} 0 0 1 ${polar2(ro-4,e-4)[0]} ${polar2(ro-4,e-4)[1]}`} stroke="#fff7e4" strokeWidth="2.5" fill="none" opacity=".55"/>
          <circle cx={polar2((ro+ri)/2,s+(e-s)*.22)[0]} cy={polar2((ro+ri)/2,s+(e-s)*.22)[1]} r="3.3" fill={vols[id].progress>=100?'#67ca8c':'#efb847'} stroke="#4d432f" strokeWidth=".55"/>
          <circle cx={polar2((ro+ri)/2,s+(e-s)*.67)[0]} cy={polar2((ro+ri)/2,s+(e-s)*.67)[1]} r="3.3" fill={vols[id].progress>=100?'#67ca8c':'#efb847'} stroke="#4d432f" strokeWidth=".55"/>
        </g>;
      })}
      <circle cx="86" cy="86" r="40" fill="#f8f3e9" stroke="#c3aa77" strokeWidth=".8"/>
      <path d="M86 67 103 104H95l-2.6-6.2H79.6L77 104h-8L86 67Z" fill="none" stroke="url(#mini-gold)" strokeWidth="1.7"/>
      <path d="M81 89h10" stroke="url(#mini-gold)" strokeWidth="2"/>
    </svg>
  );
}
