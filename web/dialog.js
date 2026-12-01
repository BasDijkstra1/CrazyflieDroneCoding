// Eigen dialoogvensters in plaats van confirm(), prompt() en alert() van de browser.
// In de kioskmodus van Firefox (volledig scherm) blijven die browservensters soms onzichtbaar,
// terwijl ze de hele pagina blokkeren: dan lijkt het paneel vast te lopen.
//
//   if (await ask('Script verwijderen?')) ...            ja/nee, geeft true of false
//   const name = await ask('Naam:', { input: '' })       tekstveld, geeft de tekst of null
//   await tell('Opslaan mislukt')                        alleen een melding met OK

function build(text, { input = null, ok = 'OK', cancel = 'Annuleren', danger = false } = {}) {
  return new Promise(resolve => {
    const wrap = document.createElement('div');
    wrap.className = 'modal dlg';
    wrap.innerHTML = `
      <div class="modal-card" role="dialog" aria-modal="true" style="width:min(460px,92vw)">
        <div class="modal-body">
          <p class="dlg-text" style="margin:0 0 12px;white-space:pre-line"></p>
          ${input !== null ? '<input class="dlg-input" spellcheck="false" style="width:100%">' : ''}
        </div>
        <div class="modal-foot" style="justify-content:flex-end">
          ${cancel ? '<button class="btn dlg-cancel"></button>' : ''}
          <button class="btn ${danger ? 'btn-danger' : 'btn-primary'} dlg-ok"></button>
        </div>
      </div>`;
    wrap.querySelector('.dlg-text').textContent = text;
    wrap.querySelector('.dlg-ok').textContent = ok;
    if (cancel) wrap.querySelector('.dlg-cancel').textContent = cancel;
    const field = wrap.querySelector('.dlg-input');
    if (field) field.value = input;

    const done = value => {
      document.removeEventListener('keydown', onKey, true);
      wrap.remove();
      resolve(value);
    };
    const yes = () => done(field ? field.value : true);
    const no = () => done(field ? null : false);
    function onKey(e) {
      if (!document.body.contains(wrap)) { document.removeEventListener('keydown', onKey, true); return; }
      if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); cancel ? no() : yes(); }
      else if (e.key === 'Enter') { e.preventDefault(); e.stopImmediatePropagation(); yes(); }
      else if (e.key === ' ' && document.activeElement !== field) e.preventDefault();   // spatie: noodstop gaat door (app.js)
      else e.stopPropagation();   // geen dronetoetsen terwijl het venster open is
    }
    document.addEventListener('keydown', onKey, true);
    wrap.querySelector('.dlg-ok').addEventListener('click', yes);
    wrap.querySelector('.dlg-cancel')?.addEventListener('click', no);
    wrap.addEventListener('click', e => { if (e.target === wrap) (cancel ? no : yes)(); });
    document.body.appendChild(wrap);
    (field || wrap.querySelector('.dlg-ok')).focus();
    if (field) field.select();
  });
}

export function ask(text, options = {}) {
  return build(text, { ok: options.input !== undefined ? 'OK' : 'Ja', ...options });
}

export function tell(text) {
  return build(text, { cancel: null });
}

// Belangrijke melding van het paneel (noodstop, accu, verbinding, opstijgen geweigerd) als venster met OK.
// Er staat er hooguit één open: nieuwe meldingen komen in hetzelfde venster erbij.
// Anders dan ask() en tell() houdt dit venster de toetsen niet tegen: tijdens het vliegen blijven de
// dronetoetsen en de noodstop (spatie) gewoon werken. Enter of Escape sluit het venster.
let notice = null;
const NOTICE_MAX = 6;

export function notify(text, level = 'error') {
  if (notice && document.body.contains(notice.wrap)) {
    const items = notice.list.children;
    const last = items[items.length - 1];
    if (last && last.dataset.text === text) {          // dezelfde melding nog eens: teller ophogen
      const n = Number(last.dataset.n || 1) + 1;
      last.dataset.n = n;
      last.textContent = `${text} (${n}×)`;
    } else {
      addNotice(text, level);
    }
    while (notice.list.childElementCount > NOTICE_MAX) notice.list.firstChild.remove();
    return;
  }
  const wrap = document.createElement('div');
  wrap.className = 'modal dlg notice';
  wrap.innerHTML = `
    <div class="modal-card" role="alertdialog" aria-modal="false" style="width:min(480px,92vw)">
      <div class="modal-body">
        <div class="notice-title"></div>
        <ul class="notice-list"></ul>
      </div>
      <div class="modal-foot" style="justify-content:flex-end">
        <span class="muted small" style="margin-right:auto">Spatie blijft de noodstop</span>
        <button class="btn btn-primary dlg-ok">OK</button>
      </div>
    </div>`;
  notice = { wrap, list: wrap.querySelector('.notice-list') };
  wrap.querySelector('.notice-title').textContent = level === 'error' ? 'Let op' : 'Melding';
  addNotice(text, level);
  const close = () => {
    document.removeEventListener('keydown', onKey, true);
    wrap.remove();
    notice = null;
  };
  function onKey(e) {
    if (e.key === 'Enter' || e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); close(); }
  }
  document.addEventListener('keydown', onKey, true);
  const ok = wrap.querySelector('.dlg-ok');
  ok.addEventListener('click', close);
  ok.addEventListener('keydown', e => { if (e.key === ' ') e.preventDefault(); });   // spatie = noodstop, niet OK
  document.body.appendChild(wrap);
}

function addNotice(t, lv) {
  const li = document.createElement('li');
  li.className = lv;
  li.dataset.text = t;
  li.textContent = t;
  notice.list.appendChild(li);
}
