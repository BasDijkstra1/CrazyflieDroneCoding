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
