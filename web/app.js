'use strict';
/* WiFi Analyzer PC — zero-dependency frontend; all Wi-Fi values come from /api/snapshot. */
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
const PAGES = {overview:'Обзор',networks:'Wi-Fi сети',channels:'Анализ каналов',signal:'История сигнала',devices:'Устройства в сети',diagnostics:'Диагностика',speed:'Тест скорости',settings:'Настройки'};
const state = {
  page: 'overview', band: '2.4 GHz', snapshot: null, deviceData: null, diagnostics: null,
  latestSpeed: null, speedHistory: [], demo: storageGet('sessionStorage','wifi-demo') === '1',
  settings: {aliases:{}, refresh_seconds:10, min_signal:-100, hidden:true},
  history: {}, selectedAP: '', scanBusy:false, busy:{}, intervalId:null, toastId:null,
  search:'', networkBand:'all', networkSort:'signal'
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
  const colors=['#40d6d2','#9a8dff','#5aabff','#ffb66a','#ec89ab','#65db9f','#edc96f','#879ce8','#66b7da'];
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
  if(!n) {
    $('connection-hero').innerHTML=`<div class="hero-content"><div class="hero-label">${icon('wifi')} СОСТОЯНИЕ WI-FI</div><h2>Нет активного подключения</h2><div class="hero-description"><span>Проверьте Wi-Fi-адаптер и подключение к сети</span></div></div><div class="hero-signal"><strong>—</strong><span>dBm</span></div>`;
    return;
  }
  $('connection-hero').innerHTML=`<div class="hero-content"><div class="hero-label">${icon('wifi')} ВАША ТЕКУЩАЯ СЕТЬ</div><h2 title="${esc(n.ssid)}">${esc(alias(n.ssid))}</h2><div class="hero-description"><span>${icon('router')} ${esc(n.bssid||'BSSID не определён')}</span><i></i><span>${esc(n.band||'—')}</span><i></i><span>Канал ${esc(n.channel||'—')}</span><i></i><span>${esc(n.security||'—')}</span></div></div><div class="hero-actions"><div class="hero-signal"><strong>${fmt(n.dbm)}</strong><span>dBm${n.estimated?' ≈':''}</span></div></div>`;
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
  const grid=[0,.5,1].map(v=>`<line x1="${left}" y1="${top+v*plotH}" x2="${w-right}" y2="${top+v*plotH}" stroke="#2c3650" stroke-dasharray="4 6"/>`).join('');
  const bars=chs.map((ch,i)=>{
    const count=ns.filter(n=>n.channel===ch).length;
    const x=left+(i+.15)*(plotW/chs.length), bw=plotW/chs.length*.7, bh=count?Math.max(7,count/max*(plotH-14)):2;
    return `<rect x="${x}" y="${top+plotH-bh}" width="${bw}" height="${bh}" rx="3" fill="${count?'url(#mini-grad)':'#2a3650'}" opacity="${count?1:.45}"><title>Канал ${ch}: ${count} сетей</title></rect><text x="${x+bw/2}" y="${h-7}" text-anchor="middle" fill="#8b9cb3" font-size="11">${ch}</text>`;
  }).join('');
  $('overview-chart').innerHTML=`<svg class="chart-svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" role="img" aria-label="Число сетей по каналам"><defs><linearGradient id="mini-grad" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#36d8d1"/><stop offset="1" stop-color="#28778e"/></linearGradient></defs>${grid}${bars}</svg>`;
}
function renderOverviewBest(){
  const band=connected()?.band||'2.4 GHz', scores=bestFor(band), best=scores[0];
  if(!best){$('overview-best').innerHTML=empty('Нет рекомендаций','Не удалось определить возможные каналы.','sparkles');return;}
  const alt=scores.slice(1,3);
  $('overview-best').innerHTML=`<div class="best-main"><div class="best-badge"><strong>${best.channel}</strong><small>КАНАЛ</small></div><div><h3>Рекомендуемый канал · ${esc(band)}</h3><p>${scoreText(best.score)}. Оценка ${best.score}/100.</p></div></div>${alt.map(s=>`<div class="score-label"><span>Канал ${s.channel}</span><strong>${s.score}/100</strong></div><div class="score-track"><span style="width:${s.score}%"></span></div>`).join('')}<div class="panel-foot" style="border:0;margin-top:16px;padding-top:0"><span>Оценка по обнаруженным точкам доступа</span></div>`;
}
function renderOverview(){
  renderHero();renderMetrics();renderOverviewChart();renderOverviewBest();
  const ns=networks().slice(0,5);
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
function channelAxis(band,ns){
  if(band==='2.4 GHz') return {min:2400,max:2490,ticks:[1,3,5,7,9,11,13]};
  if(band==='5 GHz') return {min:5160,max:5860,ticks:[36,48,64,100,116,132,149,165]};
  return {min:5940,max:7125,ticks:[1,33,65,97,129,161,193,225]};
}
function renderChannelSvg(){
  const ns=networks().filter(n=>n.band===state.band&&n.channel);
  const w=1020,h=363,top=25,bottom=40,left=56,right=17,ww=w-left-right,hh=h-top-bottom;
  const axis=channelAxis(state.band,ns), xf=(f)=>left+(f-axis.min)/(axis.max-axis.min)*ww, yf=(dbm)=>top+Math.min(1,Math.max(0,(-dbm-20)/90))*hh;
  const levels=[-30,-40,-50,-60,-70,-80,-90,-100];
  const grid=levels.map(v=>`<line x1="${left}" y1="${yf(v)}" x2="${w-right}" y2="${yf(v)}" stroke="#2b3750" stroke-dasharray="3 7"/><text x="${left-11}" y="${yf(v)+4}" fill="#7e91ab" font-size="12" text-anchor="end">${v}</text>`).join('');
  const ticks=axis.ticks.map(ch=>{const x=xf(state.band==='6 GHz'?5950+ch*5:ch<=14?2407+ch*5:5000+ch*5);return `<line x1="${x}" y1="${top}" x2="${x}" y2="${h-bottom}" stroke="#223049" stroke-dasharray="3 9"/><text x="${x}" y="${h-14}" fill="#8294af" font-size="12" text-anchor="middle">${ch}</text>`;}).join('');
  const shapes=ns.slice().sort((a,b)=>(a.dbm??-110)-(b.dbm??-110)).map(n=>{
    const center=xf(n.frequency||(state.band==='6 GHz'?5950+n.channel*5:n.channel<=14?2407+n.channel*5:5000+n.channel*5));
    const half=Math.max(11,((n.width|| (state.band==='2.4 GHz'?22:20)) / (axis.max-axis.min))*ww*.65);
    const val=yf(n.dbm??-95), baseline=yf(-109), c=colorFor(n.bssid||n.ssid), opacity=n.connected?.17:.1;
    const path=`M${(center-half*1.3).toFixed(2)},${baseline} C${(center-half).toFixed(2)},${(val+25).toFixed(1)} ${(center-half*.68).toFixed(2)},${val.toFixed(1)} ${center.toFixed(2)},${val.toFixed(1)} C${(center+half*.68).toFixed(2)},${val.toFixed(1)} ${(center+half).toFixed(2)},${(val+25).toFixed(1)} ${(center+half*1.3).toFixed(2)},${baseline} Z`;
    return `<g><path d="${path}" stroke="${c}" stroke-width="${n.connected?3:2}" fill="${c}" fill-opacity="${opacity}"/><text x="${center.toFixed(1)}" y="${(val-8).toFixed(1)}" fill="${c}" font-size="11" text-anchor="middle" font-weight="600">${esc(alias(n.ssid).slice(0,20))}</text><title>${esc(alias(n.ssid))} | ${fmt(n.dbm)} dBm | канал ${n.channel}</title></g>`;
  }).join('');
  $('channel-chart').innerHTML=ns.length?`<svg class="chart-svg" viewBox="0 0 ${w} ${h}" role="img" aria-label="Кривые сигнала точек доступа для ${esc(state.band)}">${grid}${ticks}${shapes}<text x="${w-18}" y="${h-13}" fill="#667992" text-anchor="end" font-size="10">КАНАЛ</text></svg>`:empty('Нет сетей в диапазоне '+state.band,'Попробуйте другой диапазон или выполните сканирование.','chart');
}
function renderChannelBest(){
  const scores=bestFor(state.band).slice(0,6);
  $('channel-best').innerHTML=scores.length?scores.map((s,i)=>`<div class="channel-best-row"><div class="channel-rank ${i===0?'top':''}">${i+1}</div><div class="channel-description"><strong>Канал ${s.channel}</strong><span>${s.neighbors} пересекающихся сетей</span></div><strong class="channel-score">${s.score}/100</strong></div>`).join(''):empty('Нет рекомендаций','Нет доступных каналов.');
  const ns=networks().filter(n=>n.band===state.band&&n.channel);
  let chans=state.band==='2.4 GHz'?[1,6,11]:[...new Set(ns.map(n=>n.channel))].sort((a,b)=>a-b).slice(0,14);
  if(!chans.length) { $('channel-density').innerHTML=empty('Нет данных','Ни одной сети в диапазоне.'); return; }
  const vals=chans.map(c=>[c,ns.filter(n=>n.channel===c).length]); const max=Math.max(1,...vals.map(v=>v[1]));
  $('channel-density').innerHTML=vals.map(([ch,count])=>`<div class="density-row"><span>Канал ${ch}</span><div class="density-bar"><span style="width:${count/max*100}%"></span></div><strong>${count}</strong></div>`).join('');
}
function renderChannels(){
  document.querySelectorAll('[data-band]').forEach(el=>el.classList.toggle('active',el.dataset.band===state.band));
  renderChannelSvg();renderChannelBest();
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
  if(!current||!ns.some(n=>n.bssid===current)) current=connected()?.bssid || ns[0]?.bssid || '';
  state.selectedAP=current;
  $('signal-ap').innerHTML=ns.length?ns.map(n=>`<option value="${esc(n.bssid)}" ${n.bssid===current?'selected':''}>${esc(alias(n.ssid))} · ${esc(n.bssid)} (${fmt(n.dbm)} dBm)</option>`).join(''):'<option value="">Точки доступа не обнаружены</option>';
}
function renderSignal(){
  renderSignalSelect();
  const h=state.history[state.selectedAP]||[], vals=h.map(p=>p.v);const now=vals.at(-1);
  $('signal-metrics').innerHTML=[['Текущий сигнал',now,' dBm'],['Среднее за период',vals.length?vals.reduce((a,b)=>a+b,0)/vals.length:null,' dBm'],['Измерений',vals.length,'']].map(([label,num,suff])=>`<div class="signal-stat"><small>${label}</small><strong>${fmt(num,suff)}</strong></div>`).join('');
  if(!h.length){$('signal-chart').innerHTML=empty('История пока пуста','Оставьте мониторинг включённым: данные появятся после сканирования.','activity');$('signal-log').innerHTML='';return;}
  const w=990,height=300,left=58,right=18,top=18,bottom=43,ww=w-left-right,hh=height-top-bottom,levels=[-30,-40,-50,-60,-70,-80,-90,-100];
  const yf=v=>top+(-30-v)/70*hh;
  const xf=i=>left+(h.length===1?.5:i/(h.length-1))*ww;
  const grid=levels.map(d=>`<line x1="${left}" y1="${yf(d)}" x2="${w-right}" y2="${yf(d)}" stroke="#29354d" stroke-dasharray="4 7"/><text x="${left-11}" y="${yf(d)+4}" fill="#7e8eab" text-anchor="end" font-size="12">${d}</text>`).join('');
  const points=h.map((p,i)=>`${xf(i).toFixed(1)},${yf(p.v).toFixed(1)}`).join(' ');
  const area=`${left},${top+hh} ${points} ${xf(h.length-1)},${top+hh}`;
  let times=[0,Math.floor((h.length-1)/2),h.length-1].filter((x,i,a)=>a.indexOf(x)===i).map(i=>`<text x="${xf(i)}" y="${height-10}" font-size="11" text-anchor="middle" fill="#8292ab">${timeOnly(h[i].t)}</text>`).join('');
  $('signal-chart').innerHTML=`<svg class="chart-svg" viewBox="0 0 ${w} ${height}"><defs><linearGradient id="area-sig" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#3ed6d0" stop-opacity=".31"/><stop offset="1" stop-color="#3ed6d0" stop-opacity="0"/></linearGradient></defs>${grid}<polygon points="${area}" fill="url(#area-sig)"/><polyline points="${points}" fill="none" stroke="#42dad4" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>${h.length===1?`<circle cx="${xf(0)}" cy="${yf(h[0].v)}" r="5" fill="#42dad4"/>`:''}${times}<text x="${left}" y="${top-6}" fill="#7c8da5" font-size="10">dBm</text></svg>`;
  $('signal-log').innerHTML=h.slice(-8).reverse().map(p=>`<div class="signal-log-item"><strong>${fmt(p.v)} dBm</strong><span>${timeOnly(p.t)}</span></div>`).join('');
}
function renderDevices(){
  const data=state.deviceData;
  if(!data){$('devices-list').innerHTML=empty('Список устройств ещё не загружен','Нажмите «Обновить ARP» или выполните поиск в подсети.','devices');$('device-summary').innerHTML='';return;}
  const ds=data.devices||[];
  $('device-summary').innerHTML=[['Устройств в таблице',ds.length],['Роутер',data.gateway||'—'],['Этот компьютер',data.local_ip||'—'],['Тип поиска',data.scanned?'Активный':'ARP']].map(([l,v])=>`<div class="stat-cell"><small>${esc(l)}</small><strong style="font-size:${String(v).length>12?'15':'20'}px">${esc(v)}</strong></div>`).join('');
  $('devices-list').innerHTML=ds.length?ds.map(d=>`<div class="device-row"><div class="device-icon">${icon(d.type==='Роутер'?'router':d.type==='Этот компьютер'?'monitor':'devices')}</div><div><strong>${esc(d.hostname||d.ip)}</strong><small>${esc(d.ip)}</small></div><span class="device-mac">${esc(d.mac||'MAC неизвестен')}</span><span class="device-tag">${esc(d.type)}</span></div>`).join(''):empty('Устройства не найдены','ARP-таблица пуста. Выполните активное сканирование.');
}
function renderDiagnostics(){
  const t=state.diagnostics?.tests;
  if(t) {
    $('diag-status').textContent=`Успешно: ${t.filter(x=>x.ok).length} / ${t.length}`;
    $('diagnostics-list').innerHTML=t.map(x=>`<div class="diagnostic-row"><span class="diagnostic-status ${x.ok?'':'fail'}">${icon(x.ok?'check':'alert')}</span><div><strong>${esc(x.name)}</strong><p>${esc(x.detail)}</p></div></div>`).join('');
  }
  const info=state.snapshot?.info||{}, n=info.connected||{};
  $('diagnostics-info').innerHTML=[['Сеть (SSID)',alias(n.ssid)||'—'],['BSSID',n.bssid||'—'],['IPv4 компьютера',info.ip||'—'],['Шлюз',info.gateway||'—'],['Интерфейс',info.interface||'—'],['TX link rate',info.link_tx_mbps?`${fmt(info.link_tx_mbps)} Мбит/с`:'—'],['RX link rate',info.link_rx_mbps?`${fmt(info.link_rx_mbps)} Мбит/с`:'—'],['Частота',n.frequency?`${fmt(n.frequency)} МГц`:'—']].map(([a,b])=>`<div class="detail-pair"><span>${esc(a)}</span><strong>${esc(b)}</strong></div>`).join('');
  $('router-access').innerHTML=info.gateway?`<a class="router-link" href="http://${encodeURI(info.gateway)}/" target="_blank" rel="noreferrer noopener">${icon('external')} Открыть http://${esc(info.gateway)}/</a><p class="small-muted">Адрес панели управления зависит от настроек роутера. Понадобятся его учётные данные.</p>`:'<p class="small-muted">Адрес шлюза не определён.</p>';
}
function renderSpeed(){
  const x=state.latestSpeed;
  const d=x?.download_mbps,p=x?.ping_ms,u=x?.upload_mbps;
  $('speed-down').innerHTML=`${fmt(d)} <small>Мбит/с</small>`;
  $('speed-up').innerHTML=`${fmt(u)} <small>Мбит/с</small>`;
  $('speed-ping').innerHTML=`${fmt(p)} <small>мс</small>`;
  $('speed-main').textContent=fmt(d);
  const max=150, ratio=d==null?0:Math.min(1,Math.log10(d+1)/Math.log10(max+1));
  $('speed-gauge-bar').setAttribute('stroke-dasharray',`${(487*ratio).toFixed(0)} 487`);
  if(x&&!state.busy.speed) $('speed-status-text').textContent=x.warnings?.length?`Тест завершён с замечаниями: ${x.warnings.join(' | ')}`:'Последнее измерение: '+dt(x.timestamp);
  $('speed-history').innerHTML=state.speedHistory.length?state.speedHistory.slice(0,20).map(x=>`<tr><td>${dt(x.timestamp)}</td><td>${fmt(x.download_mbps)} Мбит/с</td><td>${fmt(x.upload_mbps)} Мбит/с</td><td>${fmt(x.ping_ms)} мс</td></tr>`).join(''):'<tr><td class="empty-table" colspan="4">Здесь появятся результаты тестов</td></tr>';
}
function renderAliasList(){
  const items=Object.entries(state.settings.aliases||{});
  $('alias-list').innerHTML=items.length?items.map(([ssid,name])=>`<div class="alias-item"><div><strong>${esc(name)}</strong><small>SSID: ${esc(ssid)}</small></div><div class="alias-item-actions"><button title="Изменить" data-action="alias-edit" data-ssid="${encodeURIComponent(ssid)}">${icon('pencil')}</button><button title="Удалить" data-action="alias-delete" data-ssid="${encodeURIComponent(ssid)}">${icon('trash')}</button></div></div>`).join(''):`<p class="small-muted">Псевдонимов пока нет. Их можно добавить здесь или в списке сетей.</p>`;
}
function fillSettingsForm(){
  $('setting-interval').value=String(state.settings.refresh_seconds);
  $('setting-signal').value=String(state.settings.min_signal);
  $('setting-hidden').checked=state.settings.hidden;
  $('demo-button').textContent=state.demo?'Выключить демо':'Включить демо';
  $('demo-banner').classList.toggle('hidden',!state.demo);
  renderAliasList();
}
function sidebarStatus(){
  const n=connected(), info=state.snapshot?.info||{};
  $('sidebar-ssid').textContent=n?alias(n.ssid):'Нет Wi-Fi подключения';
  $('sidebar-count').textContent=networks().length;
  $('sidebar-state').textContent=n?'Подключено к Wi-Fi':'Wi-Fi не подключён';
  $('sidebar-status-dot').classList.toggle('off',!n);
  $('sidebar-platform').textContent=({windows:'Windows',linux:'Linux',macos:'macOS'})[state.snapshot?.platform]||'ПК';
  $('last-scan').textContent=state.snapshot?.timestamp?`Обновлено: ${timeOnly(state.snapshot.timestamp)}`:'Нет данных';
  $('footer-info').textContent=`${state.snapshot?.platform||'ПК'} · 127.0.0.1 · интервал ${state.settings.refresh_seconds} с`;
  if(n?.band&&state.page==='overview')state.band=n.band;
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
}
function changePage(page){
  if(!PAGES[page])return;
  state.page=page;document.querySelectorAll('.view').forEach(el=>el.classList.toggle('active',el.id==='view-'+page));
  document.querySelectorAll('.nav-item').forEach(el=>el.classList.toggle('active',el.dataset.page===page));
  $('breadcrumb-current').textContent=PAGES[page];$('sidebar').classList.remove('open');
  document.title=`${PAGES[page]} — WiFi Analyzer PC`;
  if(page==='signal') renderSignalSelect();
  if(page==='settings') fillSettingsForm();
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
  $('scan-now').disabled=true;$('scan-now').innerHTML=`<span class="spinner"></span> Сканирование`;
  try {
    const data=state.demo?demonstrationSnapshot():await api('/api/snapshot',{timeout:40000});
    state.snapshot=data; addHistory(data);
    notice(data.error && !state.demo ? data.error : '');
    renderAll();
  }catch(e){notice('Ошибка получения данных: '+e.message);}
  finally{state.scanBusy=false;$('scan-now').disabled=false;$('scan-now').innerHTML=`${icon('refresh')}<span>Сканировать</span>`;}
}
function startTimer(){
  if(state.intervalId)clearInterval(state.intervalId);
  state.intervalId=setInterval(()=>{if(!document.hidden)scan();},state.settings.refresh_seconds*1000);
}
async function loadSettings(){
  if(state.demo)return;
  try{state.settings={...state.settings,...await api('/api/settings')};}catch(e){console.warn('Settings:',e.message);}
}
async function loadHistory(){
  if(state.demo){state.speedHistory=[];return;}
  try{state.speedHistory=await api('/api/speed/history');state.latestSpeed=state.speedHistory[0]||null;}catch(e){console.warn('History:',e.message);}
}
async function deviceRefresh(active=false){
  if(state.busy.devices)return;
  state.busy.devices=true;
  let btn=$('devices-scan');if(btn){btn.disabled=true;btn.innerHTML=`<span class="spinner"></span> Поиск…`;}
  try{
    state.deviceData=state.demo?{devices:[{ip:'192.168.1.1',mac:'A4:91:B1:11:1A:20',type:'Роутер',hostname:'router.local'},{ip:'192.168.1.101',mac:null,type:'Этот компьютер',hostname:'desktop'},{ip:'192.168.1.108',mac:'9B:48:52:29:AA:1D',type:'Устройство',hostname:'phone'},{ip:'192.168.1.120',mac:'80:B1:C1:19:89:66',type:'Устройство',hostname:'smart-tv'}],scanned:active,gateway:'192.168.1.1',local_ip:'192.168.1.101'}:await api(active?'/api/devices/scan':'/api/devices',{method:active?'POST':'GET',timeout:90000});
    renderDevices();toast(active?'Поиск в локальной сети завершён':'ARP-таблица обновлена');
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
async function runSpeed(){
  if(state.busy.speed)return;state.busy.speed=true;const btn=$('speed-btn');
  btn.disabled=true;btn.innerHTML='<span class="spinner"></span> Измерение…';$('speed-status-text').textContent='Измерение задержки и скорости через интернет…';
  try{
    const data=state.demo?{ping_ms:18.7,download_mbps:194.6,upload_mbps:62.4,timestamp:new Date().toISOString(),warnings:[]}:await api('/api/speed/run',{method:'POST',timeout:90000});
    state.latestSpeed=data;
    if(data.download_mbps!=null||data.upload_mbps!=null||data.ping_ms!=null)state.speedHistory.unshift(data);
    toast(data.warnings?.length?'Тест завершён с предупреждениями':'Тест скорости завершён',!!data.warnings?.length);
  }catch(e){toast('Ошибка теста скорости: '+e.message,true);$('speed-status-text').textContent=e.message;}
  finally{state.busy.speed=false;btn.disabled=false;btn.innerHTML=`${icon('play')} Начать тест`;renderSpeed();}
}
async function saveSettings(){
  state.settings.refresh_seconds=Number($('setting-interval').value);
  state.settings.min_signal=Number($('setting-signal').value);
  state.settings.hidden=$('setting-hidden').checked;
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
  state.snapshot=null;state.deviceData=null;state.diagnostics=null;state.history={};state.selectedAP='';
  if(!on){await loadSettings();await loadHistory();}else{state.latestSpeed=null;state.speedHistory=[];}
  fillSettingsForm();startTimer();await scan();toast(on?'Демонстрационный режим включён':'Реальное сканирование включено');
}
function bindEvents(){
  document.querySelectorAll('[data-icon]').forEach(el=>el.innerHTML=icon(el.dataset.icon));
  document.addEventListener('click',async ev=>{
    const nav=ev.target.closest('[data-page]');if(nav){changePage(nav.dataset.page);return;}
    const band=ev.target.closest('[data-band]');if(band){state.band=band.dataset.band;renderChannels();return;}
    const el=ev.target.closest('[data-action]');if(!el)return;
    const action=el.dataset.action;
    if(action==='scan')return scan();
    if(action==='toggle-menu')return $('sidebar').classList.toggle('open');
    if(action==='notice-close')return notice('');
    if(action==='export-csv')return exportNetworks();
    if(action==='export-signal')return exportSignal();
    if(action==='devices-scan')return deviceRefresh(true);
    if(action==='devices-refresh')return deviceRefresh(false);
    if(action==='diagnose')return runDiagnostics();
    if(action==='speed-test')return runSpeed();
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
  $('alias-modal').addEventListener('click',e=>{if(e.target.id==='alias-modal')$('alias-modal').classList.add('hidden');});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'){$('alias-modal').classList.add('hidden');$('sidebar').classList.remove('open');}});
}
async function main(){
  bindEvents();
  try{let h=JSON.parse(localStorage.getItem('wifi-history-v1')||'{}');if(h&&typeof h==='object'&&!Array.isArray(h))state.history=h;}catch{}
  await loadSettings();fillSettingsForm();await loadHistory();
  await scan();startTimer();
}
main();
