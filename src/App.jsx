import React, { useState, useEffect, useMemo, useCallback, Suspense, lazy, useRef } from 'react';
import { api } from './api.js';
import { StaticNotice } from './components/StaticNotice.jsx';
import { AtlasContext } from './context.js';
import { Header, Footer, AssembleOverlay } from './components/Layout.jsx';
import { LoadingState, ErrorState } from './components/States.jsx';
import Home from './pages/Home.jsx';
// Остальные страницы грузятся отдельными чанками по маршруту: главная
// (первый экран) не тянет код ТОМ 1–3, аудита, методики и архива.
const Projects = lazy(() => import('./pages/Projects.jsx'));
const Project = lazy(() => import('./pages/Project.jsx'));
const Volume = lazy(() => import('./pages/Volume.jsx'));
const Audit = lazy(() => import('./pages/Audit.jsx'));
const Library = lazy(() => import('./pages/Library.jsx'));
const Archive = lazy(() => import('./pages/Archive.jsx'));
const Services = lazy(() => import('./pages/Services.jsx'));
const Privacy = lazy(() => import('./pages/Privacy.jsx'));
const Tom1AI = lazy(() => import('./pages/Tom1AI.jsx'));
const Tom2AI = lazy(() => import('./pages/Tom2AI.jsx'));
const Tom3AI = lazy(() => import('./pages/Tom3AI.jsx'));

export const VOL_IDS = ['acts','schemes','certificates'];

function parsePath(pathname) {
  let p = pathname.replace(/\/+$/, '');
  if (!p) p = '/';
  const parts = p.split('/').filter(Boolean).map(x => decodeURIComponent(x));
  let route = { name:'notfound', key:p, path:p };
  if (parts.length === 0) route = { name:'home', key:p, path:p };
  else if (parts[0] === 'projects' && parts.length === 1) route = { name:'projects', key:p, path:p };
  else if (parts[0] === 'projects' && parts.length === 2) route = { name:'project', pid:parts[1], key:p, path:p };
  else if (parts[0] === 'projects' && parts.length === 4 && parts[2] === 'volumes') route = { name:'volume', pid:parts[1], vid:parts[3], key:p, path:p };
  else if (parts[0] === 'audit') route = { name:'audit', pid:parts[1], key:p, path:p };
  else if (parts[0] === 'library') route = { name:'library', key:p, path:p };
  else if (parts[0] === 'archive') route = { name:'archive', key:p, path:p };
  else if (parts[0] === 'services') route = { name:'services', key:p, path:p };
  else if (parts[0] === 'privacy') route = { name:'privacy', key:p, path:p };
  else if (parts[0] === 'tom1') route = { name:'tom1', key:p, path:p };
  else if (parts[0] === 'tom2') route = { name:'tom2', key:p, path:p };
  else if (parts[0] === 'tom3') route = { name:'tom3', key:p, path:p };
  return route;
}

const TITLES = {
  home:'AI-ИД — исполнительная документация под ключ',
  projects:'Объекты и тома исполнительной документации — AI-ИД',
  project:'Объект ИД — AI-ИД',
  volume:'Том ИД — AI-ИД',
  audit:'ИИ-аудит исполнительной документации — AI-ИД',
  library:'Методика и нормативы исполнительной документации — AI-ИД',
  archive:'Архив сборок исполнительной документации — AI-ИД',
  services:'Услуги и стоимость исполнительной документации — AI-ИД',
  privacy:'Политика обработки персональных данных — AI-ИД',
  tom1:'Том 1. Акты и ведомости — AI-сборка | AI-ИД',
  tom2:'Том 2. Исполнительные схемы — замена штампов | AI-ИД',
  tom3:'Том 3. Сертификаты и паспорта по реестру | AI-ИД',
  notfound:'Страница не найдена — AI-ИД',
};

const VOLUME_TITLES = {
  acts:'Акты и ведомости',
  schemes:'Исполнительные схемы',
  certificates:'Сертификаты и паспорта',
};

export default function App() {
  const [path,setPath] = useState(window.location.pathname || '/');
  const route = useMemo(()=>parsePath(path),[path]);
  const [projects,setProjects] = useState([]);
  const [loadError,setLoadError] = useState('');
  const [loading,setLoading] = useState(true);
  const [selectedPid,setSelectedPid] = useState(() => { try { return localStorage.getItem('atlas.selectedPid') || 'school'; } catch(_) { return 'school'; } });
  const [assemble,setAssemble] = useState(null);
  const [assembling,setAssembling] = useState(false);
  const [archiveTick,setArchiveTick] = useState(0);

  const loadProjects = useCallback(async () => {
    setLoading(true); setLoadError('');
    try { const r = await api('/api/projects'); setProjects(r.projects); }
    catch (e) { setLoadError(e.message); }
    finally { setLoading(false); }
  }, []);

  useEffect(()=>{ loadProjects(); }, [loadProjects]);
  useEffect(()=>{
    const onPop = () => setPath(window.location.pathname || '/');
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);
  useEffect(()=>{
    if (route.pid) setSelectedPid(route.pid);
  }, [route.pid]);
  useEffect(()=>{
    if (projects.length && !projects.some(p=>p.id===selectedPid)) setSelectedPid(projects[0].id);
  }, [projects, selectedPid]);
  useEffect(()=>{
    try { localStorage.setItem('atlas.selectedPid', selectedPid); } catch(_) {}
  }, [selectedPid]);
  useEffect(()=>{
    window.scrollTo({ top:0, behavior:'instant' });
  }, [route.key]);
  const ymFirstRoute = useRef(true);
  useEffect(()=>{
    if (ymFirstRoute.current) { ymFirstRoute.current = false; return; }
    if (typeof window.ym === 'function') window.ym(116268500, 'hit', window.location.href);
  }, [route.key]);
  useEffect(()=>{
    // Заголовок вкладки повторяет SEO-title, который сервер подставляет в
    // index.html для этого маршрута; для объекта и тома — с названием.
    let title = TITLES[route.name] || TITLES.notfound;
    if (route.name === 'project') {
      const pr = projects.find(p=>p.id===route.pid);
      if (pr) title = `${pr.short || pr.title} — объект ИД | AI-ИД`;
    } else if (route.name === 'volume') {
      const pr = projects.find(p=>p.id===route.pid);
      if (pr) title = `${VOLUME_TITLES[route.vid] || 'Том'} · ${pr.short || pr.title} — AI-ИД`;
    }
    document.title = title;
  }, [route.key, route.name, route.pid, route.vid, projects]);

  const navigate = useCallback((to) => {
    if (to === window.location.pathname) { window.scrollTo({top:0,behavior:'smooth'}); return; }
    window.history.pushState({}, '', to);
    setPath(to);
  }, []);

  const routeHasProject = route.pid && projects.some(p=>p.id===route.pid);
  const activePid = routeHasProject ? route.pid : selectedPid;
  const activeProject = projects.find(p=>p.id===activePid) || projects[0] || null;

  const openAssemble = useCallback((pid, volumes = VOL_IDS) => {
    if (assembling) return;
    const p = projects.find(x=>x.id===pid);
    if (!p) return;
    setAssemble({ status:'select', project:p, selected: VOL_IDS.filter(v => volumes.includes(v)) });
  }, [projects, assembling]);

  const toggleVolume = useCallback((vid) => {
    setAssemble(a => {
      if (!a || a.status !== 'select') return a;
      const has = a.selected.includes(vid);
      return { ...a, selected: has ? a.selected.filter(x => x !== vid) : VOL_IDS.filter(x => x === vid || a.selected.includes(x)) };
    });
  }, []);

  const runAssemble = useCallback(async () => {
    if (!assemble || assemble.status !== 'select' || assembling) return;
    const p = assemble.project;
    const volumes = VOL_IDS.filter(v => assemble.selected.includes(v));
    if (!volumes.length) return;
    setAssemble({ status:'working', project:p, selected: volumes });
    setAssembling(true);
    try {
      const r = await api(`/api/projects/${p.id}/assemble`, { method:'POST', body:{ volumes } });
      setAssemble({ status:'done', project:p, build:r.build });
      setArchiveTick(v => v + 1);
    } catch (e) {
      setAssemble({ status:'error', project:p, error:e.message });
    } finally { setAssembling(false); }
  }, [assemble, assembling]);

  const closeAssemble = useCallback(() => setAssemble(null), []);

  let page = null;
  if (loading && projects.length === 0) page = <LoadingState/>;
  else if (loadError && projects.length === 0) page = <ErrorState message={loadError} onRetry={loadProjects}/>;
  else if (route.name === 'home') page = <Home/>;
  else if (route.name === 'projects') page = <Projects/>;
  else if (route.name === 'project') page = <Project/>;
  else if (route.name === 'volume') page = <Volume/>;
  else if (route.name === 'audit') page = <Audit/>;
  else if (route.name === 'library') page = <Library/>;
  else if (route.name === 'archive') page = <Archive/>;
  else if (route.name === 'services') page = <Services/>;
  else if (route.name === 'privacy') page = <Privacy/>;
  else if (route.name === 'tom1') page = <Tom1AI/>;
  else if (route.name === 'tom2') page = <Tom2AI/>;
  else if (route.name === 'tom3') page = <Tom3AI/>;
  else page = <div className="page"><div className="empty"><span className="kicker">404 · вне контура</span><h1 className="page-title">Страница не найдена</h1><p>Адрес не относится ни к одному тому или разделу.</p><button className="btn btn-ghost" onClick={()=>navigate('/')}>На пульт сборки</button></div></div>;

  const ctx = { path, route, projects, loading, loadError, navigate, selectedPid: activePid, setSelectedPid, activeProject, assembling, openAssemble, runAssemble, toggleVolume, assemble, closeAssemble, archiveTick };
  return (
    <AtlasContext.Provider value={ctx}>
      {!(loading && projects.length===0) && !(loadError && projects.length===0) && <Header/>}
      <StaticNotice/>
      <main><Suspense fallback={<LoadingState/>}>{page}</Suspense></main>
      {projects.length>0 && <Footer/>}
      <AssembleOverlay/>
    </AtlasContext.Provider>
  );
}
