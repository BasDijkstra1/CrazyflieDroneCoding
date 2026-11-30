// Buzz in het paneel: rechtsonder, klik erop om een vraag te stellen.
// Antwoorden komen van Buzz Brain (in de server, via /api/buzz/ask) met een taalmodel van Ollama.
import '/web/vendor/buzz/buzz.js';
import { BUZZ_EVENTS, CharacterBridge } from './buzz-bridge.js';

const $ = id => document.getElementById(id);
let bridge = null;
let busy = false;

// Wat Buzz meekrijgt: het script en de console uit het tabblad Scripts, en de status van de drone.
function context() {
  const onScripts = !$('view-scripts')?.classList.contains('hidden');
  const lines = [...($('console')?.children || [])];
  const text = el => (el.textContent || '').trim();
  return {
    lesson: onScripts ? 'Scripts' : 'Panel',
    code: onScripts ? ($('code')?.value || '') : '',
    console: lines.map(text).join('\n').slice(-2000),
    diagnostics: lines.filter(l => l.classList.contains('cl-err')).map(text).join('\n').slice(-1200),
    drone_status: [text($('view-title') || {}), text($('view-status') || {}),
      'firmware ' + text($('firmware') || {})].join(' · ').slice(0, 500),
  };
}

// Gesprek van deze sessie, zodat een student een antwoord later nog kan teruglezen
const history = [];
function addHistory(who, text) {
  history.push({ who, text });
  while (history.length > 30) history.shift();
  const log = $('buzz-log');
  log.innerHTML = '';
  for (const h of history) {
    const el = document.createElement('div');
    el.className = 'buzz-msg ' + h.who;
    el.textContent = h.text;             // als tekst, nooit als HTML
    log.appendChild(el);
  }
  log.classList.toggle('hidden', !history.length);
  log.scrollTop = log.scrollHeight;
}

// Leestijd van de tekstballon: minstens 15 s, langere antwoorden langer (hoogstens 60 s)
const readTime = text => Math.min(60000, 15000 + 60 * (text || '').length);

function openForm(open) {
  $('buzz-form').classList.toggle('hidden', !open);
  if (open) $('buzz-input').focus();
}

async function ask(question) {
  if (busy) return;
  busy = true;
  $('buzz-send').disabled = true;
  const ticket = bridge.begin(crypto.randomUUID ? crypto.randomUUID() : String(Date.now()));
  try {
    const r = await (await fetch('/api/buzz/ask', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: question, context: context() }),
    })).json();
    if (r.ok) {
      addHistory('buzz', r.reply.message);
      bridge.speak(ticket, r);
    } else {
      bridge.stop();
      addHistory('fout', r.error);
      $('buzz').speak(r.error, { duration: readTime(r.error) });
    }
  } catch (e) {
    bridge.stop();
    $('buzz').speak('Ik kan de server nu niet bereiken.', { duration: 5000 });
  } finally {
    busy = false;
    $('buzz-send').disabled = false;
  }
}

function setEnabled(on) {
  $('buzz-dock').classList.toggle('hidden', !on);
  if (!on) { openForm(false); bridge?.stop(); }
}

export function initBuzz() {
  const buzz = $('buzz');
  if (!buzz || !customElements.get('buzz-assistant')) return;
  bridge = new CharacterBridge(buzz, {
    stage: $('buzz-dock'),
    avoid: [$('buzz-form')],
    targets: { code_editor: $('code'), console: $('console'), lesson: null },
    log: () => {},
  });
  bridge.setPreset('calm');
  bridge.readTime = readTime;
  buzz.addEventListener(BUZZ_EVENTS.interact, () => openForm($('buzz-form').classList.contains('hidden')));
  $('buzz-close').addEventListener('click', () => openForm(false));
  $('buzz-form').addEventListener('submit', e => {
    e.preventDefault();
    const q = $('buzz-input').value.trim();
    if (!q) return;
    $('buzz-input').value = '';
    addHistory('jij', q);
    ask(q);
  });
  $('buzz-input').addEventListener('keydown', e => { if (e.key === 'Escape') openForm(false); });
  // Aan of uit volgens Admin (komt mee met de instellingen van de server)
  window.addEventListener('cf-config', e => setEnabled(!!e.detail.buzz));
  fetch('/api/buzz/status').then(r => r.json()).then(s => {
    setEnabled(s.enabled);
    if (s.enabled && s.error) console.warn('Buzz:', s.error);
  }).catch(() => {});
}

initBuzz();
