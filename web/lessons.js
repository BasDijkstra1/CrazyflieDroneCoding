// Lessen rechts bij de scripts: kies een les, loop met de pijltjes door de stappen.
// De lessen zelf staan in de map lessen/ (zie gui/lessons.py en lessen/README.md), niet in de code.
import { getMode, onMode } from './mode.js';

const $ = id => document.getElementById(id);
const RANK = { makkelijk: 0, normaal: 1, expert: 2 };
const MODE_RANK = { easy: 0, normal: 1, expert: 2 };
const LEVEL_LABEL = { makkelijk: 'makkelijk', normaal: 'normaal', expert: 'expert' };
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

let lessons = [];
let cur = null;
let step = 0;
let openScript = () => {};

const store = {
  get(id) { try { return JSON.parse(localStorage.getItem('cf-les-' + id)) || {}; } catch (e) { return {}; } },
  set(id, v) { try { localStorage.setItem('cf-les-' + id, JSON.stringify(v)); } catch (e) { /* geen opslag: dan niet */ } },
};

const visible = () => lessons.filter(l => RANK[l.level] <= MODE_RANK[getMode()]);

function renderList() {
  const list = visible();
  const hiddenN = lessons.length - list.length;
  $('les-list').innerHTML = (list.map(l => {
    const p = store.get(l.id);
    const meta = p.done ? 'klaar' : p.step ? `stap ${Math.min(p.step + 1, l.steps.length)} van ${l.steps.length}` : `${l.steps.length} stappen`;
    return `<button class="les-card ${p.done ? 'done' : ''}" data-id="${esc(l.id)}"><b>${esc(l.title)}</b>` +
      (l.summary ? `<small>${esc(l.summary)}</small>` : '') +
      `<span class="les-meta"><span>${esc(LEVEL_LABEL[l.level])}</span><span>${esc(meta)}</span></span></button>`;
  }).join('') || '<p class="muted small">Nog geen lessen voor deze modus. Lessen staan als bestand in de map <span class="mono">lessen/</span>.</p>') +
    (hiddenN ? `<p class="muted small">${hiddenN} ${hiddenN === 1 ? 'les is' : 'lessen zijn'} verborgen in deze modus. Zet de modus hoger bij Instellingen > Coderen.</p>` : '');
}

function renderStep() {
  const les = cur, s = les.steps[step], last = step === les.steps.length - 1;
  $('les-count').textContent = `${les.title} · stap ${step + 1} van ${les.steps.length}`;
  $('les-body').innerHTML = `<h3>${esc(s.title)}</h3>${s.html}` +
    s.scripts.map(n => `<button class="btn btn-sm les-open" data-script="${esc(n)}">Open ${esc(n)}</button>`).join('');
  $('les-body').scrollTop = 0;
  $('les-dots').innerHTML = les.steps.map((st, i) =>
    `<button class="${i === step ? 'on' : i < step ? 'past' : ''}" data-i="${i}" title="${esc(st.title)}" aria-label="Stap ${i + 1}: ${esc(st.title)}"></button>`).join('');
  $('les-prev').disabled = step === 0;
  $('les-next').textContent = last ? 'Klaar ✓' : 'Verder ▶';
  store.set(les.id, { ...store.get(les.id), step });
}

function showList() {
  cur = null;
  $('les-view').classList.add('hidden');
  $('les-list').classList.remove('hidden');
  renderList();
}

function showLesson(id) {
  const les = lessons.find(l => l.id === id);
  if (!les) return;
  cur = les;
  const p = store.get(id);
  step = p.done ? 0 : Math.min(p.step || 0, les.steps.length - 1);
  $('les-list').classList.add('hidden');
  $('les-view').classList.remove('hidden');
  renderStep();
}

function go(delta) {
  if (!cur) return;
  const n = step + delta;
  if (n < 0) return;
  if (n >= cur.steps.length) {                 // voorbij de laatste stap: les klaar
    store.set(cur.id, { step: 0, done: true });
    showList();
    return;
  }
  step = n;
  renderStep();
}

export async function loadLessons() {
  try { lessons = (await (await fetch('/api/lessons')).json()).lessons || []; } catch (e) { lessons = []; }
  if (cur && !lessons.find(l => l.id === cur.id)) cur = null;
  if (cur) { cur = lessons.find(l => l.id === cur.id); step = Math.min(step, cur.steps.length - 1); renderStep(); } else renderList();
}

function showTab(name) {
  document.querySelectorAll('.les-tabs [data-ltab]').forEach(b => b.classList.toggle('active', b.dataset.ltab === name));
  $('les-cmds').classList.toggle('hidden', name !== 'cmds');
  $('les-list').classList.toggle('hidden', name !== 'lessons' || !!cur);
  $('les-view').classList.toggle('hidden', name !== 'lessons' || !cur);
  if (name === 'cmds' && !$('les-cmds').src.includes('commandos')) {
    const theme = window.CFTheme ? window.CFTheme.get() : 'dark';
    $('les-cmds').src = '/handleiding/12-commandos.md?thema=' + theme;
  }
}

export function initLessons(opts) {
  openScript = opts.openScript;
  $('les-list').addEventListener('click', e => { const b = e.target.closest('.les-card'); if (b) showLesson(b.dataset.id); });
  $('les-back').addEventListener('click', showList);
  $('les-prev').addEventListener('click', () => go(-1));
  $('les-next').addEventListener('click', () => go(1));
  $('les-dots').addEventListener('click', e => { const b = e.target.closest('[data-i]'); if (b && cur) { step = Number(b.dataset.i); renderStep(); } });
  $('les-body').addEventListener('click', e => { const b = e.target.closest('[data-script]'); if (b) openScript(b.dataset.script); });
  document.querySelectorAll('.les-tabs [data-ltab]').forEach(b => b.addEventListener('click', () => showTab(b.dataset.ltab)));
  $('les-collapse').addEventListener('click', () => document.getElementById('view-scripts').classList.toggle('les-small'));
  // Een les aangepast of toegevoegd? Bij het openen van het tabblad Scripts worden ze opnieuw gelezen
  document.querySelector('.tabs button[data-view="scripts"]').addEventListener('click', loadLessons);
  onMode(() => {
    if (!$('les-cmds').classList.contains('hidden') && getMode() !== 'expert') showTab('lessons');
    if (cur && RANK[cur.level] > MODE_RANK[getMode()]) showList(); else if (!cur) renderList();
  });
  loadLessons();
}
