// Het dronetje rechtsonder: opent een chat met de lokale assistent (Ollama).
// Staat de assistent uit of is hij niet bereikbaar, dan zegt het dronetje dat gewoon in de chat.

const SUGGESTIONS = ['Hoe verbind ik de Crazyradio?', 'Mijn drone stijgt niet op, wat nu?', 'Wat doet de Multi-ranger?'];

const DRONE_SVG = `
<svg class="hd-svg" viewBox="0 0 120 96" aria-hidden="true">
  <ellipse class="hd-shadow" cx="60" cy="90" rx="26" ry="4"/>
  <g class="hd-float">
    <g class="hd-arms"><path d="M38 44 L16 28 M82 44 L104 28 M38 54 L16 70 M82 54 L104 70"/></g>
    <g class="hd-rotor r1"><ellipse cx="14" cy="26" rx="13" ry="3"/></g>
    <g class="hd-rotor r2"><ellipse cx="106" cy="26" rx="13" ry="3"/></g>
    <g class="hd-rotor r3"><ellipse cx="14" cy="72" rx="13" ry="3"/></g>
    <g class="hd-rotor r4"><ellipse cx="106" cy="72" rx="13" ry="3"/></g>
    <line class="hd-ant" x1="60" y1="30" x2="60" y2="20"/><circle class="hd-led" cx="60" cy="18" r="3.2"/>
    <rect class="hd-body" x="34" y="30" width="52" height="40" rx="18"/>
    <rect class="hd-face" x="41" y="38" width="38" height="24" rx="12"/>
    <g class="hd-eyes">
      <g class="hd-eye" data-eye="l"><ellipse cx="52" cy="49" rx="5.4" ry="6"/><circle class="pupil" cx="52" cy="49" r="2.6"/></g>
      <g class="hd-eye" data-eye="r"><ellipse cx="68" cy="49" rx="5.4" ry="6"/><circle class="pupil" cx="68" cy="49" r="2.6"/></g>
    </g>
    <path class="hd-mouth" d="M55 57 Q60 61 65 57"/>
    <path class="hd-zzz" d="M82 30 h6 l-6 7 h6"/>
  </g>
</svg>`;

const root = document.createElement('div');
root.id = 'helper';
root.innerHTML = `
  <section id="hd-chat" class="hd-chat hidden" aria-label="Dronehulp">
    <header><b>Dronehulp</b><span id="hd-state" class="muted small"></span>
      <button id="hd-close" class="btn btn-ghost btn-sm" aria-label="Sluiten">✕</button></header>
    <div id="hd-log" class="hd-log" role="log" aria-live="polite"></div>
    <form id="hd-form" class="hd-form">
      <input id="hd-input" placeholder="Vraag iets over de drone…" autocomplete="off" maxlength="1000">
      <button class="btn btn-primary btn-sm">Stuur</button>
    </form>
  </section>
  <button id="hd-fab" class="hd-fab" aria-label="Open de dronehulp" title="Dronehulp">${DRONE_SVG}</button>`;
document.body.appendChild(root);

const $ = id => document.getElementById(id);
const messages = [];
let enabled = false;
let busy = false;

function add(role, text) {
  const el = document.createElement('div');
  el.className = 'hd-msg ' + role;
  el.textContent = text;
  $('hd-log').appendChild(el);
  $('hd-log').scrollTop = $('hd-log').scrollHeight;
  return el;
}

function intro() {
  $('hd-log').innerHTML = '';
  add('bot', enabled
    ? 'Hoi! Ik help je met de drone: verbinden, sensoren, vliegen en scripts. Waar kan ik mee helpen?'
    : 'Ik slaap nog. De assistent staat uit. Een beheerder kan hem aanzetten op de admin-pagina.');
  if (enabled) {
    const box = document.createElement('div');
    box.className = 'hd-chips';
    SUGGESTIONS.forEach(q => {
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'hd-chip'; b.textContent = q;
      b.addEventListener('click', () => { box.remove(); ask(q); });
      box.appendChild(b);
    });
    $('hd-log').appendChild(box);
  }
}

async function refresh() {
  try {
    const p = await (await fetch('/api/public')).json();
    enabled = !!p.assistant_enabled;
  } catch (e) { /* server weg: houd de oude stand */ }
  root.classList.toggle('asleep', !enabled);
  $('hd-state').textContent = enabled ? 'online' : 'slaapt';
  $('hd-fab').title = enabled ? 'Dronehulp' : 'Dronehulp (staat uit)';
}

async function ask(text) {
  if (busy || !text.trim()) return;
  busy = true;
  document.querySelector('.hd-chips')?.remove();
  add('me', text);
  messages.push({ role: 'user', content: text });
  const wait = add('bot typing', 'denkt na…');
  root.classList.add('thinking');
  try {
    const r = await fetch('/api/assistant/chat', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ messages }),
    });
    const d = await r.json();
    wait.className = 'hd-msg bot' + (d.ok ? '' : ' notice');
    wait.textContent = d.ok ? d.reply : (d.message || 'Er ging iets mis. Probeer het zo nog eens.');
    if (d.ok) messages.push({ role: 'assistant', content: d.reply });
    else messages.pop();
    if (d.notice === 'off') { enabled = false; root.classList.add('asleep'); $('hd-state').textContent = 'slaapt'; }
  } catch (e) {
    wait.className = 'hd-msg bot notice';
    wait.textContent = 'Ik kan de server nu niet bereiken. Probeer het zo nog eens.';
    messages.pop();
  }
  root.classList.remove('thinking');
  busy = false;
  $('hd-log').scrollTop = $('hd-log').scrollHeight;
}

async function toggle(open) {
  const chat = $('hd-chat');
  const show = open ?? chat.classList.contains('hidden');
  if (show) { await refresh(); if (!$('hd-log').childElementCount) intro(); }
  chat.classList.toggle('hidden', !show);
  root.classList.toggle('open', show);
  if (show) $('hd-input').focus();
}

$('hd-fab').addEventListener('click', () => toggle());
$('hd-close').addEventListener('click', () => toggle(false));
$('hd-form').addEventListener('submit', e => {
  e.preventDefault();
  const v = $('hd-input').value;
  $('hd-input').value = '';
  ask(v);
});
// Spatie in het chatveld is geen noodstop
$('hd-chat').addEventListener('keydown', e => e.stopPropagation());
window.addEventListener('keydown', e => { if (e.key === 'Escape' && root.classList.contains('open')) toggle(false); });

// De pupillen volgen de muis.
window.addEventListener('pointermove', e => {
  const fab = $('hd-fab').getBoundingClientRect();
  const cx = fab.left + fab.width / 2, cy = fab.top + fab.height / 2;
  const dx = e.clientX - cx, dy = e.clientY - cy, d = Math.hypot(dx, dy) || 1;
  const k = Math.min(1, d / 220) * 2.2;
  document.querySelectorAll('#helper .pupil').forEach(p => {
    p.style.transform = `translate(${(dx / d) * k}px, ${(dy / d) * k}px)`;
  });
});

refresh();
setInterval(refresh, 30000);
