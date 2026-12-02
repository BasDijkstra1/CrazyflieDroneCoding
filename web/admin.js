// Admin-pagina: inloggen, instellingen, radio-adressen, wachtwoord wijzigen.

import { showVersion } from './version.js';
import { ask } from './dialog.js';
import { createAudio } from './buzz-audio.js';

const $ = id => document.getElementById(id);
const post = (url, data) => fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(data || {}) }).then(r => r.json().catch(() => ({ ok: false, error: 'Geen geldig antwoord van de server' })));

const TEXT = ['manual_url', 'bind_host', 'scripts_dir', 'buzz_provider', 'buzz_preset', 'buzz_sound_voice', 'buzz_scene_weights', 'buzz_model', 'buzz_ollama_url'];
const NUM = ['buzz_sound_volume','buzz_sound_pitch','buzz_hover_speed','buzz_hover_amplitude','buzz_rotor_speed','buzz_scale','buzz_tilt','buzz_scene_min','buzz_scene_max','buzz_talk_gap',
  'port', 'buzz_port', 'buzz_hint_level', 'buzz_activity', 'buzz_motion', 'script_max_seconds', 'limit_max_height', 'limit_max_speed',
  'limit_obstacle_min', 'limit_battery_min', 'limit_battery_takeoff_min'];
const SWITCH = ['mapping_enabled', 'multi_drone', 'takeoff_imu', 'buzz_enabled', 'buzz_reactions', 'buzz_surprises', 'buzz_sound','buzz_sound_cues','buzz_follow_cursor','buzz_blink','buzz_autonomous','buzz_welcome','buzz_ev_start','buzz_ev_ok','buzz_ev_error','buzz_ev_stop','buzz_ev_drone','buzz_ev_landed','buzz_ev_dizzy','buzz_ev_talk', 'auto_open_browser', 'fullscreen', 'clean_start'];

function show(el, kind, text) {
  el.textContent = text;
  el.className = 'msg ' + kind + (text ? '' : ' hidden');
}

function setSwitch(id, on) { const b = $(id); b.setAttribute('aria-checked', on ? 'true' : 'false'); b.classList.toggle('on', on); }
function getSwitch(id) { return $(id).getAttribute('aria-checked') === 'true'; }
SWITCH.forEach(id => $(id).addEventListener('click', () => setSwitch(id, !getSwitch(id))));

// ---------- inloggen

let managed = false;

async function init() {
  const st = await (await fetch('/api/admin/status')).json();
  managed = !!st.managed;
  if (st.logged_in) return load();
  $('auth').classList.remove('hidden');
  $('panels').classList.add('hidden');
  const first = !st.has_password;
  $('auth-title').textContent = first ? 'Kies een admin-wachtwoord' : 'Inloggen';
  $('auth-note').textContent = first
    ? 'Er is nog geen wachtwoord. Kies er een van minstens 8 tekens. Het wordt alleen als hash opgeslagen.'
    : '';
  $('auth-pw2-row').classList.toggle('hidden', !first);
  $('auth-btn').textContent = first ? 'Wachtwoord instellen' : 'Inloggen';
  $('auth-form').dataset.mode = first ? 'setup' : 'login';
  $('auth-pw').autocomplete = first ? 'new-password' : 'current-password';
  $('auth-pw').focus();
}

$('auth-form').addEventListener('submit', async e => {
  e.preventDefault();
  const err = $('auth-error');
  const setup = $('auth-form').dataset.mode === 'setup';
  if (!$('auth-pw').value) {
    err.textContent = 'Vul het wachtwoord in'; err.classList.remove('hidden'); $('auth-pw').focus(); return;
  }
  if (setup && $('auth-pw').value !== $('auth-pw2').value) {
    err.textContent = 'De twee wachtwoorden zijn niet gelijk'; err.classList.remove('hidden'); return;
  }
  $('auth-btn').disabled = true;
  const r = await post(setup ? '/api/admin/setup' : '/api/admin/login', { password: $('auth-pw').value });
  $('auth-btn').disabled = false;
  if (!r.ok) { err.textContent = r.error; err.classList.remove('hidden'); return; }
  $('auth-pw').value = ''; $('auth-pw2').value = ''; err.classList.add('hidden');
  $('auth').classList.add('hidden');
  load();
});

// In het paneel zit deze pagina in een laag: terug betekent die laag sluiten.
if (window.parent !== window) {
  // Terug naar het paneel = uitloggen, zodat een student daarna niet zomaar in Admin komt
  $('back').addEventListener('click', async e => {
    e.preventDefault();
    try { await post('/api/admin/logout'); } catch (x) { /* niet ingelogd: niets te doen */ }
    window.parent.postMessage('close-admin', location.origin);
  });
}
document.addEventListener('contextmenu', e => e.preventDefault());
$('logout').addEventListener('click', async () => { await post('/api/admin/logout'); location.reload(); });

// ---------- instellingen

async function load() {
  const r = await fetch('/api/admin/settings');
  if (r.status === 401) return init();
  const data = await r.json();
  const s = data.settings;
  [...TEXT, ...NUM].forEach(k => { $(k).value = s[k]; });
  SWITCH.forEach(k => setSwitch(k, !!s[k]));
  $('pw-managed').hidden = !managed;
  $('panels').classList.remove('hidden');
  $('logout').classList.remove('hidden');
  loadDrones();
  buildSceneTable();
}

$('save').addEventListener('click', async () => {
  const data = {};
  TEXT.forEach(k => { data[k] = $(k).value; });
  NUM.forEach(k => { data[k] = $(k).value; });
  SWITCH.forEach(k => { data[k] = getSwitch(k); });
  const r = await post('/api/admin/settings', data);
  show($('save-msg'), r.ok ? 'ok' : 'err', r.ok ? 'Opgeslagen. Poort en luisteradres werken na een herstart.' : (r.errors || [r.error]).join('\n'));
  if (r.ok) setTimeout(() => show($('save-msg'), 'ok', ''), 4000);
});

// ---------- drones

function parseUri(uri) {
  const m = /^radio:\/\/(\d+)\/(\d+)\/(250K|1M|2M)(?:\/([0-9A-Fa-f]{10}))?$/.exec(uri);
  return m ? { dongle: m[1], channel: m[2], rate: m[3], addr: (m[4] || 'E7E7E7E7E7').toUpperCase() } : null;
}
const buildUri = d => `radio://${d.dongle}/${d.channel}/${d.rate}/${d.addr}`;

async function loadDrones() {
  const data = await (await fetch('/api/admin/drones')).json();
  $('drones').innerHTML = '';
  data.drones.forEach(d => {
    const p = parseUri(d.uri) || { dongle: '0', channel: '80', rate: '2M', addr: 'E7E7E7E7E7' };
    const row = document.createElement('div');
    row.dataset.name = d.name;
    row.innerHTML = `
      <div class="drone-row">
        <div class="name">${d.name}</div>
        <label class="f"><span>Radio</span><input data-f="dongle" type="number" min="0" max="9" value="${p.dongle}"></label>
        <label class="f"><span>Kanaal</span><input data-f="channel" type="number" min="0" max="125" value="${p.channel}"></label>
        <label class="f"><span>Snelheid</span><select data-f="rate">${['250K', '1M', '2M'].map(r => `<option ${r === p.rate ? 'selected' : ''}>${r}</option>`).join('')}</select></label>
        <label class="f"><span>Adres (10 hex-tekens)</span><input data-f="addr" maxlength="10" spellcheck="false" value="${p.addr}"></label>
      </div>
      <div class="drone-uri"></div>`;
    $('drones').appendChild(row);
    const update = () => { row.querySelector('.drone-uri').textContent = buildUri(read(row)); };
    row.querySelectorAll('[data-f]').forEach(i => i.addEventListener('input', update));
    update();
  });
}
function read(row) {
  const o = {};
  row.querySelectorAll('[data-f]').forEach(i => { o[i.dataset.f] = i.value.trim(); });
  return o;
}

$('save-drones').addEventListener('click', async () => {
  const drones = [...$('drones').children].map(row => ({ name: row.dataset.name, uri: buildUri(read(row)) }));
  const r = await post('/api/admin/drones', { drones });
  show($('drones-msg'), r.ok ? 'ok' : 'err', r.ok ? 'Radio-adressen opgeslagen. Verbind de drones opnieuw om ze te gebruiken.' : (r.errors || [r.error]).join('\n'));
});

// ---------- wachtwoord wijzigen

$('pw-save').addEventListener('click', async () => {
  const r = await post('/api/admin/password', { old: $('pw-old').value, new: $('pw-new').value });
  show($('pw-msg'), r.ok ? 'ok' : 'err', r.ok ? 'Wachtwoord gewijzigd' : r.error);
  if (r.ok) { $('pw-old').value = ''; $('pw-new').value = ''; }
});

async function refresh(offline) {
  const question = offline
    ? 'Zonder bijwerken alle instellingen, eerdere vluchten en eigen scripts van deze laptop wissen en de laptop uitzetten? Dit kan niet ongedaan worden gemaakt.'
    : 'De nieuwste versie van GitHub ophalen, alle instellingen, eerdere vluchten en eigen scripts van deze laptop wissen en de laptop uitzetten? Dit kan niet ongedaan worden gemaakt.';
  if (!(await ask(question, { danger: true, ok: offline ? 'Wissen en uitzetten' : 'Wissen, bijwerken en uitzetten' }))) return;
  const btns = [$('refresh'), $('refresh-offline')];
  btns.forEach(b => { b.disabled = true; });
  show($('refresh-msg'), 'ok', offline ? 'Bezig met wissen…' : 'Bezig met ophalen van de nieuwste versie. Dit kan een minuut duren…');
  let r;
  try { r = await post('/api/admin/refresh', { offline }); } catch (e) { r = { ok: false, error: 'Geen antwoord van het paneel' }; }
  if (!r.ok) {
    btns.forEach(b => { b.disabled = false; });
    $('refresh-offline').classList.toggle('hidden', !r.can_offline);
    show($('refresh-msg'), 'err', r.error);
    return;
  }
  const done = r.offline ? 'Alles is gewist.' : 'Alles is gewist en de nieuwste versie staat klaar.';
  const next = r.power_off
    ? 'De laptop gaat nu uit. Dit duurt ongeveer een halve minuut.'
    : r.service
      ? 'Uitzetten mag het paneel op deze laptop nog niet: zet de laptop zelf uit. (Eenmalig oplossen: dubbelklik op het icoon Control Panel updaten en vul het wachtwoord van de laptop in.) Het paneel herstart nu.'
      : 'Het paneel is gestopt. Zet de laptop zelf uit.';
  const esc = t => String(t || '').replace(/&/g, '&amp;').replace(/</g, '&lt;');
  document.body.innerHTML = '<div class="adm-main"><section class="card narrow"><h2>' + esc(done) + '</h2>' +
    (r.version ? `<p class="muted">${esc(r.version)}</p>` : '') + `<p class="muted">${esc(next)}</p></section></div>`;
  if (!r.power_off && r.service) {
    setTimeout(() => {          // de oude versie draait nog even: pas daarna wachten op de nieuwe
      const poll = setInterval(async () => {
        try { const x = await fetch('/api/version', { cache: 'no-store' }); if (x.ok) { clearInterval(poll); location.href = '/'; } } catch (e) { /* nog niet klaar */ }
      }, 2000);
    }, 5000);
  }
}

$('refresh').addEventListener('click', () => refresh(false));
$('refresh-offline').addEventListener('click', () => refresh(true));

$('shutdown').addEventListener('click', async () => {
  if (!(await ask('Het hele paneel afsluiten? Je kunt het daarna opnieuw starten met het icoon.', { danger: true }))) return;
  const r = await post('/api/admin/shutdown');
  if (!r.ok) { show($('shutdown-msg'), 'err', r.error); return; }
  document.body.innerHTML = '<div class="adm-main"><section class="card narrow"><h2>Het paneel is afgesloten</h2>' +
    '<p class="muted">Start het opnieuw met het icoon op het bureaublad.</p></section></div>';
});

init();

showVersion($('version-text'));
$('theme-toggle').addEventListener('click', () => window.CFTheme && window.CFTheme.toggle());

// Buzz controleren: staat hij aan, antwoordt Ollama, staat het model op deze laptop?
$('buzz-check').addEventListener('click', async () => {
  const out = $('buzz-check-result');
  out.textContent = 'Bezig…';
  out.className = 'small';
  try {
    const s = await (await fetch('/api/buzz/status')).json();
    let text;
    if (!s.installed) text = s.error;
    else if (!s.enabled) text = 'Buzz staat uit';
    else if (!s.available) text = s.error || 'Het brein van Buzz antwoordt niet';
    else if (s.provider === 'mock') text = 'Buzz gebruikt vaste antwoorden (testmodus)';
    else if (s.error) text = s.error;
    else text = `In orde: Ollama antwoordt en ${s.model} staat op deze laptop`;
    out.textContent = text;
    out.className = 'small ' + (s.available && s.enabled && !s.error ? 'ok' : 'err');
  } catch (e) {
    out.textContent = 'Controleren mislukt';
    out.className = 'small err';
  }
});

// Tabbladen (Algemeen, Buzz); de keuze blijft staan als je de pagina herlaadt
function showTab(name) {
  if (!document.getElementById('tab-' + name)) name = 'algemeen';
  document.querySelectorAll('.tab').forEach(b => {
    const on = b.dataset.tab === name;
    b.classList.toggle('active', on);
    b.setAttribute('aria-selected', on ? 'true' : 'false');
    document.getElementById('tab-' + b.dataset.tab).classList.toggle('hidden', !on);
  });
  try { sessionStorage.setItem('admin-tab', name); } catch (e) { /* geen opslag */ }
}
document.querySelectorAll('.tab').forEach(b => b.addEventListener('click', () => showTab(b.dataset.tab)));
let savedTab = 'algemeen';
try { savedTab = sessionStorage.getItem('admin-tab') || 'algemeen'; } catch (e) { /* geen opslag */ }
showTab(savedTab);


// ---------- Buzz: geluid testen en kans per scene

const testAudio = createAudio(() => ({ enabled: true, cues: true, voice: 'blips',
  volume: Number($('buzz_sound_volume').value) || 0, pitch: Number($('buzz_sound_pitch').value) || 1 }));
$('buzz-sound-test').addEventListener('click', () => testAudio.test());

let sceneCatalog = null;
async function buildSceneTable() {
  const box = $('scene-table');
  if (!sceneCatalog) {
    try { sceneCatalog = (await import('/buzz/buzz.js')).SCENE_CATALOG; } catch (_) { sceneCatalog = null; }
  }
  if (!sceneCatalog) return;                                  // Buzz niet geïnstalleerd of uit: de uitleg blijft staan
  const current = {};
  String($('buzz_scene_weights').value || '').split(',').filter(Boolean).forEach(p => { const [n, w] = p.split('='); current[n] = w; });
  box.textContent = '';
  for (const [name, sc] of Object.entries(sceneCatalog)) {
    const row = document.createElement('label');
    row.className = 'scene-row';
    const text = document.createElement('span');
    text.textContent = sc.label + (sc.rare ? ' (zeldzaam)' : '');
    const input = document.createElement('input');
    input.type = 'number'; input.min = '0'; input.max = '100'; input.step = '1';
    input.placeholder = String(sc.weight ?? 1);
    input.dataset.scene = name;
    input.value = current[name] ?? '';
    input.addEventListener('input', collectScenes);
    row.append(text, input);
    box.append(row);
  }
}
function collectScenes() {
  const parts = [...$('scene-table').querySelectorAll('input[data-scene]')]
    .filter(i => i.value !== '' && Number.isFinite(Number(i.value)))
    .map(i => `${i.dataset.scene}=${Number(i.value)}`);
  $('buzz_scene_weights').value = parts.join(',');
}
