// Hoofdscript: websocket, drone-kaarten, besturing en alle live waarden.

import { Drone3D } from './drone3d.js';
import { LiveMap } from './livemap.js';
import { Spark, AXIS_COLORS } from './charts.js';
import { initPanels, startReplay, stopReplay } from './panels.js';
import { initScripts, onScriptMessage } from './scripts.js';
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
// Afstanden rustig tonen: de Multi-ranger springt een paar centimeter per meting.
// Alleen voor de weergave; de beveiliging gebruikt de echte metingen.
const calmed = {};
function calm(k, v) {
  if (v === null || v === undefined) { delete calmed[k]; return v; }
  const old = calmed[k];
  calmed[k] = old === undefined || Math.abs(v - old) > 0.25 ? v : old + (v - old) * 0.25;
  return calmed[k];
}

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
    else if (msg.type === 'param') onParam(msg);
    else if (msg.type === 'toc') onToc(msg);
    else if (msg.type === 'script' || msg.type === 'script_status') onScriptMessage(msg);
  };
}

function send(obj) {
  if ('drone' in obj && !obj.drone) return;     // geen drone gekozen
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
  const hadMapping = !!cfg?.mapping;
  // Een oudere server (nog niet herstart) kent de border-velden niet: dan veilige waarden gebruiken
  msg.border = msg.border || { range: 2, max: 3, height_max: 1 };
  msg.limits = msg.limits || { speed: 0.3, height: 0.8 };
  cfg = msg;
  try { applyLimits(); } catch (e) { console.error('applyLimits', e); }
  // Tabblad Mapping: alleen als het in Instellingen is aangezet. Net aangezet: meteen openen.
  $('tab-mapping').classList.toggle('hidden', !cfg.mapping);
  if (!cfg.mapping && !$('view-mapping').classList.contains('hidden')) showView('panel');
  if (cfg.mapping && !hadMapping && !first) showView('mapping');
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

  const count = Object.keys(cfg.drones).length;
  $('drone-hint').textContent = count > 1 ? `1 – ${count} om te kiezen` : '';
  if (first || oldNames !== Object.keys(cfg.drones).join()) {
    buildCards();
    if (first) { buildBars(); buildMotors(); }
    select(cfg.drones[selected] ? selected : Object.keys(cfg.drones)[0]);
  }
}

// Schuifjes in het Panel: hun maximum is het plafond dat Admin heeft ingesteld.
function applyLimits() {
  const set = (id, labelId, max, value, text) => {
    const el = $(id);
    el.max = max;
    if (document.activeElement !== el) el.value = value;
    $(labelId).textContent = text(parseFloat(el.value));
  };
  set('speed', 'speed-val', cfg.limits.speed, Math.min(parseFloat($('speed').value), cfg.limits.speed),
      v => `${v.toFixed(2)} m/s`);
  set('max-height', 'height-val', cfg.border.height_max, cfg.limits.height, v => `${v.toFixed(2)} m`);
  set('border-range', 'border-val', cfg.border.max, cfg.border.range, v => `${v.toFixed(1)} m`);
}

function buildCards() {
  const list = $('drone-list');
  list.innerHTML = Object.keys(cfg.drones).length ? '' :
    '<div class="muted small empty-drones">Nog geen drone. Zet de drone aan en klik op “Zoeken, verbinden en motortest”.</div>';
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
        <button class="btn btn-sm btn-ghost hidden" data-ref="fail" title="Laat de verbinding wegvallen">Uitval testen</button>
      </div>`;
    const ref = k => el.querySelector(`[data-ref="${k}"]`);
    const refs = { el, pill: ref('pill'), volt: ref('volt'), batt: ref('batt'), link: ref('link'), conn: ref('conn'), fail: ref('fail'), checks: ref('checks'), motors: ref('motors'), chips: ref('chips') };
    el.addEventListener('click', e => { if (!e.target.closest('button')) select(name); });
    refs.conn.addEventListener('click', () => {
      const s = state?.drones[name]?.status ?? 'offline';
      send({ type: ['offline', 'error', 'reconnecting'].includes(s) ? 'connect' : 'disconnect', drone: name });
    });
    refs.fail.addEventListener('click', () => send({ type: 'sim_fail', drone: name }));
    cards[name] = refs;
    list.appendChild(el);
  }
}

function buildBars() {
  $('ranges').innerHTML = RANGE_ROWS.map(([k, label]) =>
    `<div class="bar-row"><span>${label}</span><div class="bar"><i id="bar-${k}"></i></div><b id="val-${k}" class="none">–</b></div>`).join('');
}

function buildMotors() {
  $('motors').innerHTML = [1, 2, 3, 4].map(i =>
    `<div class="motor"><div class="vbar"><i id="motor-${i}"></i></div><b id="motor-val-${i}">0%</b><span>M${i}</span></div>`).join('');
}

function select(name) {
  if (!cfg?.drones[name]) {
    selected = null;
    $('view-title').textContent = 'Geen drone';
    $('view-swatch').style.background = 'var(--faint)';
    return;
  }
  selected = name;
  pressed.clear();
  for (const [n, c] of Object.entries(cards)) c.el.classList.toggle('selected', n === name);
  $('view-title').textContent = `Drone ${name}`;
  $('view-swatch').style.background = colors[name];
  view.setAccent(parseInt(colors[name].slice(1), 16));
  renderSelected();
}

// ------------------------------------------------------------ state

function onState(msg) {
  state = msg;
  if (msg.scan) renderScan(msg.scan);
  const anyBusy = msg.check_busy || msg.mission.active || msg.mission.busy;
  $('check-all').disabled = anyBusy;
  $('check-all').textContent = msg.check_busy ? 'Bezig met zoeken en testen…' : 'Zoeken, verbinden en motortest';
  $('scan').disabled = anyBusy || (msg.scan && msg.scan.busy);
  $('scan-deep').disabled = $('scan').disabled;
  for (const [name, t] of Object.entries(msg.drones)) {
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
  msg.logs.forEach(addLog);
}

function renderCard(name, t) {
  const c = cards[name];
  if (!c) return;
  c.pill.textContent = t.status === 'reconnecting' && t.reconnect_try
    ? `opnieuw verbinden ${t.reconnect_try}/3` : (STATUS[t.status] ?? t.status);
  c.pill.className = `pill st-${t.status}` + (['connecting', 'mission', 'reconnecting'].includes(t.status) ? ' pulse' : '');
  const live = LIVE.includes(t.status);
  c.volt.textContent = live && t.vbat ? `${t.vbat.toFixed(2)} V` : '– V';
  const pct = Math.max(0, Math.min(1, (t.vbat - 3.0) / 1.2));
  const bad = (t.checks || []).filter(i => !i.ok);
  renderMotors(c.motors, t.motor_result);
  const chips = live ? deckChips(t) : '';
  if (c.chips.innerHTML !== chips) c.chips.innerHTML = chips;
  renderChecks(c.checks, live ? bad : []);
  c.batt.style.width = live ? `${pct * 100}%` : '0';
  c.batt.style.background = pct < 0.25 ? 'var(--err)' : pct < 0.5 ? 'var(--warn)' : 'var(--ok)';
  c.link.textContent = live && t.link !== null ? `${Math.round(t.link)}%` : '';
  c.conn.textContent = ['offline', 'error', 'reconnecting'].includes(t.status) ? 'Verbinden' : 'Verbreken';
  c.conn.disabled = ['connecting', 'flying', 'mission'].includes(t.status);
  c.fail.classList.toggle('hidden', !(cfg.sim && ['flying', 'mission'].includes(t.status)));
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

function renderScan(scan) {
  const box = $('scan-box');
  const show = scan.busy || scan.time;
  box.classList.toggle('hidden', !show);
  if (!show) return;
  const key = JSON.stringify(scan);
  if (box.dataset.key === key) return;
  box.dataset.key = key;
  const when = scan.time ? new Date(scan.time * 1000).toLocaleTimeString('nl-NL') : '';
  const head = scan.busy ? 'Zoeken…' : `${scan.found.length} gevonden om ${when}`;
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

// Afstand van de drone tot de rand van de border (een vierkant rond zijn startplek), per richting.
function borderDistances(t) {
  const d = cfg.drones[selected];
  if (!d || t.x === null || t.x === undefined) return {};
  const R = cfg.border.range, [sx, sy] = d.start;
  const x0 = sx - R, x1 = sx + R, y0 = sy - R, y1 = sy + R;
  const out = {};
  for (const [key, off] of [['front', 0], ['left', 90], ['back', 180], ['right', -90]]) {
    const a = (t.yaw + off) * Math.PI / 180, dx = Math.cos(a), dy = Math.sin(a);
    let best = Infinity;
    if (dx > 1e-6) best = Math.min(best, (x1 - t.x) / dx); else if (dx < -1e-6) best = Math.min(best, (x0 - t.x) / dx);
    if (dy > 1e-6) best = Math.min(best, (y1 - t.y) / dy); else if (dy < -1e-6) best = Math.min(best, (y0 - t.y) / dy);
    out[key] = Math.max(0, best);
  }
  out.up = Math.max(0, cfg.limits.height - t.z);
  return out;
}

function renderSelected() {
  if (!state || !selected) return;
  const t = state.drones[selected];
  const live = LIVE.includes(t.status);

  $('view-status').textContent = STATUS[t.status];
  $('view-status').className = `pill st-${t.status}`;
  $('scene-empty').style.opacity = live ? 0 : 1;
  $('scene-empty').textContent = t.status === 'connecting' ? 'Verbinden…' : 'Niet verbonden';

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
  $('btn-land').disabled = !['flying', 'mission'].includes(t.status);
  $('btn-kill').disabled = !live;
  $('btn-check').disabled = !(t.status === 'connected' && t.mode === 'idle');
  renderChecks($('checks'), live ? (t.checks || []) : []);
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
  $('btn-arm').disabled = $('btn-disarm').disabled = !(t.status === 'connected' && t.mode === 'idle');
  $('btn-arm').textContent = /gearmd/.test(t.firmware || '') ? 'Gearmd ✓' : 'Armen';
  $('led-toggle').setAttribute('aria-checked', String(!!t.led));

  // Afstanden. De rand van de border telt als een muur: is die dichterbij dan wat de sensor ziet, dan is hij blauw.
  const border = live ? borderDistances(t) : {};
  const virtual = { ...t.ranges, down: t.zrange };
  const borderd = {};
  for (const [k] of RANGE_ROWS) {
    let v = calm(k, k === 'zrange' ? t.zrange : t.ranges[k]);
    if (v !== null && v !== undefined) virtual[k === 'zrange' ? 'down' : k] = v;
    const c = border[k];
    const useBorder = c !== undefined && c <= cfg.max_range && (v === null || v === undefined || c < v);
    if (useBorder) { v = c; borderd[k] = true; virtual[k] = c; }
    const bar = $(`bar-${k}`), val = $(`val-${k}`);
    const valid = live && v !== null && v !== undefined;
    bar.style.width = valid ? `${Math.min(v / cfg.max_range, 1) * 100}%` : '0';
    bar.className = !valid ? '' : useBorder ? 'border' : v < 0.4 ? 'near' : v < 1.0 ? 'mid' : '';
    bar.title = useBorder ? 'Rand van de border' : '';
    val.textContent = valid ? `${v.toFixed(2)} m` : live ? 'vrij' : '–';
    val.className = valid ? '' : 'none';
  }
  view.update({ ranges: virtual, border: borderd });

  // IMU
  const h = history[selected];
  sparkGyro.data = h.gyro; sparkGyro.draw();
  sparkAcc.data = h.acc; sparkAcc.draw();
  const xyz = (vals, d) => ['x', 'y', 'z'].map((a, i) =>
    `<span><i style="background:${AXIS_COLORS[i]}"></i>${a} ${live ? vals[i].toFixed(d) : '–'}</span>`).join('');
  $('val-gyro').innerHTML = xyz(t.gyro, 1);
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

let lastWasZero = true;
setInterval(() => {
  document.querySelectorAll('#pad button').forEach(b => b.classList.toggle('on', pressed.has(b.dataset.key)));
  const t = state?.drones[selected];
  const manual = t?.mode === 'manual';
  $('pad-center').textContent = manual ? (pressed.size ? '●' : 'hover') : '–';
  if (!manual) { lastWasZero = true; return; }

  const on = k => (pressed.has(k) ? 1 : 0);
  const speed = parseFloat($('speed').value);
  const cmd = {
    type: 'move', drone: selected,
    vx: (on('w') - on('s')) * speed,
    vy: (on('a') - on('d')) * speed,
    yaw: (on('q') - on('e')) * 60,
    dz: (on('r') - on('f')) * 0.3,
  };
  const zero = !cmd.vx && !cmd.vy && !cmd.yaw && !cmd.dz;
  if (!zero || !lastWasZero) send(cmd);   // ingedrukt: blijven sturen, losgelaten: één keer nul
  lastWasZero = zero;
}, 100);

window.addEventListener('keydown', e => {
  if (e.key === 'Escape') { closeModals(); return; }
  if (e.target.closest('input, select, textarea') || document.querySelector('.modal:not(.hidden)')) return;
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
function showView(name) {
  document.querySelectorAll('.tabs button').forEach(x => x.classList.toggle('active', x.dataset.view === name));
  document.querySelectorAll('main[id^="view-"]').forEach(m => m.classList.toggle('hidden', m.id !== 'view-' + name));
}
document.querySelectorAll('.tabs button').forEach(b => b.addEventListener('click', () => showView(b.dataset.view)));
$('mapping-settings').addEventListener('click', () => $('open-settings').click());
for (const [id, key] of [['max-height', 'MAX_HEIGHT'], ['border-range', 'BORDER_RANGE']]) {
  $(id).addEventListener('input', () => applyLimitsLabels());
  $(id).addEventListener('change', e => send({ type: 'limit', key, value: parseFloat(e.target.value) }));
}
function applyLimitsLabels() {
  $('height-val').textContent = `${parseFloat($('max-height').value).toFixed(2)} m`;
  $('border-val').textContent = `${parseFloat($('border-range').value).toFixed(1)} m`;
}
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
function manualSrc(p) {
  return p.manual_proxied ? '/manual-proxy?url=' + encodeURIComponent(p.manual_url) : p.manual_url;
}
function closeManual() { $('manual-panel').classList.add('hidden'); }
$('manual-open').addEventListener('click', async () => {
  const panel = $('manual-panel');
  if (!panel.classList.contains('hidden')) return closeManual();
  panel.classList.remove('hidden');
  if (!manualStart) {
    try { manualStart = manualSrc(await (await fetch('/api/public')).json()); } catch (e) { manualStart = ''; }
    $('manual-frame').src = manualStart || 'about:blank';
  }
});
$('manual-home').addEventListener('click', () => { if (manualStart) $('manual-frame').src = manualStart; });
$('manual-close').addEventListener('click', closeManual);
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeManual(); });
$('theme-toggle').addEventListener('click', () => window.CFTheme.toggle());
$('fs-toggle').addEventListener('click', () => {
  if (document.fullscreenElement) document.exitFullscreen();
  else document.documentElement.requestFullscreen().catch(() => {});
});

$('speed').addEventListener('input', e => { $('speed-val').textContent = `${parseFloat(e.target.value).toFixed(2)} m/s`; });
$('btn-takeoff').addEventListener('click', () => send({ type: 'takeoff', drone: selected }));
$('btn-land').addEventListener('click', () => send({ type: 'land', drone: selected }));
$('btn-kill').addEventListener('click', () => send({ type: 'kill', drone: selected }));
$('emergency').addEventListener('click', () => send({ type: 'emergency' }));
$('connect-all').addEventListener('click', () => send({ type: 'connect_all' }));
$('scan').addEventListener('click', () => send({ type: 'scan' }));
$('scan-deep').addEventListener('click', () => send({ type: 'scan', thorough: true }));
const MOTOR_WARNING = 'De motoren gaan één voor één kort draaien.\n\nStaan de drones plat op de grond en is er niets bij de propellers?';
$('check-all').addEventListener('click', () => {
  if (confirm(MOTOR_WARNING)) send({ type: 'check_all', motor_test: true });
});
$('btn-motor').addEventListener('click', () => {
  if (confirm(MOTOR_WARNING)) send({ type: 'motor_test', drone: selected });
});
document.addEventListener('click', e => {
  const add = e.target.closest('[data-add]');
  if (add) send({ type: 'add_found', uri: add.dataset.add });
});
$('btn-check').addEventListener('click', () => send({ type: 'preflight', drone: selected }));
$('btn-proptest').addEventListener('click', () => send({ type: 'prop_test', drone: selected }));
$('btn-arm').addEventListener('click', () => send({ type: 'arm', drone: selected }));
$('btn-disarm').addEventListener('click', () => send({ type: 'disarm', drone: selected }));
$('btn-reset').addEventListener('click', () => send({ type: 'reset_estimator', drone: selected }));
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

// Een fout in de pagina zelf zichtbaar maken (anders ziet niemand waarom iets ontbreekt)
function showPageError(text) {
  try { addLog({ t: Date.now() / 1000, level: 'error', text: `Fout in de pagina: ${text}` }); } catch (e) { /* ok */ }
}
window.addEventListener('error', e => showPageError(e.message));
window.addEventListener('unhandledrejection', e => showPageError(String(e.reason)));
