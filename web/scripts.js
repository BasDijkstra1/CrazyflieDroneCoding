// Python-editor: scripts schrijven, opslaan en uitvoeren, met console en noodstop.
import { ask, tell } from './dialog.js';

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

async function refreshList(select) {
  const data = await api('/api/scripts');
  meta = Object.fromEntries(data.scripts.map(s => [s.name, s]));
  $('sc-list').innerHTML = data.scripts.map(s =>
    `<button class="sc-item ${s.name === current ? 'active' : ''}" data-name="${esc(s.name)}">${esc(s.name)}` +
    (s.standard ? `<span class="sc-tag">${s.modified ? 'aangepast' : 'standaard'}</span>` : '') + '</button>').join('')
    || '<div class="muted small pad">Nog geen scripts. Maak er een met “Nieuw”.</div>';
  if (select) await openScript(select, true);
  return data;
}

async function openScript(name, force) {
  if (!force && dirty() && !(await ask('Er zijn niet-opgeslagen wijzigingen. Toch doorgaan?'))) return;
  const d = await api('/api/scripts/' + encodeURIComponent(name));
  if (d.error) { await tell(d.error); return; }
  current = name; saved = d.code; area().value = d.code; area().disabled = false;
  document.querySelectorAll('.sc-item').forEach(b => b.classList.toggle('active', b.dataset.name === name));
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

async function run(freeRadio) {
  if (current === null || running) return;
  const r = await api('/api/script-run', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name: current, code: area().value, free_radio: !!freeRadio }),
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

export function onScriptMessage(msg) {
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
  if (msg.kind === 'start') setRunning(true);
  else if (msg.kind === 'exit') setRunning(false);
}

function insertAtCursor(text) {
  const a = area();
  a.setRangeText(text, a.selectionStart, a.selectionEnd, 'end');
}

function onKey(e) {
  const a = area();
  if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); save(); return; }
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
  const r = await api('/api/scripts/' + encodeURIComponent(name), {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code: NEW_TEMPLATE }),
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
  $('sc-list').addEventListener('click', e => { const b = e.target.closest('.sc-item'); if (b) openScript(b.dataset.name); });
  $('sc-new').addEventListener('click', createNew);
  $('sc-save').addEventListener('click', save);
  $('sc-run').addEventListener('click', () => run());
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
