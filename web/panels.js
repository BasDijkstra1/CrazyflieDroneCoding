// Instellingen, eerdere vluchten en het afspelen van een vlucht op de live kaart.

import { showVersion } from './version.js';
import { tell } from './dialog.js';
import { loadMode } from './mode.js';

let ctx = null;
let schema = null;
let player = null;

const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

export function initPanels(c) {
  ctx = c;
  const { $ } = ctx;
  $('open-settings').addEventListener('click', openSettings);
  $('open-sessions').addEventListener('click', openSessions);
  $('settings-add').addEventListener('click', async () => {
    const n = $('settings-drones').children.length;
    if (schema && n >= schema.drone_max) {
      await tell(schema.drone_max < 2
        ? 'Meerdere drones gebruiken staat uit: er kan maar één drone in de lijst. Een beheerder zet dit aan op de admin-pagina.'
        : `Er kunnen hoogstens ${schema.drone_max} drones in de lijst.`);
      return;
    }
    addDroneRow();
  });
  document.querySelectorAll('[data-stab]').forEach(b => b.addEventListener('click', () => showSettingsTab(b.dataset.stab)));
  $('settings-save').addEventListener('click', saveSettings);
  // Standaardwaarden: alles terug, behalve de drones (anders verdwijnt je eigen drone uit de lijst)
  $('settings-defaults').addEventListener('click', () => fillSettings({ ...schema.defaults, drones: readSettings().drones }));
  $('replay-close').addEventListener('click', stopReplay);
  $('replay-play').addEventListener('click', () => {
    if (!player) return;
    if (player.t >= player.end) seek(0);
    player.playing = !player.playing;
  });
  $('replay-pos').addEventListener('input', e => { if (player) seek(parseFloat(e.target.value)); });
  document.querySelectorAll('#replay-speed button').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('#replay-speed button').forEach(x => x.classList.toggle('active', x === b));
    if (player) player.speed = Number(b.dataset.speed);
  }));
}

// ------------------------------------------------------------ instellingen

async function openSettings() {
  const { $ } = ctx;
  schema = await (await fetch('/api/settings')).json();
  fillSettings(schema.settings);
  showSettingsTab('general');
  $('settings-errors').classList.add('hidden');
  showVersion($('version-text'));
  $('settings').classList.remove('hidden');
}

// ---- tabblad Controller: alleen zichtbaar als er een controller verbonden is

let pad = null;          // laatste toestand van de controller (van de server)
let ctrlMap = null;      // indeling die nu in het tabblad staat
let ctrlBuiltFor = '';   // welke knoppen/sticks er in het tabblad staan

function showSettingsTab(tab) {
  const { $ } = ctx;
  if (tab === 'controller' && !pad) tab = 'general';
  document.querySelectorAll('[data-stab]').forEach(b => b.classList.toggle('active', b.dataset.stab === tab));
  $('settings-general').classList.toggle('hidden', tab !== 'general');
  $('settings-controller').classList.toggle('hidden', tab !== 'controller');
  if (tab === 'controller') buildController(true);
}

export function onGamepad(state) {
  const { $ } = ctx;
  pad = state || null;
  $('settings-tabs').classList.toggle('hidden', !pad);
  if (!pad && !$('settings-controller').classList.contains('hidden')) showSettingsTab('general');
  if (pad && !$('settings-controller').classList.contains('hidden')) buildController(false);
}

function buildController(force) {
  const { $ } = ctx;
  if (!pad || !schema) return;
  const key = JSON.stringify([Object.keys(pad.axes), Object.keys(pad.buttons)]);
  if (force || key !== ctrlBuiltFor || !ctrlMap) {
    ctrlBuiltFor = key;
    ctrlMap = ctrlMap || JSON.parse(JSON.stringify(schema.settings.CONTROLLER || { axes: {}, buttons: {} }));
    const acts = schema.controller_actions;
    const options = (list, value) => Object.entries(list).map(([k, l]) =>
      `<option value="${k}" ${k === value ? 'selected' : ''}>${esc(l)}</option>`).join('');
    $('ctrl-name').textContent = pad.name;
    $('ctrl-axes').innerHTML = Object.keys(pad.axes).map(n => {
      const m = ctrlMap.axes[n] || { action: 'none', invert: false };
      return `<div class="ctrl-row" data-axis="${n}"><span class="lamp"></span>
        <div><div>${esc(pad.axis_names[n] || 'As ' + n)} <span class="muted small">(as ${n})</span></div><div class="meter"><i></i></div></div>
        <select class="select">${options(acts.axes, m.action)}</select>
        <label><input type="checkbox" ${m.invert ? 'checked' : ''}> omkeren</label></div>`;
    }).join('');
    $('ctrl-buttons').innerHTML = Object.keys(pad.buttons).map(n => {
      const a = ctrlMap.buttons[n] || 'none';
      return `<div class="ctrl-row" data-button="${n}"><span class="lamp"></span>
        <div>${esc(pad.button_names[n] || 'Knop ' + n)} <span class="muted small">(knop ${n})</span></div>
        <select class="select">${options(acts.buttons, a)}</select><span></span></div>`;
    }).join('');
    $('settings-controller').querySelectorAll('select, input').forEach(el => el.addEventListener('change', readController));
  }
  // live: wat er nu ingedrukt of bewogen wordt
  $('ctrl-axes').querySelectorAll('[data-axis]').forEach(row => {
    const v = pad.axes[row.dataset.axis] || 0;
    row.classList.toggle('live', Math.abs(v) > 0.3);
    const bar = row.querySelector('.meter i');
    bar.style.left = `${50 + Math.min(v, 0) * 50}%`;
    bar.style.width = `${Math.abs(v) * 50}%`;
  });
  $('ctrl-buttons').querySelectorAll('[data-button]').forEach(row =>
    row.classList.toggle('live', !!pad.buttons[row.dataset.button]));
}

function readController() {
  const { $ } = ctx;
  const m = { axes: {}, buttons: {} };
  $('ctrl-axes').querySelectorAll('[data-axis]').forEach(row => {
    const action = row.querySelector('select').value;
    if (action !== 'none') m.axes[row.dataset.axis] = { action, invert: row.querySelector('input').checked };
  });
  $('ctrl-buttons').querySelectorAll('[data-button]').forEach(row => {
    const action = row.querySelector('select').value;
    if (action !== 'none') m.buttons[row.dataset.button] = action;
  });
  // Knoppen en sticks die nu niet te zien zijn, houden hun indeling
  for (const [k, v] of Object.entries((ctrlMap || {}).axes || {})) if (!(k in (pad?.axes || {}))) m.axes[k] = v;
  for (const [k, v] of Object.entries((ctrlMap || {}).buttons || {})) if (!(k in (pad?.buttons || {}))) m.buttons[k] = v;
  ctrlMap = m;
}

function fillSettings(s) {
  const { $ } = ctx;
  ctrlMap = JSON.parse(JSON.stringify(s.CONTROLLER || { axes: {}, buttons: {} }));
  ctrlBuiltFor = '';
  if (!$('settings-controller').classList.contains('hidden')) buildController(true);
  const limits = schema.limits || {};
  // De groep Vlucht hoort bij de missie (Mapping); staat Mapping uit, dan is hij niet nodig
  $('settings-form').innerHTML = schema.schema.filter(g => schema.mapping || g.group !== 'Vlucht').map(g => `
    <div class="sgroup"><h4>${esc(g.group)}</h4><div class="sgrid">${g.fields.map(([key, label, unit, lo, hi, step]) => {
      let input, hint = '';
      if (typeof s[key] === 'boolean') {
        input = `<select data-key="${key}" data-bool="1"><option value="0" ${s[key] ? '' : 'selected'}>Nee</option>` +
          `<option value="1" ${s[key] ? 'selected' : ''}>Ja</option></select>`;
      } else if (key === 'CODE_MODE') {
        input = `<select data-key="${key}">${Object.entries(schema.code_modes).map(([k, m]) =>
            `<option value="${k}" ${k === s[key] ? 'selected' : ''}>${esc(m.label)}</option>`).join('')}</select>` +
          `<small class="lim" id="code-mode-info">${esc((schema.code_modes[s[key]] || {}).info || '')}</small>`;
      } else if (key === 'PATTERN') {
        input = `<select data-key="${key}">${Object.entries(schema.patterns).map(([k, l]) =>
            `<option value="${k}" ${k === s[key] ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select>`;
      } else {
        // Grenzen met een plafond van Admin: het veld kan niet verder dan dat plafond.
        const lim = limits[key];
        if (lim) {
          if (lim.kind === 'max') { hi = Math.min(hi, lim.limit); hint = `hoogstens ${lim.limit} ${lim.unit} (Admin)`; }
          else { lo = Math.max(lo, lim.limit); hint = `minstens ${lim.limit} ${lim.unit} (Admin)`; }
        }
        input = `<input data-key="${key}" type="number" min="${lo}" max="${hi}" step="${step}" value="${s[key]}">`;
      }
      return `<label>${esc(label)}${unit ? ` (${esc(unit)})` : ''}${input}${hint ? `<small class="lim">${esc(hint)}</small>` : ''}</label>`;
    }).join('')}</div></div>`).join('');
  const modeSel = $('settings-form').querySelector('[data-key="CODE_MODE"]');
  if (modeSel) modeSel.addEventListener('change', () => {
    $('code-mode-info').textContent = (schema.code_modes[modeSel.value] || {}).info || '';
  });
  $('settings-drones').innerHTML = '';
  s.drones.forEach(d => addDroneRow(d));
}

function addDroneRow(d) {
  const { $ } = ctx;
  const body = $('settings-drones');
  if (!d) {
    const used = [...body.querySelectorAll('[data-f=name]')].map(i => i.value);
    const name = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('').find(l => !used.includes(l)) || 'X';
    const n = body.children.length;
    d = { name, uri: `radio://0/80/2M/E7E7E7E70${n + 1}`, height: 0.4 + 0.2 * (n % 3), start: [0.5, 1.0 + n], start_yaw: 0 };
  }
  const tr = document.createElement('tr');
  tr.innerHTML = `
    <td><input data-f="name" value="${esc(d.name)}" maxlength="12"></td>
    <td><input data-f="uri" value="${esc(d.uri)}" spellcheck="false"></td>
    <td><input data-f="height" type="number" step="0.05" value="${d.height}"></td>
    <td><input data-f="x" type="number" step="0.05" value="${d.start[0]}"></td>
    <td><input data-f="y" type="number" step="0.05" value="${d.start[1]}"></td>
    <td><input data-f="yaw" type="number" step="5" value="${d.start_yaw ?? 0}"></td>
    <td><button class="btn btn-sm btn-ghost" title="Weghalen">✕</button></td>`;
  tr.querySelector('button').addEventListener('click', () => tr.remove());
  body.appendChild(tr);
}

function readSettings() {
  const { $ } = ctx;
  const s = {};
  $('settings-form').querySelectorAll('[data-key]').forEach(el => {
    s[el.dataset.key] = el.dataset.bool ? el.value === '1' : el.tagName === 'SELECT' ? el.value : parseFloat(el.value);
  });
  s.CONTROLLER = ctrlMap || schema.settings.CONTROLLER;
  s.drones = [...$('settings-drones').children].map(tr => {
    const f = k => tr.querySelector(`[data-f=${k}]`).value.trim();
    return { name: f('name'), uri: f('uri'), height: parseFloat(f('height')),
             start: [parseFloat(f('x')), parseFloat(f('y'))], start_yaw: parseFloat(f('yaw')) || 0 };
  });
  return s;
}

async function saveSettings() {
  const { $ } = ctx;
  const res = await (await fetch('/api/settings', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(readSettings()),
  })).json();
  const box = $('settings-errors');
  if (res.ok) {
    loadMode();
    box.classList.add('hidden');
    $('settings').classList.add('hidden');
  } else {
    box.innerHTML = res.errors.map(e => `<div>${esc(e)}</div>`).join('');
    box.classList.remove('hidden');
  }
}

// ------------------------------------------------------------ eerdere vluchten

async function openSessions() {
  const { $ } = ctx;
  const list = $('sessions-list');
  list.innerHTML = '<div class="empty">Laden…</div>';
  $('sessions').classList.remove('hidden');
  const sessions = await (await fetch('/api/sessions')).json();
  if (!sessions.length) { list.innerHTML = '<div class="empty">Nog geen vluchten opgeslagen</div>'; return; }
  list.innerHTML = sessions.map(s => {
    const when = s.started ? new Date(s.started * 1000).toLocaleString('nl-NL') : s.name;
    const cov = s.coverage != null ? ` · dekking ${(s.coverage * 100).toFixed(0)} %` : '';
    const png = s.files.find(f => f.name === 'kaart.png');
    return `<div class="session">
      <div><b>${esc(when)}</b>${s.sim ? ' <span class="badge">simulatie</span>' : ''}
        <div class="meta">Drones ${esc(s.drones.join(', '))}${cov}${s.reason ? ` · ${esc(s.reason)}` : ''}</div></div>
      <div class="btn-row">${png ? `<button class="btn btn-sm" data-map="${png.url}">Kaart</button>` : ''}
        <button class="btn btn-sm btn-primary" data-replay="${esc(s.name)}">Afspelen</button></div>
      <div class="files">${s.files.map(f => `<a href="${f.url}" target="_blank" download>${esc(f.name)}</a>`).join('')}</div>
    </div>`;
  }).join('');
}

// ------------------------------------------------------------ afspelen

export async function startReplay(name) {
  const { $, map, colors } = ctx;
  const res = await fetch(`/api/sessions/${encodeURIComponent(name)}`);
  const data = await res.json();
  if (data.error) { await tell(data.error); return; }
  const names = Object.keys(data.drones);
  const palette = ['#4ea7fc', '#f2994a', '#bb87fc', '#4cb782'];
  const replayColors = {};
  names.forEach((n, i) => { replayColors[n] = colors[n] || palette[i % palette.length]; });
  const [L, W] = data.room;
  const cfg = ctx.getCfg();
  map.configure({
    map: { min: [-0.5, -0.5], max: [L + 0.5, W + 0.5] },
    room: [0, 0, L, W], margin: cfg ? cfg.margin : 0.3,
    max_range: cfg ? cfg.max_range : 2.0,
    drones: Object.fromEntries(names.map(n => [n, { zone: data.zones[n] || [0, W] }])),
  }, replayColors);
  const end = Math.max(0, ...names.map(n => { const r = data.drones[n]; return r.length ? r[r.length - 1][0] : 0; }));
  player = { data, names, end, t: 0, idx: {}, playing: true, speed: 1, last: performance.now() };
  ctx.setReplay(player);
  $('replay-pos').max = end;
  $('replay-bar').classList.remove('hidden');
  $('map-mode').classList.remove('hidden');
  $('map-mode').textContent = `afspelen ${name}`;
  seek(0);
  requestAnimationFrame(tick);
}

export function stopReplay() {
  if (!player) return;
  const { $ } = ctx;
  player = null;
  $('replay-bar').classList.add('hidden');
  $('map-mode').classList.add('hidden');
  ctx.map.clear();
  ctx.setReplay(null);
}

function feed(upto) {
  const { map } = ctx;
  const k = player.data.keys;
  for (const n of player.names) {
    const rows = player.data.drones[n];
    let i = player.idx[n] || 0;
    while (i < rows.length && rows[i][0] <= upto) {
      const r = Object.fromEntries(k.map((key, j) => [key, rows[i][j]]));
      map.update(n, { x: r.x, y: r.y, z: r.z ?? 0, yaw: r.yaw ?? 0, status: 'mission',
        ranges: { front: r.front, back: r.back, left: r.left, right: r.right, up: r.up } });
      i++;
    }
    player.idx[n] = i;
  }
}

function seek(t) {
  ctx.map.clear();
  player.idx = {};
  player.t = Math.max(0, Math.min(t, player.end));
  feed(player.t);
}

function tick(now) {
  if (!player) return;
  const { $ } = ctx;
  const dt = (now - player.last) / 1000;
  player.last = now;
  if (player.playing) {
    player.t = Math.min(player.end, player.t + dt * player.speed);
    feed(player.t);
    if (player.t >= player.end) player.playing = false;
  }
  $('replay-pos').value = player.t;
  $('replay-time').textContent = `${player.t.toFixed(0)} s`;
  $('replay-play').textContent = player.playing ? 'Pauze' : 'Afspelen';
  requestAnimationFrame(tick);
}
