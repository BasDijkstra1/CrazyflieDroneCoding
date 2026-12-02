// Buzz in het paneel.
//  - Snelle vraag: klik op Buzz rechtsonder, typ je vraag; het antwoord komt in de tekstballon.
//  - Chat met Buzz: knop bovenin (links naast Handleiding) opent een apart chatvenster
//    met het hele gesprek, ook de snelle vragen. Staat de handleiding open, dan staat de chat ernaast.
// Buzz is een losse component (map external/, niet in deze repository). Het paneel laadt hem hier pas,
// en alleen als hij geïnstalleerd en aan is. Ontbreekt hij of valt hij uit, dan werkt de rest van het paneel gewoon.
// Antwoorden komen van het brein van Buzz (een aparte lokale service) via /api/buzz/ask, met een taalmodel van Ollama.
import { CharacterBridge } from './buzz-bridge.js';

const $ = id => document.getElementById(id);
const STORE = 'cf-buzz-chat';
const EMPTY = 'Hoi, ik ben Buzz. Vraag me iets over je script, een foutmelding of de drone. ' +
  'Ik kijk mee met je script en de console in het tabblad Scripts.';
let bridge = null;
let BUZZ_EVENTS = null;
let SCENES = {}, EFFECTS = {}, ANIMS = [];
let busy = false;
let history = [];

// Wat Buzz meekrijgt: de les en het onderdeel waar de student is, de console, de foutmeldingen, de status van de drone
// en eerdere hints. Het script gaat alleen mee als de student dat aanvinkt (zie shareCode).
function context() {
  const onScripts = !$('view-scripts')?.classList.contains('hidden');
  const lines = [...($('console')?.children || [])];
  const text = el => (el?.textContent || '').trim();
  return {
    lesson: onScripts ? 'Scripts' : 'Panel',
    level: document.body.dataset.level || '',
    code: shareCode() ? ($('code')?.value || '') : '',
    console: lines.map(text).join('\n').slice(-2000),
    diagnostics: lines.filter(l => l.classList.contains('cl-err')).map(text).join('\n').slice(-1200),
    drone_status: [text($('view-title')), text($('view-status')), 'firmware ' + text($('firmware'))]
      .join(' · ').slice(0, 500),
  };
}

// Het script gaat alleen mee met een vraag als de student het aanvinkt (in de chat of bij de snelle vraag).
const shareCode = () => !!$('buzz-share-code')?.checked;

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
      body: JSON.stringify({ message: question, context: context(), share_code: shareCode(), mode: $('buzz-mode')?.value || null }),
    })).json();
    if (r.ok) answer = r; else error = r.error;
  } catch (e) {
    error = 'Ik kan de server nu niet bereiken.';
  }
  busy = false;
  $('buzz-send').disabled = $('buzz-quick-send').disabled = false;
  if (answer) {
    add('buzz', answer.reply.message);
    bridge.speak(ticket, answer, BUZZ_EVENTS);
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

// Het figuurtje komt van /buzz/ (src/ van dcc-buzz). Lukt het laden niet, dan blijft Buzz weg en de rest werkt.
async function loadCharacter() {
  try {
    const mod = await import('/buzz/buzz.js');
    BUZZ_EVENTS = mod.BUZZ_EVENTS;
    SCENES = mod.SCENE_CATALOG || {};
    EFFECTS = mod.EFFECT_CATALOG || {};
    ANIMS = mod.ANIMATIONS || [];
    return !!customElements.get('buzz-assistant');
  } catch (e) {
    return false;
  }
}

// Gebeurtenissen van het paneel (de gastheer beslist; Buzz doet alleen het figuurtje)
const AVOID = () => [$('buzz-quick'), $('buzz-chat')];
let lastProactive = 0;
function proactive(buzz, text, state) {
  const now = Date.now();
  if (!bridge || bridge.quiet || busy || now - lastProactive < 90000 || buzz.state === 'hidden') return false;
  lastProactive = now;
  if (state) buzz.setState(state);
  buzz.speak(text, { proactive: true, duration: readTime(text), avoid: AVOID() });
  return true;
}

// Wat gebeurt er wanneer (de gastheer beslist, Buzz doet alleen de animatie):
//   script start      gedachtewolkje
//   script klaar      confetti over het hele scherm + feestje
//   script mislukt    uitroeptekens + hulp aanbieden (hooguit eens per 90 s praten)
//   script gestopt    rookwolkjes
//   noodstop          uitroeptekens
//   drone verbonden   vonken
//   drone geland      wakker + sterretjes (na het vliegen is Buzz weer actief)
//   drone vliegt      Buzz is stil
const fx = (buzz, name, extra = {}) => { if (!bridge.quiet) void buzz.playEffect(name, { attach: 'stage', ...extra }).catch(() => {}); };

function hostEvents(buzz) {
  window.addEventListener('cf-flight', e => {
    bridge.setQuiet(!!e.detail.flying);
    if (!e.detail.flying) { safeCall(() => buzz.wakeUp()); fx(buzz, 'stars', { attach: 'buzz' }); }
  });
  window.addEventListener('cf-drone', () => fx(buzz, 'sparks', { attach: 'buzz' }));
  window.addEventListener('cf-script', e => {
    if (bridge.quiet) return;
    const d = e.detail;
    if (d.event === 'start') fx(buzz, 'thought', { attach: 'buzz' });
    else if (d.event === 'error') {
      fx(buzz, 'exclamations', { attach: 'buzz' });
      proactive(buzz, 'Ik zie een foutmelding in de console. Klik op mij en vraag het als je wilt dat ik meekijk.', 'offering-help');
    } else if (d.event === 'exit' && d.ok) {
      fx(buzz, 'confetti', { count: 30, duration: 2600, intensity: 1.3 });
      lastProactive = 0;
      proactive(buzz, 'Het script is klaar. Goed gedaan!', null);
      void buzz.celebrate();
    } else if (d.event === 'exit' && d.stopped) fx(buzz, 'smoke', { attach: 'buzz' });
    else if (d.event === 'emergency') fx(buzz, 'exclamations', { attach: 'buzz' });
  });
}
// Te veel heen en weer slepen maakt Buzz duizelig (scene "Duizelig" van Buzz zelf)
function dizzyWhenShaken(buzz) {
  let path = 0, last = null, started = 0;
  buzz.addEventListener('pointerdown', e => { path = 0; last = { x: e.clientX, y: e.clientY }; started = Date.now(); });
  window.addEventListener('pointermove', e => {
    if (!last) return;
    path += Math.hypot(e.clientX - last.x, e.clientY - last.y);
    last = { x: e.clientX, y: e.clientY };
  });
  window.addEventListener('pointerup', () => {
    if (!last) return;
    const long = path > 1800 && Date.now() - started < 8000;
    last = null;
    if (long && !bridge.quiet) setTimeout(() => { void buzz.playScene('dizzy-drone').catch(() => {}); }, 450);
  });
}
const safeCall = fn => { try { fn(); } catch (_) { /* Buzz mag het paneel nooit breken */ } };

// Alles wat Buzz kan, in een keuzelijst: scenes, losse effecten en bewegingen
const ANIM_LABELS = { hover: 'Zweven', blink: 'Knipperen', 'look-at': 'Rondkijken', 'follow-cursor': 'Muis volgen', think: 'Nadenken',
  speak: 'Praten', celebrate: 'Feestje', 'fly-to': 'Wegvliegen en terug', sleep: 'Slapen', 'wake-up': 'Wakker worden', enter: 'Binnenkomen', exit: 'Weggaan' };
function sceneMenu(buzz) {
  const select = $('buzz-scene'), play = $('buzz-scene-play');
  if (!select || !play) return;
  const group = (label, items) => {
    const g = document.createElement('optgroup'); g.label = label;
    items.forEach(([v, t]) => g.append(new Option(t, v))); select.append(g);
  };
  group('Scenes', Object.entries(SCENES).map(([n, sc]) => ['scene:' + n, sc.label + (sc.rare ? ' (zeldzaam)' : '')]));
  group('Effecten', Object.entries(EFFECTS).map(([n, label]) => ['effect:' + n, label]));
  group('Bewegingen', ANIMS.map(n => ['anim:' + n, ANIM_LABELS[n] || n]));
  play.addEventListener('click', async () => {
    if (bridge.quiet || busy) return;
    const [kind, name] = (select.value || '').split(':');
    try {
      if (kind === 'scene') await buzz.playScene(name);
      else if (kind === 'effect') await buzz.playEffect(name, { attach: name === 'confetti' ? 'stage' : 'buzz', count: name === 'confetti' ? 30 : undefined });
      else if (kind === 'anim') await buzz.playAnimation(name, name === 'fly-to' ? { target: { x: innerWidth * 0.5, y: innerHeight * 0.5 } } : {});
      else await buzz.playRandomScene();
    } catch (_) { /* onbekende of onderbroken animatie: negeren */ }
  });
}

export async function initBuzz() {
  const buzz = $('buzz');
  if (!buzz) return;
  let status = null;
  try { status = await (await fetch('/api/buzz/status')).json(); } catch (e) { /* server weg: Buzz blijft uit */ }
  if (!status || !status.usable) return;                 // niet geïnstalleerd of uit: geen Buzz en geen foutmelding
  if (!await loadCharacter()) return;
  load();
  bridge = new CharacterBridge(buzz, {
    stage: $('buzz-stage'),            // heel scherm: Buzz zweeft en vliegt vrij rond, zoals in Dions Lab op zijn podium
    avoid: [$('buzz-quick'), $('buzz-chat')],
    targets: { code_editor: $('code'), console: $('console'), lesson: null },
  });
  bridge.setPreset(['calm', 'balanced', 'playful'].includes(status.preset) ? status.preset : 'balanced');
  bridge.readTime = readTime;
  // Gedrag volgens Admin: reageren op de muis (hover, dichtbij, wiebelen, slepen), verrassingen, hoe vaak en hoe groot
  const b = status.behavior || {};
  bridge.configure({ reactions: b.reactions !== false, easterEggs: b.surprises !== false,
    activityLevel: Number.isFinite(b.activity) ? b.activity : 1, motionIntensity: Number.isFinite(b.motion) ? b.motion : 1 });
  hostEvents(buzz);
  dizzyWhenShaken(buzz);
  sceneMenu(buzz);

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
  // Eén keuze voor "script meesturen", op twee plekken
  const boxes = [$('buzz-share-code'), $('buzz-quick-share')];
  boxes.forEach(b => b.addEventListener('change', () => boxes.forEach(o => { o.checked = b.checked; })));
  render();

  // Aan of uit volgens Admin (komt mee met de instellingen van de server)
  window.addEventListener('cf-config', e => {
    setEnabled(!!e.detail.buzz);
    if (['calm', 'balanced', 'playful'].includes(e.detail.buzz_preset)) bridge.setPreset(e.detail.buzz_preset);
  });
  setEnabled(true);
  if (status.error) console.warn('Buzz:', status.error);
}

initBuzz();
