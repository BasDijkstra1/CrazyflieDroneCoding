// Buzz in het paneel.
//  - Snelle vraag: klik op Buzz rechtsonder, typ je vraag; het antwoord komt in de tekstballon.
//  - Chat met Buzz: knop bovenin (links naast Handleiding) opent een apart chatvenster
//    met het hele gesprek, ook de snelle vragen. Staat de handleiding open, dan staat de chat ernaast.
// Antwoorden komen van Buzz Brain (in de server, via /api/buzz/ask) met een taalmodel van Ollama.
import '/web/vendor/buzz/buzz.js';
import { BUZZ_EVENTS, CharacterBridge } from './buzz-bridge.js';

const $ = id => document.getElementById(id);
const STORE = 'cf-buzz-chat';
const EMPTY = 'Hoi, ik ben Buzz. Vraag me iets over je script, een foutmelding of de drone. ' +
  'Ik kijk mee met je script en de console in het tabblad Scripts.';
let bridge = null;
let busy = false;
let history = [];

// Wat Buzz meekrijgt: het script en de console uit het tabblad Scripts, en de status van de drone.
function context() {
  const onScripts = !$('view-scripts')?.classList.contains('hidden');
  const lines = [...($('console')?.children || [])];
  const text = el => (el?.textContent || '').trim();
  return {
    lesson: onScripts ? 'Scripts' : 'Panel',
    level: document.body.dataset.level || '',
    code: $('code')?.value || '',
    console: lines.map(text).join('\n').slice(-2000),
    diagnostics: lines.filter(l => l.classList.contains('cl-err')).map(text).join('\n').slice(-1200),
    drone_status: [text($('view-title')), text($('view-status')), 'firmware ' + text($('firmware'))]
      .join(' · ').slice(0, 500),
  };
}

// ---- gesprek bewaren (alleen in deze browser, tot het tabblad dicht gaat) en tonen

function save() {
  try { sessionStorage.setItem(STORE, JSON.stringify(history.slice(-80))); } catch (e) { /* geen opslag */ }
}

function load() {
  try { history = JSON.parse(sessionStorage.getItem(STORE) || '[]'); } catch (e) { history = []; }
  if (!Array.isArray(history)) history = [];
}

function render() {
  const log = $('buzz-log');
  log.innerHTML = '';
  if (!history.length) {
    const el = document.createElement('div');
    el.className = 'buzz-empty';
    el.textContent = EMPTY;
    log.appendChild(el);
  }
  for (const h of history) {
    const el = document.createElement('div');
    el.className = 'buzz-msg ' + h.who;
    el.textContent = h.text;             // altijd als tekst, nooit als HTML
    log.appendChild(el);
  }
  if (busy) {
    const el = document.createElement('div');
    el.className = 'buzz-msg denkt';
    el.textContent = 'Buzz denkt na…';
    log.appendChild(el);
  }
  log.scrollTop = log.scrollHeight;
}

function add(who, text) {
  history.push({ who, text });
  save();
  render();
}

// Leestijd van de tekstballon: minstens 15 s, langere antwoorden langer (hoogstens 60 s).
const readTime = text => Math.min(60000, 15000 + 60 * (text || '').length);

// ---- vragen (snel of via de chat: één gesprek)

async function ask(question) {
  if (busy) return;
  busy = true;
  $('buzz-send').disabled = $('buzz-quick-send').disabled = true;
  add('jij', question);
  const ticket = bridge.begin(crypto.randomUUID ? crypto.randomUUID() : String(Date.now()));
  let answer = null, error = null;
  try {
    const r = await (await fetch('/api/buzz/ask', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: question, context: context() }),
    })).json();
    if (r.ok) answer = r; else error = r.error;
  } catch (e) {
    error = 'Ik kan de server nu niet bereiken.';
  }
  busy = false;
  $('buzz-send').disabled = $('buzz-quick-send').disabled = false;
  if (answer) {
    add('buzz', answer.reply.message);
    bridge.speak(ticket, answer);
  } else {
    bridge.stop();
    add('fout', error);
    $('buzz').speak(error, { duration: readTime(error) });
  }
}

async function newChat() {
  if (busy) return;
  history = [];
  save();
  render();
  bridge.stop();
  try { await fetch('/api/buzz/reset', { method: 'POST' }); } catch (e) { /* niet erg */ }
}

// ---- snelle vraag bij Buzz

function openQuick(open) {
  $('buzz-quick').classList.toggle('hidden', !open);
  if (open) $('buzz-quick-input').focus();
}

// ---- chatvenster

function placeChat() {
  // Handleiding open? Dan staat de chat links ervan, anders tegen de rechterrand.
  const manual = $('manual-panel');
  const open = manual && !manual.classList.contains('hidden');
  $('buzz-chat').style.right = open ? manual.offsetWidth + 'px' : '0px';
}

function openChat(open) {
  $('buzz-chat').classList.toggle('hidden', !open);
  $('buzz-chat-open').classList.toggle('active', open);
  if (open) { placeChat(); render(); $('buzz-input').focus(); }
}

function setEnabled(on) {
  $('buzz-dock').classList.toggle('hidden', !on);
  $('buzz-chat-open').classList.toggle('hidden', !on);
  if (!on) { openQuick(false); openChat(false); bridge?.stop(); }
}

export function initBuzz() {
  const buzz = $('buzz');
  if (!buzz || !customElements.get('buzz-assistant')) return;
  load();
  bridge = new CharacterBridge(buzz, {
    stage: $('buzz-dock'),
    avoid: [$('buzz-quick'), $('buzz-chat')],
    targets: { code_editor: $('code'), console: $('console'), lesson: null },
    log: () => {},
  });
  bridge.setPreset('calm');
  bridge.readTime = readTime;

  // Snelle vraag
  buzz.addEventListener(BUZZ_EVENTS.interact, () => openQuick($('buzz-quick').classList.contains('hidden')));
  $('buzz-quick-close').addEventListener('click', () => openQuick(false));
  $('buzz-quick').addEventListener('submit', e => {
    e.preventDefault();
    const q = $('buzz-quick-input').value.trim();
    if (!q || busy) return;
    $('buzz-quick-input').value = '';
    openQuick(false);
    ask(q);
  });
  $('buzz-quick-input').addEventListener('keydown', e => { if (e.key === 'Escape') openQuick(false); });

  // Chatvenster
  $('buzz-chat-open').addEventListener('click', () => openChat($('buzz-chat').classList.contains('hidden')));
  $('buzz-chat-close').addEventListener('click', () => openChat(false));
  $('buzz-new').addEventListener('click', newChat);
  $('buzz-form').addEventListener('submit', e => {
    e.preventDefault();
    const q = $('buzz-input').value.trim();
    if (!q || busy) return;
    $('buzz-input').value = '';
    ask(q).then(() => $('buzz-input').focus());
  });
  $('buzz-input').addEventListener('keydown', e => { if (e.key === 'Escape') openChat(false); });
  const manual = $('manual-panel');
  if (manual) {
    new MutationObserver(placeChat).observe(manual, { attributes: true, attributeFilter: ['class', 'style'] });
    window.addEventListener('resize', placeChat);
  }
  render();

  // Aan of uit volgens Admin (komt mee met de instellingen van de server)
  window.addEventListener('cf-config', e => setEnabled(!!e.detail.buzz));
  fetch('/api/buzz/status').then(r => r.json()).then(s => {
    setEnabled(s.enabled);
    if (s.enabled && s.error) console.warn('Buzz:', s.error);
  }).catch(() => {});
}

initBuzz();
