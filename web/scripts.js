// Python-editor: scripts schrijven, opslaan en uitvoeren, met console en noodstop.
import { ask, tell } from './dialog.js';
import { getMode, onMode } from './mode.js';
import { initLessons } from './lessons.js';

const $ = id => document.getElementById(id);
const KEYWORDS = new Set(('False None True and as assert async await break class continue def del elif else ' +
  'except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield').split(' '));
const BUILTINS = new Set('print len range int float str list dict set tuple open enumerate zip min max abs round sum sorted isinstance'.split(' '));
const TOKEN = /(#[^\n]*)|("""[\s\S]*?(?:"""|$)|'''[\s\S]*?(?:'''|$)|"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?)|\b(\d+(?:\.\d+)?)\b|\b([A-Za-z_]\w*)\b/g;

const esc = s => s.replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));

function highlight(code) {
  let out = '', last = 0, m;
  TOKEN.lastIndex = 0;
  while ((m = TOKEN.exec(code))) {
    out += esc(code.slice(last, m.index));
    const t = esc(m[0]);
    if (m[1]) out += `<i class="tk-c">${t}</i>`;
    else if (m[2]) out += `<i class="tk-s">${t}</i>`;
    else if (m[3]) out += `<i class="tk-n">${t}</i>`;
    else if (KEYWORDS.has(m[4])) out += `<i class="tk-k">${t}</i>`;
    else if (BUILTINS.has(m[4])) out += `<i class="tk-b">${t}</i>`;
    else out += t;
    last = TOKEN.lastIndex;
  }
  return out + esc(code.slice(last));
}

const NEW_TEMPLATE = `"""Nieuw script."""
import cf_script

print("Drones:", cf_script.drones())
`;

const FLIGHT_TEMPLATE = `"""Mijn eerste vlucht: opstijgen, iets doen en landen.
Niveau: makkelijk."""
import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.positioning.motion_commander import MotionCommander

import cf_script

cf_script.stop_if_sim()
cflib.crtp.init_drivers()
URI = cf_script.uri("A")

with SyncCrazyflie(URI, cf=Crazyflie(rw_cache=cf_script.cache())) as scf:
    scf.cf.platform.send_arming_request(True)
    time.sleep(1.0)
    with MotionCommander(scf, default_height=0.4) as mc:
        # Zet hier je bouwstenen neer, bijvoorbeeld mc.forward(0.3)
        time.sleep(2)
print("Klaar")
`;

// Bouwstenen voor de modus Makkelijk: één klik zet de regel(s) op de plek van de cursor.
const BLOCKS = [
  ['Vooruit', 'mc.forward(0.3)'], ['Achteruit', 'mc.back(0.3)'], ['Links', 'mc.left(0.3)'], ['Rechts', 'mc.right(0.3)'],
  ['Omhoog', 'mc.up(0.2)'], ['Omlaag', 'mc.down(0.2)'], ['Draai links', 'mc.turn_left(90)'], ['Draai rechts', 'mc.turn_right(90)'],
  ['Wacht 1 s', 'time.sleep(1)'], ['Print', 'print("Hallo")'],
  ['Herhaal 3x', 'for i in range(3):\n    mc.forward(0.2)\n    mc.back(0.2)'],
];

// Uitleg bij de meest voorkomende foutmeldingen (alleen in de modus Makkelijk)
const HINTS = [
  [/IndentationError|unexpected indent|expected an indented block/, 'Regels die bij elkaar horen staan even ver naar rechts. Gebruik de Tab-toets: 4 spaties per niveau.'],
  [/SyntaxError/, 'Er staat iets verkeerd getypt. Kijk bij het regelnummer in de melding: mist er een dubbele punt, haakje of aanhalingsteken?'],
  [/NameError: name '([^']+)'/, m => `Python kent '${m[1]}' niet. Typfout? Of staat er een regel die het eerst moet maken, zoals een import?`],
  [/ModuleNotFoundError|ImportError/, 'Dit onderdeel is niet gevonden. Controleer de naam achter import.'],
  [/TypeError/, 'Je geeft een verkeerd soort waarde mee, bijvoorbeeld tekst waar een getal hoort.'],
  [/ZeroDivisionError/, 'Je deelt door nul. Controleer het getal waardoor je deelt.'],
];

let send = () => {};
let current = null;
let saved = '';
let running = false;
let startedAt = 0;
let timer = null;

const area = () => $('code');

function render() {
  const code = area().value;
  $('code-hl').innerHTML = highlight(code) + '\n';
  const n = code.split('\n').length;
  $('code-gutter').textContent = Array.from({ length: n }, (_, i) => i + 1).join('\n');
  syncScroll();
  updateButtons();
}

function syncScroll() {
  const a = area();
  $('code-hl').scrollTop = a.scrollTop; $('code-hl').scrollLeft = a.scrollLeft;
  $('code-gutter').scrollTop = a.scrollTop;
}

function dirty() { return current !== null && area().value !== saved; }

function updateButtons() {
  const has = current !== null;
  $('sc-save').disabled = !has || !dirty();
  $('sc-run').disabled = !has || running;
  $('sc-sim-run').disabled = !has || running;
  $('sc-stop').disabled = !running;
  const m = meta[current] || {};
  $('sc-delete').disabled = !has || running || (m.standard && !m.modified);
  $('sc-delete').textContent = m.standard ? 'Terugzetten' : 'Verwijderen';
  $('sc-delete').title = m.standard ? 'Terug naar het standaard script' : 'Dit script verwijderen';
  $('sc-name').textContent = has ? current + (dirty() ? ' •' : '') : 'Geen script gekozen';
  const pill = $('sc-state');
  pill.textContent = running ? 'draait' : 'gestopt';
  pill.className = 'pill ' + (running ? 'live' : '');
}

async function api(path, opts) {
  const r = await fetch(path, opts);
  return r.json();
}

let meta = {};
let allScripts = [];
const RANK = { makkelijk: 0, normaal: 1, expert: 2 };
const MODE_RANK = { easy: 0, normal: 1, expert: 2 };

// Wat de modus laat zien: standaard scripts boven het niveau van de modus zijn verborgen.
// Eigen en aangepaste scripts, en het script dat open staat, zie je altijd.
function renderList() {
  const rank = MODE_RANK[getMode()];
  const shown = allScripts.filter(s => !s.standard || s.modified || s.name === current || RANK[s.level] <= rank);
  const hidden = allScripts.length - shown.length;
  $('sc-list').innerHTML = shown.map(s =>
    `<button class="sc-item ${s.name === current ? 'active' : ''}" data-name="${esc(s.name)}" title="Niveau: ${esc(s.level || 'normaal')}">${esc(s.name)}` +
    (s.standard ? `<span class="sc-tag">${s.modified ? 'aangepast' : 'standaard'}</span>` : '') + '</button>').join('')
    || '<div class="muted small pad-text">Nog geen scripts. Maak er een met “Nieuw”.</div>';
  const note = $('sc-hidden');
  note.classList.toggle('hidden', !hidden);
  note.textContent = hidden ? `${hidden} ${hidden === 1 ? 'script is' : 'scripts zijn'} verborgen in deze modus (Instellingen > Coderen).` : '';
}

async function refreshList(select) {
  const data = await api('/api/scripts');
  allScripts = data.scripts;
  meta = Object.fromEntries(data.scripts.map(s => [s.name, s]));
  renderList();
  if (select) await openScript(select, true);
  return data;
}

async function openScript(name, force) {
  if (!force && dirty() && !(await ask('Er zijn niet-opgeslagen wijzigingen. Toch doorgaan?'))) return;
  const d = await api('/api/scripts/' + encodeURIComponent(name));
  if (d.error) { await tell(d.error); return; }
  current = name; saved = d.code; area().value = d.code; area().disabled = false;
  renderList();
  render();
}

async function save() {
  if (current === null) return true;
  const r = await api('/api/scripts/' + encodeURIComponent(current), {
    method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: area().value }),
  });
  if (!r.ok) { line('err', r.error || 'Opslaan mislukt'); return false; }
  saved = area().value; updateButtons();
  return true;
}

async function run(freeRadio, simulate) {
  if (current === null || running) return;
  if (!simulate && !freeRadio && getMode() === 'easy' &&
      !(await ask('Je laat de echte drone vliegen.\n\nStaat hij vrij, met genoeg ruimte om zich heen? Probeer het eerst met Simuleren.', { ok: 'Vliegen' }))) return;
  if (simulate) { simTrailReset(); $('sc-sim').classList.remove('hidden'); drawSim(); }
  const r = await api('/api/script-run', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name: current, code: area().value, free_radio: !!freeRadio,
                           simulate: !!simulate, world: $('sc-world').value }),
  });
  saved = area().value; updateButtons();
  if (r.needs_disconnect) {
    if (await ask(`${r.error}\n\nVerbinding met drone ${r.needs_disconnect.join(', ')} nu sluiten en het script starten?`)) run(true);
  } else if (!r.ok) {
    line('err', r.error);
  }
}

function line(kind, text, t) {
  const el = document.createElement('div');
  el.className = 'cl cl-' + kind;
  el.textContent = (t !== undefined ? `[${t.toFixed(1).padStart(5)}s] ` : '') + text;
  const box = $('console');
  const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
  box.appendChild(el);
  if (kind === 'err' && getMode() === 'easy') {
    for (const [re, tip] of HINTS) {
      const m = (text || '').match(re);
      if (m) {
        const tipEl = document.createElement('div');
        tipEl.className = 'cl cl-tip';
        tipEl.textContent = 'Tip: ' + (typeof tip === 'function' ? tip(m) : tip);
        box.appendChild(tipEl);
        break;
      }
    }
  }
  while (box.childElementCount > 1000) box.firstChild.remove();
  if (atBottom) box.scrollTop = box.scrollHeight;
}

function setRunning(on, started) {
  running = on;
  clearInterval(timer);
  if (on) {
    startedAt = started || Date.now();
    timer = setInterval(() => { $('sc-time').textContent = `${((Date.now() - startedAt) / 1000).toFixed(0)} s`; }, 500);
  } else {
    $('sc-time').textContent = '';
  }
  updateButtons();
}

// ---- Simulatie: bovenaanzicht van de nagebootste drone (zie sim_cflib/cflib/_wereld.py)

let simState = null;

function simTrailReset() { simState = null; $('sc-sim-info').textContent = 'starten…'; }

function cssVar(name, fallback) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
}

function drawSim() {
  const c = $('sc-sim-canvas');
  if (!c || $('sc-sim').classList.contains('hidden')) return;
  const dpr = window.devicePixelRatio || 1;
  const w = c.clientWidth, h = c.clientHeight;
  if (!w || !h) return;
  c.width = w * dpr; c.height = h * dpr;
  const g = c.getContext('2d');
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, w, h);
  const s = simState;
  const room = s ? s.room : [4.5, 3.5];
  const pad = 18;
  const scale = Math.min((w - 2 * pad) / room[0], (h - 2 * pad) / room[1]);
  const ox = (w - room[0] * scale) / 2, oy = (h + room[1] * scale) / 2;
  const P = (x, y) => [ox + x * scale, oy - y * scale];      // y omhoog op het scherm
  const muted = cssVar('--muted', '#8a8f98'), border = cssVar('--border-strong', '#3a3d44');
  // raster per halve meter
  g.strokeStyle = border; g.globalAlpha = 0.35; g.lineWidth = 1;
  for (let x = 0; x <= room[0] + 1e-6; x += 0.5) { const [a, b] = P(x, 0), [, d] = P(x, room[1]); g.beginPath(); g.moveTo(a, b); g.lineTo(a, d); g.stroke(); }
  for (let y = 0; y <= room[1] + 1e-6; y += 0.5) { const [a, b] = P(0, y), [e] = P(room[0], y); g.beginPath(); g.moveTo(a, b); g.lineTo(e, b); g.stroke(); }
  g.globalAlpha = 1;
  // muren
  g.strokeStyle = muted; g.lineWidth = 2;
  const [rx, ry] = P(0, room[1]); g.strokeRect(rx, ry, room[0] * scale, room[1] * scale);
  if (!s) return;
  // obstakels
  g.fillStyle = 'rgba(242, 153, 74, 0.35)'; g.strokeStyle = '#f2994a'; g.lineWidth = 1.5;
  for (const [x0, y0, x1, y1] of s.boxes) {
    const [a, b] = P(x0, y1); g.fillRect(a, b, (x1 - x0) * scale, (y1 - y0) * scale); g.strokeRect(a, b, (x1 - x0) * scale, (y1 - y0) * scale);
  }
  // startplek
  const [sx, sy] = P(s.start[0], s.start[1]);
  g.strokeStyle = muted; g.lineWidth = 1; g.beginPath(); g.arc(sx, sy, 6, 0, Math.PI * 2); g.stroke();
  // gevlogen spoor
  if (s.trail.length > 1) {
    g.strokeStyle = cssVar('--accent-hi', '#828fff'); g.lineWidth = 2; g.beginPath();
    s.trail.forEach(([x, y], i) => { const [a, b] = P(x, y); i ? g.lineTo(a, b) : g.moveTo(a, b); });
    g.stroke();
  }
  // afstanden van de Multi-ranger
  const [dx, dy] = P(s.x, s.y);
  const dirs = { front: 0, left: 90, back: 180, right: -90 };
  g.setLineDash([4, 4]); g.lineWidth = 1;
  for (const [k, off] of Object.entries(dirs)) {
    const d = s.ranges[k];
    if (d === null || d === undefined) continue;
    const a = (s.yaw + off) * Math.PI / 180;
    g.strokeStyle = d < 0.4 ? '#eb5757' : d < 1 ? '#f2c94c' : '#4cb782';
    g.beginPath(); g.moveTo(dx, dy); g.lineTo(dx + Math.cos(a) * d * scale, dy - Math.sin(a) * d * scale); g.stroke();
  }
  g.setLineDash([]);
  // drone met neus
  const a = s.yaw * Math.PI / 180, r = Math.max(6, 0.08 * scale);
  g.fillStyle = s.crashed ? '#eb5757' : s.motors ? cssVar('--accent', '#5e6ad2') : muted;
  g.beginPath(); g.arc(dx, dy, r, 0, Math.PI * 2); g.fill();
  g.strokeStyle = '#fff'; g.lineWidth = 2;
  g.beginPath(); g.moveTo(dx, dy); g.lineTo(dx + Math.cos(a) * r * 1.6, dy - Math.sin(a) * r * 1.6); g.stroke();
  $('sc-sim-info').textContent = (s.crashed ? 'BOTSING · ' : '') +
    `x ${s.x.toFixed(2)} m · y ${s.y.toFixed(2)} m · hoogte ${s.z.toFixed(2)} m` + (s.armed ? ' · gearmd' : '');
}

window.addEventListener('resize', () => drawSim());

export function onScriptMessage(msg) {
  if (msg.type === 'script_sim') {
    simState = msg.state;
    $('sc-sim').classList.remove('hidden');
    drawSim();
    return;
  }
  if (msg.type === 'script_status') {
    $('console').innerHTML = '';
    (msg.log || []).forEach(l => line(l.kind, l.text, l.t));
    setRunning(!!msg.running);
    return;
  }
  if (msg.lines) {                         // pakketje regels uit het script
    msg.lines.forEach(l => line(l.kind, l.text, l.t));
    return;
  }
  line(msg.kind, msg.text, msg.kind === 'start' ? undefined : msg.t);
  if (msg.kind === 'start') {
    setRunning(true);
    window.dispatchEvent(new CustomEvent('cf-script', { detail: { event: 'start' } }));
  } else if (msg.kind === 'exit') {
    setRunning(false);
    window.dispatchEvent(new CustomEvent('cf-script', { detail: { event: 'exit', ok: (msg.text || '').startsWith('✓'), stopped: (msg.text || '').startsWith('■') } }));
  } else if (msg.kind === 'err') {
    const emergency = (msg.text || '').startsWith('NOODSTOP');
    window.dispatchEvent(new CustomEvent('cf-script', { detail: { event: emergency ? 'emergency' : 'error' } }));
  }
}

// Een bouwsteen op een nieuwe regel onder de huidige, met dezelfde inspringing
function insertBlock(code) {
  const a = area();
  if (a.disabled) { tell('Kies eerst een script, of maak een nieuw script met “Nieuw”.'); return; }
  const pos = a.selectionStart;
  const lineStart = a.value.lastIndexOf('\n', pos - 1) + 1;
  let lineEnd = a.value.indexOf('\n', pos);
  if (lineEnd < 0) lineEnd = a.value.length;
  const ln = a.value.slice(lineStart, lineEnd);
  let indent = ln.match(/^ */)[0];
  if (/:\s*$/.test(ln)) indent += '    ';
  const text = code.split('\n').map(l => indent + l).join('\n');
  const blank = ln.trim() === '';
  if (blank) a.setRangeText(text, lineStart, lineEnd, 'end');
  else a.setRangeText('\n' + text, lineEnd, lineEnd, 'end');
  a.focus();
  render();
}

function showPos() {
  const a = area();
  const before = a.value.slice(0, a.selectionStart);
  const row = before.split('\n').length, col = before.length - before.lastIndexOf('\n');
  $('sc-pos').textContent = `Regel ${row}, kolom ${col}`;
}

function insertAtCursor(text) {
  const a = area();
  a.setRangeText(text, a.selectionStart, a.selectionEnd, 'end');
}

function onKey(e) {
  const a = area();
  if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); save(); return; }
  if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key === 'Enter') { e.preventDefault(); run(false, true); return; }
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); run(); return; }
  if (e.key === 'Tab') {
    e.preventDefault();
    if (e.shiftKey) {
      const start = a.value.lastIndexOf('\n', a.selectionStart - 1) + 1;
      if (a.value.startsWith('    ', start)) {
        a.setRangeText('', start, start + 4, 'preserve');
        a.selectionStart = a.selectionEnd = Math.max(start, a.selectionStart - 4);
      }
    } else insertAtCursor('    ');
    render();
  } else if (e.key === 'Enter' && a.selectionStart === a.selectionEnd) {
    const before = a.value.slice(0, a.selectionStart);
    const ln = before.slice(before.lastIndexOf('\n') + 1);
    let indent = ln.match(/^ */)[0];
    if (/:\s*$/.test(ln)) indent += '    ';
    if (indent) { e.preventDefault(); insertAtCursor('\n' + indent); render(); }
  }
}

async function createNew() {
  let name = await ask('Naam van het nieuwe script (bijv. mijn_vlucht.py):', { input: '', ok: 'Maken' });
  if (!name) return;
  name = name.trim();
  if (!name.endsWith('.py')) name += '.py';
  if (meta[name]) {                         // bestaat al: niet overschrijven met een leeg sjabloon
    await tell(`Er is al een script ${name}. Kies een andere naam.`);
    return;
  }
  const r = await api('/api/scripts/' + encodeURIComponent(name), {
    method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: getMode() === 'easy' ? FLIGHT_TEMPLATE : NEW_TEMPLATE }),
  });
  if (!r.ok) { await tell(r.error); return; }
  await refreshList(name);
}

export function initScripts(ctx) {
  send = ctx.send;
  area().disabled = true;
  area().addEventListener('input', render);
  area().addEventListener('scroll', syncScroll);
  area().addEventListener('keydown', onKey);
  ['keyup', 'click', 'input'].forEach(ev => area().addEventListener(ev, showPos));
  $('sc-blocks').insertAdjacentHTML('beforeend', BLOCKS.map(([label, code], i) => `<button type="button" class="blk" data-i="${i}" title="${esc(code)}">${esc(label)}</button>`).join(''));
  $('sc-blocks').addEventListener('click', e => { const b = e.target.closest('.blk'); if (b) insertBlock(BLOCKS[Number(b.dataset.i)][1]); });
  onMode(() => renderList());
  initLessons({ openScript: name => openScript(name) });
  $('sc-list').addEventListener('click', e => { const b = e.target.closest('.sc-item'); if (b) openScript(b.dataset.name); });
  $('sc-new').addEventListener('click', createNew);
  $('sc-save').addEventListener('click', save);
  $('sc-run').addEventListener('click', () => run());
  $('sc-sim-run').addEventListener('click', () => run(false, true));
  $('sc-sim-close').addEventListener('click', () => $('sc-sim').classList.add('hidden'));
  $('sc-stop').addEventListener('click', () => api('/api/script-stop', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }));
  $('sc-estop').addEventListener('click', () => send({ type: 'emergency' }));
  $('sc-clear').addEventListener('click', () => { $('console').innerHTML = ''; });
  $('sc-delete').addEventListener('click', async () => {
    const m = meta[current] || {};
    if (current === null || !(await ask(m.standard ? `${current} terugzetten naar het standaard script? Jouw aanpassingen gaan verloren.` : `Script ${current} verwijderen?`, { danger: true }))) return;
    const r = await api('/api/scripts/' + encodeURIComponent(current), { method: 'DELETE' });
    if (!r.ok) { await tell(r.error); return; }
    const keep = m.standard ? current : null;
    current = null; saved = ''; area().value = ''; area().disabled = true;
    await refreshList(keep); render();
  });
  window.addEventListener('beforeunload', e => { if (dirty()) e.preventDefault(); });
  refreshList().then(d => { if (d.scripts.length) openScript(d.scripts[0].name, true); });
  render();
}
