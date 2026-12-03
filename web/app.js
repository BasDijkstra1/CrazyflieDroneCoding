// Hoofdscript: websocket, drone-kaarten, besturing en alle live waarden.

import { Drone3D } from './drone3d.js';
import { ask, notify } from './dialog.js';
import { LiveMap } from './livemap.js';
import { Spark, AXIS_COLORS } from './charts.js';
import { initPanels, startReplay, stopReplay, onGamepad } from './panels.js';
import { initScripts, onScriptMessage } from './scripts.js';
import { loadMode } from './mode.js';
import { initDecks, onConfigDecks, onToc, renderDecks, deckChips } from './decks.js';

const $ = id => document.getElementById(id);
const PALETTE = ['#4ea7fc', '#f2994a', '#bb87fc', '#4cb782'];
const STATUS = {
  offline: 'offline', connecting: 'verbinden…', connected: 'verbonden',
  flying: 'vliegt', mission: 'missie', error: 'fout', reconnecting: 'opnieuw verbinden',
  testing: 'motortest',
};
const LIVE = ['connected', 'testing', 'flying', 'mission'];
const RANGE_ROWS = [['front', 'Voor'], ['back', 'Achter'], ['left', 'Links'],
                    ['right', 'Rechts'], ['up', 'Boven'], ['zrange', 'Onder']];
const MOVE_KEYS = 'wasdqerf';
const HISTORY = 150;

let ws = null;
let cfg = null;
let replay = null;   // eerdere vlucht die wordt afgespeeld
let state = null;
let selected = null;
const colors = {};
const cards = {};
const history = {};
const pressed = new Set();

const view = new Drone3D($('scene'));
const map = new LiveMap($('map'));
const sparkGyro = new Spark($('spark-gyro'), 20);
const sparkAcc = new Spark($('spark-acc'), 0.25);

// ------------------------------------------------------------ websocket

function connect() {
  ws = new WebSocket(`ws://${location.host}/ws`);
  ws.onopen = () => setServer(true);
  ws.onclose = () => { setServer(false); setTimeout(connect, 1500); };
  ws.onmessage = e => {
    const msg = JSON.parse(e.data);
    if (msg.type === 'config') onConfig(msg);
    else if (msg.type === 'state') onState(msg);
    else if (msg.type === 'logs') { $('log').innerHTML = ''; msg.logs.forEach(addLog); }
    else if (msg.type === 'param') onParam(msg);
    else if (msg.type === 'toc') onToc(msg);
    else if (msg.type === 'script' || msg.type === 'script_status' || msg.type === 'script_sim') onScriptMessage(msg);
  };
}

function send(obj) {
  if ('drone' in obj && !obj.drone) return;      // nog geen drone gekozen
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj));
}

function setServer(ok) {
  $('server-dot').className = 'dot ' + (ok ? 'ok' : 'err');
  $('server-text').textContent = ok ? 'Server verbonden' : 'Geen verbinding met server, opnieuw proberen…';
}

// ------------------------------------------------------------ config

function onConfig(msg) {
  const first = cfg === null;
  const oldNames = cfg ? Object.keys(cfg.drones).join() : '';
  cfg = msg;
  window.dispatchEvent(new CustomEvent('cf-config', { detail: cfg }));
  try { applyLimits(); } catch (e) { console.error(e); }
  Object.keys(cfg.drones).forEach((n, i) => { colors[n] = PALETTE[i % PALETTE.length]; });
  $('sim-badge').classList.toggle('hidden', !cfg.sim);
  $('param-list').innerHTML = cfg.params.map(p => `<option value="${p}">`).join('');
  onConfigDecks(cfg);
  $('mission-time').value = cfg.flight_time;
  $('mission-pattern').innerHTML = Object.entries(cfg.patterns).map(([k, label]) =>
    `<option value="${k}" ${k === cfg.pattern ? 'selected' : ''}>${label}</option>`).join('');
  if (!replay) map.configure(cfg, colors);
  $('map-legend').innerHTML = Object.entries(cfg.drones).map(([n, d]) =>
    `<span><i class="swatch" style="background:${colors[n]}"></i>${n} · ${Math.round(d.height * 100)} cm</span>`).join('');

  // Mapping (missie en live kaart) staat aan of uit via Admin
  const mapping = !!cfg.mapping;
  $('mission-section').classList.toggle('hidden', !mapping);
  $('map-panel').classList.toggle('hidden', !mapping);
  $('center').classList.toggle('no-map', !mapping);
  $('open-sessions').classList.toggle('hidden', !mapping);   // eerdere vluchten horen bij Mapping
  if (mapping) requestAnimationFrame(() => window.dispatchEvent(new Event('resize')));   // kaart en 3D opnieuw schalen
  const count = Object.keys(cfg.drones).length;
  $('drone-hint').textContent = count > 1 ? `1 – ${count} om te kiezen` : '';

  if (first || oldNames !== Object.keys(cfg.drones).join()) {
    buildCards();
    if (first) { buildBars(); buildMotors(); }
    select(cfg.drones[selected] ? selected : Object.keys(cfg.drones)[0]);
  }
}

// Schuifjes in het paneel: hun maximum is het plafond dat Admin heeft ingesteld.
function applyLimits() {
  if (!cfg.border) return;            // oude server zonder grenzen
  const set = (id, labelId, max, value, text) => {
    const el = $(id);
    el.max = max;
    if (document.activeElement !== el) el.value = value;
    $(labelId).textContent = text(parseFloat(el.value));
  };
  set('speed', 'speed-val', cfg.limits.speed, Math.min(parseFloat($('speed').value), cfg.limits.speed),
      v => `${v.toFixed(2)} m/s`);
  set('max-height', 'height-val', cfg.border.height_max, cfg.limits.height, v => `${v.toFixed(2)} m`);
}

function buildCards() {
  const list = $('drone-list');
  list.innerHTML = Object.keys(cfg.drones).length ? '' :
    '<div class="muted small empty-drones">Nog geen drone. Zet je drone aan en klik op “Zoeken, verbinden en motortest”.</div>';
  for (const [name, d] of Object.entries(cfg.drones)) {
    history[name] = { gyro: [[], [], []], acc: [[], [], []], updated: 0 };
    const el = document.createElement('div');
    el.className = 'drone-card';
    el.style.setProperty('--c', colors[name]);
    el.innerHTML = `
      <div class="drone-head">
        <span class="swatch" style="background:${colors[name]}"></span>
        <span class="drone-name">Drone ${name}</span>
        <span class="drone-sub">${Math.round(d.height * 100)} cm</span>
        <span class="pill" data-ref="pill">offline</span>
      </div>
      <div class="drone-meta">
        <span data-ref="volt">– V</span>
        <div class="batt"><i data-ref="batt" style="width:0"></i></div>
        <span data-ref="link"></span>
      </div>
      <div class="checks" data-ref="checks"></div>
      <div class="motors-res hidden" data-ref="motors"></div>
      <div class="chips" data-ref="chips"></div>
      <div class="btn-row">
        <button class="btn btn-sm" data-ref="conn">Verbinden</button>
        <select class="select select-sm hidden" data-ref="fail" title="Alleen in de simulatie: doe een storing na en kijk welke melding het paneel geeft">
          <option value="">Storing nadoen…</option>
          <option value="link">Verbinding valt weg</option>
          <option value="battery">Accu bijna leeg</option>
          <option value="floor">Vloer slecht zichtbaar</option>
          <option value="front">Obstakel voor (5 s)</option>
          <option value="under">Hand eronder (5 s)</option>
          <option value="crash">Gecrasht / omgevallen</option>
          <option value="motor">Motor 2 kapot</option>
          <option value="reset">Alles herstellen</option>
        </select>
      </div>`;
    const ref = k => el.querySelector(`[data-ref="${k}"]`);
    const refs = { el, pill: ref('pill'), volt: ref('volt'), batt: ref('batt'), link: ref('link'), conn: ref('conn'), fail: ref('fail'), checks: ref('checks'), motors: ref('motors'), chips: ref('chips') };
    el.addEventListener('click', e => { if (!e.target.closest('button')) select(name); });
    refs.conn.addEventListener('click', () => {
      if (refs.conn.dataset.wait) return;          // tweede klik tijdens verbinden telt niet
      refs.conn.dataset.wait = '1';
      setTimeout(() => { delete refs.conn.dataset.wait; }, 2500);
      const s = state?.drones[name]?.status ?? 'offline';
      send({ type: ['offline', 'error', 'reconnecting'].includes(s) ? 'connect' : 'disconnect', drone: name });
    });
    refs.fail.addEventListener('change', () => {
      if (refs.fail.value) send({ type: 'sim_fault', drone: name, fault: refs.fail.value });
      refs.fail.value = '';
      refs.fail.blur();                       // anders vangt de keuzelijst de dronetoetsen
    });
    cards[name] = refs;
    list.appendChild(el);
  }
}

function buildBars() {
  $('ranges').innerHTML = RANGE_ROWS.map(([k, label]) =>
    `<div class="bar-row"><span id="label-${k}">${label}</span><div class="bar"><i id="bar-${k}"></i></div><b id="val-${k}" class="none">–</b></div>`).join('');
}

function buildMotors() {
  $('motors').innerHTML = [1, 2, 3, 4].map(i =>
    `<div class="motor"><div class="vbar"><i id="motor-${i}"></i></div><b id="motor-val-${i}">0%</b><span>M${i}</span></div>`).join('');
}

function select(name) {
  if (!cfg?.drones[name]) {
    selected = null;                     // nog geen drone
    $('view-title').textContent = 'Geen drone';
    $('view-swatch').style.background = 'var(--faint)';
    return;
  }
  selected = name;
  send({ type: 'select', drone: name });   // de controller via USB stuurt deze drone
  pressed.clear();
  for (const [n, c] of Object.entries(cards)) c.el.classList.toggle('selected', n === name);
  $('view-title').textContent = `Drone ${name}`;
  $('view-swatch').style.background = colors[name];
  view.setAccent(parseInt(colors[name].slice(1), 16));
  renderSelected();
}

// ------------------------------------------------------------ state

let wasFlying = false;
const wasLive = {};
function onState(msg) {
  onGamepad(msg.gamepad);
  state = msg;
  if (msg.scan) renderScan(msg.scan);
  const flying = Object.values(msg.drones).some(d => d.mode !== 'idle');
  if (flying !== wasFlying) {                           // Buzz wordt stil tijdens het vliegen
    wasFlying = flying;
    window.dispatchEvent(new CustomEvent('cf-flight', { detail: { flying } }));
  }
  const anyBusy = msg.check_busy || msg.mission.active || msg.mission.busy || flying;
  $('check-all').disabled = anyBusy;
  $('check-all').textContent = msg.check_busy ? 'Bezig met zoeken en testen…' : 'Zoeken, verbinden en motortest';
  $('check-all').title = flying ? 'Kan niet terwijl een drone vliegt' : '';
  $('scan').disabled = anyBusy || (msg.scan && msg.scan.busy);
  $('scan-deep').disabled = $('scan').disabled;
  for (const [name, raw] of Object.entries(msg.drones)) {
    const t = msg.drones[name] = restFilter(name, raw);
    if (t.status === 'connected' && wasLive[name] === false) window.dispatchEvent(new CustomEvent('cf-drone', { detail: { name } }));
    wasLive[name] = t.status === 'connected' || t.status === 'testing' || t.status === 'flying' || t.status === 'mission';
    if (!replay) map.update(name, t);
    const h = history[name];
    if (h && t.updated && t.updated !== h.updated) {
      h.updated = t.updated;
      for (let i = 0; i < 3; i++) {
        h.gyro[i].push(t.gyro[i]); h.acc[i].push(t.acc[i]);
        if (h.gyro[i].length > HISTORY) { h.gyro[i].shift(); h.acc[i].shift(); }
      }
    }
    renderCard(name, t);
  }
  renderSelected();
  renderMission(msg.mission);
  msg.logs.forEach(e => { addLog(e); if (e.popup) notify(e.text, e.level); });
}

function renderCard(name, t) {
  const c = cards[name];
  if (!c) return;
  c.pill.textContent = t.status === 'reconnecting' && t.reconnect_try
    ? `opnieuw verbinden ${t.reconnect_try}/3` : (STATUS[t.status] ?? t.status);
  c.pill.className = `pill st-${t.status}` + (['connecting', 'mission', 'reconnecting'].includes(t.status) ? ' pulse' : '');
  const live = LIVE.includes(t.status);
  const v = t.vbat_avg || t.vbat;
  const pct = battPct(v);
  c.volt.textContent = live && v ? `${Math.round(pct * 100)}% · ${v.toFixed(2)} V` : '– V';
  c.volt.title = 'Geschat uit de spanning van de 1S LiPo (350 mAh). Tijdens het vliegen zakt de spanning ' +
    'door de belasting, dan lijkt de accu leger dan hij is.';
  const bad = (t.checks || []).filter(i => !i.ok);
  renderMotors(c.motors, t.motor_result);
  const chips = live ? deckChips(t) : '';
  if (c.chips.innerHTML !== chips) c.chips.innerHTML = chips;
  renderChecks(c.checks, live ? bad : []);
  c.batt.style.width = live ? `${pct * 100}%` : '0';
  c.batt.style.background = pct < 0.25 ? 'var(--err)' : pct < 0.5 ? 'var(--warn)' : 'var(--ok)';
  c.link.textContent = live && t.link !== null ? `radio ${Math.round(t.link)}%` : '';
  c.link.title = 'Kwaliteit van de radioverbinding (niet de accu)';
  c.conn.textContent = ['offline', 'error', 'reconnecting'].includes(t.status) ? 'Verbinden' : 'Verbreken';
  c.conn.disabled = ['connecting', 'flying', 'mission'].includes(t.status);
  c.fail.classList.toggle('hidden', !(cfg.sim && live));
}

function renderMotors(el, r) {
  el.classList.toggle('hidden', !r);
  if (!r) return;
  const cells = [1, 2, 3, 4].map(i => {
    const m = r.motors.find(x => x.motor === i);
    return `<i class="${m ? (m.ok ? 'ok' : 'bad') : ''}">${i}</i>`;
  }).join('');
  const text = r.busy ? 'motortest…' : (r.ok ? 'motoren in orde' : 'motortest niet in orde');
  if (el.dataset.v !== text + cells) { el.dataset.v = text + cells; el.innerHTML = cells + `<span>${text}</span>`; }
}

// Lading van een 1S LiPo (3,7 V, zoals de 350 mAh-accu van de Crazyflie) uit de spanning in rust.
// Een LiPo is niet lineair: tussen 3,7 en 3,9 V zit het grootste deel van de lading.
const LIPO_CURVE = [[3.27, 0], [3.61, 5], [3.69, 10], [3.71, 15], [3.73, 20], [3.75, 25], [3.77, 30],
  [3.79, 35], [3.80, 40], [3.82, 45], [3.84, 50], [3.85, 55], [3.87, 60], [3.91, 65], [3.95, 70],
  [3.98, 75], [4.02, 80], [4.08, 85], [4.11, 90], [4.15, 95], [4.20, 100]];

function battPct(v) {
  if (!v) return 0;
  if (v <= LIPO_CURVE[0][0]) return 0;
  for (let i = 1; i < LIPO_CURVE.length; i++) {
    const [v1, p1] = LIPO_CURVE[i];
    if (v <= v1) {
      const [v0, p0] = LIPO_CURVE[i - 1];
      return (p0 + (p1 - p0) * (v - v0) / (v1 - v0)) / 100;
    }
  }
  return 1;
}

function renderScan(scan) {
  const box = $('scan-box');
  const show = scan.busy || scan.time;
  box.classList.toggle('hidden', !show);
  if (!show) return;
  const key = JSON.stringify(scan);
  if (box.dataset.key === key) return;
  box.dataset.key = key;
  const when = scan.time ? new Date(scan.time * 1000).toLocaleTimeString('nl-NL') : '';
  const head = scan.busy ? `Zoeken… ${Math.round((scan.progress || 0) * 100)} %` : `${scan.found.length} gevonden om ${when}`;
  box.innerHTML = `<div class="head">${head}</div>` + scan.found.map(f => `<div class="row">
      <code title="${f.uri}">${f.uri}</code>
      ${f.name ? `<span class="tag">${f.name}</span>` : `<button class="btn btn-sm" data-add="${f.uri}">Toevoegen</button>`}
    </div>`).join('');
}

function renderChecks(el, items) {
  el.innerHTML = '';
  for (const i of items) {
    const row = document.createElement('div');
    row.className = i.ok ? '' : 'bad';
    row.textContent = i.text;
    el.appendChild(row);
  }
}

function fmt(v, digits = 2, unit = '') {
  return v === null || v === undefined ? '–' : `${v.toFixed(digits)}${unit}`;
}

// Ligt de drone stil op de grond (niet gearmd, motoren uit, geen echte beweging), dan tonen we hem
// ook stil. Het Flow deck laat de geschatte positie dan langzaam weglopen en de IMU ruist een beetje;
// dat zag eruit alsof de drone bewoog. Pak je hem op of kantel je hem, dan volgt alles meteen weer.
const STILL_GYRO = 6;      // °/s: daarboven draait de drone echt
const STILL_ACC = 0.06;    // g: zoveel mag de versnelling van 1 g afwijken
const STILL_AFTER = 400;   // ms zonder beweging voordat we de weergave stilzetten

function restFilter(name, t) {
  const h = history[name];
  if (!h || !t) return t;
  const now = performance.now();
  const g = t.gyro || [0, 0, 0], a = t.acc || [0, 0, 1];
  const busy = t.mode !== 'idle' || /gearmd/.test(t.firmware || '') || (t.motors || []).some(m => m > 0)
    || !LIVE.includes(t.status);
  const moving = Math.hypot(...g) > STILL_GYRO || Math.abs(Math.hypot(...a) - 1) > STILL_ACC;
  if (busy || moving) {
    h.lastMove = now;
    h.anchor = null;
    return t;
  }
  if (now - (h.lastMove || 0) < STILL_AFTER) return t;
  if (!h.anchor) h.anchor = { x: t.x, y: t.y, z: t.z, roll: t.roll, pitch: t.pitch, yaw: t.yaw };
  return { ...t, ...h.anchor, gyro: [0, 0, 0], still: true };
}

const DRONE_BUTTONS = ['btn-check', 'btn-arm', 'btn-disarm', 'btn-takeoff', 'btn-land', 'btn-kill', 'btn-motor',
  'btn-proptest', 'btn-reset', 'btn-calibrate', 'param-get', 'param-set', 'watch-add', 'led-toggle', 'hold-toggle'];

function renderSelected() {
  if (state && !selected) DRONE_BUTTONS.forEach(id => { if ($(id)) $(id).disabled = true; });
  if (!state || !selected) return;
  const t = state.drones[selected];
  if (!t) return;
  const live = LIVE.includes(t.status);

  $('view-status').textContent = STATUS[t.status];
  $('view-status').className = `pill st-${t.status}`;
  $('scene-empty').style.opacity = live ? 0 : 1;
  $('scene-empty').textContent = t.status === 'connecting' ? 'Verbinden…' : 'Niet verbonden';

  view.setDecks(t.decks ? t.decks.map(d => d.id) : null);
  view.update({
    roll: t.roll, pitch: t.pitch, yaw: t.yaw, x: t.x ?? 0, y: t.y ?? 0, z: t.z,
    motors: t.motors, led: t.led, connected: live,
  });

  $('hud-roll').textContent = fmt(t.roll, 1, '°');
  $('hud-pitch').textContent = fmt(t.pitch, 1, '°');
  $('hud-yaw').textContent = fmt(t.yaw, 0, '°');
  $('hud-x').textContent = live ? fmt(t.x, 2, ' m') : '–';
  $('hud-y').textContent = live ? fmt(t.y, 2, ' m') : '–';
  $('hud-z').textContent = live ? fmt(t.z, 2, ' m') : '–';

  // Besturing
  $('btn-takeoff').disabled = !(t.status === 'connected' && t.mode === 'idle');
  const ground = t.status === 'connected' && t.mode === 'idle';
  const armed = /gearmd/.test(t.firmware || '');
  $('btn-arm').disabled = !ground || armed;
  $('btn-arm').textContent = armed ? 'Gearmd ✓' : 'Armen';
  $('btn-disarm').disabled = !ground || !armed;
  $('btn-land').disabled = !['flying', 'mission'].includes(t.status);
  $('btn-kill').disabled = !live;
  $('btn-check').disabled = !(t.status === 'connected' && t.mode === 'idle');
  renderChecks($('checks'), live && t.mode === 'idle' ? (t.checks || []) : []);   // in de lucht is die lijst verouderd
  renderDecks(selected, t);
  $('firmware').textContent = live ? t.firmware : '–';
  $('firmware').style.color = live && ['vergrendeld', 'gecrasht', 'ligt scheef', 'controle niet gehaald'].includes(t.firmware) ? 'var(--err)' : '';
  $('nearest').textContent = t.nearest ? `${t.nearest.name} · ${t.nearest.dist.toFixed(2)} m` : '–';
  $('nearest').style.color = t.nearest && t.nearest.dist < cfg.min_dist ? 'var(--warn)' : '';
  $('blocked').textContent = t.blocked ? `Beperkt: ${t.blocked}` : '';
  $('blocked').classList.toggle('hidden', !t.blocked);
  $('target-z').textContent = t.mode === 'manual' ? `${t.target_z.toFixed(2)} m` : '–';
  $('mode').textContent = { idle: 'op de grond', manual: 'handbesturing', mission: 'missie' }[t.mode];
  document.querySelectorAll('#pad button').forEach(b => { b.disabled = t.mode !== 'manual'; });
  $('btn-proptest').disabled = !(t.status === 'connected' && t.mode === 'idle');
  $('btn-motor').disabled = !(t.status === 'connected' && t.mode === 'idle');
  $('btn-reset').disabled = !(t.status === 'connected' && t.mode === 'idle');
  $('btn-calibrate').disabled = !(t.status === 'connected' && t.mode === 'idle');
  $('led-toggle').setAttribute('aria-checked', String(!!t.led));
  $('led-toggle').disabled = !live;
  $('hold-toggle').disabled = !live;
  ['param-get', 'watch-add'].forEach(id => { $(id).disabled = !live; });
  $('param-set').disabled = !(live && t.mode === 'idle');
  $('param-set').title = live && t.mode !== 'idle' ? 'Parameters schrijven kan alleen op de grond' : '';
  $('hold-toggle').setAttribute('aria-checked', String(!!t.hold_height));

  // Afstanden (Multi-ranger en Flow deck)
  for (const [k] of RANGE_ROWS) {
    const v = k === 'zrange' ? t.zrange : t.ranges[k];
    const bar = $(`bar-${k}`), val = $(`val-${k}`);
    const valid = live && v !== null && v !== undefined;
    bar.style.width = valid ? `${Math.min(v / cfg.max_range, 1) * 100}%` : '0';
    bar.className = !valid ? '' : v < 0.4 ? 'near' : v < 1.0 ? 'mid' : '';
    val.textContent = valid ? `${v.toFixed(2)} m` : live ? 'vrij' : '–';
    // Onder: ook hoe goed het Flow deck de vloer ziet (motion.squal, goed is boven 30)
    if (k === 'zrange') {
      const lab = $('label-zrange');
      const q = live && t.squal !== null && t.squal !== undefined ? t.squal : null;
      lab.textContent = q === null ? 'Onder' : `Onder · vloer ${q}`;
      lab.style.color = q !== null && q < 30 ? 'var(--warn)' : '';
      lab.title = 'Vloer: hoe goed het Flow deck de vloer ziet. Goed is boven 30; daaronder kan de drone wegdrijven.';
    }
    val.className = valid ? '' : 'none';
  }
  view.update({ ranges: { ...t.ranges, down: t.zrange } });

  // IMU
  const h = history[selected];
  sparkGyro.data = h.gyro; sparkGyro.draw();
  sparkAcc.data = h.acc; sparkAcc.draw();
  const xyz = (vals, d) => ['x', 'y', 'z'].map((a, i) =>
    `<span><i style="background:${AXIS_COLORS[i]}"></i>${a} ${live ? vals[i].toFixed(d) : '–'}</span>`).join('');
  $('val-gyro').innerHTML = xyz(t.gyro, 1) + (t.still ? '<span style="color:var(--faint)">ligt stil</span>' : '');
  $('val-acc').innerHTML = xyz(t.acc, 2);

  // Motoren
  t.motors.forEach((m, i) => {
    const pct = live ? m / 65535 : 0;
    $(`motor-${i + 1}`).style.height = `${pct * 100}%`;
    $(`motor-val-${i + 1}`).textContent = `${Math.round(pct * 100)}%`;
  });
}

function renderMission(m) {
  const busy = m.active || m.busy;
  $('mission-bar').style.width = m.active ? `${Math.min(m.elapsed / m.duration, 1) * 100}%` : '0';
  $('time-text').textContent = m.active ? `${Math.max(0, m.duration - m.elapsed).toFixed(0)} s` : '–';
  const cov = m.active || m.result ? m.coverage : null;
  $('cov-bar').style.width = cov === null ? '0' : `${Math.min(cov, 1) * 100}%`;
  $('cov-text').textContent = cov === null ? '–' : `${(cov * 100).toFixed(0)} %` + (m.target ? ` / ${m.target.toFixed(0)}` : '');
  if (m.busy) $('mission-text').textContent = `Bezig: ${m.phase}…`;
  else if (m.active) $('mission-text').textContent = `Vliegt met ${m.drones.join(' + ')}`;
  else $('mission-text').textContent = m.result ? `Klaar: ${m.result.reason}` : 'Klaar om te starten';
  $('mission-start').disabled = busy;
  $('mission-stop').disabled = !m.active;
  $('mission-pattern').disabled = busy;
  $('mission-time').disabled = busy;

  const res = $('mission-result');
  const key = m.result ? m.result.session : '';
  res.classList.toggle('hidden', !m.result || busy);
  if (m.result && res.dataset.key !== key) {
    res.dataset.key = key;
    const png = m.result.files.find(f => f.name === 'kaart.png');
    res.innerHTML = `<div class="small">Dekking <b>${(m.result.coverage * 100).toFixed(0)} %</b>` +
      (m.result.closest ? ` · kleinste afstand ${m.result.closest.toFixed(2)} m` : '') + `</div>` +
      `<div class="btn-row"><button class="btn btn-sm" data-map="${png ? png.url : ''}">Bekijk kaart</button>` +
      `<button class="btn btn-sm" data-replay="${key}">Afspelen</button></div>` +
      `<div class="files">${m.result.files.map(f => `<a href="${f.url}" target="_blank" download>${f.name}</a>`).join('')}</div>`;
  }
}

function addLog(entry) {
  const log = $('log');
  const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 20;
  const time = new Date(entry.t * 1000).toLocaleTimeString('nl-NL');
  const row = document.createElement('div');
  row.innerHTML = `<time>${time}</time><span class="${entry.level}"></span>`;
  row.lastChild.textContent = entry.text;
  log.appendChild(row);
  while (log.children.length > 300) log.firstChild.remove();
  if (atBottom) log.scrollTop = log.scrollHeight;
}

function onParam(msg) {
  $('param-result').textContent = msg.ok
    ? `${msg.drone} · ${msg.name} = ${msg.value}`
    : `${msg.drone} · ${msg.name}: ${msg.error}`;
}

// ------------------------------------------------------------ besturing

// Gamecontroller (Xbox-indeling, modus 2): linker stick = omhoog/omlaag en draaien, rechter stick =
// vooruit/achteruit en opzij. A = opstijgen, B = landen, Back/View = noodstop voor alle drones.
// Werkt naast het toetsenbord; de grenzen van het paneel gelden net zo.
const PAD_DEAD = 0.15;                  // kleine uitslag van een stick telt niet (sticks staan nooit precies op 0)
const PAD_TAKEOFF = 0, PAD_LAND = 1, PAD_STOP = 8;
const padHeld = {};
let padName = null;

function stick(v) {
  if (Math.abs(v) < PAD_DEAD) return 0;
  return Math.sign(v) * (Math.abs(v) - PAD_DEAD) / (1 - PAD_DEAD);
}

function readPad() {
  if (state?.gamepad) {                    // het paneel leest de controller zelf (USB): niet dubbel sturen
    if (padName !== 'server') padName = 'server';
    return null;
  }
  const pads = navigator.getGamepads ? [...navigator.getGamepads()].filter(Boolean) : [];
  const pad = pads.find(p => p.mapping === 'standard') || pads[0];
  if ((pad?.id || null) !== padName) {
    padName = pad?.id || null;
    addLog({ t: Date.now() / 1000, level: 'info',
             text: padName ? `Gamecontroller verbonden: ${padName}` : 'Gamecontroller losgekoppeld' });
  }
  if (!pad) return null;
  // Knoppen alleen bij indrukken laten werken, niet zolang je ze vasthoudt
  const edge = i => {
    const down = !!pad.buttons[i]?.pressed;
    const hit = down && !padHeld[i];
    padHeld[i] = down;
    return hit;
  };
  if (edge(PAD_STOP)) send({ type: 'emergency' });
  if (edge(PAD_TAKEOFF)) send({ type: 'takeoff', drone: selected });
  if (edge(PAD_LAND)) send({ type: 'land', drone: selected });
  const a = pad.axes;
  return { lx: stick(a[0] || 0), ly: stick(a[1] || 0), rx: stick(a[2] || 0), ry: stick(a[3] || 0) };
}

const clamp1 = v => Math.max(-1, Math.min(1, v));

let lastWasZero = true;
setInterval(() => {
  document.querySelectorAll('#pad button').forEach(b => b.classList.toggle('on', pressed.has(b.dataset.key)));
  const pad = readPad();
  const t = state?.drones[selected];
  const manual = t?.mode === 'manual';
  const padActive = pad && (pad.lx || pad.ly || pad.rx || pad.ry);
  $('pad-center').textContent = manual ? (pressed.size || padActive ? '●' : 'hover') : '–';
  if (!manual) { lastWasZero = true; return; }

  const on = k => (pressed.has(k) ? 1 : 0);
  const p = pad || { lx: 0, ly: 0, rx: 0, ry: 0 };
  const speed = parseFloat($('speed').value);
  const cmd = {
    type: 'move', drone: selected,
    vx: clamp1(on('w') - on('s') - p.ry) * speed,
    vy: clamp1(on('a') - on('d') - p.rx) * speed,
    yaw: clamp1(on('q') - on('e') - p.lx) * 60,
    dz: clamp1(on('r') - on('f') - p.ly) * 0.3,
  };
  const zero = !cmd.vx && !cmd.vy && !cmd.yaw && !cmd.dz;
  if (!zero || !lastWasZero) send(cmd);   // ingedrukt: blijven sturen, losgelaten: één keer nul
  lastWasZero = zero;
}, 100);

window.addEventListener('keydown', e => {
  if (e.key === 'Escape') { closeModals(); return; }
  const typing = e.target.closest('textarea, select, input:not([type=range]):not([type=checkbox]):not([type=radio])');
  // Spatie is altijd de noodstop, ook als er een venster open is. Alleen niet tijdens typen.
  if (e.key === ' ' && !(typing && e.target.tagName !== 'SELECT')) {
    e.preventDefault(); send({ type: 'emergency' }); return;
  }
  if (typing || document.querySelector('.modal:not(.hidden):not(.notice)')) return;
  const k = e.key.toLowerCase();
  if ($('view-panel').classList.contains('hidden') && k !== ' ') return;   // in de editor-weergave geen dronetoetsen
  if (MOVE_KEYS.includes(k) && k.length === 1) { pressed.add(k); e.preventDefault(); }
  else if (k === ' ') { e.preventDefault(); send({ type: 'emergency' }); }
  else if (k === 't') send({ type: 'takeoff', drone: selected });
  else if (k === 'l') send({ type: 'land', drone: selected });
  else if (k === 'escape') closeModals();
  else if (/^[1-9]$/.test(k) && cfg) select(Object.keys(cfg.drones)[Number(k) - 1]);
});
window.addEventListener('keyup', e => pressed.delete(e.key.toLowerCase()));
window.addEventListener('blur', () => pressed.clear());

document.querySelectorAll('#pad button').forEach(b => {
  const key = b.dataset.key;
  b.addEventListener('pointerdown', e => { b.setPointerCapture(e.pointerId); pressed.add(key); });
  for (const ev of ['pointerup', 'pointercancel', 'lostpointercapture']) {
    b.addEventListener(ev, () => pressed.delete(key));
  }
});

// Na een klik de focus van de knop halen, zodat Space niet nog eens op die knop drukt.
document.addEventListener('click', e => e.target.closest('button')?.blur());

// Weergave wisselen (Panel / Scripts) en de handleiding-knop
document.querySelectorAll('.tabs button').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('.tabs button').forEach(x => x.classList.toggle('active', x === b));
  document.querySelectorAll('main[id^="view-"]').forEach(m => m.classList.toggle('hidden', m.id !== 'view-' + b.dataset.view));
}));
loadMode();
initScripts({ send });
// Lukt volledig scherm niet vanzelf, dan gaat het paneel erin bij de eerste klik of toets.
fetch('/api/public').then(r => r.json()).then(p => {
  if (!p.fullscreen || document.fullscreenElement) return;
  const go = () => {
    document.removeEventListener('pointerdown', go, true);
    if (!document.fullscreenElement && window.innerHeight < screen.height - 5) {
      document.documentElement.requestFullscreen().catch(() => {});
    }
  };
  document.addEventListener('pointerdown', go, true);
}).catch(() => {});

document.addEventListener('contextmenu', e => e.preventDefault());   // geen rechtermuisknopmenu

// ---------- admin in een laag over het paneel (de pagina zelf blijft staan, dus ook volledig scherm)
$('admin-open').addEventListener('click', () => {
  $('admin-frame').src = '/admin';
  $('admin-overlay').classList.remove('hidden');
});
window.addEventListener('message', e => {
  if (e.origin === location.origin && e.data === 'close-admin') {
    $('admin-overlay').classList.add('hidden');
    $('admin-frame').src = 'about:blank';
  }
});

// ---------- handleiding in een zijpaneel (geen nieuw tabblad)
let manualStart = '';
// Eigen handleiding: in hetzelfde thema (licht/donker) als het paneel
const manualTheme = () => (window.CFTheme ? window.CFTheme.get() : 'dark');
const localManual = url => /^\/handleiding(\/|$)/.test(url || '');
let manualPage = '';          // pagina die nu open staat in de eigen handleiding
window.addEventListener('message', e => {
  if (e.source === $('manual-frame').contentWindow && e.data && typeof e.data.manualPage === 'string'
      && localManual(e.data.manualPage)) {
    manualPage = e.data.manualPage;
    document.body.dataset.manualPage = manualPage;     // Buzz leest hieruit bij welke les de student is
    // Staat er een les open, dan weet Buzz bij welk level de student is
    const m = manualPage.match(/\/2\d-level-(\d)/);
    if (m) document.body.dataset.level = 'Level ' + m[1];
    else if (/\/27-final/.test(manualPage)) document.body.dataset.level = 'Final';
  }
});
window.addEventListener('themechange', () => {
  if (manualStart && localManual(manualStart)) {
    manualStart = manualStart.split('?')[0] + '?thema=' + manualTheme();
    $('manual-frame').src = (manualPage || manualStart.split('?')[0]) + '?thema=' + manualTheme();
  }
});
function manualSrc(p) {
  if (localManual(p.manual_url)) return p.manual_url.split('?')[0] + '?thema=' + manualTheme();
  return p.manual_proxied ? '/manual-proxy?url=' + encodeURIComponent(p.manual_url) : p.manual_url;
}
function closeManual() { $('manual-panel').classList.add('hidden'); }

// ---- hulp bij het onderdeel waar je mee bezig bent (koppeling staat in handleiding/hulp.json)
let helpMap = {};
fetch('/api/help-map').then(r => r.json()).then(m => { helpMap = m || {}; updateNow(); }).catch(() => {});

function contextKey() {
  if (!$('admin-overlay').classList.contains('hidden')) return 'admin';
  if (!$('settings').classList.contains('hidden')) return 'instellingen';
  if (!$('buzz-chat').classList.contains('hidden')) return 'buzz';
  if (!$('view-scripts').classList.contains('hidden')) return 'tab-scripts';
  const t = state && selected ? state.drones[selected] : null;
  if (!t || ['offline', 'connecting', 'reconnecting', 'error'].includes(t.status)) return 'geen-drone';
  if (t.mode === 'mission') return 'missie';
  if (t.mode === 'manual' || t.status === 'flying') return 'vliegt';
  return 'verbonden';
}

function manualPageFor(key) {
  const item = helpMap[key];
  return item ? item.page : '';
}

function updateNow() {
  const item = helpMap[contextKey()];
  $('manual-now-text').textContent = item ? 'Nu: ' + item.label : '';
  $('manual-now-go').classList.toggle('hidden', !item);
}

// Opent de eigen handleiding op een pagina (met eventueel #anker), of op het begin
async function openManualAt(page) {
  $('manual-panel').classList.remove('hidden');
  if (!manualStart) {
    try { manualStart = manualSrc(await (await fetch('/api/public')).json()); } catch (e) { manualStart = ''; }
  }
  if (page && localManual(manualStart)) {
    const [path, hash] = page.split('#');
    manualPage = '/handleiding/' + path;
    $('manual-frame').src = manualPage + '?thema=' + manualTheme() + (hash ? '#' + hash : '');
  } else {
    $('manual-frame').src = manualStart || 'about:blank';
  }
  updateNow();
}
setInterval(() => { if (!$('manual-panel').classList.contains('hidden')) updateNow(); }, 800);
$('manual-now-go').addEventListener('click', () => openManualAt(manualPageFor(contextKey())));

// Vraagtekenknopje naast elke titel met data-help
document.querySelectorAll('[data-help]').forEach(el => {
  const b = document.createElement('button');
  b.type = 'button'; b.className = 'help-i'; b.textContent = '?';
  b.title = 'Uitleg bij dit onderdeel'; b.setAttribute('aria-label', 'Uitleg bij dit onderdeel');
  b.addEventListener('click', e => { e.stopPropagation(); openManualAt(manualPageFor(el.dataset.help)); });
  el.appendChild(b);
});
$('manual-open').addEventListener('click', async () => {
  if (!$('manual-panel').classList.contains('hidden')) return closeManual();
  await openManualAt(manualPageFor(contextKey()));
});
$('manual-home').addEventListener('click', () => { if (manualStart) $('manual-frame').src = manualStart; });
$('manual-close').addEventListener('click', closeManual);
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeManual(); });
$('fs-toggle').addEventListener('click', () => {
  if (document.fullscreenElement) document.exitFullscreen();
  else document.documentElement.requestFullscreen().catch(() => {});
});

$('speed').addEventListener('input', e => { $('speed-val').textContent = `${parseFloat(e.target.value).toFixed(2)} m/s`; });
$('btn-takeoff').addEventListener('click', () => send({ type: 'takeoff', drone: selected }));
$('btn-land').addEventListener('click', () => send({ type: 'land', drone: selected }));
$('btn-arm').addEventListener('click', () => send({ type: 'arm', drone: selected }));
$('btn-disarm').addEventListener('click', () => send({ type: 'disarm', drone: selected }));
$('btn-kill').addEventListener('click', () => send({ type: 'kill', drone: selected }));
$('emergency').addEventListener('click', () => send({ type: 'emergency' }));
$('connect-all').addEventListener('click', () => send({ type: 'connect_all' }));
$('scan').addEventListener('click', () => send({ type: 'scan' }));
$('scan-deep').addEventListener('click', () => send({ type: 'scan', thorough: true }));
const MOTOR_WARNING = 'De motoren gaan één voor één kort draaien.\n\nStaan de drones plat op de grond en is er niets bij de propellers?';
$('check-all').addEventListener('click', async () => {
  if ($('check-all').disabled) return;
  if (await ask(MOTOR_WARNING)) send({ type: 'check_all', motor_test: true });
});
$('btn-motor').addEventListener('click', async () => {
  if (!selected) return;
  if (await ask(MOTOR_WARNING)) send({ type: 'motor_test', drone: selected });
});
document.addEventListener('click', e => {
  const add = e.target.closest('[data-add]');
  if (add) send({ type: 'add_found', uri: add.dataset.add });
});
$('btn-check').addEventListener('click', () => send({ type: 'preflight', drone: selected }));
$('btn-proptest').addEventListener('click', () => send({ type: 'prop_test', drone: selected }));
$('btn-reset').addEventListener('click', () => send({ type: 'reset_estimator', drone: selected }));
$('btn-calibrate').addEventListener('click', () => send({ type: 'calibrate', drone: selected }));
$('hold-toggle').addEventListener('click', () =>
  send({ type: 'hold_height', drone: selected, on: !state?.drones[selected]?.hold_height }));
$('led-toggle').addEventListener('click', () =>
  send({ type: 'led', drone: selected, on: !state?.drones[selected]?.led }));
$('param-get').addEventListener('click', () => {
  const name = $('param-name').value.trim();
  if (name) send({ type: 'param_get', drone: selected, name });
});
$('param-set').addEventListener('click', () => {
  const name = $('param-name').value.trim(), value = $('param-value').value.trim();
  if (!name || value === '') return;
  send({ type: 'param_set', drone: selected, name, value });
  $('param-result').textContent = `${selected} · ${name} = ${value} verstuurd`;
});

$('mission-start').addEventListener('click', () => {
  stopReplay();
  map.clear();
  send({ type: 'mission_start', duration: parseFloat($('mission-time').value) || 90, pattern: $('mission-pattern').value });
});
$('mission-stop').addEventListener('click', () => send({ type: 'mission_stop' }));
function showMap(url) {
  $('modal-img').src = `${url}?t=${Date.now()}`;
  $('modal').classList.remove('hidden');
}
function closeModals() { document.querySelectorAll('.modal').forEach(m => m.classList.add('hidden')); }
document.querySelectorAll('.modal').forEach(m => m.addEventListener('click', e => {
  if (e.target === m || e.target.closest('[data-close]')) closeModals();
}));
document.addEventListener('click', e => {
  const mapBtn = e.target.closest('[data-map]');
  if (mapBtn && mapBtn.dataset.map) showMap(mapBtn.dataset.map);
  const rep = e.target.closest('[data-replay]');
  if (rep) { closeModals(); startReplay(rep.dataset.replay); }
});
$('map-clear').addEventListener('click', () => map.clear());

document.querySelectorAll('#cam-mode button').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('#cam-mode button').forEach(x => x.classList.toggle('active', x === b));
  view.setCameraMode(b.dataset.mode);
}));

initDecks({ $, send });
initPanels({ $, map, colors, getCfg: () => cfg, setReplay: r => { replay = r; if (!r && cfg) map.configure(cfg, colors); } });
connect();

// Licht of donker
$('theme-toggle').addEventListener('click', () => window.CFTheme && window.CFTheme.toggle());

// Schuifje maximale hoogte: bij loslaten naar de server (die begrenst op het plafond)
for (const [id, key] of [['max-height', 'MAX_HEIGHT']]) {
  $(id).addEventListener('input', () => {
    $('height-val').textContent = `${parseFloat($('max-height').value).toFixed(2)} m`;
  });
  $(id).addEventListener('change', e => send({ type: 'limit', key, value: parseFloat(e.target.value) }));
}
