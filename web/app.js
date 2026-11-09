'use strict';
/* WiFi Analyzer PC — data sources: Native Wi-Fi on PC and remote MiWiFi RF scan. */
const ICONS = {
  wifi:'<path d="M2 8.8a15 15 0 0 1 20 0"/><path d="M5 12a10 10 0 0 1 14 0"/><path d="M8.5 15.5a5 5 0 0 1 7 0"/><circle cx="12" cy="19" r="1" fill="currentColor" stroke="none"/>',
  layout:'<rect x="3" y="3" width="7" height="7" rx="1.3"/><rect x="14" y="3" width="7" height="7" rx="1.3"/><rect x="3" y="14" width="7" height="7" rx="1.3"/><rect x="14" y="14" width="7" height="7" rx="1.3"/>',
  chart:'<path d="M3 3v18h18"/><path d="M6 15l4-5 4 3 6-8"/>',
  activity:'<polyline points="2,12 7,12 10,5 14,19 17,12 22,12"/>',
  devices:'<rect x="2" y="4" width="14" height="12" rx="2"/><path d="M6 20h7M9 16v4"/><rect x="17" y="9" width="5" height="10" rx="1"/>',
  shield:'<path d="M12 22c4-2 8-4.5 8-10V5l-8-3-8 3v7c0 5.5 4 8 8 10z"/><path d="m9 12 2 2 4-4"/>',
  gauge:'<path d="M5.5 18a9 9 0 1 1 13 0"/><path d="M12 13l4-4"/><circle cx="12" cy="13" r="1" fill="currentColor" stroke="none"/>',
  settings:'<path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6 7 7M17 17l1.4 1.4M18.4 5.6 17 7M7 17l-1.4 1.4"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="2"/>',
  monitor:'<rect x="2" y="4" width="20" height="14" rx="2"/><path d="M8 22h8M12 18v4"/>',
  refresh:'<path d="M20 7v5h-5M4 17v-5h5"/><path d="M5 9a8 8 0 0 1 14-2l1 5M4 12l1 5a8 8 0 0 0 14-2"/>',
  search:'<circle cx="11" cy="11" r="7"/><path d="m16 16 5 5"/>',
  download:'<path d="M12 3v13m-5-5 5 5 5-5M4 18v3h16v-3"/>',
  upload:'<path d="M12 17V4m-5 5 5-5 5 5M4 18v3h16v-3"/>',
  arrow:'<path d="M4 12h16m-6-6 6 6-6 6"/>',
  router:'<rect x="3" y="12" width="18" height="8" rx="2"/><path d="M7 12V6m10 6V6M5 6l2-3 2 3m6 0 2-3 2 3"/><circle cx="7" cy="16" r=".7" fill="currentColor" stroke="none"/><circle cx="11" cy="16" r=".7" fill="currentColor" stroke="none"/>',
  sparkles:'<path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3zM5 16l.8 2.2L8 19l-2.2.8L5 22l-.8-2.2L2 19l2.2-.8L5 16z"/>',
  check:'<path d="m4 12 5 5L20 6"/>',
  alert:'<path d="M12 3 2 21h20L12 3z"/><path d="M12 9v5m0 3v.2"/>',
  info:'<circle cx="12" cy="12" r="10"/><path d="M12 11v6m0-10v.5"/>',
  trash:'<path d="M3 6h18M8 6V4h8v2M5 6l1 15h12l1-15M10 10v7m4-7v7"/>',
  lock:'<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
  play:'<path d="m7 4 14 8-14 8V4z"/>',
  plus:'<path d="M12 4v16M4 12h16"/>',
  pencil:'<path d="M12 20H4v-8L17 3l4 4-9 13zM14 6l4 4"/>',
  menu:'<path d="M3 6h18M3 12h18M3 18h18"/>',
  external:'<path d="M13 4h7v7m0-7-9 9M19 13v6H5V5h6"/>',
  globe:'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c-5 5-5 13 0 18M12 3c5 5 5 13 0 18"/>',
  server:'<rect x="3" y="3" width="18" height="8" rx="2"/><rect x="3" y="13" width="18" height="8" rx="2"/><path d="M7 7h.01M7 17h.01"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
};
const icon = (name) => `<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${ICONS[name] || ICONS.info}</svg>`;
const $ = (id) => document.getElementById(id);
const storageGet = (kind,key) => {try{return window[kind].getItem(key)}catch{return null}};
const storageSet = (kind,key,value) => {try{window[kind].setItem(key,value)}catch{}};
const esc = (v) => String(v == null ? '' : v).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = (v, suffix='') => v == null || !Number.isFinite(+v) ? '—' : `${Number(v).toLocaleString('ru-RU', {maximumFractionDigits: 1})}${suffix}`;
const dt = (v) => { try{return new Date(v).toLocaleString('ru-RU',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'});}catch{return '—';} };
const timeOnly = (v) => {try{return new Date(v).toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit',second:'2-digit'});}catch{return '—';}};
const ROUTER_ADAPTER='router:miwifi';
const isRouterSource=()=>state.settings.adapter_id===ROUTER_ADAPTER;
const PAGES = {overview:'Обзор',networks:'Wi-Fi сети',channels:'Анализ каналов',signal:'История сигнала',devices:'Устройства в сети',diagnostics:'Диагностика',speed:'Тест скорости',router:'Роутер MiWiFi',settings:'Настройки'};
const state = {
  page: 'channels', band: '2.4 GHz', channelRange:'near', snapshot: null, deviceData: null, diagnostics: null,
  adapters: [], routerPing: null, pingBusy:false, demo: storageGet('sessionStorage','wifi-demo') === '1' || new URLSearchParams(location.search).has('demo'),
  settings: {aliases:{}, refresh_seconds:4, min_signal:-100, hidden:true, adapter_id:null},
  history: {}, selectedAP: '', scanBusy:false, liveBusy:false, lastScanStamp:null, busy:{}, intervalId:null, liveTimer:null, toastId:null,
  search:'', networkBand:'all', networkSort:'signal', speedServers:[], speedServersMeta:null, speedServersLoading:false, speedServersLastCheck:0, wsChecking:false,
  routerSession:{connected:false},routerWifi:null,routerDevices:null,routerRadios:null,routerMesh:null,routerBusy:{}
};

async function api(path, opts={}) {
  const controller=new AbortController(); const timeout=setTimeout(()=>controller.abort(),opts.timeout||35000);
  try {
    const response=await fetch(path, {method:opts.method||'GET',headers:opts.data?{'Content-Type':'application/json'}:{},body:opts.data?JSON.stringify(opts.data):undefined,signal:controller.signal,cache:'no-store'});
    let data=await response.json();
    if(!response.ok) throw Error(data.error || `Ошибка HTTP ${response.status}`);
    return data;
  } finally {clearTimeout(timeout);}
}
function toast(message, failure=false) {
  const el=$('toast'); el.textContent=message; el.style.background=failure?'#4c2937':'#23443e';el.style.borderColor=failure?'#764052':'#3c766d';el.classList.remove('hidden');
  clearTimeout(state.toastId);state.toastId=setTimeout(()=>el.classList.add('hidden'),4100);
}
function notice(message) {
  $('notice-text').textContent=message;
  $('notice').classList.toggle('hidden',!message);
}
function connected() {return state.snapshot?.info?.connected || null;}
function alias(ssid) {return state.settings.aliases?.[ssid] || ssid || '(скрытая сеть)';}
function allNetworks() {return state.snapshot?.networks || [];}
function networks() {
  return allNetworks().filter(n=>n.dbm==null || n.dbm>=state.settings.min_signal)
    .filter(n=>state.settings.hidden || n.ssid!=='(скрытая сеть)');
}
function colorFor(str) {
  const colors=['#ff6a6b','#60d985','#ffcc3e','#67bbff','#c28bff','#ff9957','#4ed2d9','#e884d5','#90db70'];
  let h=0; for(const ch of String(str))h=(h*31+ch.charCodeAt(0))>>>0;
  return colors[h%colors.length];
}
function signalLabel(dbm) {
  if(dbm==null) return 'Нет данных';
  if(dbm>=-55) return 'Отличный';if(dbm>=-67) return 'Хороший';if(dbm>=-75) return 'Средний';return 'Слабый';
}
function signalBars(dbm) {
  let n=dbm==null?0:dbm>=-55?4:dbm>=-67?3:dbm>=-78?2:1;
  let cls=dbm!=null&&dbm<-77?'bad':dbm!=null&&dbm<-66?'medium':'';
  return `<div class="meter-bars" aria-label="${esc(signalLabel(dbm))}">${[1,2,3,4].map(i=>`<i class="${i<=n?'on '+cls:''}"></i>`).join('')}</div>`;
}
function empty(title,desc,ico='wifi') {return `<div class="empty-content">${icon(ico)}<h3>${esc(title)}</h3><p>${esc(desc)}</p></div>`;}
function badgeSecurity(s) {
  const ss=String(s||'').toUpperCase();
  const cls=ss.includes('WPA3')?'green':ss.includes('WPA')?'purple':/(OPEN|NONE|ОТКР|WEP)/.test(ss)?'warn':'';
  return `<span class="badge ${cls}">${esc(s||'Неизвестно')}</span>`;
}
function metric(label,value,sub,type='wifi',cls='') {
  return `<div class="metric-card"><span class="metric-label">${esc(label)}</span><span class="metric-icon ${cls}">${icon(type)}</span><div class="metric-value">${value}</div><div class="metric-sub">${esc(sub)}</div></div>`;
}
function bestFor(band) {return state.snapshot?.channel_scores?.[band] || [];}
function scoreText(s){return s>=90?'Минимальная загруженность':s>=75?'Низкая загруженность':s>=55?'Умеренная загруженность':'Высокая загруженность';}
function netLine(n,withAction=false) {
  return `<div class="network-item"><div class="network-icon">${icon('wifi')}</div><div class="network-identity"><strong title="${esc(n.ssid)}">${esc(alias(n.ssid))}${n.connected?' <span class="badge green">Ваша</span>':''}</strong><span>${esc(n.bssid||'—')}</span></div><div class="network-tags"><strong>${esc(n.band||'—')}</strong>Канал ${esc(n.channel||'—')}</div><div class="dbm-meter">${signalBars(n.dbm)}<span>${fmt(n.dbm)}</span></div></div>`;
}
function renderHero(){
  const n=connected(), info=state.snapshot?.info||{};
  if(!n && isRouterSource()) {
    $('connection-hero').innerHTML=`<div class="hero-content"><div class="hero-label">${icon('router')} ИСТОЧНИК · MIWIFI</div><h2>Сканирование роутером</h2><div class="hero-description"><span>${esc(info.gateway||'Xiaomi / Redmi')}</span><i></i><span>Найдено ${networks().length} точек доступа</span><i></i><span>Сигнал ПК не измеряется</span></div></div><div class="hero-actions"><div class="hero-signal"><strong>${networks().length}</strong><span>сетей</span></div></div>`;
    return;
  }
  if(!n) {
    $('connection-hero').innerHTML=`<div class="hero-content"><div class="hero-label">${icon('wifi')} СОСТОЯНИЕ WI-FI</div><h2>Нет активного подключения</h2><div class="hero-description"><span>Проверьте Wi-Fi-адаптер и подключение к сети</span></div></div><div class="hero-signal"><strong>—</strong><span>dBm</span></div>`;
    return;
  }
  $('connection-hero').innerHTML=`<div class="hero-content"><div class="hero-label">${icon('wifi')} ВАША ТЕКУЩАЯ СЕТЬ</div><h2 title="${esc(n.ssid)}">${esc(alias(n.ssid))}</h2><div class="hero-description"><span>${icon('router')} ${esc(n.bssid||'BSSID не определён')}</span><i></i><span>${esc(n.band||'—')}</span><i></i><span>Канал ${esc(n.channel||'—')}</span><i></i><span>${esc(n.security||'—')}</span>${info.router_vendor?`<i></i><span>Производитель: ${esc(info.router_vendor)}</span>`:''}</div></div><div class="hero-actions"><div class="hero-signal"><strong>${fmt(n.dbm)}</strong><span>dBm${n.estimated?' ≈':''}</span></div></div>`;
}
function renderMetrics() {
  const ns=networks(), n=connected(), info=state.snapshot?.info||{};
  $('metrics-grid').innerHTML=[
    metric('НАЙДЕНО СЕТЕЙ',fmt(ns.length),'Точки доступа в эфире','wifi'),
    metric('УРОВЕНЬ СИГНАЛА',n?`${fmt(n.dbm)} <small>dBm${n.estimated?' ≈':''}</small>`:'—', n?signalLabel(n.dbm):'Нет подключения','activity','purple'),
    metric('ТЕКУЩИЙ КАНАЛ',n?fmt(n.channel):'—',n?.band||'Диапазон не определён','chart','orange'),
    metric('ЛОКАЛЬНЫЙ IPv4',`<span style="font-size:${info.ip?.length>13?'18':'22'}px">${esc(info.ip||'—')}</span>`,info.interface||'Адрес компьютера','monitor','blue')
  ].join('');
}
function renderOverviewChart(){
  const band=connected()?.band||'2.4 GHz'; $('overview-band-name').textContent=band;
  let ns=networks().filter(n=>n.band===band&&n.channel);
  const chs=band==='2.4 GHz'?Array.from({length:13},(_,i)=>i+1):[...new Set(ns.map(n=>n.channel))].sort((a,b)=>a-b);
  if(!chs.length){$('overview-chart').innerHTML=empty('Нет сетей','В выбранном диапазоне отсутствуют данные.');return;}
  const max=Math.max(1,...chs.map(ch=>ns.filter(n=>n.channel===ch).length));
  const w=650,h=180, left=25, right=10, top=15,bottom=26,plotW=w-left-right,plotH=h-top-bottom;
  const grid=[0,.5,1].map(v=>`<line x1="${left}" y1="${top+v*plotH}" x2="${w-right}" y2="${top+v*plotH}" stroke="#324050" stroke-dasharray="4 6"/>`).join('');
  const bars=chs.map((ch,i)=>{
    const count=ns.filter(n=>n.channel===ch).length;
    const x=left+(i+.15)*(plotW/chs.length), bw=plotW/chs.length*.7, bh=count?Math.max(7,count/max*(plotH-14)):2;
    return `<rect x="${x}" y="${top+plotH-bh}" width="${bw}" height="${bh}" rx="3" fill="${count?'url(#mini-grad)':'#2a3650'}" opacity="${count?1:.45}"><title>Канал ${ch}: ${count} сетей</title></rect><text x="${x+bw/2}" y="${h-7}" text-anchor="middle" fill="#8b9cb3" font-size="11">${ch}</text>`;
  }).join('');
  $('overview-chart').innerHTML=`<svg class="chart-svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" role="img" aria-label="Число сетей по каналам"><defs><linearGradient id="mini-grad" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#ffd96b"/><stop offset="1" stop-color="#a67d2e"/></linearGradient></defs>${grid}${bars}</svg>`;
}
function renderOverviewBest(){
  const band=connected()?.band||'2.4 GHz', scores=bestFor(band), best=scores[0];
  if(!best){$('overview-best').innerHTML=empty('Нет рекомендаций','Не удалось определить возможные каналы.','sparkles');return;}
  const alt=scores.slice(1,3);
  $('overview-best').innerHTML=`<div class="best-main"><div class="best-badge"><strong>${best.channel}</strong><small>КАНАЛ</small></div><div><h3>Рекомендуемый канал · ${esc(band)}</h3><p>${scoreText(best.score)}. Оценка ${best.score}/100.</p></div></div>${alt.map(s=>`<div class="score-label"><span>Канал ${s.channel}</span><strong>${s.score}/100</strong></div><div class="score-track"><span style="width:${s.score}%"></span></div>`).join('')}<div class="panel-foot" style="border:0;margin-top:16px;padding-top:0"><span>Оценка по обнаруженным точкам доступа</span></div>`;
}
function renderOverview(){
  renderHero();renderMetrics();renderOverviewChart();renderOverviewBest();
  const ns=networks().slice(0,3);
  $('overview-networks').innerHTML=ns.length?ns.map(n=>netLine(n)).join(''):empty('Сети не обнаружены','Нажмите «Сканировать» или проверьте доступ к адаптеру.');
}
function renderNetworkSummary(){
  const ns=networks();
  $('network-summary').innerHTML=[['Все точки доступа',ns.length],['2.4 ГГц',ns.filter(n=>n.band==='2.4 GHz').length],['5 ГГц',ns.filter(n=>n.band==='5 GHz').length],['6 ГГц',ns.filter(n=>n.band==='6 GHz').length]].map(([l,v])=>`<div class="stat-cell"><small>${l}</small><strong>${v}</strong></div>`).join('');
}
function renderNetworks(){
  renderNetworkSummary();let ns=networks().filter(n=>(state.networkBand==='all'||n.band===state.networkBand)&&`${n.ssid} ${n.bssid} ${alias(n.ssid)}`.toLowerCase().includes(state.search.toLowerCase()));
  ns.sort((a,b)=>state.networkSort==='ssid'?alias(a.ssid).localeCompare(alias(b.ssid),'ru'):state.networkSort==='channel'?(a.channel||999)-(b.channel||999):(b.dbm??-120)-(a.dbm??-120));
  $('network-rows').innerHTML=ns.length?ns.map(n=>`<tr><td><span class="table-ssid" title="${esc(n.ssid)}">${esc(alias(n.ssid))}${n.connected?' <span class="badge green">Подключена</span>':''}</span><span class="table-bssid">${esc(n.bssid)}</span></td><td><div class="dbm-meter" style="justify-content:flex-start">${signalBars(n.dbm)}<span class="signal-value">${fmt(n.dbm)}</span></div>${n.estimated?'<small style="color:#677d97">≈ dBm</small>':'<small style="color:#677d97">dBm</small>'}</td><td><span class="badge">${esc(n.band||'—')}</span></td><td>${esc(n.channel??'—')}</td><td>${badgeSecurity(n.security)}</td><td><div class="table-actions"><button data-action="alias-edit" data-ssid="${encodeURIComponent(n.ssid)}" title="Назначить псевдоним">${icon('pencil')} Имя</button></div></td></tr>`).join(''):`<tr><td colspan="6" class="empty-table">Нет сетей, соответствующих условиям поиска</td></tr>`;
  $('sidebar-count').textContent=networks().length;
}
function channelFrequency(band, ch){
  return band==='6 GHz' ? 5950+ch*5 : band==='2.4 GHz' ? (ch===14?2484:2407+ch*5) : 5000+ch*5;
}
function channelAxis(band, ns, mode='near'){
  const limits=band==='2.4 GHz'?[2400,2490]:band==='5 GHz'?[5160,5860]:[5940,7125];
  const full=()=>({min:limits[0],max:limits[1],ticks:band==='2.4 GHz'?[1,3,5,7,9,11,13]:band==='5 GHz'?[36,48,64,100,116,132,149,165]:[1,33,65,97,129,161,193,225],focused:false});
  if(mode==='all'||!ns.length||band==='2.4 GHz')return full();
  const fs=ns.map(n=>Number(n.frequency)||channelFrequency(band,Number(n.channel))).filter(Number.isFinite);
  if(!fs.length)return full();
  const lower=Math.min(...fs.map((f,k)=>f-(Number(ns[k]?.width)||20)/2));
  const upper=Math.max(...fs.map((f,k)=>f+(Number(ns[k]?.width)||20)/2));
  const spread=upper-lower;
  if(spread>260)return full();
  const margin=Math.max(20,Math.min(52,spread*.55));
  const min=Math.max(limits[0],Math.floor((lower-margin)/5)*5),max=Math.min(limits[1],Math.ceil((upper+margin)/5)*5);
  const channels=band==='5 GHz'?[36,40,44,48,52,56,60,64,100,104,108,112,116,120,124,128,132,136,140,144,149,153,157,161,165,169,173,177]:Array.from({length:233},(_,i)=>i+1).filter(n=>n%4===1);
  const ticks=channels.filter(ch=>{const f=channelFrequency(band,ch);return f>=min&&f<=max;});
  return {min,max,ticks,focused:true};
}
function renderChannelSvg(){
  const host=$('channel-chart');if(!host)return;
  const ns=networks().filter(n=>n.band===state.band&&Number.isFinite(Number(n.channel))&&Number(n.channel)>0);
  const w=Math.max(320,Math.round(host.clientWidth||850)-8),h=Math.max(210,Math.round(host.clientHeight||270)-8);
  const left=49,right=18,top=23,bottom=33,ww=w-left-right,hh=h-top-bottom;
  const axis=channelAxis(state.band,ns,state.channelRange||'near');
  const xf=(f)=>left+(f-axis.min)/(axis.max-axis.min)*ww;
  const yf=(d)=>top+Math.min(1,Math.max(0,(-d-20)/90))*hh;
  const baseline=yf(-110),levels=[-30,-40,-50,-60,-70,-80,-90,-100];
  const grid=levels.map(v=>`<line x1="${left}" y1="${yf(v)}" x2="${w-right}" y2="${yf(v)}" stroke="#314252" stroke-opacity=".7"/><text x="${left-9}" y="${yf(v)+4}" fill="#b6c3d5" font-size="11" text-anchor="end">${v}</text>`).join('');
  const tickstep= Math.max(1,Math.ceil(axis.ticks.length/(ww/43)));
  const ticks=axis.ticks.filter((_,i)=>i%tickstep===0).map(ch=>{const x=xf(channelFrequency(state.band,ch));return `<line x1="${x}" y1="${top}" x2="${x}" y2="${h-bottom}" stroke="#2f3e50"/><text x="${x}" y="${h-9}" fill="#b6c3d5" font-size="11" text-anchor="middle">${ch}</text>`;}).join('');
  const measured=ns.filter(n=>Number.isFinite(n.dbm));
  const shapes=measured.slice().sort((a,b)=>a.dbm-b.dbm).map((n,i)=>{
    const freq=Number(n.frequency)||channelFrequency(state.band,Number(n.channel));
    const center=xf(freq),half=Math.max(6, ((Number(n.width)||20)/2)/(axis.max-axis.min)*ww);
    const val=yf(n.dbm??-95),c=colorFor(n.bssid||n.ssid),opacity=n.connected?.35:.22;
    const edgeA=Math.max(left,center-half*1.4),edgeB=Math.min(w-right,center+half*1.4);
    const path=`M${edgeA.toFixed(1)},${baseline.toFixed(1)} C${(center-half).toFixed(1)},${(val+18).toFixed(1)} ${(center-half*.60).toFixed(1)},${val.toFixed(1)} ${center.toFixed(1)},${val.toFixed(1)} C${(center+half*.60).toFixed(1)},${val.toFixed(1)} ${(center+half).toFixed(1)},${(val+18).toFixed(1)} ${edgeB.toFixed(1)},${baseline.toFixed(1)} Z`;
    const label=(i%3)*12;
    return `<g data-bssid="${esc(n.bssid)}"><path d="${path}" stroke="${c}" stroke-width="${n.connected?2.5:1.8}" fill="${c}" fill-opacity="${opacity}"/><text x="${center.toFixed(1)}" y="${Math.max(14,val-7-label).toFixed(1)}" fill="${c}" font-size="11" text-anchor="middle" font-weight="650">${esc(alias(n.ssid).slice(0,17))}</text><title>${esc(alias(n.ssid))} | ${fmt(n.dbm)} dBm | канал ${n.channel}</title></g>`;
  }).join('');
  const emptyText=measured.length?'':`<g class="chart-empty-note"><rect x="${w/2-148}" y="${h/2-27}" rx="14" width="296" height="58" fill="#202a35" stroke="#475668"/><text x="${w/2}" y="${h/2-3}" text-anchor="middle" fill="#e3e9f1" font-size="14" font-weight="600">${ns.length?ns.length+' сетей без RSSI':'Нет сетей в диапазоне '+esc(state.band)}</text><text x="${w/2}" y="${h/2+16}" text-anchor="middle" fill="#aebcce" font-size="11">${ns.length?'Роутер не передал уровень сигнала':'Сканируйте снова или переключите диапазон'}</text></g>`;
  host.innerHTML=`<svg class="chart-svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="График каналов ${esc(state.band)}: ${ns.length} сетей">${grid}${ticks}${shapes}${emptyText}<text x="${w-right}" y="${h-9}" fill="#aebcce" text-anchor="end" font-size="10">канал</text></svg>`;
  $('channel-legend').innerHTML=ns.slice(0,18).map(n=>`<span class="network-legend-item" title="${esc(n.bssid)}"><i style="background:${colorFor(n.bssid||n.ssid)}"></i>${esc(alias(n.ssid))}<small>${fmt(n.dbm)} dBm</small></span>`).join('');
  $('channel-legend').hidden=!ns.length;
}

function renderChannelBest(){
  const present=networks().filter(n=>n.band===state.band&&n.channel);
  if(!present.length){
    $('channel-best').innerHTML=empty('Нет измерений','Канал нельзя оценить без обнаруженных точек доступа.','info');
    $('channel-density').innerHTML=empty('Нет измерений','В выбранном диапазоне пока нет сетей.','info');return;
  }
  const scores=bestFor(state.band).slice(0,6);
  $('channel-best').innerHTML=scores.length?scores.map((s,i)=>`<div class="channel-best-row"><div class="channel-rank ${i===0?'top':''}">${i+1}</div><div class="channel-description"><strong>Канал ${s.channel}</strong><span>${s.neighbors} пересекающихся сетей</span></div><strong class="channel-score">${s.score}/100</strong></div>`).join(''):empty('Нет рекомендаций','Нет доступных каналов.');
  const ns=networks().filter(n=>n.band===state.band&&n.channel);
  let chans=state.band==='2.4 GHz'?[1,6,11]:[...new Set(ns.map(n=>n.channel))].sort((a,b)=>a-b).slice(0,14);
  if(!chans.length) { $('channel-density').innerHTML=empty('Нет данных','Ни одной сети в диапазоне.'); return; }
  const vals=chans.map(c=>[c,ns.filter(n=>n.channel===c).length]); const max=Math.max(1,...vals.map(v=>v[1]));
  $('channel-density').innerHTML=vals.map(([ch,count])=>`<div class="density-row"><span>Канал ${ch}</span><div class="density-bar"><span style="width:${count/max*100}%"></span></div><strong>${count}</strong></div>`).join('');
}
function renderChannels(){
  document.querySelectorAll('[data-band]').forEach(el=>{const selected=el.dataset.band===state.band;el.classList.toggle('active',selected);el.setAttribute('aria-pressed',String(selected));});
  $('chart-count').textContent=networks().filter(n=>n.band===state.band).length+' сетей';
  document.querySelectorAll('[data-channel-range]').forEach(el=>{const on=el.dataset.channelRange===state.channelRange;el.classList.toggle('active',on);el.setAttribute('aria-pressed',String(on));});
  renderChannelSvg();renderChannelBest();
  const caption=document.querySelector('#view-channels .chart-caption');
  if(caption)caption.textContent=isRouterSource()?'Источник: радиомодуль MiWiFi. Непредоставленные роутером значения RSSI не подменяются оценкой. Частота сканирования ограничена возможностями прошивки.':'Каждая кривая соответствует BSSID. RSSI Windows берётся из Native Wi-Fi API; свежесть результатов определяется драйвером.';
}
function addHistory(snap){
  const t=snap.timestamp || new Date().toISOString();
  for(const n of snap.networks||[]){
    if(n.dbm==null||!n.bssid)continue;
    if(!state.history[n.bssid])state.history[n.bssid]=[];
    const h=state.history[n.bssid];
    if(h.at(-1)?.t===t)continue;
    h.push({t,v:n.dbm});if(h.length>120)h.splice(0,h.length-120);
  }
  try{localStorage.setItem('wifi-history-v1',JSON.stringify(state.history));}catch{}
}
function renderSignalSelect(){
  const ns=networks();let current=state.selectedAP;
  if(!current||!ns.some(n=>n.bssid===current))current=connected()?.bssid||ns[0]?.bssid||'';
  state.selectedAP=current;
  const signature=ns.map(n=>n.bssid).join('|');
  if($('signal-ap').dataset.signature!==signature){
    $('signal-ap').innerHTML=ns.length?ns.map(n=>`<option value="${esc(n.bssid)}">${esc(alias(n.ssid))} · ${esc(n.bssid)}</option>`).join(''):'<option value="">Точки доступа не обнаружены</option>';
    $('signal-ap').dataset.signature=signature;
  }
  $('signal-ap').value=current;
}

function renderSignal(){
  renderSignalSelect();
  const current=state.selectedAP;
  const ap=networks().find(n=>n.bssid===current);
  const chosen=state.history[current]||[], vals=chosen.map(p=>p.v);
  const now=vals.at(-1);
  $('signal-metrics').innerHTML=[['Текущий сигнал',now,' dBm'],['Среднее',vals.length?vals.reduce((a,b)=>a+b,0)/vals.length:null,' dBm'],['Измерений',vals.length,'']].map(([label,num,suff])=>`<div class="signal-stat"><small>${label}</small><strong>${fmt(num,suff)}</strong></div>`).join('');
  const ns=networks().filter(n=>state.history[n.bssid]?.length);
  const shown=[ap,...ns.filter(n=>n.bssid!==current)].filter(Boolean).slice(0,9);
  const W=1020,H=430,L=57,R=17,T=22,B=40,iw=W-L-R,ih=H-T-B;
  const y=(v)=>T+Math.max(0,Math.min(1,(-v-25)/80))*ih;
  const nowMs=Date.now(), allRecent=shown.flatMap(n=>(state.history[n.bssid]||[]).map(p=>new Date(p.t).getTime()).filter(t=>t>nowMs-120000)), oldest=allRecent.length?Math.min(...allRecent):nowMs-5000;
  const duration=Math.max(20000,Math.min(120000,nowMs-oldest+4500)), from=nowMs-duration;
  const x=(t)=>L+Math.max(0,Math.min(1,(t-from)/duration))*iw;
  const levels=[-30,-40,-50,-60,-70,-80,-90,-100];
  const grid=levels.map(v=>`<line x1="${L}" x2="${W-R}" y1="${y(v)}" y2="${y(v)}" stroke="#434343"/><text x="${L-11}" y="${y(v)+4}" fill="#9a9a9a" font-size="13" text-anchor="end">${v}</text>`).join('');
  const ticks=Array.from({length:7},(_,i)=>{
    const at=from+i*duration/6, xx=x(at);
    return `<line x1="${xx}" x2="${xx}" y1="${T}" y2="${H-B}" stroke="#383838"/><text x="${xx}" y="${H-12}" fill="#aaa" text-anchor="middle" font-size="11">${timeOnly(at)}</text>`;
  }).join('');
  const lines=shown.map(n=>{
    const all=state.history[n.bssid]||[];
    const recent=all.filter(p=>new Date(p.t).getTime()>=from && Number.isFinite(p.v));
    if(!recent.length)return '';
    const pts=recent.map(p=>`${x(new Date(p.t).getTime()).toFixed(1)},${y(p.v).toFixed(1)}`).join(' ');
    const c=colorFor(n.bssid||n.ssid);
    return `<polyline points="${pts}" fill="none" stroke="${c}" stroke-width="${n.bssid===current?2.9:1.7}" stroke-linecap="round" stroke-linejoin="round" opacity="${n.bssid===current?1:.83}"/>`;
  }).join('');
  $('signal-chart').innerHTML=`<svg class="chart-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-label="История RSSI всех обнаруженных точек доступа">${grid}${ticks}${lines}<text x="${L}" y="${T-9}" fill="#aaa" font-size="12">dBm</text></svg>`;
  $('signal-legend').innerHTML=shown.map(n=>`<span class="network-legend-item ${n.bssid===current?'selected':''}" data-select-ap="${esc(n.bssid)}"><i style="background:${colorFor(n.bssid||n.ssid)}"></i>${esc(alias(n.ssid))}<small>${fmt(state.history[n.bssid]?.at(-1)?.v)} dBm</small></span>`).join('');
  $('signal-log').innerHTML=chosen.slice(-8).reverse().map(p=>`<div class="signal-log-item"><strong>${fmt(p.v)} dBm</strong><span>${timeOnly(p.t)}</span></div>`).join('');
}

function renderDevices(){
  const data=state.deviceData;
  if(!data){$('devices-list').innerHTML=empty('Список устройств ещё не загружен',isRouterSource()?'Получите клиентов из панели роутера MiWiFi.':'Нажмите «Обновить ARP» или выполните поиск в подсети.','devices');$('device-summary').innerHTML='';return;}
  const ds=data.devices||[];
  $('device-summary').innerHTML=[['Устройств в таблице',ds.length],['Роутер',data.gateway||'—'],['Этот компьютер',data.local_ip||'—'],['Источник',data.source==='router'?'MiWiFi':data.scanned?'Активный':'ARP']].map(([l,v])=>`<div class="stat-cell"><small>${esc(l)}</small><strong style="font-size:${String(v).length>12?'15':'20'}px">${esc(v)}</strong></div>`).join('');
  $('devices-list').innerHTML=ds.length?ds.map(d=>`<div class="device-row"><div class="device-icon">${icon(d.type==='Роутер'||d.type==='Mesh-узел'?'router':d.type==='Этот компьютер'?'monitor':'devices')}</div><div><strong>${esc(d.name||d.hostname||d.ip)}</strong><small>${esc(d.ip)}${d.vendor?' · '+esc(d.vendor):''}</small></div><span class="device-mac">${esc(d.mac||'MAC неизвестен')}</span><span class="device-tag">${esc(d.type)}</span></div>`).join(''):empty('Устройства не найдены','ARP-таблица пуста. Выполните активное сканирование.');
}
function renderDiagnostics(){
  const t=state.diagnostics?.tests;
  if(t) {
    $('diag-status').textContent=`Успешно: ${t.filter(x=>x.ok).length} / ${t.length}`;
    $('diagnostics-list').innerHTML=t.map(x=>`<div class="diagnostic-row"><span class="diagnostic-status ${x.ok?'':'fail'}">${icon(x.ok?'check':'alert')}</span><div><strong>${esc(x.name)}</strong><p>${esc(x.detail)}</p></div></div>`).join('');
  }
  const info=state.snapshot?.info||{}, n=info.connected||{};
  $('diagnostics-info').innerHTML=[['Сеть (SSID)',alias(n.ssid)||'—'],['BSSID',n.bssid||'—'],['IPv4 компьютера',info.ip||'—'],['Шлюз роутера',info.gateway||'—'],['Производитель шлюза',info.gateway_vendor||'Не определён'],['MAC шлюза',info.gateway_mac||'—'],['Производитель точки доступа',info.ap_vendor||'Не определён'],['Интерфейс',info.interface||'—'],['TX link rate',info.link_tx_mbps?`${fmt(info.link_tx_mbps)} Мбит/с`:'—'],['RX link rate',info.link_rx_mbps?`${fmt(info.link_rx_mbps)} Мбит/с`:'—'],['Частота',n.frequency?`${fmt(n.frequency)} МГц`:'—']].map(([a,b])=>`<div class="detail-pair"><span>${esc(a)}</span><strong>${esc(b)}</strong></div>`).join('');
  $('router-access').innerHTML=info.gateway?`<a class="router-link" href="http://${encodeURI(info.gateway)}/" target="_blank" rel="noreferrer noopener">${icon('external')} Открыть http://${esc(info.gateway)}/</a><p class="small-muted">Определение по OUI может показать производителя сетевого модуля, а не марку устройства. Адрес панели управления может отличаться от адреса шлюза.</p>`:'<p class="small-muted">Адрес шлюза не определён.</p>';
}
function renderSpeed(){
  const info=state.snapshot?.info||{}, p=state.routerPing;
  $('router-ping-value').textContent=p?.ms != null ? fmt(p.ms) : '—';
  $('router-ping-button').disabled=state.pingBusy;
  $('router-ping-state').textContent=state.pingBusy?'Измерение…':p?.ok ? (p.ms==null?p.detail:`Ответ получен · ${timeOnly(p.timestamp)}`):p?.detail||'Ожидание измерения';
  const gw=p?.ip||info.gateway||'—';
  const rows=[['Шлюз',gw],['Адаптер',info.interface||'—'],['Производитель роутера (OUI)',info.router_vendor||'Не определён'],['Источник производителя',info.vendor_source||'—'],['BSSID точки доступа',info.connected?.bssid||'—']];
  $('speed-router-details').innerHTML=rows.map(([a,b])=>`<div class="detail-pair"><span>${esc(a)}</span><strong>${esc(b)}</strong></div>`).join('');
}
function renderAdapterOptions(){
  const local=state.adapters.filter(a=>a.kind!=='router');
  const remote=state.adapters.filter(a=>a.kind==='router');
  const opt=a=>{
    const hardware=a.name||a.description||a.id;
    const aliasName=a.interface_name&&a.interface_name!==hardware?` (${a.interface_name})`:'';
    const offline=a.kind==='router'&&a.state!=='connected';
    return `<option value="${esc(a.id)}" ${offline?'disabled':''}>${esc(hardware+aliasName)}${a.state==='connected'?' · доступен':''}${offline?' · войдите в разделе «Роутер»':''}</option>`;
  };
  const markup=`<option value="">Wi-Fi компьютера (авто)</option>`+
    `<optgroup label="Адаптеры компьютера">${local.map(opt).join('')}</optgroup>`+
    `<optgroup label="Сканирование через сеть">${remote.map(opt).join('')}</optgroup>`;
  for(const key of ['adapter-select','setting-adapter']){
    const el=$(key);if(!el)continue;
    const signature=JSON.stringify(state.adapters.map(a=>[a.id,a.name,a.interface_name,a.state,a.kind]));
    if(el.dataset.signature!==signature){el.innerHTML=markup;el.dataset.signature=signature;}
    el.value=state.settings.adapter_id||'';
    if(el.selectedIndex<0)el.value='';
  }
}
async function loadAdapters(){
  if(state.demo){state.adapters=[{id:'demo-wifi',name:'Демонстрационный Wi-Fi',state:'connected'}];renderAdapterOptions();return;}
  try{
    const data=await api('/api/adapters',{timeout:18000});
    state.adapters=data.adapters||[];
    if(state.settings.adapter_id && !state.adapters.some(a=>a.id===state.settings.adapter_id && (a.kind!=='router'||a.state==='connected'))){
      state.settings.adapter_id=null;
    }
    renderAdapterOptions();
  }catch(e){console.warn('Wi-Fi adapters:',e.message);}
}
async function setAdapter(id){
  const chosen=id||null;
  if(chosen===state.settings.adapter_id)return;
  if(chosen && !state.adapters.some(a=>a.id===chosen && (a.kind!=='router'||a.state==='connected'))){
    toast(chosen===ROUTER_ADAPTER?'Сначала войдите в MiWiFi через раздел «Роутер»':'Источник не найден',true);
    renderAdapterOptions(); if(chosen===ROUTER_ADAPTER)changePage('router');return;
  }
  const previous=state.settings.adapter_id;
  state.settings.adapter_id=chosen;
  if(!state.demo){
    try{state.settings=await api('/api/settings',{method:'POST',data:state.settings});}
    catch(e){state.settings.adapter_id=previous;renderAdapterOptions();toast('Не удалось выбрать адаптер: '+e.message,true);return;}
  }
  state.snapshot=null;state.lastScanStamp=null;state.deviceData=null;state.diagnostics=null;
  state.history={};state.routerPing=null;state.selectedAP='';
  try{localStorage.removeItem('wifi-history-v1');}catch{}
  renderAdapterOptions();renderAll();
  await forceScan();
  if(state.page==='speed')await measureRouterPing();
  toast('Источник данных обновлён');
}
async function measureRouterPing(){
  if(state.pingBusy)return;
  state.pingBusy=true;renderSpeed();
  try{
    state.routerPing=state.demo?{ip:'192.168.1.1',ms:2.3,ok:true,timestamp:new Date().toISOString()}:
      await api('/api/router/ping',{method:'POST',timeout:6500});
  }catch(e){state.routerPing={ms:null,ok:false,detail:e.message};}
  finally{state.pingBusy=false;renderSpeed();}
}
function renderAliasList(){
  const items=Object.entries(state.settings.aliases||{});
  $('alias-list').innerHTML=items.length?items.map(([ssid,name])=>`<div class="alias-item"><div><strong>${esc(name)}</strong><small>SSID: ${esc(ssid)}</small></div><div class="alias-item-actions"><button title="Изменить" data-action="alias-edit" data-ssid="${encodeURIComponent(ssid)}">${icon('pencil')}</button><button title="Удалить" data-action="alias-delete" data-ssid="${encodeURIComponent(ssid)}">${icon('trash')}</button></div></div>`).join(''):`<p class="small-muted">Псевдонимов пока нет. Их можно добавить здесь или в списке сетей.</p>`;
}
function fillSettingsForm(){
  renderAdapterOptions();
  $('setting-interval').value=String(state.settings.refresh_seconds);
  $('setting-signal').value=String(state.settings.min_signal);
  $('setting-hidden').checked=state.settings.hidden;
  $('demo-button').textContent=state.demo?'Выключить демо':'Включить демо';
  $('demo-banner').classList.toggle('hidden',!state.demo);
  renderAliasList();
}
function sidebarStatus(){
  const n=connected(), info=state.snapshot?.info||{};
  const selected=state.adapters.find(a=>a.id===state.settings.adapter_id);
  const source=selected?.name||selected?.description|| (state.settings.adapter_id?'Адаптер не определён':'Все Wi-Fi-адаптеры (авто)');
  $('ctx-connect').textContent=isRouterSource()?'MiWiFi · '+(state.routerSession.ip||info.gateway||'подключён'):state.demo?'Демо · '+(n?alias(n.ssid):'нет сети'):(n?alias(n.ssid):'Нет подключения');
  $('ctx-adapter').textContent=source;
  $('ctx-adapter').title=source+(selected?.interface_name?' · '+selected.interface_name:'');
  $('ctx-gateway').textContent=info.gateway||'Не определён';
  $('ctx-networks').textContent=String(networks().length);
  $('ctx-connect').parentElement.classList.toggle('offline',!n&&!isRouterSource());

  $('sidebar-ssid').textContent=isRouterSource()?'Сканирование MiWiFi':n?alias(n.ssid):'Нет Wi-Fi подключения';
  $('sidebar-count').textContent=networks().length;
  $('sidebar-state').textContent=isRouterSource()?'Данные радиомодуля роутера':n?'Подключено к Wi-Fi':'Wi-Fi не подключён';
  const liveLabel=document.querySelector('.live-label');
  if(liveLabel){const indicator=isRouterSource()?'MIWIFI':'LIVE';if(liveLabel.dataset.mode!==indicator){liveLabel.innerHTML=`<span class="live-dot"></span> ${indicator}`;liveLabel.dataset.mode=indicator;}}
  const liveRssi=$('live-rssi');if(liveRssi&&isRouterSource())liveRssi.textContent='Сканирование роутером';
  $('sidebar-status-dot').classList.toggle('off',!n&&!isRouterSource());
  $('sidebar-platform').textContent=({windows:'Windows',linux:'Linux',macos:'macOS'})[state.snapshot?.platform]||'ПК';
  $('last-scan').textContent=state.snapshot?.timestamp?`Обновлено: ${timeOnly(state.snapshot.timestamp)}`:'Нет данных';
  $('footer-info').textContent=`${state.snapshot?.platform||'ПК'} · 127.0.0.1 · интервал ${state.settings.refresh_seconds} с`;
  
}
function renderAll(){
  sidebarStatus();
  if(state.page==='overview') renderOverview();
  if(state.page==='networks') renderNetworks();
  if(state.page==='channels') renderChannels();
  if(state.page==='signal') renderSignal();
  if(state.page==='devices') renderDevices();
  if(state.page==='diagnostics') renderDiagnostics();
  if(state.page==='speed') renderSpeed();
  if(state.page==='settings') renderAliasList();
  if(state.page==='router') renderRouter();
}
function changePage(page){
  if(!PAGES[page])return;
  state.page=page;document.body.dataset.activePage=page;document.querySelectorAll('.view').forEach(el=>el.classList.toggle('active',el.id==='view-'+page));
  document.querySelectorAll('.nav-item,.mobile-nav-item[data-page]').forEach(el=>{const selected=el.dataset.page===page;el.classList.toggle('active',selected);el.setAttribute('aria-current',selected?'page':'false');});
  $('breadcrumb-current').textContent=PAGES[page];$('sidebar').classList.remove('open');document.body.classList.remove('drawer-open');
  document.title=`${PAGES[page]} — WiFi Analyzer PC`;
  $('view-'+page)?.setAttribute('data-active','1');
  if(page==='signal') renderSignalSelect();
  if(page==='settings') {fillSettingsForm();loadAdapters();}
  if(page==='speed') { measureRouterPing(); if(!state.speedServers.length || Date.now()-state.speedServersLastCheck>30*60*1000)load2ipServers(); }
  if(page==='router') loadRouterSession();
  if(location.hash!=='#'+page) history.replaceState(null,'','#'+page);
  renderAll();window.scrollTo({top:0,behavior:'instant'});
}
function demonstrationSnapshot(){
  const now=new Date().toISOString(), jitter=Math.round((Math.random()-.5)*4);
  const entries=[
    ['HomeNet-5G','A4:91:B1:11:1A:20',-48+jitter,36,5180,'WPA2 / WPA3',true],
    ['Studio-2G','10:7B:44:80:22:35',-56+jitter,6,2437,'WPA2',false],
    ['HomeNet-2G','A4:91:B1:11:1A:1F',-64+jitter,1,2412,'WPA2 / WPA3',false],
    ['Coffee-Guest','60:32:B1:65:44:22',-70-jitter,11,2462,'WPA2',false],
    ['IoT-Network','C8:3A:35:1E:22:AA',-78,6,2437,'WPA2',false],
    ['Mesh-Office','84:CE:11:32:55:CD',-73,44,5220,'WPA3',false],
    ['Neighbor-5G','BC:11:AA:90:12:EE',-85,36,5180,'WPA2',false],
    ['WiFi-6E','64:80:99:0F:12:22',-67,37,6135,'WPA3',false],
    ['Guest-WLAN','44:11:22:1A:9B:01',-87,11,2462,'Open',false]
  ];
  const ns=entries.map(([ssid,bssid,dbm,channel,frequency,security,connected])=>({ssid,bssid,dbm,channel,frequency,security,connected,estimated:false,band:frequency>5925?'6 GHz':frequency>4900?'5 GHz':'2.4 GHz',width:20}));
  const scores={};
  for(const band of ['2.4 GHz','5 GHz','6 GHz']){
    const chs=band==='2.4 GHz'?[1,6,11]:band==='5 GHz'?[36,40,44,48,52,56,60,64,100,104,108,112,149,153,157,161,165]:Array.from({length:58},(_,i)=>i*4+1);
    scores[band]=chs.map(ch=>{
      let neighbor=ns.filter(n=>n.band===band&& !n.connected && Math.abs(n.channel-ch)<(band==='2.4 GHz'?5:4));
      let interference=neighbor.reduce((sum,n)=>sum+(n.dbm+100)/36,0);
      return {channel:ch,score:Math.max(0,Math.round(100/(1+interference*.31))),interference,neighbors:neighbor.length};
    }).sort((a,b)=>b.score-a.score||a.channel-b.channel);
  }
  return {timestamp:now,platform:'windows',version:'1.0.0',networks:ns,info:{connected:ns[0],ip:'192.168.1.101',gateway:'192.168.1.1',interface:'Wi-Fi',link_tx_mbps:866.7,link_rx_mbps:866.7},channel_scores:scores,error:null,scan_ms:350};
}
async function scan(){
  if(state.scanBusy)return;
  state.scanBusy=true;
  try{
    const data=state.demo?demonstrationSnapshot():await api('/api/snapshot',{timeout:9000});
    if(!state.demo)notice(data.error||'');
    const changed=data.timestamp && data.timestamp!==state.lastScanStamp;
    if(changed){
      state.lastScanStamp=data.timestamp;
      state.snapshot=data;
      if(isRouterSource()&&data.scan_status==='completed'){
        state.routerWifi=data.networks||[];
        const status=$('miwifi-wifi-status');if(status)status.textContent=`Радиомодуль MiWiFi · ${timeOnly(data.timestamp)} · ${state.routerWifi.length} сетей`;
      }
      addHistory(data);
      renderAll();
    }else if(!state.snapshot){
      state.snapshot=data;
      renderAll();
    }
    const status=$('scan-progress');
    if(status){
      if(state.demo) status.textContent='ДЕМО · ДАННЫЕ СИМУЛИРУЮТСЯ';
      else if(isRouterSource()&&data.scan_in_progress)status.textContent='● MiWiFi сканирует эфир…';
      else if(data.scan_in_progress)status.textContent='● Поиск точек доступа…';
      else if(data.scan_status && data.scan_status!=='completed')status.textContent=isRouterSource()?'● MiWiFi · '+(data.scan_status==='waiting'?'ожидание':'ошибка сканирования'):'● Драйвер не подтвердил скан · '+(data.scan_status==='timeout'?'таймаут':'ошибка');
      else status.textContent=(isRouterSource()?'● MiWiFi: ':'● Сканирование: ')+fmt(data.age_seconds, ' с назад');
    }
  }catch(e){notice('Ошибка получения данных: '+e.message);}
  finally{state.scanBusy=false;}
}
async function live(){
  if(state.liveBusy||!state.snapshot||document.hidden)return;
  state.liveBusy=true;
  try{
    let data;
    if(state.demo){
      const active=connected();
      data=active?{timestamp:new Date().toISOString(),connected:{bssid:active.bssid,dbm:-48+Math.round((Math.random()-.5)*9)},estimated:false}:null;
    } else data=await api('/api/live',{timeout:6500});
    const updates=data?.network_updates||[];
    if(updates.length){
      const stamp=data.timestamp;
      for(const bss of updates){
        const ap=state.snapshot.networks.find(k=>k.bssid===bss.bssid);
        if(!ap||!Number.isFinite(bss.dbm))continue;
        ap.dbm=bss.dbm;ap.estimated=false;
        if(bss.frequency){ap.frequency=bss.frequency;ap.channel=bss.channel;ap.band=bss.frequency>5925?'6 GHz':bss.frequency>4900?'5 GHz':'2.4 GHz';}
        const hist=state.history[bss.bssid]||(state.history[bss.bssid]=[]);
        if(hist.at(-1)?.t!==stamp){hist.push({t:stamp,v:bss.dbm});if(hist.length>120)hist.shift();}
      }
    }
    const n=data?.connected;
    if(n&&n.bssid&&Number.isFinite(n.dbm)){
      const bssid=n.bssid.toUpperCase();
      const current=state.snapshot.info?.connected;
      if(current?.bssid?.toUpperCase()===bssid){
        current.dbm=n.dbm;current.estimated=data.estimated;
        const entry=state.snapshot.networks.find(k=>k.bssid===bssid);
        if(entry){entry.dbm=n.dbm;entry.estimated=data.estimated;}
        const h=state.history[bssid]||(state.history[bssid]=[]);
        if(h.at(-1)?.t!==data.timestamp){h.push({t:data.timestamp,v:n.dbm});if(h.length>120)h.shift();}
        if(state.page==='signal')renderSignal();
        else if(state.page==='channels')renderChannelSvg();
        else if(state.page==='overview')renderHero();
        const status=$('live-rssi');if(status)status.textContent=fmt(n.dbm)+' dBm'+(data.estimated?' ≈':'');
      }
    }
    if(updates.length && (!n||!n.bssid)){
      if(state.page==='channels')renderChannelSvg();
      if(state.page==='signal')renderSignal();
    }
  }catch(e){console.debug('Fast RSSI read:',e.message);}
  finally{state.liveBusy=false;}
}
async function forceScan(){
  if(!state.demo){try{await api('/api/snapshot/refresh',{method:'POST',timeout:5000});}catch(e){toast('Ошибка запуска сканирования: '+e.message,true);return;}}
  const status=$('scan-progress');if(status)status.textContent='● Запрошено новое сканирование…';
  await scan();
}
function startTimer(){
  if(state.intervalId)clearInterval(state.intervalId);
  if(state.liveTimer)clearInterval(state.liveTimer);
  state.intervalId=setInterval(()=>{if(!document.hidden)scan();},950);
  state.liveTimer=setInterval(live,1000);
  if(state.speedServersTimer)clearInterval(state.speedServersTimer);
  state.speedServersTimer=setInterval(()=>{if(!document.hidden && state.page==='speed'&&!twoIpTest.running)load2ipServers();},30*60*1000);
  if(state.pingTimer)clearInterval(state.pingTimer);
  state.pingTimer=setInterval(()=>{if(state.page==='speed'&&!document.hidden)measureRouterPing();},3000);
}

async function loadSettings(){
  if(state.demo)return;
  try{state.settings={...state.settings,...await api('/api/settings')};}catch(e){console.warn('Settings:',e.message);}
}
async function deviceRefresh(active=false){
  if(state.busy.devices)return;
  state.busy.devices=true;
  let btn=$('devices-scan');if(btn){btn.disabled=true;btn.innerHTML=`<span class="spinner"></span> Поиск…`;}
  try{
    state.deviceData=state.demo?{devices:[{ip:'192.168.1.1',mac:'A4:91:B1:11:1A:20',type:'Роутер',hostname:'router.local'},{ip:'192.168.1.101',mac:null,type:'Этот компьютер',hostname:'desktop'},{ip:'192.168.1.108',mac:'9B:48:52:29:AA:1D',type:'Устройство',hostname:'phone'},{ip:'192.168.1.120',mac:'80:B1:C1:19:89:66',type:'Устройство',hostname:'smart-tv'}],scanned:active,gateway:'192.168.1.1',local_ip:'192.168.1.101'}:await api(active?'/api/devices/scan':'/api/devices',{method:active?'POST':'GET',timeout:90000});
    renderDevices();toast(isRouterSource()?'Список клиентов MiWiFi обновлён':active?'Поиск в локальной сети завершён':'ARP-таблица обновлена');
  }catch(e){toast('Не удалось получить устройства: '+e.message,true);}
  finally{state.busy.devices=false;if(btn){btn.disabled=false;btn.innerHTML=`${icon('search')} Найти устройства`;}}
}
async function runDiagnostics(){
  if(state.busy.diagnostics)return; state.busy.diagnostics=true;
  const btn=$('diagnose-btn');btn.disabled=true;btn.innerHTML='<span class="spinner"></span> Проверка…';
  $('diag-status').textContent='Выполняется…';
  try{
    state.diagnostics=state.demo?{tests:[{name:'IPv4-адрес',ok:true,detail:'192.168.1.101'},{name:'Доступность маршрутизатора',ok:true,detail:'192.168.1.1 · 2 мс'},{name:'DNS',ok:true,detail:'example.com → 93.184.215.14 · 12 мс'},{name:'Интернет (TCP)',ok:true,detail:'1.1.1.1:443 · 21 мс'},{name:'HTTPS',ok:true,detail:'Успешный HTTPS-запрос · 85 мс'}]}:await api('/api/diagnostics',{method:'POST',timeout:40000});renderDiagnostics();
  }catch(e){toast('Ошибка проверки: '+e.message,true);$('diag-status').textContent='Ошибка';}
  finally{state.busy.diagnostics=false;btn.disabled=false;btn.innerHTML=`${icon('play')} Запустить проверку`;}
}
async function saveSettings(){
  state.settings.refresh_seconds=Number($('setting-interval').value);
  state.settings.min_signal=Number($('setting-signal').value);
  state.settings.hidden=$('setting-hidden').checked;
  const adapterChanged=state.settings.adapter_id!==($('setting-adapter').value||null);
  if(adapterChanged){await setAdapter($('setting-adapter').value);}
  if(!state.demo){try{state.settings=await api('/api/settings',{method:'POST',data:state.settings});}catch(e){toast('Ошибка сохранения: '+e.message,true);return;}}
  startTimer();toast('Настройки сохранены');renderAll();
}
function showAliasModal(ssid=''){
  $('alias-ssid').value=ssid;$('alias-name').value=state.settings.aliases[ssid]||'';
  $('alias-modal').classList.remove('hidden');$('alias-name').focus();
}
function downloadCsv(filename,rows){
  const csv='\ufeff'+rows.map(row=>row.map(value=>`"${String(value??'').replaceAll('"','""')}"`).join(';')).join('\r\n');
  const blob=new Blob([csv],{type:'text/csv;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');
  a.href=url;a.download=filename;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function exportNetworks(){
  downloadCsv('wifi-networks-'+new Date().toISOString().slice(0,10)+'.csv', [['SSID','Alias','BSSID','dBm','RSSI estimated','Band','Frequency MHz','Channel','Security','Connected'],...networks().map(n=>[n.ssid,alias(n.ssid),n.bssid,n.dbm,n.estimated?'Yes':'No',n.band,n.frequency,n.channel,n.security,n.connected])]);
  toast('CSV со списком сетей создан');
}
function exportSignal(){
  const h=state.history[state.selectedAP]||[];
  downloadCsv('wifi-signal-'+new Date().toISOString().slice(0,10)+'.csv',[['Timestamp UTC','BSSID','RSSI dBm'],...h.map(p=>[p.t,state.selectedAP,p.v])]);
  toast('CSV с историей сигнала создан');
}
async function demoToggle(on){
  state.demo=on;storageSet('sessionStorage','wifi-demo',on?'1':'0');
  state.snapshot=null;state.lastScanStamp=null;state.deviceData=null;state.diagnostics=null;state.history={};state.selectedAP='';
  if(!on){await loadSettings();await loadAdapters();}else{await loadAdapters();}
  fillSettingsForm();startTimer();await scan();toast(on?'Демонстрационный режим включён':'Реальное сканирование включено');
}
function switchSpeedTab(tab){
  if(!['internet','router'].includes(tab))return;
  const view=$('view-speed');if(!view)return;
  view.dataset.speedActive=tab;
  document.querySelectorAll('[data-speed-tab]').forEach(btn=>{
    const selected=btn.dataset.speedTab===tab;
    btn.classList.toggle('active',selected);
    btn.setAttribute('aria-pressed',String(selected));
  });
}
function speedDiagPretty(diag){
  if(!diag)return 'Для этого запуска подробных данных пока нет. Нажмите «Обновить список».\n';
  return [
    'Время (UTC): '+(diag.timestamp||'—'),
    'Операция: '+(diag.operation||'—'),
    'Результат: '+(diag.status||'—'),
    'Этап: '+(diag.stage||'—'),
    'URL: '+(diag.endpoint||'https://2ip.io/ru/speed/'),
    'Тип ошибки: '+(diag.error_code||'—'),
    'Исключение Python: '+(diag.exception_type||'—'),
    'HTTP-статус: '+(diag.http_status??'—'),
    'HTTPS-прокси: '+(diag.proxy_configured===true?'настроен':diag.proxy_configured===false?'не обнаружен':'—'),
    'Content-Type: '+(diag.content_type||'—'),
    'Размер ответа: '+(diag.bytes_received??'—')+' байт',
    'Время запроса: '+(diag.duration_ms??'—')+' мс',
    'Сообщение: '+(diag.error_message||'—'),
    'Причина / рекомендация: '+(diag.hint||'—'),
    'Резервный источник: '+(diag.fallback_source||'—'),
    'Резервных серверов: '+(diag.fallback_servers??'—'),
    'Получено серверов: '+(diag.server_count??'—')
  ].join('\n');
}
function showSpeedUpdateError(diag, fallback){
  const el=$('speed-update-error');if(!el)return;
  if(!diag||diag.status!=='failed'){el.hidden=true;el.textContent='';return;}
  el.hidden=false;
  const http=diag.http_status?' · HTTP '+diag.http_status:'';
  el.textContent='Онлайн-обновление не выполнено: '+(diag.error_code||'ERROR')+http+' · '+(diag.error_message||'Ошибка запроса')+'. '+(diag.hint||'')+' Используется: '+fallback+'.';
}
let speedDiagnosticsText='';
async function refreshSpeedDiagnostics(){
  const out=$('speed-diagnostics-log');if(!out)return;
  try{
    const data=await api('/api/speed/servers/diagnostics',{timeout:5000});
    const entries=(data.entries||[]).slice(-30).reverse();
    speedDiagnosticsText=entries.length?entries.map((e,i)=>'#'+(entries.length-i)+' · '+speedDiagPretty(e)).join('\n\n'+'─'.repeat(34)+'\n\n'):'Журнал пока пуст. Нажмите «Обновить список».';
    out.textContent=speedDiagnosticsText;
    $('speed-diagnostics-path').textContent='Локальный журнал: '+(data.log_file||'data/speed_servers.log')+' · '+(data.count||0)+' записей';
  }catch(e){
    speedDiagnosticsText='Не удалось открыть локальный журнал: '+e.message;
    out.textContent=speedDiagnosticsText;
  }
}
async function copySpeedDiagnostics(){
  if(!speedDiagnosticsText)await refreshSpeedDiagnostics();
  try{await navigator.clipboard.writeText(speedDiagnosticsText);toast('Журнал скопирован');}
  catch(e){toast('Не удалось скопировать. Используйте «Скачать .log».',true);}
}
async function downloadSpeedDiagnostics(){
  if(!speedDiagnosticsText)await refreshSpeedDiagnostics();
  const blob=new Blob([speedDiagnosticsText],{type:'text/plain;charset=utf-8'});
  const url=URL.createObjectURL(blob);
  const link=document.createElement('a');link.href=url;link.download='wifi-analyzer-2ip-diagnostics.log';
  document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
async function load2ipServers(force=false){
  const select=$('speed-server-select'),btn=$('speed-refresh-servers'),status=$('speed-server-update');
  if(!select||state.speedServersLoading)return;
  if(twoIpTest.running){if(force)toast('Остановите измерение перед обновлением списка',true);return;}
  state.speedServersLoading=true;
  if(btn)btn.disabled=true;
  if(status)status.textContent='Обновляем список серверов 2ip.io…';
  $('speed-update-error').hidden=true;
  const existing=select.value||storageGet('localStorage','wifi-speed-server');
  try {
    const result=await api('/api/speed/servers'+(force?'?refresh=1':''),{timeout:16000});
    const platforms=Array.isArray(result.servers)?result.servers:[];
    const allowed=/^wss:\/\/server-(\d+)\.2ipcore\.com:(\d{2,5})\/ws$/i;
    const partner={'520':'wss://speedtest-2ip.kovrov.net:8001/ws','695':'wss://2ip.nadym.tv:8001/ws'};
    state.speedServers=platforms.filter(s=>{if(typeof s.url!=='string')return false;const m=allowed.exec(s.url);return (m&&String(s.id)===m[1]&&Number(m[2])>=1024&&Number(m[2])<=65535)||partner[String(s.id)]===s.url;});
    state.speedServers.sort((a,b)=>String(a.city).localeCompare(String(b.city),'ru'));
    if(!state.speedServers.length)throw Error('Список доступных площадок пуст');
    state.speedServersMeta=result;
    state.speedServersLastCheck=Date.now();
    const options=state.speedServers.map(s=>`<option value="${esc(s.id)}">${esc(s.city)} · ${esc(s.name)}</option>`).join('');
    select.innerHTML=options;
    const selection=existing&&state.speedServers.some(s=>s.id===existing)?existing:state.speedServers[0].id;
    select.value=selection;
    if(!twoIpTest?.running && selection!==existing) storageSet('localStorage','wifi-speed-server',selection);
    const source={live:'С сайта 2ip.io (онлайн)',cache:'Сохранённый результат онлайн-обновления',import:'Импорт из сохранённой копии',snapshot:'Снимок страницы 2ip.io (офлайн)',fallback:'Резервный список'}[result.source]||'Неизвестный источник';
    const age=result.updated_at?' · '+dt(result.updated_at):'';
    if(status){status.textContent=`${source} · ${state.speedServers.length} серверов${age}${result.error?' · Ошибка обновления (подробности ниже)':''}`;status.title=result.error||'';}
    showSpeedUpdateError(result.diagnostic,source);
    await refreshSpeedDiagnostics();
    if(!twoIpTest.running)$('speed-connect-label').textContent='Готово к измерению. Выберите сервер и нажмите «Начать тест».';
    if(result.error && force)toast('Не удалось обновить 2ip.io: '+(result.diagnostic?.error_code||result.error),true);
  }catch(e){
    if(!state.speedServers.length)select.innerHTML='<option value="">Нет доступных площадок</option>';
    if(status)status.textContent='Ошибка обновления: '+e.message;
    showSpeedUpdateError({status:'failed',error_code:'LOCAL_API_ERROR',error_message:e.message,hint:'Локальный сервер не ответил. Проверьте запущенный Python-процесс.'},'ранее загруженные данные');
    await refreshSpeedDiagnostics();
    if(!twoIpTest.running)$('speed-connect-label').textContent='Не удалось загрузить список серверов 2ip.io';
  }finally{state.speedServersLoading=false;if(btn)btn.disabled=false;}
}
async function import2ipServers(file){
  if(!file)return;
  if(twoIpTest.running){toast('Остановите измерение перед импортом',true);return;}
  if(state.speedServersLoading){toast('Дождитесь завершения загрузки списка',true);return;}
  if(file.size>4_000_000){toast('Максимальный размер ZIP/HTML — 4 МБ',true);return;}
  const status=$('speed-server-update');
  status.textContent='Разбираем сохранённую страницу 2ip.io…';
  const controller=new AbortController();const timer=setTimeout(()=>controller.abort(),20000);
  try{
    const response=await fetch('/api/speed/servers/import',{method:'POST',
      headers:{'Content-Type':'application/octet-stream','X-Import-Filename':encodeURIComponent(file.name)},
      body:file,cache:'no-store',signal:controller.signal});
    const result=await response.json();
    if(!response.ok)throw Error(result.error||'Импорт не выполнен');
    state.speedServersLastCheck=0;
    await load2ipServers();
    toast(`Импортировано ${result.count} площадок из копии 2ip.io`);
  }catch(err){status.textContent='Ошибка импорта: '+err.message;toast('Импорт серверов: '+err.message,true);}
  finally{clearTimeout(timer);$('speed-import-file').value='';}
}
function check2ipServer(){
  if(state.wsChecking)return;
  const s=state.speedServers.find(s=>s.id===$('speed-server-select')?.value);
  if(!s){toast('Выберите сервер 2ip.io',true);return;}
  state.wsChecking=true;
  const btn=$('speed-check-server'),status=$('speed-status-chip'),label=$('speed-connect-label'),num=$('speed-connect-ms');
  btn.disabled=true;btn.textContent='Подключение…';status.textContent='Проверка';status.classList.remove('speed-error','speed-ok');
  label.textContent='Проверяем установку WebSocket-соединения…';num.textContent='—';
  const start=performance.now();let ws=null, finished=false;
  let timeout;
  const done=(ok,message,ms)=>{
    if(finished)return;finished=true;clearTimeout(timeout);
    try{ws?.close(1000,'close');}catch{}
    state.wsChecking=false;btn.disabled=false;btn.innerHTML=`${icon('activity')} Проверить сервер`;
    status.textContent=ok?'Доступен':'Недоступен';status.classList.toggle('speed-ok',ok);status.classList.toggle('speed-error',!ok);
    label.textContent=message;num.textContent=ms!=null ? `${Math.round(ms)} мс (открытие WSS)`:'—';
  };
  try{
    if(!/^wss:\/\/[a-z0-9.-]+:\d{3,5}\/ws$/i.test(s.url))throw Error('Неверный адрес сервера');
    ws=new WebSocket(s.url);ws.binaryType='arraybuffer';
    timeout=setTimeout(()=>done(false,'Тайм-аут соединения (7 секунд)'),7000);
    ws.onopen=()=>done(true,'Соединение WebSocket установлено. Это НЕ ping и НЕ тест скорости.',performance.now()-start);
    ws.onerror=()=>done(false,'Сервер недоступен, или соединение блокирует сеть/браузер');
    ws.onclose=()=>{if(!finished)done(false,'Сервер закрыл соединение');};
  }catch(e){done(false,'Ошибка подключения: '+e.message);}
}

/* 2ip.io public speed server protocol, reimplemented from the user-supplied
   speed-2025.min.js. All rendering is local. Do not POST saved measurements.
   Ping: PING timestamp; download: DOWNLOAD byteCount; upload: binary UPLOAD payload.
   A measurement starts only after a user click and can be cancelled. */
const twoIpTest={running:false,cancelled:false,sockets:new Set(),timers:new Set(),phase:'idle',started:0,bytes:0,lastMB:0,ping:null,down:null,up:null,runId:0,waiters:new Set()};
function speedIndicator(status,msg,fail=false){
  const chip=$('speed-status-chip');chip.textContent=status;chip.classList.toggle('speed-error',fail);chip.classList.toggle('speed-ok',!fail&&status==='Завершён');
  $('speed-connect-label').textContent=msg;
}
function speedUi(){
  const fmtSpeed=v=>Number.isFinite(v)?v.toLocaleString('ru-RU',{maximumFractionDigits:2}):'—';
  $('speed-down').textContent=fmtSpeed(twoIpTest.down);
  $('speed-up').textContent=fmtSpeed(twoIpTest.up);
  $('speed-server-ping').textContent=twoIpTest.ping==null?'—':fmtSpeed(twoIpTest.ping);
}
function speedStop(reason='Остановлено пользователем',failed=false){
  if(!twoIpTest.running)return;
  twoIpTest.cancelled=true;twoIpTest.runId++;
  for(const reject of [...twoIpTest.waiters]){reject(Error('Тест отменён'));}twoIpTest.waiters.clear();
  for(const t of twoIpTest.timers){clearTimeout(t);clearInterval(t);}twoIpTest.timers.clear();
  for(const ws of twoIpTest.sockets){try{ws.close(1000,'done');}catch{}}twoIpTest.sockets.clear();
  twoIpTest.running=false;twoIpTest.phase='idle';twoIpTest.started=0;
  $('speed-server-select').disabled=false;const b=$('speed-check-server');b.disabled=false;b.innerHTML=`${icon('play')} Начать тест`;
  speedIndicator(failed?'Ошибка':(reason==='Тест завершён'?'Завершён':'Остановлен'),reason,failed);
  $('speed-connect-ms').textContent='';speedUi();
}
function speedDelay(ms){return new Promise((resolve,reject)=>{
  if(twoIpTest.cancelled)return reject(Error('Тест отменён'));
  const id=setTimeout(()=>{twoIpTest.timers.delete(id);twoIpTest.cancelled?reject(Error('Тест отменён')):resolve()},ms);twoIpTest.timers.add(id);
});}
function speedSocket(url){return new Promise((resolve,reject)=>{
  if(twoIpTest.cancelled)return reject(Error('Тест отменён'));
  const ws=new WebSocket(url);ws.binaryType='arraybuffer';twoIpTest.sockets.add(ws);
  const t=setTimeout(()=>{try{ws.close()}catch{}reject(Error('Сервер 2ip не отвечает (7 секунд)'));},7000);twoIpTest.timers.add(t);
  ws.onopen=()=>{clearTimeout(t);twoIpTest.timers.delete(t);resolve(ws)};
  ws.onerror=()=>{clearTimeout(t);twoIpTest.timers.delete(t);reject(Error('Ошибка WebSocket (сервер или политика Origin)'))};
  ws.onclose=()=>{twoIpTest.sockets.delete(ws);clearTimeout(t);twoIpTest.timers.delete(t);if(ws.readyState!==WebSocket.OPEN)reject(Error('Соединение WSS закрыто'));};
});}
async function twoIpPing(url){
  const ws=await speedSocket(url);let min=Infinity;
  try{
    for(let n=0;n<13;n++){
      if(twoIpTest.cancelled)throw Error('Тест отменён');
      const ms=await new Promise((resolve,reject)=>{
        const start=performance.now();let done=false;
        const finish=(e=null)=>{if(done)return;done=true;clearTimeout(timer);twoIpTest.timers.delete(timer);twoIpTest.waiters.delete(cancel);if(e)reject(e);else resolve(performance.now()-start)};
        const cancel=e=>finish(e);twoIpTest.waiters.add(cancel);
        const timer=setTimeout(()=>finish(Error('Тайм-аут PING')),4000);twoIpTest.timers.add(timer);
        ws.onmessage=()=>finish();
        try{ws.send('PING '+Date.now())}catch(e){finish(e)};
      });
      min=Math.min(min,ms);twoIpTest.ping=Math.round(min*10)/10;speedUi();
      $('speed-connect-ms').textContent=`${n+1}/13`;
    }
    return min;
  }finally{try{ws.close()}catch{}twoIpTest.sockets.delete(ws);}
}
function speedUploadPacket(n){
  // The original 2ip protocol expects a binary packet beginning with "UPLOAD ".
  const buf=new Uint8Array(n);buf.set([85,80,76,79,65,68,32]);
  for(let i=7;i<n;i++)buf[i]=20+(i%10);
  return buf.buffer;
}
async function twoIpTransfer(url,mode,seconds=14){
  const sockets=new Set(),phaseStart=performance.now();let bytes=0,acks=0,opened=0;
  const download=mode==='download',desired=4;
  const msDuration=seconds*1000;
  const maxSample=5120000;
  const progress=()=>{
    const elapsed=Math.max(.05,(performance.now()-phaseStart)/1000);
    const mbps=bytes*8/elapsed/1000000;
    if(download)twoIpTest.down=mbps;else twoIpTest.up=mbps;
    speedUi();
    $('speed-connect-ms').textContent=`${Math.min(100,Math.round(elapsed/seconds*100))}%`;
    $('speed-progress').style.width=`${Math.min(100,elapsed/seconds*100)}%`;
    return mbps;
  };
  const updater=setInterval(progress,125);twoIpTest.timers.add(updater);
  const spawn=async()=>{
    let ws;try{ws=await speedSocket(url)}catch(e){if(!opened)throw e;return;}
    if(twoIpTest.cancelled||twoIpTest.phase!==mode){ws.close();return;}
    opened++;sockets.add(ws);
    let sampleSize=5000,prev=performance.now();
    const send=()=>{
      if(twoIpTest.cancelled||twoIpTest.phase!==mode||ws.readyState!==WebSocket.OPEN)return;
      try{download?ws.send('DOWNLOAD '+sampleSize):ws.send(speedUploadPacket(sampleSize));}catch{try{ws.close()}catch{}}
    };
    ws.onmessage=()=>{
      if(twoIpTest.cancelled||twoIpTest.phase!==mode)return;
      bytes+=sampleSize;acks++;
      const now=performance.now();
      if(now-prev<300&&sampleSize<maxSample)sampleSize=Math.min(maxSample,sampleSize*(download?4:2));
      prev=now;
      if(ws.bufferedAmount<maxSample*3)send();
    };
    send();
  };
  try{
    // Require at least one WebSocket to open, but don't fail the measurement for
    // individual subsequent sockets that cannot connect.
    await spawn();
    await Promise.allSettled(Array.from({length:desired-1},()=>spawn()));
    if(!opened)throw Error('Нет подключений к серверу');
    // The 2ip original expands to 8–12 sockets on high-speed links.
    await speedDelay(650);
    if(progress()>50){await Promise.allSettled(Array.from({length:4},()=>spawn()));}
    const remaining=Math.max(0,msDuration-(performance.now()-phaseStart));
    await speedDelay(remaining);
    const elapsed=Math.max(.05,(performance.now()-phaseStart)/1000);
    if(!acks)throw Error('Нет ответов сервера на '+(download?'DOWNLOAD':'UPLOAD'));
    const result=bytes*8/elapsed/1000000;
    return result;
  }finally{
    clearInterval(updater);twoIpTest.timers.delete(updater);
    for(const ws of sockets){try{ws.close()}catch{}twoIpTest.sockets.delete(ws);}
  }
}
async function start2ipSpeedTest(){
  if(twoIpTest.running){speedStop();return;}
  const server=state.speedServers.find(s=>s.id===$('speed-server-select')?.value);
  if(!server||!/^wss:\/\/[a-z0-9.-]+:\d{3,5}\/ws$/i.test(server.url)) {toast('Выберите сервер 2ip.io',true);return;}
  twoIpTest.running=true;twoIpTest.cancelled=false;const runId=++twoIpTest.runId;twoIpTest.phase='ping';twoIpTest.ping=null;twoIpTest.down=null;twoIpTest.up=null;speedUi();
  $('speed-server-select').disabled=true;$('speed-check-server').innerHTML=`${icon('trash')} Остановить`;
  $('speed-progress').style.width='0%';speedIndicator('PING','Измерение задержки до сервера 2ip.io…');
  try{
    await twoIpPing(server.url);
    if(twoIpTest.cancelled||twoIpTest.runId!==runId)return;
    twoIpTest.phase='download';speedIndicator('Загрузка','Измеряем скорость скачивания…');$('speed-progress').style.width='0%';
    twoIpTest.down=await twoIpTransfer(server.url,'download');
    if(twoIpTest.cancelled||twoIpTest.runId!==runId)return;
    twoIpTest.phase='upload';speedIndicator('Отдача','Измеряем скорость отправки…');$('speed-progress').style.width='0%';
    twoIpTest.up=await twoIpTransfer(server.url,'upload');
    if(twoIpTest.cancelled||twoIpTest.runId!==runId)return;
    $('speed-progress').style.width='100%';speedStop('Тест завершён');
  }catch(e){
    if(twoIpTest.cancelled||twoIpTest.runId!==runId)return;
    speedStop('Тест прерван: '+e.message,true);
  }
}

// Read-only router integration. This deliberately never saves passwords or tokens in the browser.
function renderRouter(){
  const r=state.routerSession||{}, online=!!r.connected;
  const indicator=$('miwifi-indicator');if(!indicator)return;
  indicator.textContent=online?'Подключён · '+(r.ip||''): 'Нет подключения';
  indicator.classList.toggle('online',online);
  const auth=$('miwifi-session');
  if(online){
    if(auth.dataset.mode!=='connected'){
      auth.innerHTML=`<div class="router-connected">${icon('check')} <div><strong>${esc(r.ip||'Роутер')}</strong><small>Сессия Xiaomi/Redmi MiWiFi активна</small></div><button type="button" class="button button-primary button-sm" data-action="router-use-source">${isRouterSource()?'Выбран как источник':'Использовать для графиков'}</button><button type="button" class="button button-secondary button-sm" data-action="router-logout">Выйти</button></div>`;
      auth.dataset.mode='connected';
    }else{
      const strong=auth.querySelector('strong');if(strong)strong.textContent=r.ip||'Роутер';
      const selectBtn=auth.querySelector('[data-action="router-use-source"]');if(selectBtn)selectBtn.textContent=isRouterSource()?'Выбран как источник':'Использовать для графиков';
    }
  } else if(auth.dataset.mode!=='login'){
    auth.innerHTML=`<form id="miwifi-login-form" class="router-login" autocomplete="off"><label>IP роутера<input class="modal-input" id="miwifi-ip" name="routerIp" inputmode="decimal" placeholder="192.168.31.1" aria-label="IP роутера" value="${esc(r.suggested_ip||'')}"/></label><label>Пароль администратора<input class="modal-input" id="miwifi-password" name="routerPassword" type="password" autocomplete="off" placeholder="Пароль панели MiWiFi" aria-label="Пароль администратора"/></label><button class="button button-primary" type="submit" id="miwifi-login-button">${icon('lock')} Войти</button></form><div id="miwifi-login-error" class="router-login-error" role="alert"></div>`;
    auth.querySelector('form').addEventListener('submit',e=>{e.preventDefault();routerLogin();});
    auth.dataset.mode='login';
  } else if(r.suggested_ip&&!$('miwifi-ip').value) $('miwifi-ip').value=r.suggested_ip;
  for(const action of ['router-radios','router-wifi-scan','router-devices','router-mesh']){
    const button=document.querySelector(`[data-action="${action}"]`);
    if(button)button.disabled=!online||!!state.routerBusy[action];
  }
  if(!online){
    $('miwifi-radios').textContent='Нет данных без авторизации.';
    $('miwifi-mesh').textContent='Нет данных без авторизации.';
    $('miwifi-wifi').innerHTML='';$('miwifi-devices').innerHTML='';
    $('miwifi-wifi-status').textContent='Авторизуйтесь для сканирования с роутера.';
    $('miwifi-devices-status').textContent='Авторизуйтесь для получения списка клиентов.';
    return;
  }
  if(state.routerRadios){
    $('miwifi-radios').innerHTML=state.routerRadios.length ? state.routerRadios.map(d=>`<div class="router-compact-row"><strong>${esc(d.ssid||d.ifname||'Радиосеть')}</strong><span>Канал ${esc(d.channel||'—')} · ${esc(d.ifname||'')}</span></div>`).join('') : '<p class="small-muted">Роутер не вернул список своих радиосетей.</p>';
  }
  if(state.routerMesh){
    $('miwifi-mesh').innerHTML=state.routerMesh.length ? state.routerMesh.map(d=>`<div class="router-compact-row"><div><strong>${esc(d.name||d.model||'Mesh-узел')}</strong><small>${esc(d.mac)}</small></div><span>${esc(d.ip||'—')}</span></div>`).join('') : '<div class="router-no-result">Нет узлов Mesh в ответе API.</div>';
  }
  if(state.routerWifi){
    $('miwifi-wifi').innerHTML=state.routerWifi.length ? state.routerWifi.map(n=>`<div class="router-compact-row"><div><strong>${esc(n.ssid||'(скрытая сеть)')}</strong><small>${esc(n.bssid)}</small></div><span>${esc(n.band||'—')} · Канал ${esc(n.channel||'—')}${n.dbm!=null?' · '+fmt(n.dbm)+' dBm':''}</span></div>`).join('') : '<div class="router-no-result">Роутер вернул пустой список соседних сетей.</div>';
  }
  if(state.routerDevices){
    $('miwifi-devices').innerHTML=state.routerDevices.length ? state.routerDevices.map(d=>`<div class="router-compact-row"><div><strong>${esc(d.name||d.ip||'Устройство')}</strong><small>${esc(d.mac)}${d.vendor?' · '+esc(d.vendor):''}</small></div><span>${esc(d.ip||'—')} · ${d.online?'В сети':'Не в сети'}${d.type==='Mesh-узел'?' · Mesh':''}</span></div>`).join('') : '<div class="router-no-result">Роутер не сообщил об устройствах.</div>';
  }
}
async function loadRouterSession(){
  if(state.demo){state.routerSession={connected:false,suggested_ip:'192.168.31.1'};renderRouter();return;}
  try{state.routerSession=await api('/api/router/session',{timeout:10000});renderRouter();}
  catch(e){toast('Статус роутера: '+e.message,true);}
}
async function routerLogin(){
  if(state.demo){toast('В демонстрационном режиме вход к роутеру недоступен',true);return;}
  const input=$('miwifi-password');if(!input)return;
  const password=input.value,ip=$('miwifi-ip').value.trim();
  const button=$('miwifi-login-button');button.disabled=true;button.textContent='Подключение…';
  try{
    state.routerSession=await api('/api/router/login',{method:'POST',data:{ip,password},timeout:18000});
    state.routerWifi=state.routerDevices=state.routerRadios=state.routerMesh=null;
    await loadAdapters();renderRouter();toast('Подключение к MiWiFi установлено. Выберите его как источник графиков.');
    // Read-only requests are requested explicitly by the user in the panels.
  }catch(e){const error=$('miwifi-login-error');if(error)error.textContent=e.message;toast('Вход: '+e.message,true);}
  finally{input.value='';if(document.contains(button)){button.disabled=false;button.textContent='Войти';}}
}
async function routerLogout(){
  try{await api('/api/router/logout',{method:'POST'});}catch(e){toast(e.message,true);}
  state.routerSession={connected:false,suggested_ip:state.routerSession.ip};
  state.routerWifi=state.routerDevices=state.routerRadios=state.routerMesh=null;
  $('miwifi-session').dataset.mode='';
  if(isRouterSource()){state.settings.adapter_id=null;state.snapshot=null;state.lastScanStamp=null;state.history={};}
  await loadAdapters();renderRouter();if(!state.demo)await forceScan();
}
async function routerLoad(mode){
  if(!state.routerSession?.connected)return toast('Сначала авторизуйтесь на роутере',true);
  const action=mode==='wifi'?'router-wifi-scan':'router-'+mode;
  if(state.routerBusy[action])return;
  state.routerBusy[action]=true;renderRouter();
  const status=$(mode==='wifi'?'miwifi-wifi-status':mode==='devices'?'miwifi-devices-status':mode==='mesh'?'miwifi-mesh':'miwifi-radios');
  if(status)status.textContent=mode==='wifi'?'Сканирование радиомодулем роутера… (может занять до 30 секунд)':'Запрос к роутеру…';
  try{
    const url=mode==='wifi'?'/api/router/wifi/scan':mode==='devices'?'/api/router/devices':mode==='mesh'?'/api/router/mesh':'/api/router/radios';
    const result=await api(url,{method:mode==='wifi'?'POST':'GET',timeout:mode==='wifi'?45000:20000});
    if(mode==='wifi'){
      if(!result.pending)state.routerWifi=result.networks||[];
      if(isRouterSource())await scan();
    }
    if(mode==='devices')state.routerDevices=result.devices||[];
    if(mode==='radios')state.routerRadios=result.radios||[];
    if(mode==='mesh')state.routerMesh=result.nodes||[];
    if(status&&(mode==='wifi'||mode==='devices'))status.textContent=result.pending?'Сканирование поставлено в очередь · новые данные появятся в общих графиках':`Источник: роутер · ${timeOnly(result.timestamp||new Date().toISOString())} · ${mode==='wifi'?state.routerWifi.length:state.routerDevices.length} записей`;
    renderRouter();
  }catch(e){
    if(status)status.textContent='Ошибка API: '+e.message;
    toast('Роутер: '+e.message,true);
    if(/сеанс|Сначала авторизуйтесь/i.test(e.message))loadRouterSession();
  }finally{state.routerBusy[action]=false;renderRouter();}
}

function bindEvents(){
  document.querySelectorAll('[data-icon]').forEach(el=>el.innerHTML=icon(el.dataset.icon));
  document.addEventListener('click',async ev=>{
    const speedTab=ev.target.closest('[data-speed-tab]');if(speedTab){switchSpeedTab(speedTab.dataset.speedTab);return;}
    const nav=ev.target.closest('[data-page]');if(nav){changePage(nav.dataset.page);return;}
    const selectAP=ev.target.closest('[data-select-ap]');if(selectAP){state.selectedAP=selectAP.dataset.selectAp;renderSignal();return;}
    const band=ev.target.closest('[data-band]');if(band){state.band=band.dataset.band;renderChannels();return;}
    const range=ev.target.closest('[data-channel-range]');if(range){state.channelRange=range.dataset.channelRange;renderChannels();return;}
    const el=ev.target.closest('[data-action]');if(!el)return;
    const action=el.dataset.action;
    if(action==='speed-check')return start2ipSpeedTest();
    if(action==='speed-refresh-servers')return load2ipServers(true);
    if(action==='speed-copy-log')return copySpeedDiagnostics();
    if(action==='speed-download-log')return downloadSpeedDiagnostics();
    if(action==='scan')return forceScan();
    if(action==='toggle-menu'){const on=$('sidebar').classList.toggle('open');document.body.classList.toggle('drawer-open',on);return;}
    if(action==='notice-close')return notice('');
    if(action==='export-csv')return exportNetworks();
    if(action==='export-signal')return exportSignal();
    if(action==='router-login')return routerLogin();
    if(action==='router-use-source'){await loadAdapters();await setAdapter(ROUTER_ADAPTER);changePage('channels');return;}
    if(action==='router-logout')return routerLogout();
    if(action==='router-radios')return routerLoad('radios');
    if(action==='router-devices')return routerLoad('devices');
    if(action==='router-mesh')return routerLoad('mesh');
    if(action==='router-wifi-scan')return routerLoad('wifi');
    if(action==='devices-scan')return deviceRefresh(true);
    if(action==='devices-refresh')return deviceRefresh(false);
    if(action==='diagnose')return runDiagnostics();
    if(action==='ping-router')return measureRouterPing();
    if(action==='save-settings')return saveSettings();
    if(action==='demo-toggle')return demoToggle(!state.demo);
    if(action==='demo-off')return demoToggle(false);
    if(action==='clear-history'){state.history={};try{localStorage.removeItem('wifi-history-v1');}catch{}renderSignal();toast('История сигнала очищена');return;}
    if(action==='alias-edit')return showAliasModal(decodeURIComponent(el.dataset.ssid||''));
    if(action==='alias-add')return showAliasModal('');
    if(action==='alias-close')return $('alias-modal').classList.add('hidden');
    if(action==='alias-delete'){
      delete state.settings.aliases[decodeURIComponent(el.dataset.ssid||'')];renderAliasList();return toast('Псевдоним удалён. Для сохранения нажмите «Сохранить».');
    }
    if(action==='alias-save'){
      const ssid=$('alias-ssid').value.trim(), name=$('alias-name').value.trim();
      if(!ssid||!name){toast('Укажите SSID и псевдоним',true);return;}
      state.settings.aliases[ssid]=name;$('alias-modal').classList.add('hidden');renderAliasList();toast('Псевдоним добавлен. Сохраните настройки.');return;
    }
  });
  $('network-search').addEventListener('input',e=>{state.search=e.target.value;renderNetworks();});
  $('network-band').addEventListener('change',e=>{state.networkBand=e.target.value;renderNetworks();});
  $('network-sort').addEventListener('change',e=>{state.networkSort=e.target.value;renderNetworks();});
  $('signal-ap').addEventListener('change',e=>{state.selectedAP=e.target.value;renderSignal();});
  $('adapter-select').addEventListener('change',e=>setAdapter(e.target.value));
  $('speed-server-select').addEventListener('change',e=>storageSet('localStorage','wifi-speed-server',e.target.value));
  $('speed-import-file').addEventListener('change',e=>import2ipServers(e.target.files?.[0]));
  $('speed-diagnostics').addEventListener('toggle',e=>{if(e.target.open)refreshSpeedDiagnostics();});
  $('alias-modal').addEventListener('click',e=>{if(e.target.id==='alias-modal')$('alias-modal').classList.add('hidden');});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'){$('alias-modal').classList.add('hidden');$('sidebar').classList.remove('open');document.body.classList.remove('drawer-open');}});
}
async function main(){
  bindEvents();
  // Keep SVG coordinates mapped 1:1 to the actual chart surface after layout changes.
  if(typeof ResizeObserver!=='undefined'){
    let previous='';
    const resizeObserver=new ResizeObserver(entries=>{
      if(state.page!=='channels')return;
      const r=entries[0]?.contentRect;const size=r?`${Math.round(r.width)}x${Math.round(r.height)}`:'';
      if(size&&size!==previous){previous=size;renderChannelSvg();}
    });
    resizeObserver.observe($('channel-chart'));
  }

  switchSpeedTab('internet');
  const requested=decodeURIComponent(location.hash.replace(/^#/,''));
  if(PAGES[requested])changePage(requested);

  try{let h=JSON.parse(localStorage.getItem('wifi-history-v1')||'{}');if(h&&typeof h==='object'&&!Array.isArray(h))state.history=h;}catch{}
  await loadSettings();await loadAdapters();fillSettingsForm();
  if(state.page==='router')await loadRouterSession();
  document.querySelectorAll('.nav-item').forEach(el=>el.setAttribute('aria-current',el.dataset.page===state.page?'page':'false'));
  await scan();startTimer();await live();
  if(state.page==='speed'&&!state.speedServers.length)load2ipServers();
}
main();
