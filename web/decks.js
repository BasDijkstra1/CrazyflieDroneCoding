// Decks van de gekozen drone: testen, buzzer, LED-ring, AI-deck camera en logwaarden volgen.

let ctx = null;
let current = null;           // naam van de gekozen drone
const tocs = {};              // drone -> {params, logs}
const asked = {};             // toc al opgevraagd
const watching = {};          // drone -> [lognamen]
let camBusy = false;

const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
let rainbow = null;
const optionList = obj => Object.entries(obj).map(([k, v]) => `<option value="${k}">${k} · ${esc(v)}</option>`).join('');

export function initDecks(c) {
  ctx = c;
  const { $, send } = ctx;
  const d = () => current;
  $('buzzer-play').addEventListener('click', () => send({ type: 'param_set', drone: d(), name: 'sound.effect', value: $('buzzer-effect').value }));
  $('buzzer-stop').addEventListener('click', () => send({ type: 'param_set', drone: d(), name: 'sound.effect', value: 0 }));
  $('ring-apply').addEventListener('click', () => {
    const hex = $('ring-color').value;
    const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
    const effect = $('ring-effect').value;
    if (effect === '7') {
      send({ type: 'param_set', drone: d(), name: 'ring.solidRed', value: r });
      send({ type: 'param_set', drone: d(), name: 'ring.solidGreen', value: g });
      send({ type: 'param_set', drone: d(), name: 'ring.solidBlue', value: b });
    }
    send({ type: 'param_set', drone: d(), name: 'ring.effect', value: effect });
    send({ type: 'param_set', drone: d(), name: 'ring.headlightEnable', value: $('ring-head').checked ? 1 : 0 });
  });
  $('ring-color').addEventListener('input', () => { $('ring-effect').value = '7'; });

  // Kleur kiezen met een klik: meteen op de lampjes
  const setColor = hex => {
    stopRainbow();
    const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
    $('ring-color').value = hex;
    $('ring-effect').value = '7';
    send({ type: 'param_set', drone: d(), name: 'ring.effect', value: 7 });
    send({ type: 'param_set', drone: d(), name: 'ring.solidRed', value: r });
    send({ type: 'param_set', drone: d(), name: 'ring.solidGreen', value: g });
    send({ type: 'param_set', drone: d(), name: 'ring.solidBlue', value: b });
  };
  $('ring-swatches').addEventListener('click', e => { const b = e.target.closest('[data-c]'); if (b) setColor(b.dataset.c); });
  $('ring-off').addEventListener('click', () => {
    stopRainbow();
    $('ring-effect').value = '0';
    send({ type: 'param_set', drone: d(), name: 'ring.effect', value: 0 });
  });

  // Regenboog testen: de lampjes lopen twee keer door alle kleuren
  const hsv = h => {
    const f = n => { const k = (n + h / 60) % 6; return Math.round(255 * (1 - Math.max(0, Math.min(k, 4 - k, 1)))); };
    return [f(5), f(3), f(1)];
  };
  function stopRainbow(text = '') {
    if (rainbow) { clearInterval(rainbow.timer); rainbow = null; }
    $('ring-rainbow').textContent = 'Regenboog testen';
    $('ring-rainbow-msg').textContent = text;
  }
  $('ring-rainbow').addEventListener('click', () => {
    if (rainbow) { stopRainbow('Gestopt'); return; }
    const drone = d();
    if (!drone) return;
    let step = 0;
    const total = 72;                                     // 2 rondjes van 36 kleuren
    send({ type: 'param_set', drone, name: 'ring.effect', value: 7 });
    $('ring-rainbow').textContent = 'Stop regenboog';
    rainbow = { drone, timer: setInterval(() => {
      if (step >= total || d() !== drone) { send({ type: 'param_set', drone, name: 'ring.effect', value: 0 }); stopRainbow('Klaar. Zag je alle kleuren van de regenboog?'); return; }
      const [r, g, b] = hsv((step % 36) * 10);
      send({ type: 'param_set', drone, name: 'ring.solidRed', value: r });
      send({ type: 'param_set', drone, name: 'ring.solidGreen', value: g });
      send({ type: 'param_set', drone, name: 'ring.solidBlue', value: b });
      $('ring-rainbow-msg').textContent = `Kleur ${(step % 36) * 10}°`;
      step++;
    }, 220) };
  });
  $('cam-start').addEventListener('click', () => send({ type: 'camera_start', drone: d(), host: $('cam-host').value.trim(), port: parseInt($('cam-port').value, 10) || 5000 }));
  $('cam-stop').addEventListener('click', () => send({ type: 'camera_stop', drone: d() }));
  $('watch-add').addEventListener('click', addWatch);
  $('watch-name').addEventListener('keydown', e => { if (e.key === 'Enter') addWatch(); });
  $('deck-list').addEventListener('click', e => {
    const b = e.target.closest('[data-test]');
    if (!b) return;
    const kind = b.dataset.kind;
    if (kind === 'camera') { $('cam-start').click(); }
    send({ type: 'deck_test', drone: d(), deck: b.dataset.test });
  });
  $('watch-list').addEventListener('click', e => {
    const b = e.target.closest('[data-unwatch]');
    if (!b) return;
    watching[d()] = (watching[d()] || []).filter(n => n !== b.dataset.unwatch);
    send({ type: 'watch', drone: d(), names: watching[d()] });
  });
}

export function onConfigDecks(cfg) {
  ctx.$('buzzer-effect').innerHTML = optionList(cfg.buzzer_effects);
  ctx.$('buzzer-effect').value = '6';
  ctx.$('ring-effect').innerHTML = optionList(cfg.ring_effects);
  ctx.$('ring-effect').value = '7';
}

export function onToc(msg) {
  tocs[msg.drone] = msg;
  if (msg.drone === current) fillLists();
}

function fillLists() {
  const { $ } = ctx;
  const toc = tocs[current];
  if (!toc) return;
  $('param-list').innerHTML = toc.params.map(p => `<option value="${p}">`).join('');
  $('log-list').innerHTML = toc.logs.map(p => `<option value="${p}">`).join('');
}

function addWatch() {
  const { $, send } = ctx;
  const name = $('watch-name').value.trim();
  if (!name || !current) return;
  const toc = tocs[current];
  if (toc && !toc.logs.includes(name)) { $('watch-name').setCustomValidity('onbekend'); $('watch-name').reportValidity(); return; }
  const list = watching[current] || [];
  if (!list.includes(name)) list.push(name);
  watching[current] = list.slice(-6);
  $('watch-name').value = '';
  send({ type: 'watch', drone: current, names: watching[current] });
}

const fmtVal = v => v === null || v === undefined ? '–' : (typeof v === 'number' ? (Number.isInteger(v) ? v : v.toFixed(3)) : String(v));

export function renderDecks(name, t) {
  const { $, send } = ctx;
  const live = ['connected', 'testing', 'flying', 'mission'].includes(t.status);
  if (name !== current) {
    current = name;
    fillLists();
    $('cam-img').classList.add('hidden');
  }
  if (live && !asked[name]) { asked[name] = true; send({ type: 'toc', drone: name }); }
  if (!live) asked[name] = false;

  const decks = live ? (t.decks || []) : [];
  $('deck-hint').textContent = live ? `${decks.length} gevonden` : 'verbind eerst';
  const html = decks.map(dk => {
    const r = dk.result;
    let cls = '', text = dk.how || 'Geen vaste test, gebruik parameters en logwaarden';
    if (r) {
      text = r.text;
      cls = r.busy ? 'ask' : r.ok === true ? 'ok' : r.ok === false ? 'bad' : 'ask';
    }
    const idle = t.status === 'connected' && t.mode === 'idle' && !(r && r.busy);
    return `<div class="deck"><b>${esc(dk.label)}</b>
      <button class="btn btn-sm" data-test="${dk.id}" data-kind="${dk.test || ''}" ${idle ? '' : 'disabled'}>${r && r.busy ? 'Bezig…' : 'Test'}</button>
      <div class="res ${cls}">${esc(text)}</div></div>`;
  }).join('') || (live ? '<div class="muted small">Geen decks gevonden</div>' : '');
  if ($('deck-list').dataset.html !== html) { $('deck-list').dataset.html = html; $('deck-list').innerHTML = html; }

  const has = id => decks.some(d => d.id === id);
  $('deck-buzzer').classList.toggle('hidden', !has('bcBuzzer'));
  // Lampjes ook tonen als de drone ze wel kent (ring.effect) maar het deck een andere naam heeft
  const toc = tocs[name];
  const lights = has('bcLedRing') || has('bcColorLedBot') || (toc && toc.params.includes('ring.effect')) ||
    decks.some(d => /led|light|dome|ring/i.test(d.label || ''));
  $('deck-ring').classList.toggle('hidden', !lights);
  if (!live && rainbow) { clearInterval(rainbow.timer); rainbow = null; $('ring-rainbow').textContent = 'Regenboog testen'; }
  $('deck-camera').classList.toggle('hidden', !has('bcAI'));

  // Camera: steeds het nieuwste beeld ophalen zolang hij loopt.
  const cam = t.camera || {};
  $('cam-status').textContent = cam.running
    ? `${cam.frames} beelden · ${cam.fps} per seconde` + (cam.size ? ` · ${cam.size[0]}x${cam.size[1]}` : '')
    : (cam.error || (cam.frames ? 'gestopt' : 'Verbind de pc met de wifi van het AI-deck en klik Camera aan'));
  if (cam.running && cam.frames > 0 && !camBusy) {
    camBusy = true;
    const img = $('cam-img');
    img.onload = img.onerror = () => { camBusy = false; img.classList.remove('hidden'); };
    img.src = `/api/camera/${encodeURIComponent(name)}?t=${Date.now()}`;
  }

  const w = t.watch || {};
  const rows = Object.entries(w).map(([n, v]) =>
    `<div><span>${esc(n)}</span><b>${esc(fmtVal(v))}</b><button data-unwatch="${esc(n)}" title="Niet meer volgen">✕</button></div>`).join('');
  if ($('watch-list').innerHTML !== rows) $('watch-list').innerHTML = rows;
}

export function deckChips(t) {
  if (!t.decks || !t.decks.length) return '';
  return t.decks.map(d => `<i>${esc(d.label.replace(/ deck.*$/, ''))}</i>`).join('');
}
