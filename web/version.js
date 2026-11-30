// Versienummer tonen (Instellingen en Admin). Zegt ook als de server oudere code draait dan er op schijf staat.
export async function showVersion(el) {
  if (!el) return;
  try {
    const v = await (await fetch('/api/version')).json();
    el.textContent = `versie ${v.version}` + (v.commit ? ` · ${v.commit}` : '') +
      (v.restart_needed ? ` · nieuwere versie (${v.on_disk}) staat klaar: herstart het paneel` : '');
    el.style.color = v.restart_needed ? 'var(--warn)' : '';
  } catch (e) {
    el.textContent = '';
  }
}
