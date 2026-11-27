// Admin-pagina: inloggen, instellingen, radio-adressen, assistent testen, wachtwoord wijzigen.

const $ = id => document.getElementById(id);
const post = (url, data) => fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(data || {}) }).then(r => r.json().catch(() => ({ ok: false, error: 'Geen geldig antwoord van de server' })));

const TEXT = ['manual_url', 'ollama_host', 'ollama_model', 'ollama_system_prompt', 'bind_host', 'scripts_dir'];
const NUM = ['ollama_port', 'ollama_timeout', 'port', 'script_max_seconds', 'laptop_number'];
const SWITCH = ['assistant_enabled', 'auto_open_browser', 'assistant_use_knowledge'];
let defaultPrompt = '';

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

$('logout').addEventListener('click', async () => { await post('/api/admin/logout'); location.reload(); });

// ---------- instellingen

async function load() {
  const r = await fetch('/api/admin/settings');
  if (r.status === 401) return init();
  const data = await r.json();
  defaultPrompt = data.defaults_prompt;
  const s = data.settings;
  [...TEXT, ...NUM].forEach(k => { $(k).value = s[k]; });
  SWITCH.forEach(k => setSwitch(k, !!s[k]));
  $('pw-card').hidden = managed;
  $('pw-managed').hidden = !managed;
  $('panels').classList.remove('hidden');
  $('logout').classList.remove('hidden');
  loadDrones();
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

$('prompt-reset').addEventListener('click', () => { $('ollama_system_prompt').value = defaultPrompt; });

$('assistant-test').addEventListener('click', async () => {
  const out = $('test-result');
  out.className = 'small'; out.textContent = 'Testen…';
  const r = await post('/api/admin/assistant-test', {
    ollama_host: $('ollama_host').value.trim(), ollama_port: $('ollama_port').value, ollama_model: $('ollama_model').value.trim(),
  });
  out.className = 'small ' + (r.ok ? 'ok' : 'err');
  out.textContent = r.message || r.error;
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

// ---------- radioplan

function planText(plan, laptop) {
  return `Laptop ${laptop}:\n` + plan.map(p => `Drone ${p.name}: kanaal ${p.channel}, adres ${p.address}`).join('\n');
}
$('plan-show').addEventListener('click', async () => {
  const n = $('laptop_number').value;
  const r = await (await fetch('/api/admin/radio-plan?laptop=' + encodeURIComponent(n))).json();
  show($('plan-box'), r.ok ? 'ok' : 'err', r.ok ? planText(r.plan, r.laptop) : r.error);
});
$('plan-apply').addEventListener('click', async () => {
  const r = await post('/api/admin/radio-apply', { laptop: $('laptop_number').value });
  show($('plan-box'), r.ok ? 'ok' : 'err', r.ok ? planText(r.plan, $('laptop_number').value) + '\nToegepast. Zet dit ook in de drones zelf.' : (r.errors || [r.error]).join('\n'));
  if (r.ok) loadDrones();
});

// ---------- wachtwoord wijzigen

$('pw-save').addEventListener('click', async () => {
  const r = await post('/api/admin/password', { old: $('pw-old').value, new: $('pw-new').value });
  show($('pw-msg'), r.ok ? 'ok' : 'err', r.ok ? 'Wachtwoord gewijzigd' : r.error);
  if (r.ok) { $('pw-old').value = ''; $('pw-new').value = ''; }
});

$('shutdown').addEventListener('click', async () => {
  if (!confirm('Het hele paneel afsluiten? Je kunt het daarna opnieuw starten met het icoon.')) return;
  const r = await post('/api/admin/shutdown');
  if (!r.ok) { show($('shutdown-msg'), 'err', r.error); return; }
  document.body.innerHTML = '<div class="adm-main"><section class="card narrow"><h2>Het paneel is afgesloten</h2>' +
    '<p class="muted">Start het opnieuw met het icoon op het bureaublad.</p></section></div>';
});

init();
