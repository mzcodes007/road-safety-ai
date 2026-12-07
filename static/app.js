/* Road Safety AI v2 - frontend (Leaflet map + Chart.js, no build step). */
const $ = id => document.getElementById(id);
const API = (p, o) => fetch(p, o).then(r => r.json());
const post = (p, b, m = 'POST') => API(p, {method: m, headers: {'Content-Type': 'application/json'}, body: JSON.stringify(b)});
const hav = (a, b) => {const R = 6371000, t = Math.PI / 180, dp = (b[0] - a[0]) * t, dl = (b[1] - a[1]) * t,
  h = Math.sin(dp / 2) ** 2 + Math.cos(a[0] * t) * Math.cos(b[0] * t) * Math.sin(dl / 2) ** 2; return 2 * R * Math.asin(Math.sqrt(h))};
const gauss = () => Math.sqrt(-2 * Math.log(1 - Math.random())) * Math.cos(2 * Math.PI * Math.random());
const COL = {low: '#22c55e', medium: '#f59e0b', high: '#ef4444'};
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const inr = v => v >= 1e5 ? `₹${(v / 1e5).toFixed(v >= 1e6 ? 0 : 1)}L` : `₹${(v / 1e3).toFixed(0)}k`;
const pct = v => (v * 100).toFixed(1) + '%';

const S = {hour: new Date().getHours(), weather: 'clear', weekend: [0, 6].includes(new Date().getDay()) ? 1 : 0, month: new Date().getMonth() + 1,
  lang: 'en', tab: 'driver', state: 'normal', segs: [], segById: {}, routes: null, pick: 'safest', running: false, pos: 0, cum: [], path: [],
  alerted: new Set(), beh: {normal: 1, drowsy: 0, aggressive: 0}, anomaly: false, plan: null, charts: {}};
let cfg, map, roadLayer, routeLayer, hotLayer, heatLayer, repLayer, dangerLayer, car, scanLayer;
S.zones = []; S.zoneDone = new Set(); S.carAng = 0;
const q = () => `hour=${S.hour}&weather=${S.weather}&weekend=${S.weekend}&month=${S.month}`;

// ------------------------------------------------------------------ init
async function init() {
  cfg = await API('/api/config');
  Object.entries(cfg.weathers).forEach(([k, v]) => $('wx').insertAdjacentHTML('beforeend', `<option value="${k}">${v}</option>`));
  MONTHS.forEach((m, i) => $('month').insertAdjacentHTML('beforeend', `<option value="${i + 1}">${m}</option>`));
  const nodes = [...cfg.nodes].sort((a, b) => a.name.localeCompare(b.name));
  nodes.forEach(n => {$('from').insertAdjacentHTML('beforeend', `<option value="${n.id}">${n.name}</option>`);
    $('to').insertAdjacentHTML('beforeend', `<option value="${n.id}">${n.name}</option>`)});
  $('from').value = cfg.demo_from; $('to').value = cfg.demo_to; $('cityName').textContent = cfg.city;   // Pari Chowk -> Bennett University
  $('hour').value = S.hour; $('hourv').textContent = `${S.hour}:00`; $('month').value = S.month; $('weekend').checked = !!S.weekend;

  map = L.map('map', {zoomControl: true}).setView(cfg.center, 14);
  // Base maps: real street map by default (like v1), satellite, dark; real Google Maps if GOOGLE_MAPS_KEY is set
  const osm = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 19, attribution: '© OpenStreetMap contributors'});
  const sat = L.layerGroup([
    L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {maxZoom: 19, attribution: 'Imagery © Esri'}),
    L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}', {maxZoom: 19})]);
  const dark = L.tileLayer('https://{s}.basemap.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {maxZoom: 19, attribution: '© OpenStreetMap © CARTO'});
  const bases = {'🗺️ Street map': osm, '🛰️ Satellite + labels': sat, '🌙 Dark': dark};
  if (cfg.google_tiles?.roadmap) bases['Google Maps'] = L.tileLayer(cfg.google_tiles.roadmap, {maxZoom: 20, attribution: 'Map data © Google'});
  if (cfg.google_tiles?.satellite) bases['Google Satellite'] = L.tileLayer(cfg.google_tiles.satellite, {maxZoom: 20, attribution: 'Imagery © Google'});
  (bases['Google Maps'] || osm).addTo(map);
  roadLayer = L.layerGroup().addTo(map); routeLayer = L.layerGroup().addTo(map); repLayer = L.layerGroup().addTo(map);
  hotLayer = L.layerGroup(); heatLayer = L.layerGroup();
  S.layerCtl = L.control.layers(bases, {'Predicted risk (roads)': roadLayer, 'Planned route': routeLayer, 'Hotspot clusters (DBSCAN)': hotLayer,
    'Accident heatmap (history)': heatLayer, 'Driver reports': repLayer}, {collapsed: false, position: 'topright'}).addTo(map);
  cfg.nodes.forEach(n => L.circleMarker([n.lat, n.lon], {radius: 3, color: '#cbd5e1', weight: 1, fillOpacity: .8}).bindTooltip(n.name).addTo(map));
  map.on('click', mapClick);
  scanLayer = L.layerGroup().addTo(map); S.layerCtl.addOverlay(scanLayer, '🛰️ AI scan of real roads');
  const ScanCtl = L.Control.extend({options: {position: 'topleft'}, onAdd() {const b = L.DomUtil.create('button', 'scanbtn');
    b.innerHTML = '🛰️ AI-scan roads in view'; b.title = 'Score every real OpenStreetMap road visible on the map'; L.DomEvent.disableClickPropagation(b);
    b.onclick = () => runScan(false); return b}});
  new ScanCtl().addTo(map);
  dangerLayer = L.layerGroup().addTo(map);
  // top-down car (front = up); rotated to the driving direction every tick
  const carSvg = '<div class="carIco"><svg viewBox="0 0 24 40" width="18" height="30"><rect x="2" y="2" width="20" height="36" rx="7" fill="#2563eb" stroke="#fff" stroke-width="2"/>' +
    '<rect x="5" y="9" width="14" height="8" rx="2" fill="#bfdbfe"/><rect x="5" y="28" width="14" height="5" rx="2" fill="#93c5fd"/><circle cx="7" cy="4.6" r="1.7" fill="#fde047"/><circle cx="17" cy="4.6" r="1.7" fill="#fde047"/></svg></div>';
  car = L.marker(cfg.center, {icon: L.divIcon({className: '', html: carSvg, iconSize: [18, 30], iconAnchor: [9, 15]}), zIndexOffset: 1000}).addTo(map);

  API('/api/model').then(m => {const f = m.road.final_test;
    $('mchip').innerHTML = `<i></i>AI live · ${m.road.best} · ROC-AUC ${f.roc_auc.toFixed(3)} · calibrated${m.severity_source === 'real' ? ' · severity: real UK data' : ''}`});
  await refresh(); await planRoute(); loadReports(); loadHot(); loadHeat(); updatePhysics(); renderProbs();
  loadRadar(); await loadWeather(true); loadForecast(); setInterval(() => loadWeather(S.live), 10 * 60 * 1000);
  setInterval(tick, 250); setInterval(behTick, 2000);
}

async function refresh() {
  const d = await API('/api/segments?' + q());
  S.segs = d.segments; const keep = Object.values(S.segById || {}).filter(s => s.attrs);
  S.segById = Object.fromEntries(S.segs.map(s => [s.id, s])); keep.forEach(s => S.segById[s.id] = s);
  roadLayer.clearLayers(); S.roadLines = {};
  S.segs.forEach(s => {
    const w = s.road_type === 'highway' ? 7 : s.road_type === 'arterial' ? 6 : 4;
    L.polyline(s.geom, {color: '#0f172a', weight: w + 3, opacity: .55}).addTo(roadLayer);
    S.roadLines[s.id] = L.polyline(s.geom, {color: COL[s.band], weight: w, opacity: .95})
      .bindTooltip(`<b>${s.name}</b><br>Risk index <b>${s.index}</b>/100 (${s.band}) · P=${pct(s.risk)}<br>${s.reasons.join(' · ') || 'no strong risk factor'}` +
        (s.fixed.length ? `<br>✔ ${s.fixed.length} fix(es) applied` : '') + (s.reports ? `<br>⚑ ${s.reports} reports` : ''), {sticky: true})
      .on('click', () => openDetail(s.id)).addTo(roadLayer);
  });
  if (S.tab === 'auth') loadAuth();
  if (S.tab === 'lab' && $('pgCard')) pgRun();
  if (S.scan) runScan(true);
}

// ------------------------------------------------------------------ routing
async function planRoute() {
  if (S.rmode === 'osm') return planOsm();
  const r = await API(`/api/route?from=${$('from').value}&to=${$('to').value}&` + q());
  if (r.error) {$('routeNote').textContent = r.error; return}
  S.routes = r; renderRoutes(); setPath();
}
function renderRoutes() {
  const r = S.routes, card = (k, t) => {const x = r[k];
    return `<div class="rc ${S.pick === k ? 'on' : ''}" data-k="${k}"><h4>${t}</h4><div>${x.km} km · ${x.minutes} min</div>
     <div>Avg risk index <b>${x.avg_index}</b></div><div>${x.high_stretches} high-risk stretch${x.high_stretches === 1 ? '' : 'es'}</div></div>`};
  $('routes').innerHTML = card('fastest', '⚡ Fastest') + card('safest', '🛡️ Safest');
  const f = r.fastest, s = r.safest;
  $('routeNote').textContent = r.same ? 'Both options use the same roads here - no alternative route is genuinely safer right now.' :
    `Safest route: ${(s.minutes - f.minutes).toFixed(1)} min longer, risk index ${(f.avg_index - s.avg_index).toFixed(1)} pts lower, ${f.high_stretches - s.high_stretches} fewer high-risk stretches.`;
  routeLayer.clearLayers();
  if (S.rmode === 'osm') {      // real roads: draw the chosen route stretch by stretch in risk colours
    const other = S.pick === 'safest' ? f : s, mine = r[S.pick];
    if (!r.same) L.polyline(other.coords, {color: '#64748b', weight: 4, dashArray: '6 6', opacity: .8}).bindTooltip(S.pick === 'safest' ? 'Fastest route' : 'Safest route').addTo(routeLayer);
    L.polyline(mine.coords, {color: '#0f172a', weight: 10, opacity: .6}).addTo(routeLayer);
    mine.segments.forEach(c => L.polyline(c.coords, {color: COL[c.band], weight: 6, opacity: 1})
      .bindTooltip(`<b>${c.name}</b> (${c.road_type}, ~${c.osrm_kmh} km/h)<br>Risk index <b>${c.index}</b> (${c.band}) · ${c.intersections} junctions<br>${c.reasons.join(' · ') || 'no strong risk factor'}<br><i>measured: curvature, junctions, road class · others estimated</i>`, {sticky: true})
      .addTo(routeLayer));
    pins(); return;
  }
  L.polyline(f.coords, {color: '#94a3b8', weight: 3, dashArray: '6 6', opacity: S.pick === 'fastest' ? 1 : .6}).addTo(routeLayer);
  L.polyline(s.coords, {color: '#60a5fa', weight: 3, opacity: S.pick === 'safest' ? 1 : .6}).addTo(routeLayer);
}
$('routes').onclick = e => {const c = e.target.closest('.rc'); if (!c) return; S.pick = c.dataset.k; renderRoutes(); setPath(); resetDrive()};
$('plan').onclick = () => {resetDrive(); planRoute()};
function setPath() {
  const r = S.routes[S.pick]; S.path = r.coords; S.cum = [0];
  for (let i = 1; i < S.path.length; i++) S.cum.push(S.cum[i - 1] + hav(S.path[i - 1], S.path[i]));
  const scale = S.cum[S.cum.length - 1] / r.segments.reduce((a, s) => a + s.length_m, 0);   // align segment offsets to path length
  S.routeSegs = r.segments.map(s => ({...s, start: s.start_m * scale, end: (s.start_m + s.length_m) * scale}));
  if (S.rmode === 'osm') r.segments.forEach(c => S.segById[c.id] = c);
  S.zones = (r.danger_zones || []).map(z => ({...z, start: z.start_m * scale, end: z.end_m * scale}));
  S.pos = 0; car.setLatLng(S.path[0]); faceAhead(); map.fitBounds(L.polyline(S.path).getBounds().pad(.25));
  drawDanger();
}
function at(d) {   // point at distance d along the route, interpolated between vertices (smooth car motion)
  let lo = 0, hi = S.cum.length - 1; while (lo < hi) {const m = (lo + hi) >> 1; S.cum[m] < d ? lo = m + 1 : hi = m}
  if (lo === 0) return S.path[0];
  const a = S.path[lo - 1], b = S.path[lo], L0 = S.cum[lo] - S.cum[lo - 1], t = L0 > 0 ? Math.min(1, Math.max(0, (d - S.cum[lo - 1]) / L0)) : 1;
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
}
function slice(d0, d1) {const pts = [at(d0)]; S.cum.forEach((c, i) => {if (c > d0 && c < d1) pts.push(S.path[i])}); pts.push(at(d1)); return pts}
// ------------------------------------------------------------------ car heading: the avatar faces where it is driving
const bearing = (a, b) => Math.atan2((b[1] - a[1]) * Math.cos(a[0] * Math.PI / 180), b[0] - a[0]) * 180 / Math.PI;   // clockwise from north
function faceAhead() {
  if (!S.path.length) return;
  const total = S.cum[S.cum.length - 1], p = at(S.pos), q = at(Math.min(total, S.pos + 25));
  if (hav(p, q) < 1) return;
  const d = ((bearing(p, q) - S.carAng) % 360 + 540) % 360 - 180; S.carAng += d;          // shortest turn, no 350->10 spin
  const el = car.getElement()?.querySelector('.carIco'); if (el) el.style.transform = `rotate(${S.carAng}deg)`;
}
// ------------------------------------------------------------------ danger points: the ONLY places the voice speaks
function segInfo(id) {const g = S.segById[id] || {}; return {name: g.name || 'Road stretch', index: g.index ?? '-', reasons: g.reasons || []}}
function drawDanger() {
  dangerLayer.clearLayers();
  const r = S.routes[S.pick];
  S.routeSegs.filter(s => s.band === 'medium').forEach(s => {const g = segInfo(s.id);
    L.circleMarker(at((s.start + s.end) / 2), {radius: 5, color: '#fff', weight: 1.5, fillColor: '#f59e0b', fillOpacity: 1})
      .bindTooltip(`<b>Caution stretch</b> · risk index ${g.index}<br>${g.name}<br><i>shown on screen only - no voice</i>`).addTo(dangerLayer)});
  S.zones.forEach(z => {
    const ids = z.seg_ids.map(segInfo), top = ids.reduce((a, b) => (+b.index > +a.index ? b : a));
    L.polyline(slice(z.start, z.end), {color: '#ef4444', weight: 14, opacity: .3, interactive: false}).addTo(dangerLayer);
    L.marker(at(z.start), {icon: L.divIcon({className: '', html: `<div class="dz" id="dz${z.n}">⚠${z.n}</div>`, iconSize: [28, 28], iconAnchor: [14, 14]}), zIndexOffset: 900})
      .bindTooltip(`<b>Danger point #${z.n}</b> · 🔊 voice alert here<br>${top.name}${ids.length > 1 ? ` (+${ids.length - 1} more stretch)` : ''}<br>risk index ${top.index} (HIGH) · ${Math.round((z.end - z.start) / 10) / 100} km<br>${top.reasons.join(' · ')}`).addTo(dangerLayer);
  });
  const cond = `${S.hour}:00 · ${cfg.weathers[S.weather]}${S.weekend ? ' · weekend' : ''}`;
  $('danger').innerHTML = S.zones.length ?
    `<div class="dzhead">🔊 Voice alerts only at <b>${S.zones.length} red danger point${S.zones.length > 1 ? 's' : ''}</b> · ${r.caution_stretches || 0} amber caution stretch${r.caution_stretches === 1 ? '' : 'es'} on screen only <span class="mute">(${cond})</span></div>` +
      S.zones.map(z => {const g = segInfo(z.seg_ids[0]); return `<div class="dzrow"><span class="dzn">⚠${z.n}</span><span><b>${g.name}</b> at ${(z.start / 1000).toFixed(1)} km · risk index ${g.index}<br><span class="mute">${g.reasons.join(' · ') || 'high predicted risk'}</span></span></div>`}).join('')
    : `<div class="dzhead">✅ <b>No danger points</b> on this route for ${cond}: the voice stays silent. Change the hour or weather and they appear where the model predicts HIGH risk.</div>`;
}

// ------------------------------------------------------------------ physics (mirrors core.py)
const impaired = () => S.beh.drowsy >= cfg.beh_alert || S.beh.aggressive >= cfg.beh_alert || S.anomaly;
function stopping(v) {const ms = v / 3.6, P = cfg.physics; return ms * P.reaction[impaired() ? 'impaired' : 'alert'] + ms * ms / (2 * P.friction[S.weather] * 9.81)}
function lookahead(v) {return Math.max(stopping(v) * 1.5 + 40, v / 3.6 * cfg.physics.min_s)}
function updatePhysics() {const v = +$('spd').value; $('stopM').textContent = Math.round(stopping(v)); $('lookM').textContent = Math.round(lookahead(v))}

// ------------------------------------------------------------------ drive loop
let lastAdv = null, overWarned = new Set(), lastBig = 0;
function tick() {
  if (!S.running || !S.path.length) return;
  const v = +$('spd').value, total = S.cum[S.cum.length - 1];
  S.pos = Math.min(total, S.pos + v / 3.6 * .25 * (+$('demo').value));
  const p = at(S.pos); car.setLatLng(p); faceAhead(); if (S.tab === 'driver') map.panTo(p, {animate: true, duration: .25});
  const reach = lookahead(v); updatePhysics();
  const cur = S.routeSegs.find(s => S.pos >= s.start && S.pos < s.end);
  const next = S.routeSegs.find(s => s.start > S.pos);
  trackTrip(v, cur); renderHud(v, cur);
  if (cur) {
    const seg = S.segById[cur.id];
    $('nextInfo').innerHTML = `On <b>${seg.name}</b> · risk index ${seg.index} (${seg.band})` +
      (next ? `<br>Next: ${S.segById[next.id].name} in ${Math.round(next.start - S.pos)} m (risk ${S.segById[next.id].index})` : '');
  }
  for (const s of S.routeSegs) {
    const d = s.start - S.pos;
    if (!S.alerted.has(s.id) && d >= 0 && d <= reach) {S.alerted.add(s.id); fire(s, d, v)}
  }
  if (cur && lastAdv && v > lastAdv + 5 && !overWarned.has(cur.id) && Date.now() - lastBig > 7000) {overWarned.add(cur.id);
    banner('info', `ℹ️ ${S.lang === 'hi' ? `सलाह दी गई गति ${lastAdv} है` : `Advised speed here is ${lastAdv} km/h`} - you are at ${v}.`)}
  if (S.pos >= total - 1) {S.running = false; $('go').textContent = '▶ Start'; banner('', '🏁 Destination reached. Your trip safety scorecard is on screen.'); endTrip()}
}
async function fire(s, d, v) {
  const id = s.id, seg = S.segById[id], where = seg && seg.attrs ? {features: seg.attrs, name: seg.name} : {segment_id: id};
  const r = await post('/api/alert', {...where, hour: S.hour, weather: S.weather, weekend: S.weekend, month: S.month,
    behavior: S.beh, anomaly: S.anomaly, distance_m: Math.round(d), speed_kmh: v, lang: S.lang});
  lastAdv = r.advisory_speed; $('advS').textContent = r.advisory_speed;
  const z = S.zones.find(z => z.seg_ids.includes(id));
  if (z) {                                   // RED danger point: banner + voice, once per zone
    if (S.zoneDone.has(z.n)) return; S.zoneDone.add(z.n); if (S.trip) {S.trip.alerts++; if (r.level === 'critical') S.trip.critical++}
    document.getElementById('dz' + z.n)?.classList.add('live');
    const lvl = r.level === 'critical' ? 'critical' : 'high', msg = r.message || `High risk stretch in ${Math.round(d)} metres.`;
    banner(lvl, `${lvl === 'critical' ? '🛑' : '⚠️'} Danger point #${z.n}: ${msg}`); say(msg); lastBig = Date.now();
    addLog(lvl, `🔊 DANGER POINT #${z.n}`, `${r.segment} · index ${r.index} · in ${Math.round(d)} m · advise ${r.advisory_speed} km/h · stop ${r.stopping_m} m / sight ${r.sight_m} m`);
  } else if (s.band === 'medium') {          // AMBER caution stretch: screen only, no voice
    if (Date.now() - lastBig > 5000) banner('caution', `⚠️ Caution (screen only): ${r.segment} in ${Math.round(d)} m · risk index ${r.index} · advised ${r.advisory_speed} km/h`);
    addLog('caution', 'caution (no voice)', `${r.segment} · index ${r.index} · advise ${r.advisory_speed} km/h`);
  }
}
function addLog(cls, tag, text) {
  if ($('log').classList.contains('mute')) {$('log').innerHTML = ''; $('log').classList.remove('mute')}
  $('log').insertAdjacentHTML('afterbegin', `<div><span class="lv-${cls}">● ${tag}</span> ${new Date().toLocaleTimeString()} · ${text}</div>`);
}
const DRV_MSG = {en: {drowsy: 'Driver warning: signs of drowsiness detected. Please take a break soon.', aggressive: 'Driver warning: aggressive driving detected. Please slow down and keep distance.'},
  hi: {drowsy: 'चेतावनी: नींद के लक्षण दिख रहे हैं। कृपया जल्द आराम करें।', aggressive: 'चेतावनी: आक्रामक ड्राइविंग दिख रही है। कृपया धीमे चलें और दूरी रखें।'}};
function driverWarn() {   // behaviour AI: ONE voice warning when the state turns drowsy/aggressive (repeats at most once a minute)
  const st = S.beh.drowsy >= cfg.beh_alert ? 'drowsy' : S.beh.aggressive >= cfg.beh_alert ? 'aggressive' : null;
  if (!st || Date.now() - lastBig < 6000) return;
  if (S.lastWarn && S.lastWarn.st === st && Date.now() - S.lastWarn.t < 60000) return;
  S.lastWarn = {st, t: Date.now()}; const m = DRV_MSG[S.lang][st]; if (S.trip) S.trip.warnings++;
  banner('caution', '🧠 ' + m); say(m); addLog('caution', '🔊 DRIVER STATE', `${st} (behaviour AI, simulated sensors)`);
}
function banner(cls, text) {$('banner').className = cls; $('bannerText').textContent = text}
function say(t) {if (!('speechSynthesis' in window)) return; speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(t);
  u.lang = S.lang === 'hi' ? 'hi-IN' : 'en-IN'; u.rate = 1.02; speechSynthesis.speak(u)}
function resetDrive() {S.trip = null; $('hud').classList.add('hide'); S.lastAlert = null; S.lastWarn = null; S.zoneDone.clear(); document.querySelectorAll('.dz.live').forEach(e => e.classList.remove('live')); S.running = false; S.pos = 0; S.alerted.clear(); overWarned.clear(); lastAdv = null; $('go').textContent = '▶ Start';
  if (S.path.length) {car.setLatLng(S.path[0]); faceAhead()} banner('', 'Reset. Press Start.'); $('advS').textContent = '-'}
$('go').onclick = () => {S.running = !S.running; $('go').textContent = S.running ? '⏸ Pause' : '▶ Start';
  if (S.running && S.pos === 0) {banner('', '🚗 Driving… monitoring road risk and driver behaviour.'); S.trip = newTrip()}
  if (S.running && $('camOn').checked && S.path.length) map.setView(at(S.pos), Math.max(map.getZoom(), 16))};   // chase cam
$('rst').onclick = () => {resetDrive(); $('log').innerHTML = 'No alerts yet.'; $('log').classList.add('mute')};
$('spd').oninput = e => {$('spdv').textContent = e.target.value; updatePhysics()};
$('state').onclick = e => {const b = e.target.closest('button'); if (!b) return; S.state = b.dataset.s;
  [...$('state').children].forEach(x => x.classList.toggle('on', x === b))};

// ------------------------------------------------------------------ behaviour telemetry (simulated sensors)
const PROFILE = {   // mean, sd per state - same generator family as the training data
  normal: {speed_std: [2.2, 1], over_limit_pct: [4, 4], lane_dev_std: [.17, .07], harsh_brakes: [.4, .6], harsh_accel: [.3, .5], steer_corr_per_min: [8, 3], steer_entropy: [.35, .1], perclos: [.06, .04], yawns_per_min: [.1, .2]},
  drowsy: {speed_std: [3.4, 1.6], over_limit_pct: [6, 6], lane_dev_std: [.4, .17], harsh_brakes: [1, .9], harsh_accel: [.2, .4], steer_corr_per_min: [14, 5], steer_entropy: [.62, .14], perclos: [.24, .1], yawns_per_min: [1.2, .7]},
  aggressive: {speed_std: [5.2, 2], over_limit_pct: [32, 14], lane_dev_std: [.26, .11], harsh_brakes: [2.6, 1.4], harsh_accel: [2.4, 1.3], steer_corr_per_min: [12, 4], steer_entropy: [.48, .12], perclos: [.07, .04], yawns_per_min: [.15, .25]}};
async function behTick() {
  if (!S.running) return;
  const f = {}; for (const [k, [m, s]] of Object.entries(PROFILE[S.state])) f[k] = Math.max(0, m + s * gauss() * .8);
  f.harsh_brakes = Math.round(f.harsh_brakes); f.harsh_accel = Math.round(f.harsh_accel);
  const r = await post('/api/behavior', f);
  for (const k in S.beh) S.beh[k] = .6 * S.beh[k] + .4 * r.probs[k];
  S.anomaly = r.anomaly; renderProbs(); driverWarn();
  if (S.trip) S.trip.beh.push({km: +(S.pos / 1000).toFixed(2), drowsy: +(S.beh.drowsy * 100).toFixed(0), aggressive: +(S.beh.aggressive * 100).toFixed(0)});
  $('telem').textContent = `PERCLOS ${(f.perclos * 100).toFixed(0)}% · lane dev ${f.lane_dev_std.toFixed(2)} m · harsh brakes ${f.harsh_brakes}/min · over-limit ${f.over_limit_pct.toFixed(0)}% · yawns ${f.yawns_per_min.toFixed(1)}/min`;
}
function renderProbs() {
  const c = {normal: '#22c55e', drowsy: '#a855f7', aggressive: '#ef4444'};
  $('probs').innerHTML = Object.entries(S.beh).map(([k, v]) => `<div class="prob"><span>${k}</span><div class="bar"><i style="width:${v * 100}%;background:${c[k]}"></i></div><b>${Math.round(v * 100)}%</b></div>`).join('');
  $('anom').textContent = 'anomaly: ' + (S.anomaly ? 'YES' : 'no'); $('anom').style.background = S.anomaly ? '#7f1d1d' : '';
}

// ------------------------------------------------------------------ reports / hotspots / heat
async function loadReports() {repLayer.clearLayers(); (await API('/api/reports')).reports.forEach(r =>
  L.circleMarker([r.lat, r.lon], {radius: 6, color: '#fff', weight: 1, fillColor: '#a855f7', fillOpacity: 1}).bindTooltip(`⚑ ${r.kind}<br>${r.ts.slice(0, 16).replace('T', ' ')}`).addTo(repLayer))}
$('flag').onclick = async () => {const p = car.getLatLng(); await post('/api/reports', {lat: p.lat, lon: p.lng, kind: $('kind').value}); loadReports(); refresh();
  banner('info', `⚑ ${$('kind').value} reported - nearby road risk updated.`)};
async function loadHot() {
  const d = (await API('/api/hotspots')).hotspots; hotLayer.clearLayers();
  d.forEach(h => L.circle([h.lat, h.lon], {radius: h.radius_m, color: '#f43f5e', weight: 2, fillOpacity: .15, dashArray: '4 4'})
    .bindTooltip(`<b>Hotspot #${h.rank}</b><br>${h.n} serious+fatal crashes (${h.fatal} fatal)<br>peak ${h.peak_hour}:00 · ${h.top_weather} · night ${Math.round(h.night_share * 100)}%`).addTo(hotLayer));
  $('hot').innerHTML = `<table><tr><th>#</th><th>Near</th><th>Crashes</th><th>Fatal</th><th>Peak</th></tr>` + d.slice(0, 8).map(h =>
    `<tr data-ll="${h.lat},${h.lon}" style="cursor:pointer"><td>${h.rank}</td><td>${h.segment}</td><td>${h.n}</td><td>${h.fatal}</td><td>${h.peak_hour}:00</td></tr>`).join('') + '</table>';
}
$('hot').onclick = e => {const r = e.target.closest('tr[data-ll]'); if (!r) return; map.addLayer(hotLayer); map.flyTo(r.dataset.ll.split(',').map(Number), 16)};
async function loadHeat() {const a = await API('/api/analytics'); S.ana = a; heatLayer.clearLayers();
  L.heatLayer(a.heat, {radius: 12, blur: 16, max: 6, minOpacity: .2, gradient: {.3: '#3b82f6', .6: '#f59e0b', 1: '#ef4444'}}).addTo(heatLayer)}

// ------------------------------------------------------------------ authority
async function loadAuth() {
  const [d, st] = await Promise.all([API('/api/dashboard?' + q()), API('/api/stats')]);
  $('k1').textContent = st.alerts; $('k2').textContent = d.counts.high; $('k3').textContent = st.reports; $('k4').textContent = st.fixes;
  $('spots').innerHTML = d.spots.map((s, i) => `<div class="spot"><div class="t"><span class="pill ${s.band}">${s.index}</span><b>#${i + 1} ${s.name}</b>
    <button class="sm ghost" data-d="${s.id}">Explain</button></div>
    <div>${s.reasons.map(r => `<span class="chip">${r}</span>`).join('')}<span class="chip v" title="Relative score from a class-balanced severity model (trained on real UK STATS19 crashes): higher = a crash here is more likely to be fatal. Not a calibrated probability.">fatal-severity score ${pct(s.fatal_share)}</span>
     <span class="chip">advise ${s.advisory_speed}/${s.speed_limit} km/h</span>${s.reports ? `<span class="chip v">⚑ ${s.reports}</span>` : ''}</div>
    ${s.applied.length ? `<div class="small" style="color:#86efac">✔ ${s.applied.join(', ')} - expected harm ${s.expected_harm_before} → <b>${s.expected_harm}</b> (−${Math.round(100 * (1 - s.expected_harm / s.expected_harm_before))}%)</div>` : ''}
    ${s.fixes.map(f => `<div class="fix"><button class="sm" data-s="${s.id}" data-f="${f.key}">Apply</button><span><b>${f.label}</b> · ${inr(f.cost)} · cuts harm ${f.harm_cut_pct}% · ${f.per_lakh} per ₹L</span></div>`).join('')}</div>`).join('');
}
$('spots').onclick = async e => {const b = e.target.closest('button'); if (!b) return;
  if (b.dataset.d) return openDetail(+b.dataset.d);
  await post('/api/interventions', {segment_id: +b.dataset.s, fix_key: b.dataset.f}); refresh()};
$('rfix').onclick = async () => {await post('/api/interventions', {}, 'DELETE'); S.plan = null; $('planOut').innerHTML = ''; $('applyPlan').classList.add('hide'); refresh()};
$('csv').onclick = () => location.href = '/api/export.csv?' + q();

// ------------------------------------------------------------------ printable audit report (Authority)
const esc = t => String(t).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
async function auditReport() {
  const w = window.open('', '_blank');
  if (!w) return alert('Please allow pop-ups for this page to open the audit report.');
  w.document.write('<p style="font-family:sans-serif;padding:20px">Building the audit report…</p>');
  const qs = q();
  const [d, m] = await Promise.all([API('/api/dashboard?' + qs), API('/api/model')]);
  const top = d.spots.slice(0, 10);
  const cfs = await Promise.all(top.slice(0, 5).map(s => API(`/api/counterfactual/${s.id}?` + qs).catch(() => null)));
  const f = m.road.final_test, cond = cfs.find(Boolean)?.conditions || qs, band = b => `<span class="b ${b}">${b.toUpperCase()}</span>`;
  const rows = top.map((s, i) => `<tr><td>${i + 1}</td><td><b>${esc(s.name)}</b><br><small>${esc(s.road_type)}</small></td><td>${band(s.band)} ${s.index}</td>
    <td>${s.reasons.map(esc).join(', ')}</td><td>${s.advisory_speed}/${s.speed_limit}</td>
    <td>${s.fixes[0] ? `${esc(s.fixes[0].label)}<br><small>${inr(s.fixes[0].cost)} · harm −${s.fixes[0].harm_cut_pct}%</small>` : '-'}</td>
    <td>${s.applied.length ? esc(s.applied.join(', ')) : '-'}</td></tr>`).join('');
  const plans = cfs.map((c, i) => c ? `<tr><td>${i + 1}</td><td>${esc(top[i].name)}</td><td>${band(c.before_band)} → ${band(c.after_band)}</td>
    <td>${c.fixes.length ? c.fixes.map(x => esc(x.label || x.key)).join(' + ') : 'none needed'}</td><td>${inr(c.cost || 0)}</td>
    <td><small>${c.target === 'low' ? 'reaches LOW' : c.target === 'medium' ? 'LOW not reachable; leaves HIGH' : 'no fix set leaves HIGH here; lowest reachable risk shown'} · ${c.searched} combinations searched</small></td></tr>` : '').join('');
  w.document.open(); w.document.write(`<!DOCTYPE html><html><head><meta charset="utf-8"><title>Road Safety Audit - ${esc(cond)}</title><style>
    body{font-family:Segoe UI,Arial,sans-serif;color:#0f172a;margin:28px;font-size:12px}h1{margin:0;font-size:22px}h2{font-size:15px;margin:22px 0 6px;border-bottom:2px solid #e2e8f0;padding-bottom:4px}
    .sub{color:#475569;margin:4px 0 14px}.kpi{display:flex;gap:10px}.kpi div{flex:1;border:1px solid #e2e8f0;border-radius:8px;padding:8px 10px}.kpi b{font-size:20px;display:block}
    table{width:100%;border-collapse:collapse}th,td{border-bottom:1px solid #e2e8f0;padding:5px 6px;text-align:left;vertical-align:top}th{background:#f1f5f9;font-size:11px}
    .b{font-size:10px;font-weight:700;padding:1px 6px;border-radius:9px;color:#fff}.b.high{background:#dc2626}.b.medium{background:#d97706}.b.low{background:#16a34a}
    small{color:#64748b}.note{background:#f8fafc;border-left:3px solid #2563eb;padding:6px 10px;color:#334155}.bar{height:4px;background:linear-gradient(90deg,#ef4444,#f59e0b,#22c55e);margin:10px 0 16px;border-radius:2px}
    @media print{body{margin:12mm}button{display:none}}</style></head><body>
    <button onclick="print()" style="float:right;padding:6px 12px">🖨 Print / Save as PDF</button>
    <h1>🚦 Road Safety Audit Report</h1><div class="sub">Greater Noida demo network · conditions: <b>${esc(cond)}</b> · month ${S.month} · generated ${new Date().toLocaleString()}</div><div class="bar"></div>
    <div class="kpi"><div><b>${d.counts.high}</b>HIGH-risk stretches</div><div><b>${d.counts.medium}</b>MEDIUM</div><div><b>${d.counts.low}</b>LOW</div>
      <div><b>${f.roc_auc.toFixed(3)}</b>model ROC-AUC (2024 test)</div><div><b>${Math.round(f.recall * 100)}%</b>recall at alert threshold</div></div>
    <h2>1. Top black spots (ranked by expected harm)</h2><table><tr><th>#</th><th>Stretch</th><th>Risk</th><th>Main reasons</th><th>Advised / limit km/h</th><th>Most cost-effective fix</th><th>Fixes applied</th></tr>${rows}</table>
    <h2>2. Cheapest safe plan for the top 5 (counterfactual search)</h2><table><tr><th>#</th><th>Stretch</th><th>Band</th><th>Cheapest fix set</th><th>Cost</th><th>Result</th></tr>${plans}</table>
    <h2>3. Method and honest limitations</h2><p class="note">Road-risk model: ${esc(m.road.best)}, isotonic-calibrated, temporal split (train 2021-22, validate 2023, test 2024), trained on <b>synthetic</b> data
    (Indian crash-level data is not public). Severity model: ${m.severity_source === 'real' ? 'trained on <b>real UK STATS19 2024</b> crashes (class-balanced, relative score)' : 'synthetic'}.
    Reasons are exact Shapley values. Fix costs and effects are <b>illustrative assumptions</b>. Risk is relative risk for the selected conditions, not a crash count.</p>
    <p><small>Road Safety AI v2 · Mukund, Khushi, Ishika · Bennett University</small></p></body></html>`);
  w.document.close(); setTimeout(() => w.print(), 500);
}
$('audit').onclick = auditReport;
$('opt').onclick = async () => {
  $('planOut').innerHTML = '<span class="mute">Optimising…</span>';
  const r = await API(`/api/budget?amount_lakh=${$('budget').value}`); S.plan = r;
  $('planOut').innerHTML = `<div class="row"><span class="chip g">spend ${inr(r.spent)} of ${inr(r.budget)}</span><span class="chip g">network harm −${r.network_harm_cut_pct}%</span><span class="chip">${r.plan.length} fixes from ${r.candidates} candidates</span></div>
   <table><tr><th>Segment</th><th>Fix</th><th>Cost</th><th>Harm cut</th></tr>${r.plan.map(p => `<tr><td>${p.segment}</td><td>${p.label}</td><td>${inr(p.cost)}</td><td>${p.harm_cut_pct}%</td></tr>`).join('')}</table>`;
  $('applyPlan').classList.toggle('hide', !r.plan.length);
};
$('applyPlan').onclick = async () => {await post('/api/budget/apply', {plan: S.plan.plan}); $('applyPlan').classList.add('hide');
  $('planOut').insertAdjacentHTML('afterbegin', '<div class="small" style="color:#86efac">✔ Plan applied - map and rankings updated.</div>'); refresh()};

// ------------------------------------------------------------------ segment detail drawer (Shapley + 24h profile)
async function openDetail(id) {
  const d = await API(`/api/segment/${id}?` + q());
  const mx = Math.max(...d.shapley.values.map(v => Math.abs(v.value)), .01);
  const sh = d.shapley.values.map(v => {const w = Math.abs(v.value) / mx * 50, pos = v.value >= 0;
    return `<div class="shap"><span>${v.factor}</span><div class="track"><div class="mid"></div><i style="left:${pos ? 50 : 50 - w}%;width:${w}%;background:${pos ? '#ef4444' : '#22c55e'}"></i></div><b style="color:${pos ? '#fca5a5' : '#86efac'}">${v.value >= 0 ? '+' : ''}${(v.value * 100).toFixed(1)}</b></div>`}).join('');
  const attrs = Object.entries(d.attributes).map(([k, v]) => `<tr><td>${k}</td><td>${v}</td></tr>`).join('');
  $('drawerBody').innerHTML = `<div class="row"><h2 style="margin:0;font-size:16px;flex:1">${d.name}</h2><button class="ghost sm" id="closeD">✕</button></div>
   <div class="row"><span class="pill ${d.band}">risk index ${d.index}</span><span class="chip">P(accident) ${pct(d.risk)}</span><span class="chip">${d.road_type} · ${d.length_m} m</span>
    <span class="chip">advise ${d.advisory_speed}/${d.speed_limit} km/h · sight ${d.sight_m} m</span><span class="chip v">history ${d.history} crashes (${d.history_fatal} fatal)</span></div>
   <div class="card"><h3>Why is this stretch risky? <span class="r mute small">exact Shapley values, 12 factor groups</span></h3>
    <div class="small mute" style="margin-bottom:6px">Typical road at typical time = ${(d.shapley.base * 100).toFixed(1)} → this stretch now = <b>${(d.shapley.prediction * 100).toFixed(1)}</b> (model score). Red pushes risk up, green pulls it down.</div>${sh}</div>
   <div class="card"><h3>Risk through the day <span class="r mute small">${cfg.weathers[S.weather]}${d.profile_unfixed ? ' · before vs after fixes' : ''}</span></h3><canvas id="cProf" height="150"></canvas></div>
   <div class="card"><h3>If a crash happens here - predicted severity</h3>${SEVO.map(k => [k, d.severity[k]]).map(([k, v]) => `<div class="prob"><span>${k}</span><div class="bar"><i style="width:${v * 100}%;background:${k === 'fatal' ? '#ef4444' : k === 'serious' ? '#f59e0b' : '#22c55e'}"></i></div><b>${Math.round(v * 100)}%</b></div>`).join('')}<div class="note" style="margin-top:6px">Class-balanced severity model trained on real UK STATS19 crashes: compare the bars between stretches, they are not real-world shares (in the real data only ~1.5% of crashes are fatal).</div></div>
   <div class="card" id="cfCard"><h3>🎯 What is the cheapest way to make this stretch safe? <span class="r mute small">counterfactual search</span></h3>
    <div class="small mute">Tries every combination of the fixes that apply here for ${S.hour}:00 · ${cfg.weathers[S.weather]} and picks the cheapest one that brings risk down to LOW.</div>
    <div class="row"><button class="sm" id="cfGo">Find cheapest safe plan</button></div><div id="cfOut"></div></div>
   <div class="card"><h3>Recommended fixes (cost-effectiveness order)</h3>${d.fixes.length ? d.fixes.map(f => `<div class="fix"><button class="sm" data-s="${id}" data-f="${f.key}">Apply</button><span><b>${f.label}</b> · ${inr(f.cost)} · harm −${f.harm_cut_pct}%</span></div>`).join('') : '<span class="mute">No further cost-effective fix.</span>'}
    ${d.applied.length ? `<div class="small" style="color:#86efac;margin-top:6px">✔ Applied: ${d.applied.join(', ')}</div>` : ''}</div>
   <div class="card"><h3>Road attributes (model inputs)</h3><table>${attrs}</table></div>`;
  $('drawer').classList.remove('hide');
  $('closeD').onclick = () => $('drawer').classList.add('hide');
  $('drawerBody').querySelectorAll('button[data-f]').forEach(b => b.onclick = async () => {await post('/api/interventions', {segment_id: id, fix_key: b.dataset.f}); await refresh(); openDetail(id)});
  $('cfGo').onclick = async () => {
    $('cfOut').innerHTML = '<span class="mute">Searching all fix combinations…</span>';
    const c = await API(`/api/counterfactual/${id}?` + q());
    const pill = (b, i) => `<span class="pill ${b}">${b.toUpperCase()} · ${i}</span>`;
    if (c.before_band === 'low') {$('cfOut').innerHTML = `<div class="small" style="color:#86efac">✔ Already LOW risk (index ${c.before_index}) for ${c.conditions} - no fix needed.</div>`; return}
    const head = c.target === 'low' ? 'Cheapest plan that makes it LOW risk' : c.target === 'medium' ? 'LOW is not reachable with these fixes - cheapest plan to get it out of HIGH' : `LOW is not reachable under these conditions (time / weather drive the risk) - the most any combination achieves`;
    $('cfOut').innerHTML = `<div class="row">${pill(c.before_band, c.before_index)} <b>→</b> ${pill(c.after_band, c.after_index)} <span class="chip g">${inr(c.cost)}</span></div>
      <div class="small"><b>${head}:</b> ${c.fixes.map(f => `<span class="chip">${f.label} · ${inr(f.cost)}</span>`).join('')}</div>
      <div class="small mute">Searched all ${c.searched} combinations of ${c.candidates} applicable fixes for ${c.conditions}. Any cheaper combination stays above the target band. Costs are illustrative.</div>
      ${c.fixes.length ? '<div class="row"><button class="sm" id="cfApply">Apply this plan</button></div>' : ''}`;
    if ($('cfApply')) $('cfApply').onclick = async () => {for (const f of c.fixes) await post('/api/interventions', {segment_id: id, fix_key: f.key}); await refresh(); openDetail(id)};
  };
  const ds = [{label: 'risk now', data: d.profile.map(v => v * 100), borderColor: '#ef4444', backgroundColor: 'rgba(239,68,68,.15)', fill: true, tension: .3, pointRadius: 0}];
  if (d.profile_unfixed) ds.unshift({label: 'before fixes', data: d.profile_unfixed.map(v => v * 100), borderColor: '#94a3b8', borderDash: [5, 5], tension: .3, pointRadius: 0});
  new Chart($('cProf'), {type: 'line', data: {labels: [...Array(24).keys()].map(h => h + 'h'), datasets: ds},
    options: chartOpts({y: {title: {display: true, text: 'P(accident) %', color: '#8ea0bb'}}})});
}
$('drawer').onclick = e => {if (e.target.id === 'drawer') $('drawer').classList.add('hide')};

// ------------------------------------------------------------------ analytics
Chart.defaults.color = '#8ea0bb'; Chart.defaults.borderColor = '#24344f'; Chart.defaults.font.family = 'Segoe UI, system-ui, sans-serif';
function chartOpts(extra = {}, stacked = false) {return {responsive: true, animation: false, plugins: {legend: {labels: {boxWidth: 10}}},
  scales: {x: {stacked, grid: {display: false}}, y: {stacked, beginAtZero: true, ...(extra.y || {})}}}}
const SEVC = {minor: '#22c55e', serious: '#f59e0b', fatal: '#ef4444'};
const SEVO = ['minor', 'serious', 'fatal'];
const sevDs = obj => SEVO.map(k => [k, obj[k]]).map(([k, v]) => ({label: k, data: v, backgroundColor: SEVC[k], borderColor: SEVC[k]}));
function mk(id, cfgc) {S.charts[id]?.destroy(); S.charts[id] = new Chart($(id), cfgc)}
async function loadAna() {
  const a = S.ana || await API('/api/analytics'); S.ana = a;
  $('a1').textContent = a.total.toLocaleString(); $('a2').textContent = a.serious.toLocaleString(); $('a3').textContent = a.fatal.toLocaleString();
  mk('cHour', {type: 'bar', data: {labels: [...Array(24).keys()], datasets: sevDs(a.by_hour)}, options: chartOpts({}, true)});
  mk('cDow', {type: 'bar', data: {labels: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'], datasets: sevDs(a.by_dow)}, options: chartOpts({}, true)});
  mk('cMonth', {type: 'bar', data: {labels: MONTHS, datasets: sevDs(a.by_month)}, options: chartOpts({}, true)});
  mk('cYear', {type: 'line', data: {labels: a.years, datasets: sevDs(a.by_year).map(d => ({...d, tension: .3}))}, options: chartOpts()});
  mk('cWx', {type: 'doughnut', data: {labels: Object.keys(a.by_weather), datasets: [{data: Object.values(a.by_weather), backgroundColor: ['#22c55e', '#3b82f6', '#1e40af', '#94a3b8'], borderWidth: 0}]},
    options: {plugins: {legend: {position: 'right', labels: {boxWidth: 10}}}}});
  mk('cType', {type: 'bar', data: {labels: Object.keys(a.per_km_by_type), datasets: [{label: 'accidents / km (4 yrs)', data: Object.values(a.per_km_by_type), backgroundColor: '#3b82f6'}]}, options: chartOpts()});
}

// ------------------------------------------------------------------ real public data (UK STATS19)
let realMap;
$('anaMode').onclick = e => {const b = e.target.closest('button'); if (!b) return;
  [...$('anaMode').children].forEach(x => x.classList.toggle('on', x === b));
  $('anaSyn').classList.toggle('hide', b.dataset.a !== 'syn'); $('anaReal').classList.toggle('hide', b.dataset.a !== 'real');
  if (b.dataset.a === 'real') loadReal()};
const DOW = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
async function loadReal() {
  const r = S.real || await API('/api/real'); S.real = r;
  if (!r.available) {$('anaReal').innerHTML = `<div class="card"><h3>🇬🇧 Real public data not loaded yet</h3>
    <p class="small">The app can learn from the UK Department for Transport's official <b>STATS19</b> open data: every police-reported injury crash in Great Britain (~100,000 per year) with location, time, weather, light, road type, speed limit, junction and severity.</p>
    <p class="small">${r.how}</p><p class="small mute">If the download is blocked, open data.dft.gov.uk → road-accidents-safety-data → collision 2024 CSV in your browser, then run <code>python real_data.py --file &lt;that file&gt;</code>.</p></div>`; return}
  const p = r.patterns, s = r.severity, hs = r.hotspots, pc = s.per_class;
  const lightRows = Object.entries(p.light).filter(([k]) => k !== 'Unknown'), speedRows = Object.entries(p.speed).sort((a, b) => +a[0] - +b[0]);
  $('anaReal').innerHTML = `<div class="note" style="margin-bottom:10px"><b>Real data:</b> ${r.source}. ${r.rows.toLocaleString()} crashes from ${r.year}. ${r.used_for_severity ? '✔ The app\'s severity model is now trained on this real data.' : ''}</div>
   <div class="kpis k3"><div class="kpi"><b>${p.total.toLocaleString()}</b><span>real crashes</span></div><div class="kpi"><b>${p.serious.toLocaleString()}</b><span>serious</span></div><div class="kpi"><b>${p.fatal.toLocaleString()}</b><span>fatal</span></div></div>
   <div class="grid2"><div class="card"><h3>Real: by hour of day</h3><canvas id="rHour"></canvas></div><div class="card"><h3>Real: by day of week</h3><canvas id="rDow"></canvas></div>
    <div class="card"><h3>Real: % fatal by light condition</h3><canvas id="rLight"></canvas><div class="small mute">Darkness without street lights is far deadlier: this is why the authority tab recommends lighting.</div></div>
    <div class="card"><h3>Real: % fatal by speed limit (mph)</h3><canvas id="rSpeed"></canvas><div class="small mute">Higher speed limits, more fatal crashes: the physics in the driver app agrees.</div></div>
    <div class="card"><h3>Real: by month</h3><canvas id="rMonth"></canvas></div><div class="card"><h3>Real: by weather</h3><canvas id="rWx"></canvas></div></div>
   <div class="card"><h3>🧠 Severity model trained on REAL crashes <span class="r chip">tested on unseen Oct-Dec</span></h3>
    <div class="kpis"><div class="kpi"><b>${s.macro_f1.toFixed(3)}</b><span>macro-F1</span></div><div class="kpi"><b>${s.baseline_macro_f1.toFixed(3)}</b><span>baseline (always "slight")</span></div>
     <div class="kpi"><b>${pct(pc.fatal.recall)}</b><span>fatal recall</span></div><div class="kpi"><b>${pct(pc.serious.recall)}</b><span>serious recall</span></div></div>
    <div class="grid2"><img class="rep" src="/static/reports/real_cm_severity.png?${r.generated}"><div class="small">Same 22-feature schema as the app. Mapped from STATS19: ${r.mapped_features.join(', ')}. Not recorded in STATS19 (held constant): ${r.constant_features.join(', ')}.<br><br>A road-<b>risk</b> model needs traffic exposure (how many cars passed safely), which STATS19 does not have, so real data powers severity, patterns and hotspots.</div></div></div>
   ${hs ? `<div class="card"><h3>📍 Real black-spot clusters <span class="r mute small">DBSCAN on ${hs.n_crashes.toLocaleString()} serious + fatal crashes, busiest UK city area</span></h3>
    <div id="realMap" style="height:380px;border-radius:8px"></div>
    <table style="margin-top:8px"><tr><th>#</th><th>Crashes</th><th>Fatal</th><th>Peak hour</th><th>% in dark</th></tr>${hs.clusters.slice(0, 8).map((c, i) => `<tr data-ll="${c.lat},${c.lon}" style="cursor:pointer"><td>${i + 1}</td><td>${c.n}</td><td>${c.fatal}</td><td>${c.peak_hour}:00</td><td>${c.dark_pct}%</td></tr>`).join('') || '<tr><td colspan="5" class="mute">No dense cluster found</td></tr>'}</table></div>` : ''}`;
  mk('rHour', {type: 'bar', data: {labels: [...Array(24).keys()], datasets: sevDs(p.by_hour)}, options: chartOpts({}, true)});
  mk('rDow', {type: 'bar', data: {labels: DOW, datasets: sevDs(p.by_dow)}, options: chartOpts({}, true)});
  mk('rMonth', {type: 'bar', data: {labels: MONTHS, datasets: sevDs(p.by_month)}, options: chartOpts({}, true)});
  mk('rWx', {type: 'doughnut', data: {labels: Object.keys(p.by_weather), datasets: [{data: Object.values(p.by_weather), backgroundColor: ['#22c55e', '#3b82f6', '#94a3b8', '#f59e0b', '#1e40af', '#a855f7', '#64748b', '#e2e8f0', '#334155'], borderWidth: 0}]}, options: {plugins: {legend: {position: 'right', labels: {boxWidth: 10}}}}});
  mk('rLight', {type: 'bar', data: {labels: lightRows.map(r => r[0]), datasets: [{label: '% fatal', data: lightRows.map(r => r[1].fatal_pct), backgroundColor: '#ef4444'}]}, options: chartOpts()});
  mk('rSpeed', {type: 'bar', data: {labels: speedRows.map(r => r[0]), datasets: [{label: '% fatal', data: speedRows.map(r => r[1].fatal_pct), backgroundColor: '#f59e0b'}]}, options: chartOpts()});
  if (hs) {
    if (realMap) realMap.remove();
    realMap = L.map('realMap').setView(hs.center, 12);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 19, attribution: '© OpenStreetMap · crashes: DfT STATS19'}).addTo(realMap);
    L.heatLayer(hs.points, {radius: 10, blur: 14, max: 4, minOpacity: .25}).addTo(realMap);
    hs.clusters.forEach((c, i) => L.circle([c.lat, c.lon], {radius: 150, color: '#dc2626', weight: 2, fillOpacity: .2})
      .bindTooltip(`<b>Real black spot #${i + 1}</b><br>${c.n} serious+fatal crashes (${c.fatal} fatal)<br>peak ${c.peak_hour}:00 · ${c.dark_pct}% in dark`).addTo(realMap));
    document.querySelectorAll('#anaReal tr[data-ll]').forEach(tr => tr.onclick = () => realMap.flyTo(tr.dataset.ll.split(',').map(Number), 16));
    setTimeout(() => { realMap.invalidateSize(); if (hs.clusters.length) realMap.fitBounds(L.latLngBounds(hs.clusters.map(c => [c.lat, c.lon])).pad(.15)); }, 200);
  }
}

// ------------------------------------------------------------------ model lab
async function loadLab() {
  const m = await API('/api/model'), r = m.road, f = r.final_test, b = m.behavior, sv = m.severity;
  const cols = ['val_pr_auc', 'test_roc_auc', 'test_pr_auc', 'test_recall', 'test_precision', 'test_f1', 'train_seconds'];
  const lr = r.comparison.find(x => x.model.startsWith('Logistic'));
  $('lab').innerHTML = `
  <div class="card"><h3>🏆 Selected road-risk model: ${r.best} <span class="r chip">trained ${m.generated} · sklearn ${m.sklearn_version}</span></h3>
   <div class="kpis k6"><div class="kpi"><b>${f.roc_auc.toFixed(3)}</b><span>ROC-AUC</span></div><div class="kpi"><b>${f.pr_auc.toFixed(3)}</b><span>PR-AUC</span></div>
    <div class="kpi"><b>${pct(f.recall)}</b><span>recall @ alert thr.</span></div><div class="kpi"><b>${pct(f.precision)}</b><span>precision</span></div>
    <div class="kpi"><b>${r.lift.toFixed(1)}×</b><span>lift vs random</span></div><div class="kpi"><b>${f.brier.toFixed(3)}</b><span>Brier (calibration)</span></div></div>
   <div class="note">Temporal split - ${m.data.split}. Model picked on 2023 PR-AUC, isotonic-calibrated on 2023, reported once on 2024.
    Alert threshold ${r.alert_threshold} chosen for ≥85% recall (missing a dangerous stretch is worse than a false alarm). Base accident rate ${pct(r.base_rate)}.
    PR-AUC vs Logistic Regression baseline: ${lr.test_pr_auc.toFixed(3)} → ${f.pr_auc.toFixed(3)}.</div></div>
  <div class="card"><h3>Model comparison (road risk)</h3><table><tr><th>Model</th>${cols.map(c => `<th>${c.replace('test_', '2024 ').replace('val_', '2023 ').replace('_', ' ')}</th>`).join('')}</tr>
   ${r.comparison.map(x => `<tr class="${x.model === r.best ? 'best' : ''}"><td>${x.model === r.best ? '🏆 ' : ''}${x.model}</td>${cols.map(c => `<td>${typeof x[c] === 'number' ? (c === 'train_seconds' ? x[c] + 's' : x[c].toFixed(3)) : x[c]}</td>`).join('')}</tr>`).join('')}</table></div>
  <div class="grid2"><div class="card"><h3>ROC & Precision-Recall (2024)</h3><img class="rep" src="/static/reports/roc_pr.png?${m.generated}"></div>
   <div class="card"><h3>Permutation importance</h3><img class="rep" src="/static/reports/importance.png?${m.generated}"></div>
   <div class="card"><h3>Calibration</h3><img class="rep" src="/static/reports/calibration.png?${m.generated}"></div>
   <div class="card"><h3>Confusion matrix @ alert threshold</h3><img class="rep" src="/static/reports/cm_road.png?${m.generated}"></div></div>
  <div class="grid2"><div class="card"><h3>Driver-behaviour model: ${b.best}</h3>
    <table><tr><th>Model</th><th>5-fold macro-F1</th><th>± sd</th></tr>${b.comparison.map(x => `<tr class="${x.model === b.best ? 'best' : ''}"><td>${x.model}</td><td>${x.cv_f1_macro.toFixed(3)}</td><td>${x.cv_std.toFixed(3)}</td></tr>`).join('')}</table>
    <p class="small">Test accuracy <b>${pct(b.test_accuracy)}</b> · macro-F1 <b>${b.macro_f1.toFixed(3)}</b> · drowsy recall <b>${pct(b.per_class.drowsy.recall)}</b> · aggressive recall <b>${pct(b.per_class.aggressive.recall)}</b>. Plus an Isolation Forest (trained on normal driving only) flags unseen erratic patterns.</p>
    <img class="rep" src="/static/reports/cm_behavior.png?${m.generated}"></div>
   <div class="card"><h3>Severity model: minor / serious / fatal ${m.severity_source === 'real' ? '<span class="r chip g">now trained on REAL UK data - see Analytics → Real</span>' : ''}</h3><p class="small">Synthetic version: ${sv.model} · macro-F1 <b>${sv.macro_f1.toFixed(3)}</b> · fatal recall <b>${pct(sv.per_class.fatal.recall)}</b>.
    Severity is noisy (it depends on vehicle, helmet, response time we don't observe) - we use it to <b>weight</b> risk into expected harm, not as a hard label.</p>
    <img class="rep" src="/static/reports/cm_severity.png?${m.generated}"></div></div>
  <div class="card"><h3>How the AI pipeline fits together</h3><div class="small">
   <b>1. Data</b> ${m.data.segments} road segments · ${m.data.samples.toLocaleString()} segment-time samples · ${m.data.accidents.toLocaleString()} crashes (synthetic, labelled).<br>
   <b>2. Features</b> 13 road-engineering + 9 context features (cyclic hour, night, peak, weekend, monsoon, rain/heavy rain/fog).<br>
   <b>3. Models</b> road risk (${r.best}, calibrated) · severity (HistGB) · driver behaviour (${b.best}) · anomaly (Isolation Forest) · hotspots (DBSCAN + K-Means).<br>
   <b>4. Decisions</b> physics-based look-ahead & advisory speed · risk + behaviour fusion into 4 alert levels · risk-weighted Dijkstra safest route · knapsack budget optimiser.<br>
   <b>5. Explainability</b> exact Shapley values (4,096 coalitions) per stretch + permutation importance globally.</div></div>`;
  $('lab').insertAdjacentHTML('afterbegin', PG_HTML()); pgInit();
}

// ------------------------------------------------------------------ "Any place" mode: OpenStreetMap search + OSRM real roads
S.rmode = 'demo'; S.A = null; S.B = null; let pinLayer;
$('rmode').onclick = e => {const b = e.target.closest('button'); if (!b) return; S.rmode = b.dataset.m;
  [...$('rmode').children].forEach(x => x.classList.toggle('on', x === b));
  $('demoPick').classList.toggle('hide', S.rmode !== 'demo'); $('osmPick').classList.toggle('hide', S.rmode !== 'osm');
  if (S.rmode === 'osm') {map.removeLayer(roadLayer); pinLayer && pinLayer.addTo(map)} else {roadLayer.addTo(map); pinLayer && map.removeLayer(pinLayer)}
  resetDrive(); planRoute()};
function pins() {
  pinLayer = pinLayer || L.layerGroup().addTo(map); pinLayer.clearLayers();
  [[S.A, 'A', '🟢'], [S.B, 'B', '🏁']].forEach(([p, k, ic]) => p && L.marker([p.lat, p.lon], {icon: L.divIcon({className: '', html: `<div class="pin${k}">${ic}</div>`, iconSize: [26, 26], iconAnchor: [13, 22]})})
    .bindTooltip(`${k}: ${p.short || p.name}`).addTo(pinLayer));
}
async function resolve(which) {          // typed text -> coordinates (first search result) if no suggestion was picked
  const inp = which === 'A' ? $('qFrom') : $('qTo'), cur = S[which];
  if (cur && cur.text === inp.value) return cur;
  const r = await API('/api/geocode?q=' + encodeURIComponent(inp.value));
  if (!r.results?.length) throw new Error(r.error || `No place found for "${inp.value}"`);
  S[which] = {...r.results[0], text: inp.value}; return S[which];
}
async function planOsm() {
  $('routeNote').textContent = 'Finding real routes on OpenStreetMap…'; $('routes').innerHTML = ''; $('danger').innerHTML = ''; dangerLayer.clearLayers(); S.zones = [];
  try {
    const a = await resolve('A'), b = await resolve('B');
    const r = await fetch(`/api/osm_route?from=${a.lat},${a.lon}&to=${b.lat},${b.lon}&` + q()).then(x => x.json());
    if (r.error) throw new Error(r.error);
    S.routes = r; renderRoutes(); setPath();
    $('routeNote').textContent += ` · ${r.alternatives} real route option${r.alternatives > 1 ? 's' : ''} from OSRM, cut into ~500 m stretches and scored by the AI.`;
  } catch (e) {$('routeNote').textContent = '⚠️ ' + e.message; $('routes').innerHTML = ''; S.path = []}
}
$('planOsm').onclick = () => {resetDrive(); planOsm()};
let gt;
function suggest(inp, box, which) {
  inp.oninput = () => {clearTimeout(gt); S[which] = null; if (inp.value.length < 3) return box.classList.add('hide');
    gt = setTimeout(async () => {const r = await API('/api/geocode?q=' + encodeURIComponent(inp.value));
      if (!r.results?.length) {box.innerHTML = `<div class="mute">${r.error || 'No match'}</div>`; box.classList.remove('hide'); return}
      box.innerHTML = r.results.map((p, i) => `<div data-i="${i}"><b>${p.short}</b><br><span class="mute">${p.name}</span></div>`).join('');
      box.classList.remove('hide');
      box.onclick = e => {const d = e.target.closest('[data-i]'); if (!d) return; const p = r.results[+d.dataset.i];
        inp.value = p.short; S[which] = {...p, text: p.short}; box.classList.add('hide'); pins(); map.panTo([p.lat, p.lon])};
    }, 600)};
  inp.onblur = () => setTimeout(() => box.classList.add('hide'), 250);
}
suggest($('qFrom'), $('sFrom'), 'A'); suggest($('qTo'), $('sTo'), 'B');
function mapClick(e) {
  if (S.rmode !== 'osm') return;
  const which = !S.A || (S.A && S.B) ? 'A' : 'B'; if (which === 'A') S.B = S.B && S.A ? null : S.B;
  const p = {lat: +e.latlng.lat.toFixed(6), lon: +e.latlng.lng.toFixed(6)}; p.short = `Pinned point (${p.lat.toFixed(4)}, ${p.lon.toFixed(4)})`; p.text = p.short;
  S[which] = p; (which === 'A' ? $('qFrom') : $('qTo')).value = p.short; pins();
  if (S.A && S.B) {resetDrive(); planOsm()}
}

// ------------------------------------------------------------------ top bar + tabs
$('hour').oninput = e => {manual(); S.hour = +e.target.value; $('hourv').textContent = `${S.hour}:00`; S.alerted.clear(); refreshDebounced()};
$('wx').onchange = e => {manual(); S.weather = e.target.value; S.alerted.clear(); updatePhysics(); refreshDebounced()};
$('month').onchange = e => {S.month = +e.target.value; refreshDebounced()};
$('weekend').onchange = e => {S.weekend = e.target.checked ? 1 : 0; refreshDebounced()};
$('lang').onclick = e => {const b = e.target.closest('button'); if (!b) return; S.lang = b.dataset.l; [...$('lang').children].forEach(x => x.classList.toggle('on', x === b))};
// ------------------------------------------------------------------ live weather (Open-Meteo, no key) + rain radar (RainViewer)
const WX_ICON = c => c === 0 || c === 1 ? '☀️' : c <= 3 ? '⛅' : c <= 48 ? '🌫️' : c <= 67 || (c >= 80 && c <= 82) ? '🌧️' : c >= 95 ? '⛈️' : '🌥️';
S.live = false;
async function loadWeather(apply) {
  let r; try {r = await API(`/api/weather?lat=${cfg.center[0]}&lon=${cfg.center[1]}`)} catch (e) {r = {error: 'offline'}}
  S.wx = r;
  if (r.error) {$('liveTxt').textContent = 'offline'; $('wxBig').textContent = '--';
    $('wxDesc').textContent = 'Live weather unavailable (no internet?). Use the Weather dropdown.'; $('useLive').disabled = true; return}
  $('useLive').disabled = false;
  $('wxBig').textContent = `${WX_ICON(r.code)} ${Math.round(r.temp_c)}°C`;
  $('wxDesc').innerHTML = `${r.description} → model input: <b>${cfg.weathers[r.weather]}</b>`;
  $('wxMeta').textContent = `Rain ${r.precip_mm} mm/h · humidity ${r.humidity}% · wind ${Math.round(r.wind_kmh)} km/h` +
    (r.visibility_km != null ? ` · visibility ${r.visibility_km} km` : '') + ` · updated ${r.time?.slice(11) || ''}`;
  $('liveTxt').textContent = `${Math.round(r.temp_c)}°C ${cfg.weathers[r.weather]}${S.live ? ' ✓' : ''}`;
  if (apply) applyLive();
}
function applyLive() {
  if (!S.wx || S.wx.error) return;
  const now = new Date(); S.live = true;
  S.hour = now.getHours(); S.weather = S.wx.weather; S.month = now.getMonth() + 1; S.weekend = [0, 6].includes(now.getDay()) ? 1 : 0;
  $('hour').value = S.hour; $('hourv').textContent = `${S.hour}:00`; $('wx').value = S.weather; $('month').value = S.month; $('weekend').checked = !!S.weekend;
  $('live').classList.remove('ghost'); $('liveTxt').textContent = `${Math.round(S.wx.temp_c)}°C ${cfg.weathers[S.weather]} ✓`;
  S.alerted.clear(); updatePhysics(); refreshDebounced();
}
function manual() {if (S.live) {S.live = false; $('live').classList.add('ghost'); if (S.wx && !S.wx.error) $('liveTxt').textContent = `${Math.round(S.wx.temp_c)}°C ${cfg.weathers[S.wx.weather]}`}}
$('live').onclick = () => S.live ? manual() : loadWeather(true);
$('useLive').onclick = () => loadWeather(true);
async function loadRadar() {
  try {
    const d = await fetch('https://api.rainviewer.com/public/weather-maps.json').then(r => r.json());
    const last = d.radar.past[d.radar.past.length - 1];
    const radar = L.tileLayer(`${d.host}${last.path}/256/{z}/{x}/{y}/2/1_1.png`, {opacity: .65, maxNativeZoom: 10, maxZoom: 19, attribution: 'Radar © RainViewer'});
    S.layerCtl.addOverlay(radar, `🌧️ Live rain radar (${new Date(last.time * 1000).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'})})`);
  } catch (e) {console.log('radar unavailable', e)}
}
let rt; function refreshDebounced() {clearTimeout(rt); rt = setTimeout(async () => {await refresh(); if (!S.running && S.routes) {const pk = S.pick; await planRoute(); S.pick = pk}}, 150)}
document.querySelector('.tabs').onclick = e => {const b = e.target.closest('button'); if (!b) return; S.tab = b.dataset.t;
  document.querySelectorAll('.tabs button').forEach(x => x.classList.toggle('on', x === b));
  ['driver', 'auth', 'ana', 'lab'].forEach(t => $(t).classList.toggle('hide', t !== S.tab));
  $('aside').classList.toggle('wide', S.tab === 'ana' || S.tab === 'lab'); setTimeout(() => map.invalidateSize(), 300);
  if (S.tab === 'auth') loadAuth(); if (S.tab === 'ana') loadAna(); if (S.tab === 'lab') loadLab()};
init();

// ------------------------------------------------------------------ 24 h risk forecast + time-lapse on the map
const FC_BAND = {h: 'high', m: 'medium', l: 'low'}, sleep = ms => new Promise(r => setTimeout(r, ms));
async function loadForecast() {
  const f = await API('/api/forecast?weather=' + S.weather); S.fc = f;
  const hs = f.hours;
  mk('cFc', {type: 'bar', data: {labels: hs.map(h => h.label.slice(4, 6)), datasets: [
      {label: 'HIGH stretches', data: hs.map(h => h.high), backgroundColor: '#ef4444', stack: 'r', yAxisID: 'y'},
      {label: 'medium', data: hs.map(h => h.medium), backgroundColor: '#f59e0b', stack: 'r', yAxisID: 'y'},
      {label: 'rain mm/h', type: 'line', data: hs.map(h => h.precip_mm), borderColor: '#60a5fa', backgroundColor: '#60a5fa', pointRadius: 0, tension: .3, yAxisID: 'y1'}]},
    options: {responsive: true, animation: false, plugins: {legend: {labels: {boxWidth: 10, font: {size: 10}}}},
      scales: {x: {stacked: true, grid: {display: false}, ticks: {font: {size: 9}}}, y: {stacked: true, beginAtZero: true, title: {display: true, text: 'stretches', color: '#8ea0bb'}},
        y1: {position: 'right', beginAtZero: true, grid: {display: false}, display: f.live, title: {display: true, text: 'rain', color: '#8ea0bb'}}}}});
  const pk = f.peak, sf = f.safest;
  $('fcPeak').innerHTML = `⚠️ Most dangerous hour: <b>${pk.label}</b> (${pk.desc}) · <b style="color:#fca5a5">${pk.high} HIGH</b> + ${pk.medium} medium stretches<br>✅ Safest hour to travel: <b>${sf.label}</b> · ${sf.high} HIGH stretches`;
  $('fcSrc').textContent = `${f.source}. ${f.note}`;
}
function showFcHour(k) {
  const h = S.fc.hours[k];
  S.fc.segment_ids.forEach((id, j) => S.roadLines[id]?.setStyle({color: COL[FC_BAND[h.bands[j]]]}));
  $('fcBadge').innerHTML = `<div class="small mute">🔮 AI risk forecast${S.fc.live ? ' · real weather forecast' : ' · weather: your selection'}</div>
    <b>${h.label}</b> · ${h.desc}${h.precip_mm ? ` ${h.precip_mm} mm/h` : ''}${h.temp_c != null ? ` · ${Math.round(h.temp_c)}°C` : ''}
    <div><span style="color:#fca5a5;font-weight:700">${h.high} HIGH</span> · <span style="color:#fcd34d">${h.medium} medium</span> · ${48 - h.high - h.medium} low · avg risk index ${h.avg_index}</div>
    <div class="bar"><i style="width:${(k + 1) / S.fc.hours.length * 100}%"></i></div>`;
  const ch = S.charts.cFc; ch.data.datasets[0].backgroundColor = S.fc.hours.map((_, i) => i === k ? '#fff' : '#ef4444'); ch.update('none');
}
async function stopFc() {S.fcPlaying = false; $('fcPlay').textContent = '▶ Play on map'; $('fcBadge').classList.add('hide');
  if (S.charts.cFc) {S.charts.cFc.data.datasets[0].backgroundColor = '#ef4444'; S.charts.cFc.update('none')} await refresh()}
$('fcPlay').onclick = async () => {
  if (S.fcPlaying) return stopFc();
  if (S.rmode === 'osm') {$('fcPeak').innerHTML = 'ℹ️ The time-lapse colours the Demo network - switch the Route planner to 🧪 Demo network.'; return}
  S.fcPlaying = true; $('fcPlay').textContent = '⏹ Stop'; $('fcBadge').classList.remove('hide'); $('fcBadge').innerHTML = 'Loading forecast…';
  await loadForecast(); map.fitBounds(L.featureGroup(Object.values(S.roadLines)).getBounds().pad(.1));
  for (let k = 0; k < S.fc.hours.length && S.fcPlaying; k++) {showFcHour(k); await sleep(750)}
  if (S.fcPlaying) {await sleep(1500); stopFc()}
};

// ------------------------------------------------------------------ live driving HUD (map overlay)
function renderHud(v, cur) {
  const el = $('hud'); if (S.tab !== 'driver') return el.classList.add('hide'); el.classList.remove('hide');
  const adv = lastAdv, over = adv && v > adv + 5, seg = cur && S.segById[cur.id];
  const z = S.zones.find(z => z.end > S.pos && !(S.pos >= z.start && S.pos < z.end) && z.start > S.pos);
  const inZone = S.zones.find(z => S.pos >= z.start && S.pos < z.end);
  const st = S.beh.drowsy >= cfg.beh_alert ? 'drowsy' : S.beh.aggressive >= cfg.beh_alert ? 'aggressive' : 'normal';
  const stC = {normal: '#22c55e', drowsy: '#a855f7', aggressive: '#ef4444'}[st], stI = {normal: '😊', drowsy: '😴', aggressive: '😠'}[st];
  let dz;
  if (inZone) dz = `<div class="hz red">⚠${inZone.n} IN DANGER ZONE · ${Math.round(inZone.end - S.pos)} m left</div>`;
  else if (z) {const d = z.start - S.pos, look = lookahead(v);
    dz = `<div class="hz ${d <= look ? 'red' : ''}">Next danger point ⚠${z.n} in <b>${d >= 1000 ? (d / 1000).toFixed(1) + ' km' : Math.round(d) + ' m'}</b></div>
      <div class="hbar"><i style="width:${Math.max(3, Math.min(100, 100 - d / 30))}%"></i><span style="left:${Math.max(0, 100 - look / 30)}%" title="alert look-ahead"></span></div>`}
  else dz = `<div class="hz ok">✓ No danger points ahead</div>`;
  el.innerHTML = `<div class="hrow"><div class="spd ${over ? 'over' : ''}"><b>${v}</b><span>km/h</span></div>
     <div class="adv"><span>advised</span><b>${adv ?? '-'}</b></div>
     <div class="st" style="border-color:${stC}"><span>${stI}</span><small>${st}</small></div></div>
    ${dz}
    <div class="hmeta">${seg ? `On ${seg.name.length > 34 ? seg.name.slice(0, 33) + '…' : seg.name} · risk <b style="color:${COL[seg.band]}">${seg.index}</b>` : ''}</div>`;
}

// ------------------------------------------------------------------ trip safety scorecard
function newTrip() {return {t0: Date.now(), ticks: 0, over: 0, impaired: 0, high: 0, alerts: 0, critical: 0, warnings: 0, beh: [], vmax: 0, vsum: 0}}
function trackTrip(v, cur) {
  const t = S.trip; if (!t) return;
  t.ticks++; t.vsum += v; t.vmax = Math.max(t.vmax, v);
  if (lastAdv && v > lastAdv + 5) t.over++;
  if (impaired()) t.impaired++;
  if (cur && cur.band === 'high') t.high++;
}
function endTrip() {
  const t = S.trip; if (!t || !t.ticks) return; S.trip = null;
  const f = k => t[k] / t.ticks, overF = f('over'), impF = f('impaired'), highF = f('high');
  const score = Math.max(0, Math.round(100 - 60 * overF - 60 * impF - 5 * t.critical));
  const grade = score >= 85 ? ['Excellent', '#22c55e'] : score >= 70 ? ['Good', '#84cc16'] : score >= 50 ? ['Needs care', '#f59e0b'] : ['Risky trip', '#ef4444'];
  const r = S.routes[S.pick], tips = [];
  if (overF > .1) tips.push(`You were above the advised speed ${Math.round(overF * 100)}% of the time - slow down near danger points.`);
  if (impF > .1) tips.push('Drowsiness / aggressive signs were detected - take a break every 2 hours.');
  if (S.pick === 'fastest' && !S.routes.same && r.high_stretches > S.routes.safest.high_stretches) tips.push(`The Safest route had ${r.high_stretches - S.routes.safest.high_stretches} fewer high-risk stretches.`);
  if (!tips.length) tips.push('Great drive - speed matched the advice and no impairment was detected.');
  $('tripBody').innerHTML = `<div class="row"><h2 style="margin:0;font-size:17px;flex:1">🏁 Trip safety scorecard</h2><button class="ghost sm" id="tripX">✕</button></div>
   <div class="trip">
    <div class="ring" style="--p:${score};--c:${grade[1]}"><div><b>${score}</b><span>/100</span></div></div>
    <div><div style="font-size:18px;font-weight:700;color:${grade[1]}">${grade[0]}</div>
     <div class="small mute">${r.km} km · ${S.pick} route · ${S.hour}:00 ${cfg.weathers[S.weather]}</div>
     <div class="small mute" style="margin-top:6px">Score = 100 − 60 × (share of time above advised speed) − 60 × (share of time drowsy/aggressive) − 5 × (critical alerts). A simple, transparent rule - not an ML model.</div></div></div>
   <div class="kpis" style="margin-top:12px">
    <div class="kpi"><b>${Math.round(overF * 100)}%</b><span>time over advised speed</span></div>
    <div class="kpi"><b>${Math.round(highF * 100)}%</b><span>time on HIGH-risk stretches</span></div>
    <div class="kpi"><b>${t.alerts}</b><span>danger-point alerts${t.critical ? ` (${t.critical} critical)` : ''}</span></div>
    <div class="kpi"><b>${Math.round(impF * 100)}%</b><span>time drowsy / aggressive</span></div></div>
   <div class="card"><h3>Driver state through the trip <span class="r mute small">behaviour AI · simulated sensors</span></h3><canvas id="cTrip" height="110"></canvas></div>
   <div class="card"><h3>💡 Tips</h3>${tips.map(x => `<div class="small" style="margin:3px 0">• ${x}</div>`).join('')}</div>
   <div class="row"><button id="tripAgain">↺ Drive again</button><button class="ghost" id="tripClose">Close</button></div>`;
  $('trip').classList.remove('hide');
  const b = t.beh.length ? t.beh : [{km: 0, drowsy: 0, aggressive: 0}];
  mk('cTrip', {type: 'line', data: {labels: b.map(x => x.km + ' km'), datasets: [
      {label: 'drowsy %', data: b.map(x => x.drowsy), borderColor: '#a855f7', backgroundColor: 'rgba(168,85,247,.15)', fill: true, tension: .3, pointRadius: 0},
      {label: 'aggressive %', data: b.map(x => x.aggressive), borderColor: '#ef4444', tension: .3, pointRadius: 0}]},
    options: chartOpts({y: {max: 100}})});
  const close = () => $('trip').classList.add('hide');
  $('tripX').onclick = close; $('tripClose').onclick = close;
  $('tripAgain').onclick = () => {close(); resetDrive(); $('go').click()};
}
$('trip').onclick = e => {if (e.target.id === 'trip') $('trip').classList.add('hide')};

// ------------------------------------------------------------------ AI dashcam: pseudo-3D view of the next 600 m
// Drawn from the real route geometry (bends come from the path), coloured by the MODEL's band for each stretch;
// danger points appear as red gantry signs. A visualisation of the model output, not a camera feed.
const CAM = {pos: 0, t: 0, drops: Array.from({length: 70}, () => [Math.random(), Math.random(), .5 + Math.random()]),
  stars: Array.from({length: 40}, () => [Math.random(), Math.random() * .9])};
function camShown() {return $('camOn').checked && S.tab === 'driver' && !$('hud').classList.contains('hide') && S.path.length > 1}
function camFrame(ts) {
  requestAnimationFrame(camFrame);
  const box = $('camBox');
  if (!camShown()) {box.classList.add('hide'); return}
  box.classList.remove('hide'); box.style.bottom = (22 + $('hud').offsetHeight + 10) + 'px';
  const cv = $('cam'), dpr = window.devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight;
  if (cv.width !== W * dpr) {cv.width = W * dpr; cv.height = H * dpr}
  const g = cv.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0);
  CAM.pos += (S.pos - CAM.pos) * .2; if (Math.abs(S.pos - CAM.pos) > 300) CAM.pos = S.pos;   // smooth between 250 ms ticks
  const total = S.cum[S.cum.length - 1], night = S.hour >= 19 || S.hour < 6, hz = H * .42;
  // sky + ground
  const sky = g.createLinearGradient(0, 0, 0, hz);
  if (night) {sky.addColorStop(0, '#020617'); sky.addColorStop(1, '#1e293b')} else {sky.addColorStop(0, S.weather === 'clear' ? '#38bdf8' : '#64748b'); sky.addColorStop(1, '#cbd5e1')}
  g.fillStyle = sky; g.fillRect(0, 0, W, hz);
  if (night) {g.fillStyle = '#e2e8f0'; CAM.stars.forEach(([x, y]) => g.fillRect(x * W, y * hz * .8, 1.2, 1.2))}
  g.fillStyle = night ? '#0b1a10' : '#3f6212'; g.fillRect(0, hz, W, H - hz);
  // camera frame: heading from the car to 15 m ahead
  const p0 = at(CAM.pos), p1 = at(Math.min(total, CAM.pos + 15));
  const th = bearing(p0, p1 === p0 ? at(Math.min(total, CAM.pos + 40)) : p1) * Math.PI / 180, cs = Math.cos(th), sn = Math.sin(th);
  const kx = 111320 * Math.cos(p0[0] * Math.PI / 180), ky = 110540, f = W * .9, camH = 4.5;
  const loc = p => {const dx = (p[1] - p0[1]) * kx, dy = (p[0] - p0[0]) * ky; return [dx * cs - dy * sn, dx * sn + dy * cs]};   // [lateral, forward]
  const proj = (x, z) => [W / 2 + x * f / z, hz + camH * f / z];
  const bandAt = d => (S.routeSegs.find(s => d >= s.start && d < s.end) || {}).band;
  const samples = [];
  for (let d = 0, step = 3; d <= 600 && CAM.pos + d <= total; d += step, step = Math.min(14, step * 1.06)) {
    const [x, z] = loc(at(CAM.pos + d)); samples.push({d, x, z, band: bandAt(CAM.pos + d)})}
  const hw = 4.2;   // half road width (m)
  for (let i = samples.length - 2; i >= 0; i--) {
    const a = samples[i], b = samples[i + 1]; if (a.z < 1.5 || b.z < 1.5) continue;
    let tx = b.x - a.x, tz = b.z - a.z; const n = Math.hypot(tx, tz) || 1; tx /= n; tz /= n;
    const [la, ra, lb, rb] = [proj(a.x - tz * hw, a.z + tx * hw), proj(a.x + tz * hw, a.z - tx * hw), proj(b.x - tz * hw, b.z + tx * hw), proj(b.x + tz * hw, b.z - tx * hw)];
    const zone = S.zones.find(zz => CAM.pos + a.d >= zz.start && CAM.pos + a.d < zz.end);
    const fog = S.weather === 'fog' ? Math.min(1, a.z / 160) : night ? Math.min(.85, a.z / 500) : Math.min(.5, a.z / 900);
    g.globalAlpha = 1; g.fillStyle = zone ? '#7f1d1d' : '#334155';
    g.beginPath(); g.moveTo(...la); g.lineTo(...ra); g.lineTo(...rb); g.lineTo(...lb); g.closePath(); g.fill();
    // risk-coloured edge lines (the model's band for this stretch)
    g.strokeStyle = COL[a.band] || '#94a3b8'; g.lineWidth = Math.max(1, 3 * f / a.z / 40);
    g.beginPath(); g.moveTo(...la); g.lineTo(...lb); g.moveTo(...ra); g.lineTo(...rb); g.stroke();
    if (Math.floor((CAM.pos + a.d) / 6) % 2 === 0) {const [ca, cb] = [proj(a.x, a.z), proj(b.x, b.z)];
      g.strokeStyle = '#f8fafc'; g.lineWidth = Math.max(.6, 1.2 * f / a.z / 40); g.beginPath(); g.moveTo(...ca); g.lineTo(...cb); g.stroke()}
    if (fog > .02) {g.globalAlpha = fog; g.fillStyle = night ? '#020617' : '#e2e8f0';
      g.beginPath(); g.moveTo(...la); g.lineTo(...ra); g.lineTo(...rb); g.lineTo(...lb); g.closePath(); g.fill()}
  }
  g.globalAlpha = 1;
  // danger-point gantry signs (the only places the voice speaks)
  S.zones.filter(zz => zz.start > CAM.pos + 4 && zz.start < CAM.pos + 600).reverse().forEach(zz => {
    const [x, z] = loc(at(zz.start)); if (z < 4) return;
    const s = f / z, [bx, by] = proj(x, z), w = Math.max(18, 9 * s), hgt = Math.max(9, 3.2 * s), top = by - 6.5 * s;
    g.fillStyle = '#94a3b8'; g.fillRect(bx - w / 2 - 1, top, 1.5, by - top); g.fillRect(bx + w / 2, top, 1.5, by - top);
    g.fillStyle = '#dc2626'; g.fillRect(bx - w / 2, top - hgt, w, hgt);
    g.fillStyle = '#fff'; g.font = `700 ${Math.max(7, Math.min(16, hgt * .62))}px Segoe UI, sans-serif`; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.fillText(`⚠${zz.n} ${Math.round(zz.start - CAM.pos)} m`, bx, top - hgt / 2)});
  // weather
  if (S.weather === 'rain' || S.weather === 'heavy_rain') {
    const n = S.weather === 'rain' ? 35 : 70; g.strokeStyle = 'rgba(203,213,225,.55)'; g.lineWidth = 1;
    g.beginPath(); CAM.drops.slice(0, n).forEach(dp => {dp[1] = (dp[1] + .035 * dp[2] * (S.running ? 1.6 : .8)) % 1;
      const x = dp[0] * W, y = dp[1] * H; g.moveTo(x, y); g.lineTo(x - 3, y + 9 * dp[2])}); g.stroke()}
  // bonnet + inside-zone warning
  g.fillStyle = '#1e3a8a'; g.beginPath(); g.moveTo(W * .18, H); g.quadraticCurveTo(W / 2, H * .86, W * .82, H); g.fill();
  const inZone = S.zones.find(zz => S.pos >= zz.start && S.pos < zz.end);
  if (inZone && Math.floor(ts / 400) % 2) {g.strokeStyle = '#ef4444'; g.lineWidth = 6; g.strokeRect(3, 3, W - 6, H - 6)}
}
$('camX').onclick = () => {$('camOn').checked = false};
requestAnimationFrame(camFrame);


// ------------------------------------------------------------------ AI Playground (Model Lab): design a road, watch the model think
const PG_SL = [['curvature', 'Sharp curve', '🌀'], ['junction_density', 'Busy junctions', '🔀'], ['pothole_index', 'Potholes / bad surface', '🕳️'],
  ['traffic_volume', 'Traffic volume', '🚚'], ['ped_density', 'Pedestrians', '🚶'], ['hist_density', 'Crash history', '📜']];
const PG_TG = [['poor_light', 'Poor street lighting', '💡'], ['no_median', 'No median divider', '🚧'], ['school_zone', 'School zone', '🏫']];
const PG_PRESETS = {
  gate: ['🎓 College gate at night', {road_class: 'arterial', curvature: .75, junction_density: .8, pothole_index: .6, traffic_volume: .6, ped_density: .85, hist_density: .7, poor_light: 1, no_median: 1, school_zone: 1}],
  expr: ['🛣️ Good expressway', {road_class: 'highway', curvature: .1, junction_density: .15, pothole_index: .05, traffic_volume: .5, ped_density: 0, hist_density: .05, poor_light: 0, no_median: 0, school_zone: 0}],
  vill: ['🌾 Village road', {road_class: 'local', curvature: .5, junction_density: .3, pothole_index: .8, traffic_volume: .15, ped_density: .4, hist_density: .3, poor_light: 1, no_median: 1, school_zone: 0}]};
S.pg = {...PG_PRESETS.gate[1]}; S.pgSeq = 0;
function PG_HTML() {
  return `<div class="card pg" id="pgCard"><h3>🧪 AI Playground: build a road, watch the model think <span class="r chip">same model · exact Shapley · live</span></h3>
   <div class="row" id="pgPre">${Object.entries(PG_PRESETS).map(([k, [n]]) => `<button class="sm ghost" data-p="${k}">${n}</button>`).join('')}
    <button class="sm" data-p="fix" title="Street lights on, median added, surface repaired (crash history stays)">🔧 Fix it: lights + median + resurface</button></div>
   <div class="pgwrap"><div class="pgctl">
     <div class="row"><span class="mute small">Road class</span><span class="seg" id="pgRc">${['highway', 'arterial', 'local'].map(c => `<button data-c="${c}">${c}</button>`).join('')}</span></div>
     ${PG_SL.map(([k, n, ic]) => `<label class="pgs"><span>${ic} ${n}</span><input type="range" min="0" max="1" step=".01" data-k="${k}"><b data-v="${k}"></b></label>`).join('')}
     <div class="pgt">${PG_TG.map(([k, n, ic]) => `<label><input type="checkbox" data-t="${k}"> ${ic} ${n}</label>`).join('')}</div>
     <div class="small mute" id="pgCond"></div></div>
    <div class="pgout"><div class="pgtop"><div class="ring" id="pgRing"><div><b id="pgIdx">-</b><span>risk index</span></div></div>
      <div class="grow"><div id="pgBand"></div><div class="small" id="pgProb"></div><div class="small" id="pgVoice" style="margin-top:4px"></div></div>
      <div class="pgsign"><span>advised</span><b id="pgAdv">-</b><small id="pgLim"></small></div></div>
     <canvas id="cPgShap" height="190"></canvas><canvas id="cPg24" height="90" style="margin-top:6px"></canvas></div></div>
   <div class="note">Your road is scored by the same calibrated road-risk model as the map, for the conditions in the top bar. Bars are exact Shapley values
    (in % points of probability) against a typical road at a typical time: red pushes risk up, green pulls it down. Advised speed is physics (sight distance vs stopping distance).</div></div>`;
}
function pgSync() {
  document.querySelectorAll('#pgCard input[data-k]').forEach(i => {i.value = S.pg[i.dataset.k]; document.querySelector(`#pgCard [data-v="${i.dataset.k}"]`).textContent = Math.round(S.pg[i.dataset.k] * 100) + '%'});
  document.querySelectorAll('#pgCard input[data-t]').forEach(i => i.checked = !!S.pg[i.dataset.t]);
  [...$('pgRc').children].forEach(b => b.classList.toggle('on', b.dataset.c === S.pg.road_class));
}
let pgTimer;
function pgInit() {
  pgSync();
  $('pgCard').addEventListener('input', e => {const k = e.target.dataset.k; if (!k) return; S.pg[k] = +e.target.value;
    document.querySelector(`#pgCard [data-v="${k}"]`).textContent = Math.round(S.pg[k] * 100) + '%'; clearTimeout(pgTimer); pgTimer = setTimeout(pgRun, 90)});
  $('pgCard').addEventListener('change', e => {const t = e.target.dataset.t; if (!t) return; S.pg[t] = e.target.checked ? 1 : 0; pgRun()});
  $('pgRc').onclick = e => {const b = e.target.closest('button'); if (!b) return; S.pg.road_class = b.dataset.c; pgSync(); pgRun()};
  $('pgPre').onclick = e => {const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.p === 'fix') Object.assign(S.pg, {poor_light: 0, no_median: 0, pothole_index: +(S.pg.pothole_index * .3).toFixed(2)});
    else S.pg = {...PG_PRESETS[b.dataset.p][1]};
    pgSync(); pgRun()};
  pgRun();
}
async function pgRun() {
  const seq = ++S.pgSeq;
  const d = await post('/api/whatif', {...S.pg, hour: S.hour, weather: S.weather, weekend: S.weekend, month: S.month});
  if (seq !== S.pgSeq || !$('pgCard')) return;
  const c = COL[d.band];
  $('pgRing').style.cssText = `--p:${d.index};--c:${c}`; $('pgIdx').textContent = Math.round(d.index); $('pgIdx').style.color = c;
  $('pgBand').innerHTML = `<span class="pill ${d.band}" style="font-size:14px">${d.band.toUpperCase()}</span>`;
  $('pgProb').innerHTML = `P(accident) = <b>${pct(d.risk)}</b> · severity if a crash: fatal-severity score ${pct(d.severity.fatal)}`;
  $('pgVoice').innerHTML = d.band === 'high' ? '🔊 <b style="color:#fca5a5">Danger point: the voice alert WOULD speak here</b>'
    : d.band === 'medium' ? '🟠 Caution: screen only, no voice' : '🔇 Silent: low risk';
  $('pgAdv').textContent = d.advisory_speed; $('pgLim').textContent = `limit ${d.speed_limit} · sight ${d.sight_m} m`;
  $('pgCond').textContent = `Conditions (top bar): ${d.conditions}. Change the hour or weather up top and this updates too.`;
  const v = d.shapley.values.filter(x => Math.abs(x.value) > .0005);
  const sh = {type: 'bar', data: {labels: v.map(x => x.factor), datasets: [{data: v.map(x => +(x.value * 100).toFixed(2)),
      backgroundColor: v.map(x => x.value > 0 ? '#ef4444' : '#22c55e'), borderRadius: 4}]},
    options: {indexAxis: 'y', responsive: true, animation: {duration: 250}, plugins: {legend: {display: false},
      title: {display: true, text: `Why? Shapley: typical road ${pct(d.shapley.base)} → this road ${pct(d.shapley.prediction)}`, color: '#cbd5e1'}},
      scales: {x: {title: {display: true, text: '% points of accident probability'}, grid: {color: '#22314d'}}, y: {grid: {display: false}}}}};
  if (S.charts.cPgShap && S.charts.cPgShap.canvas === $('cPgShap')) {const ch = S.charts.cPgShap; ch.data = sh.data; ch.options.plugins.title.text = sh.options.plugins.title.text; ch.update()}
  else mk('cPgShap', sh);
  const pr = {type: 'line', data: {labels: d.profile.map((_, h) => h), datasets: [
      {label: 'this road, 24 h', data: d.profile.map(x => x * 100), borderColor: '#a78bfa', backgroundColor: 'rgba(167,139,250,.15)', fill: true, tension: .3, pointRadius: h => h.dataIndex === S.hour ? 5 : 0},
      {label: 'HIGH band', data: d.profile.map(() => d.thresholds.high * 100), borderColor: '#ef4444', borderDash: [4, 4], pointRadius: 0}]},
    options: {responsive: true, animation: {duration: 250}, plugins: {legend: {labels: {boxWidth: 10}}}, scales: {y: {beginAtZero: true, title: {display: true, text: 'P %'}}, x: {grid: {display: false}}}}};
  if (S.charts.cPg24 && S.charts.cPg24.canvas === $('cPg24')) {const ch = S.charts.cPg24; ch.data = pr.data; ch.update()} else mk('cPg24', pr);
}


// ------------------------------------------------------------------ patrol / ambulance deployment (Authority)
let patrolLayer;
async function deployPatrol() {
  if (!patrolLayer) patrolLayer = L.layerGroup().addTo(map);
  $('pOut').innerHTML = '<span class="mute">Searching every placement…</span>';
  const d = await API(`/api/patrol?k=${$('pK').value}&minutes=${$('pMin').value}&` + q());
  patrolLayer.clearLayers();
  d.covered_ids.forEach(id => {const g = S.segById[id]?.geom; if (g) L.polyline(g, {color: '#38bdf8', weight: 14, opacity: .28, interactive: false}).addTo(patrolLayer)});
  d.units.forEach((u, i) => L.marker([u.lat, u.lon], {zIndexOffset: 900, icon: L.divIcon({className: '', iconSize: [34, 34], iconAnchor: [17, 17],
      html: `<div class="cop"><span>🚓</span><b>${i + 1}</b></div>`})})
    .bindTooltip(`<b>Unit ${i + 1} · ${u.name}</b><br>reaches ${u.covers.length} stretches within ${d.minutes} min<br>adds ${u.new_harm_pct}% of tonight's expected harm`).addTo(patrolLayer));
  map.fitBounds(L.featureGroup(patrolLayer.getLayers()).getBounds().pad(.15));
  $('pClear').classList.remove('hide'); S.patrol = d;
  $('pOut').innerHTML = `<div class="pbar"><div><b style="color:#38bdf8">${d.optimum_pct}%</b><span>harm reachable in ${d.minutes} min (optimal)</span></div>
     <div><b>${d.random_pct}%</b><span>if parked at random</span></div><div><b>${d.high_covered}/${d.high_total}</b><span>HIGH stretches covered</span></div></div>
    ${d.units.map((u, i) => `<div class="fix"><span class="cop sm"><span>🚓</span><b>${i + 1}</b></span><span><b>${u.name}</b> · covers ${u.covers.length} stretches · +${u.new_harm_pct}% harm</span></div>`).join('')}
    <div class="note" style="margin-top:6px">Exact search over all ${d.searched.toLocaleString()} ways to place ${d.k} unit(s) at ${d.candidates} junctions (${d.conditions}).
     The greedy algorithm (1−1/e guarantee) reaches ${d.greedy_vs_optimum}% of this optimum. Change the hour: the best spots move with the risk.
     Travel time assumes driving at the speed limit; harm weights are the app's illustrative severity weights.</div>`;
}
$('pGo').onclick = deployPatrol;
$('pClear').onclick = () => {patrolLayer?.clearLayers(); $('pClear').classList.add('hide')};


// ------------------------------------------------------------------ AI scan: every real road in the visible map area
async function runScan(again) {
  let box = again && S.scan ? S.scan.box : (b => ({s: b.getSouth(), w: b.getWest(), n: b.getNorth(), e: b.getEast()}))(map.getBounds());
  if (hav([box.s, box.w], [box.n, box.e]) > 8000) {           // zoomed out too far: scan the central ~5 x 5 km
    const c = map.getCenter(), dl = 2500 / 110540, dg = 2500 / (111320 * Math.cos(c.lat * Math.PI / 180));
    box = {s: c.lat - dl, n: c.lat + dl, w: c.lng - dg, e: c.lng + dg}}
  const el = $('scanBadge'); el.classList.remove('hide');
  if (!again) el.innerHTML = '🛰️ Fetching every real road in view from OpenStreetMap and scoring it with the AI…<div class="bar"><i class="busy"></i></div>';
  let d;
  try {const r = await fetch(`/api/scan?s=${box.s}&w=${box.w}&n=${box.n}&e=${box.e}&` + q()); d = await r.json(); if (!r.ok) throw new Error(d.error)}
  catch (err) {if (!again) el.innerHTML = `⚠️ ${err.message || 'Scan failed'} <button class="sm ghost" id="scanX">✕</button>`; $('scanX') && ($('scanX').onclick = clearScan); return}
  S.scan = {box}; scanLayer.clearLayers(); map.addLayer(scanLayer);
  L.rectangle([[box.s, box.w], [box.n, box.e]], {color: '#a78bfa', weight: 1.5, dashArray: '6 6', fill: false, interactive: false}).addTo(scanLayer);
  [...d.pieces].reverse().forEach(c => {const w = c.road_type === 'highway' ? 6 : c.road_type === 'arterial' ? 5 : 3;
    L.polyline(c.coords, {color: COL[c.band], weight: w, opacity: c.band === 'low' ? .65 : .95})
      .bindTooltip(`<b>${c.name}</b> · OSM ${c.highway}<br>Risk index <b>${c.index}</b>/100 (${c.band}) · P=${pct(c.risk)}<br>${c.reasons.join(' · ') || 'no strong risk factor'}<br><small>measured: ${c.measured.join(', ')}; rest estimated</small>`, {sticky: true})
      .addTo(scanLayer)});
  const top = d.pieces.filter(c => c.band === 'high').slice(0, 3);
  el.innerHTML = `<div class="row" style="gap:10px"><b style="font-size:20px">${d.pieces.length.toLocaleString()}</b><span>real road stretches scanned · ${d.km} km · ${d.conditions}</span>
     <button class="sm ghost" id="scanX" title="Remove the scan">✕</button></div>
    <div class="row" style="gap:6px;margin-top:4px"><span class="pill high">${d.counts.high} HIGH</span><span class="pill medium">${d.counts.medium} MEDIUM</span><span class="pill low">${d.counts.low} LOW</span></div>
    ${top.length ? `<div class="small" style="margin-top:4px">Riskiest: ${top.map(c => `<a href="#" data-ll="${c.coords[0]}">${c.name} (${c.index})</a>`).join(' · ')}</div>` : ''}
    <div class="small mute" style="margin-top:4px">Data: ${d.data === 'live' ? 'live OpenStreetMap (Overpass)' : d.data} · measured: curvature, junctions, road class${d.lit_measured ? `, lighting on ${d.lit_measured} stretches` : ''}; rest estimated. Change hour/weather: it re-scores.</div>`;
  $('scanX').onclick = clearScan;
  el.querySelectorAll('a[data-ll]').forEach(a => a.onclick = e => {e.preventDefault(); map.flyTo(a.dataset.ll.split(',').map(Number), 17)});
}
function clearScan() {S.scan = null; scanLayer.clearLayers(); $('scanBadge').classList.add('hide')}


// ------------------------------------------------------------------ Ask Road AI: Hinglish voice / text commands (rule-based)
const sleep2 = ms => new Promise(r => setTimeout(r, ms));
function askShow(html, speak) {const el = $('askReply'); el.innerHTML = html + '<button class="askx" id="askX">✕</button>'; el.classList.remove('hide');
  $('askX').onclick = () => el.classList.add('hide'); clearTimeout(S.askT); S.askT = setTimeout(() => el.classList.add('hide'), 16000);
  if (speak) {const lang = S.lang; S.lang = 'en'; say(speak); S.lang = lang}}
function setTab(t) {document.querySelector(`.tabs [data-t="${t}"]`).click()}
const condTxt = () => `${String(S.hour).padStart(2, '0')}:00 ${cfg.weathers[S.weather]}${S.weekend ? ' weekend' : ''}`;
async function askRun(text) {
  if (!text.trim()) return;
  askShow(`🤖 <i>"${esc(text)}"</i><br>Samajh raha hoon…`);
  const a = await post('/api/ask', {text});
  let changed = false;
  if (a.hour !== null) {$('hour').value = a.hour; S.hour = a.hour; $('hourv').textContent = `${a.hour}:00`; changed = true}
  if (a.weather) {$('wx').value = a.weather; S.weather = a.weather; changed = true}
  if (a.weekend !== null) {$('weekend').checked = !!a.weekend; S.weekend = a.weekend; changed = true}
  if (changed) {manual(); S.alerted.clear(); updatePhysics(); await refresh()}
  const heard = `🤖 <i>"${esc(text)}"</i> <span class="mute small">· understood: ${a.understood.join(', ') || 'nothing'}</span><br>`;
  let msg = '', speak = '';
  const nHigh = () => S.segs.filter(s => s.band === 'high').length;
  if (a.action === 'route' || a.action === 'drive') {
    setTab('driver'); if (S.rmode === 'osm') document.querySelector('#rmode [data-m=demo]').click();
    if (a.dst !== null) {$('to').value = a.dst; if (a.src !== null) $('from').value = a.src; else if (+$('from').value === a.dst) $('from').value = cfg.demo_from}
    if (a.dst !== null || a.src !== null || !S.routes || a.action === 'route') {resetDrive(); await planRoute()}
    if (a.mode && S.routes) {S.pick = a.mode; renderRoutes(); setPath(); resetDrive()}
    const R = S.routes, fz = R.fastest.danger_zones.length, sz = R.safest.danger_zones.length, pick = R[S.pick];
    const from = $('from').selectedOptions[0].text, to = $('to').selectedOptions[0].text;
    msg = `<b>${from} → ${to}</b>, ${condTxt()}: fastest route par <b>${fz}</b> danger point${fz === 1 ? '' : 's'}, safest par <b>${sz}</b>. `
      + `${S.pick === 'safest' ? 'Safest' : 'Fastest'} route select kiya (${pick.km} km, ${pick.minutes} min, risk index ${pick.avg_index}).`
      + (pick.danger_zones.length ? ' Voice sirf laal ⚠ points par bolegi.' : ' Is route par koi danger point nahi, voice chup rahegi.');
    speak = `${S.pick} route selected. ${pick.danger_zones.length} danger point${pick.danger_zones.length === 1 ? '' : 's'} on this route.`;
    if (a.action === 'drive') {await sleep2(300); if (!S.running) $('go').click(); msg += ' Drive shuru!'; speak += ' Starting the drive.'}
  } else if (a.action === 'blackspot') {
    setTab('auth'); const d = await API('/api/dashboard?' + q()); const s = d.spots[0];
    msg = `${condTxt()} par sabse khatarnak: <b>${esc(s.name)}</b>, risk index <b>${s.index}</b> (${s.band.toUpperCase()}). Kyun: ${s.reasons.join(', ')}. Sabse sasta asardaar fix: ${s.fixes[0] ? `${esc(s.fixes[0].label)} (${inr(s.fixes[0].cost)})` : '-'}. Explain khol raha hoon.`;
    speak = `The most dangerous stretch right now is ${s.name}, risk index ${Math.round(s.index)}.`; openDetail(s.id);
  } else if (a.action === 'patrol') {
    setTab('auth'); await deployPatrol(); const d = S.patrol;
    msg = `${d.k} patrol units ${d.minutes} min ke andar <b>${d.optimum_pct}%</b> expected harm tak pahunch sakte hain (random jagah: ${d.random_pct}%). Jagah: ${d.units.map(u => u.name).join(', ')}.`;
    speak = `Deploy ${d.k} units at ${d.units.map(u => u.name).join(', ')}.`;
  } else if (a.action === 'scan') {
    msg = 'Map par dikh rahi har asli sadak OpenStreetMap se laake AI se score kar raha hoon…'; speak = 'Scanning every real road in view.'; runScan(false);
  } else if (a.action === 'forecast') {
    setTab('driver'); if (!S.fc) await loadForecast(); const pk = S.fc.peak, sf = S.fc.safest;
    msg = `Agle 24 ghante: sabse khatarnak <b>${pk.label}</b> (${pk.high} HIGH stretches), sabse safe <b>${sf.label}</b>. Map par time-lapse chala raha hoon.`;
    speak = `Most dangerous hour ${pk.label}. Safest hour ${sf.label}.`; if (!S.fcPlaying) $('fcPlay').click();
  } else if (a.action === 'conditions') {
    msg = `Set kiya: <b>${condTxt()}</b>. Network par ab <b>${nHigh()}</b> HIGH-risk stretches hain.`; speak = `${nHigh()} high risk stretches now.`;
  } else {
    msg = 'Samajh nahi aaya. Try karo: <i>"raat 11 baje tez baarish mein Bennett ka safe rasta"</i>, <i>"sabse khatarnak sadak"</i>, <i>"police kahan khadi karein"</i>, <i>"drive shuru karo"</i>, <i>"agle 24 ghante"</i>.';
  }
  askShow(heard + msg + `<div class="mute small" style="margin-top:4px">${a.parser}</div>`, speak);
}
$('askForm').onsubmit = e => {e.preventDefault(); askRun($('askIn').value)};
$('askMic').onclick = () => {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) return askShow('🎙️ Is browser mein speech recognition nahi hai: type karke Ask dabao.');
  const r = new SR(); r.lang = 'en-IN'; r.interimResults = true; $('askMic').classList.add('rec');
  r.onresult = e => {const t = [...e.results].map(x => x[0].transcript).join(' '); $('askIn').value = t; if (e.results[e.results.length - 1].isFinal) askRun(t)};
  r.onerror = e => askShow(`🎙️ Mic error (${e.error}). Mic ke liye internet + permission chahiye; type karke bhi pooch sakte ho.`);
  r.onend = () => $('askMic').classList.remove('rec'); r.start();
};


// ------------------------------------------------------------------ intro screen (shown once per browser session; ?intro=1 forces it)
(function intro() {
  const force = /[?&]intro=1/.test(location.search);
  if (!force && sessionStorage.getItem('introSeen')) return;
  const el = $('intro'); el.classList.remove('hide'); const t0 = Date.now();
  el.querySelectorAll('[data-n]').forEach(b => {const n = +b.dataset.n, t1 = performance.now();
    const step = now => {const k = Math.min(1, (now - t1) / 1600), e = 1 - (1 - k) ** 3; b.textContent = Math.round(n * e).toLocaleString('en-IN'); if (k < 1) requestAnimationFrame(step)};
    requestAnimationFrame(step)});
  const iv = setInterval(() => {const sec = Math.floor((Date.now() - t0) / 1000); $('iDead').textContent = `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}`}, 500);
  $('introGo').onclick = () => {sessionStorage.setItem('introSeen', 1); clearInterval(iv); el.classList.add('out'); setTimeout(() => el.classList.add('hide'), 500); map && map.invalidateSize()};
})();
