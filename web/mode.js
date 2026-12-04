// De modus voor het coderen (easy, normal, expert), ingesteld bij Instellingen > Coderen.
// Andere modules luisteren met onMode() en passen zich aan; body[data-code-mode] is er voor CSS.
let mode = 'normal';
const listeners = [];

export const getMode = () => mode;
export const onMode = f => { listeners.push(f); f(mode); };

export function setMode(m) {
  if (!['easy', 'normal', 'expert'].includes(m)) m = 'normal';
  const changed = m !== mode;
  mode = m;
  document.body.dataset.codeMode = m;
  if (changed || !listeners.length) listeners.forEach(f => f(m));
}

export async function loadMode() {
  try {
    const s = await (await fetch('/api/settings')).json();
    setMode(s.settings.CODE_MODE);
  } catch (e) { /* zonder server blijft het normaal */ }
}
