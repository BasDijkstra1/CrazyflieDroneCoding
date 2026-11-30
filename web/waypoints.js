// Menu Waypoints: punten van de eigen route bewerken (tabel + voorvertoning).
const $ = id => document.getElementById(id);
let points = [];
let dirty = false;
let cage = 2;

function msg(kind, text) {
  const el = $('wp-msg');
  el.textContent = text;
  el.className = 'msg ' + kind;
}

function render() {
  $('wp-rows').innerHTML = points.map((p, i) => `
    <tr>
      <td>${i + 1}</td>
      <td><input type="number" step="0.1" data-i="${i}" data-k="x" value="${p.x}"></td>
      <td><input type="number" step="0.1" data-i="${i}" data-k="y" value="${p.y}"></td>
      <td class="wp-actions">
        <button data-act="up" data-i="${i}" title="Omhoog" ${i === 0 ? 'disabled' : ''}>↑</button>
        <button data-act="down" data-i="${i}" title="Omlaag" ${i === points.length - 1 ? 'disabled' : ''}>↓</button>
        <button data-act="del" data-i="${i}" title="Verwijderen">✕</button>
      </td>
    </tr>`).join('') || '<tr><td colspan="4" class="muted">Nog geen punten. Klik op "+ Punt toevoegen".</td></tr>';
  drawMap();
}

function drawMap() {
  const all = [{ x: 0, y: 0 }, ...points];
  const ext = Math.max(2, cage, ...all.map(p => Math.max(Math.abs(p.x), Math.abs(p.y)))) + 0.5;
  const svg = $('wp-svg');
  // x (vooruit) gaat omhoog, y (links) gaat naar links
  const X = p => -p.y, Y = p => -p.x;
  svg.setAttribute('viewBox', `${-ext} ${-ext} ${2 * ext} ${2 * ext}`);
  const grid = [];
  for (let g = -Math.floor(ext); g <= Math.floor(ext); g++) {
    grid.push(`<line x1="${g}" y1="${-ext}" x2="${g}" y2="${ext}" class="g"/><line x1="${-ext}" y1="${g}" x2="${ext}" y2="${g}" class="g"/>`);
  }
  const line = all.length > 1 ? `<polyline class="route" points="${all.map(p => `${X(p)},${Y(p)}`).join(' ')}"/>` : '';
  const dots = points.map((p, i) => `<circle cx="${X(p)}" cy="${Y(p)}" r="0.12" class="pt"/>
    <text x="${X(p) + 0.18}" y="${Y(p) - 0.12}" class="lbl">${i + 1}</text>`).join('');
  const cageBox = `<rect x="${-cage}" y="${-cage}" width="${2 * cage}" height="${2 * cage}" class="cage"/>`;
  svg.innerHTML = grid.join('') + cageBox + line + `<circle cx="0" cy="0" r="0.15" class="start"/>` + dots;
}

async function load() {
  try {
    const r = await (await fetch('/api/route')).json();
    points = r.points || [];
    if (r.cage) cage = r.cage;
    dirty = false;
    render();
  } catch (e) { msg('err', 'Route ophalen mislukt'); }
}

async function save() {
  const r = await (await fetch('/api/route', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ points }),
  })).json();
  if (r.ok) { points = r.points; dirty = false; render(); msg('ok', `Opgeslagen: ${points.length} punten.`); return true; }
  msg('err', r.error || 'Opslaan mislukt');
  return false;
}

$('wp-rows').addEventListener('input', e => {
  const t = e.target;
  if (!t.dataset.k) return;
  const v = parseFloat(t.value);
  if (Number.isFinite(v)) { points[+t.dataset.i][t.dataset.k] = v; dirty = true; drawMap(); }
});
$('wp-rows').addEventListener('click', e => {
  const b = e.target.closest('button[data-act]');
  if (!b) return;
  const i = +b.dataset.i;
  if (b.dataset.act === 'del') points.splice(i, 1);
  if (b.dataset.act === 'up' && i > 0) [points[i - 1], points[i]] = [points[i], points[i - 1]];
  if (b.dataset.act === 'down' && i < points.length - 1) [points[i + 1], points[i]] = [points[i], points[i + 1]];
  dirty = true;
  render();
});
$('wp-add').addEventListener('click', () => {
  const last = points[points.length - 1] || { x: 0, y: 0 };
  points.push({ x: +(last.x + 0.5).toFixed(2), y: last.y });
  dirty = true;
  render();
});
$('wp-square').addEventListener('click', () => {
  points = [{ x: 1, y: 0 }, { x: 1, y: 1 }, { x: 0, y: 1 }, { x: 0, y: 0 }];
  dirty = true;
  render();
});
$('wp-clear').addEventListener('click', () => { points = []; dirty = true; render(); });
$('wp-save').addEventListener('click', save);
$('wp-fly').addEventListener('click', async () => {
  if (!points.length) { msg('err', 'Maak eerst minstens één punt'); return; }
  if (!(await save())) return;
  document.dispatchEvent(new CustomEvent('wp-fly'));
});
function studio(open) {
  const frame = $('wp-frame');
  frame.classList.toggle('hidden', !open);
  $('wp-back').classList.toggle('hidden', !open);
  $('wp-menu').classList.toggle('hidden', open);
  if (open && !frame.src) frame.src = frame.dataset.src;
}
$('wp-studio').addEventListener('click', () => studio(true));
$('wp-back').addEventListener('click', () => studio(false));

document.querySelector('.tabs button[data-view="waypoints"]').addEventListener('click', () => { if (!dirty) load(); });
render();
load();
