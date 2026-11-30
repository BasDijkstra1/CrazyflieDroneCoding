import { clamp } from './config.js';

const svgNS = 'http://www.w3.org/2000/svg';
const palette = ['#85CEE4', '#A8E7D8', '#FFDD00', '#DB789A'];
const line = d => '<path d="' + d + '" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>';
const glyphs = {
  spark: line('M-6 2-1-4 1 0 6-3'),
  star: '<path d="M0-7 2-2 7-2 3 1 4 6 0 3-4 6-3 1-7-2-2-2Z"/>',
  heart: '<path d="M0 6C-2 4-11-2-6-6-3-8-1-7 0-4 1-7 3-8 6-6 11-2 2 4 0 6Z"/>',
  confetti: '<rect x="-3" y="-2" width="6" height="4" rx="1"/>',
  cloud: '<path d="M-9 5A5 5 0 0 1-10-5a6 6 0 0 1 11-1 5 5 0 1 1 7 10z"/>',
  dust: '<circle r="2.4"/><circle cx="5" cy="-4" r="1.6" opacity=".48"/>',
  trail: line('M-11 0H9m-6 4h11'),
  tear: '<path d="M0-8C0-5-5-1-5 3a5 5 0 0 0 10 0c0-4-5-8-5-11z"/>',
  blush: '<ellipse rx="9" ry="3" opacity=".65"/>',
  bulb: line('M-4 3a6 6 0 1 1 8 0v4h-8zM-2 10h4M0-10v-3m-9 6-2-2m20 2 2-2'),
  question: line('M-4-4c0-5 8-6 8-1 0 3-4 3-4 6m0 4v1'),
  exclamation: line('M0-8v9m0 4v1'),
  scan: '<path d="M-28-1H28L34 6H-34Z" opacity=".26"/>' + line('M-28-1H28'),
  glitch: '<path d="M-17-6h17v2h-17zM2-2h15v2H2zM-15 3h28v2h-28z" opacity=".63"/>',
  charge: line('M-2-8-6 1h6l-2 7 8-10h-6l2-6'),
  code: '<text text-anchor="middle" y="3" font-size="9" font-family="monospace" font-weight="700">01</text>',
  error: '<rect x="-47" y="-15" width="94" height="30" rx="4" fill="#232936" stroke="currentColor" stroke-width="1.2"/>' +
    '<text x="0" y="-3" text-anchor="middle" font-size="7" font-family="system-ui,sans-serif" font-weight="700">BUZZ · SIMULATIE</text>' +
    '<text x="0" y="8" text-anchor="middle" font-size="8" font-family="system-ui,sans-serif">Fictieve fout</text>',
  thought: '<ellipse rx="19" ry="11" fill="#232936" stroke="currentColor"/><circle cx="-13" cy="12" r="3"/><circle cx="-19" cy="17" r="1.5"/>' +
    '<circle cx="-7" r="1.5"/><circle r="1.5"/><circle cx="7" r="1.5"/>',
  bug: '<ellipse rx="3" ry="5"/>' + line('M-3-2-6-4m3 6-3 2m9-6 3-2m-3 6 3 2'),
};

// label, glyph, movement, default count, default colour, relative vertical origin
const definitions = {
  confetti: ['Confetti', 'confetti', 'burst', 24, null, -.36],
  hearts: ['Hartjes', 'heart', 'float', 7, '#DB789A', -.15],
  stars: ['Sterren', 'star', 'burst', 8, '#FFDD00', -.26],
  smoke: ['Rookwolkjes', 'cloud', 'float', 12, '#C6C5BF', .12],
  sparks: ['Vonken', 'spark', 'burst', 12, '#FFDD00', .04],
  exhaust: ['Raketuitlaat', 'cloud', 'down', 14, '#FFDD00', .34],
  trails: ['Snelheidslijnen', 'trail', 'stream', 8, '#85CEE4', .04],
  dust: ['Stof', 'dust', 'burst', 14, '#C6C5BF', .39],
  glitch: ['Digitale storing', 'glitch', 'stream', 5, '#DB789A', 0],
  lightbulb: ['Lampje', 'bulb', 'mark', 1, '#FFDD00', -.41],
  questions: ['Vraagtekens', 'question', 'float', 3, '#85CEE4', -.33],
  exclamations: ['Uitroeptekens', 'exclamation', 'float', 3, '#FFDD00', -.31],
  tears: ['Tranen', 'tear', 'down', 6, '#85CEE4', .11],
  blush: ['Blozende wangen', 'blush', 'cheeks', 2, '#DB789A', .10],
  scanning: ['Scanstraal', 'scan', 'sweep', 1, '#85CEE4', -.1],
  charging: ['Opladen', 'charge', 'float', 5, '#A8E7D8', .15],
  'code-rain': ['Digitale coderegen', 'code', 'rain', 24, '#A8E7D8', -.31],
  'fictional-error': ['Fictief foutvenster', 'error', 'mark', 1, '#FFDD00', 0],
  thought: ['Gedachtewolkje', 'thought', 'mark', 1, '#85CEE4', -.39],
  bug: ['Digitaal insect', 'bug', 'bug', 1, '#85CEE4', -.15],
};

export const EFFECT_CATALOG = Object.freeze(Object.fromEntries(
  Object.entries(definitions).map(([name, [label]]) => [name, label]),
));

export function readEffect(name, options = {}) {
  if (!Object.hasOwn(definitions, name)) throw new RangeError('Unknown Buzz effect: ' + name);
  if (!options || typeof options !== 'object' || Array.isArray(options)) throw new TypeError('Invalid effect options');
  const { duration = 1400, intensity = 1, count = definitions[name][3], color,
    attach = 'buzz', position, driftX = 0, driftY = 0, signal } = options;
  if (![duration, intensity, count, driftX, driftY].every(Number.isFinite) ||
      (position !== undefined && (!Number.isFinite(position?.x) || !Number.isFinite(position?.y)))) {
    throw new TypeError('Effect coordinates, count and timing must be finite');
  }
  if (!['buzz', 'stage'].includes(attach) || (color !== undefined && !/^#[0-9a-f]{6}$/i.test(color))) {
    throw new TypeError('Effect attachment or color is invalid');
  }
  return {
    duration: clamp(duration, 90, 4500), intensity: clamp(intensity, 0, 2), count: clamp(Math.round(count), 1, 30),
    color, attach, position, driftX: clamp(driftX, -220, 220), driftY: clamp(driftY, -150, 150), signal,
  };
}

function random(min, max) { return min + Math.random() * (max - min); }

export class Effects {
  #active = new Set();
  #frame = 0;
  #areaKey;

  constructor(field, bounds, actor, display) {
    this.field = field;
    this.svg = field.querySelector('svg');
    this.bounds = bounds;
    this.actor = actor;
    this.display = display;
  }

  play(name, options, still) {
    const settings = readEffect(name, options);
    if (settings.signal?.aborted) return Promise.resolve(false);
    const [, glyph, kind, , baseColor, height] = definitions[name];
    if (this.#active.size >= 3) this.#active.values().next().value.finish(false);
    const group = this.svg.ownerDocument.createElementNS(svgNS, 'g');
    group.dataset.effectRun = name;
    const count = still || name === 'fictional-error' ? 1 : settings.count;
    const particles = Array.from({ length: count }, (_, index) => {
      const node = this.svg.ownerDocument.createElementNS(svgNS, 'g');
      const color = settings.color ?? baseColor ?? palette[index % palette.length];
      node.setAttribute('color', color);
      node.setAttribute('fill', color);
      node.innerHTML = glyphs[glyph];
      group.append(node);
      return { node, angle: random(0, 2 * Math.PI), speed: random(.68, 1.25), delay: count === 1 ? 0 : random(0, .32),
        across: random(-1, 1), size: count === 1 ? 1 : random(.7, 1.15) };
    });
    this.svg.append(group);
    this.field.hidden = false;
    const actor = this.actor();
    const start = performance.now();
    return new Promise(resolve => {
      let timer;
      const abort = () => finish(false);
      const finish = result => {
        if (!this.#active.delete(run)) return;
        clearTimeout(timer);
        settings.signal?.removeEventListener('abort', abort);
        group.remove();
        if (!this.#active.size) {
          cancelAnimationFrame(this.#frame);
          this.#frame = 0;
          this.field.hidden = true;
        }
        resolve(result);
      };
      const run = {
        name, kind, height, group, particles, settings, still, start, finish,
        origin: settings.position ?? { x: actor.left + actor.width / 2, y: actor.top + actor.height * (.5 + height) },
        time: still ? Math.min(settings.duration, 1000) : settings.duration,
      };
      this.#active.add(run);
      settings.signal?.addEventListener('abort', abort, { once: true });
      if (still) {
        this.#paint(start);
        timer = setTimeout(() => finish(true), run.time);
      } else if (!this.#frame) this.#frame = requestAnimationFrame(this.#tick);
    });
  }

  #tick = now => {
    this.#frame = 0;
    this.#paint(now);
    if ([...this.#active].some(run => !run.still)) this.#frame = requestAnimationFrame(this.#tick);
  };

  #paint(now) {
    const area = this.bounds();
    const actor = this.actor();
    const key = [area.left, area.top, area.right, area.bottom].join(':');
    if (key !== this.#areaKey) {
      this.#areaKey = key;
      Object.assign(this.field.style, { left: area.left + 'px', top: area.top + 'px',
        width: (area.right - area.left) + 'px', height: (area.bottom - area.top) + 'px' });
    }
    for (const run of this.#active) {
      const fraction = clamp((now - run.start) / run.time, 0, 1);
      if (fraction === 1) {
        run.finish(true);
        continue;
      }
      this.#draw(run, fraction, run.name === 'fictional-error' ? this.display() : actor, area);
    }
  }

  #draw(run, fraction, actor, area) {
    const { settings, kind, origin, height, still, particles, name } = run;
    const attached = settings.attach === 'buzz' || name === 'fictional-error';
    const position = settings.position ?? { x: 0, y: 0 };
    const startX = attached ? actor.left + actor.width / 2 + position.x : origin.x;
    const startY = attached ? actor.top + actor.height * (.5 + height) +
      (name === 'fictional-error' ? clamp(position.y, -actor.height / 4, actor.height / 4) : position.y) : origin.y;
    const amplitude = settings.intensity * clamp(actor.width / 270, .55, 1.55);
    const moving = still ? 0 : amplitude;
    const edges = name === 'fictional-error'
      ? { left: Math.max(area.left, actor.left), right: Math.min(area.right, actor.right),
        top: Math.max(area.top, actor.top), bottom: Math.min(area.bottom, actor.bottom) }
      : area;
    const margin = name === 'fictional-error' ? 48 : kind === 'sweep' ? 35 : 19;
    const positionOn = (value, low, high) => high - low < 2 * margin ? (low + high) / 2 : clamp(value, low + margin, high - margin);
    for (const [index, particle] of particles.entries()) {
      const phase = still ? .45 : clamp((fraction - particle.delay) / (1 - particle.delay), 0, 1);
      const travel = (1 - (1 - phase) ** 2) * particle.speed * moving;
      let x = (still ? 0 : settings.driftX * phase);
      let y = (still ? 0 : settings.driftY * phase);
      switch (kind) {
        case 'burst': x += Math.cos(particle.angle) * 100 * travel; y += Math.sin(particle.angle) * 65 * travel + phase ** 2 * 29 * moving; break;
        case 'float': x += particle.across * 94 * travel; y -= 74 * travel; break;
        case 'down': x += particle.across * 37 * travel; y += 98 * travel; break;
        case 'stream': x -= 120 * travel; y += particle.across * 36 * travel; break;
        case 'rain': x += particle.across * 112 * moving; y += 121 * travel; break;
        case 'cheeks': x += (index % 2 ? 1 : -1) * actor.width * .17; break;
        case 'sweep': y += (phase - .5) * 100 * moving; break;
        case 'bug': x += Math.cos(phase * 2 * Math.PI) * 81 * moving; y += Math.sin(phase * 3 * Math.PI) * 42 * moving; break;
      }
      if (name === 'fictional-error' && (edges.right - edges.left < 12 || edges.bottom - edges.top < 12)) {
        particle.node.setAttribute('opacity', 0);
        continue;
      }
      const scale = name === 'fictional-error'
        ? Math.min(1, (edges.right - edges.left) / 96, (edges.bottom - edges.top) / 31)
        : particle.size * (.75 + amplitude * .32);
      const localX = positionOn(startX + x, edges.left, edges.right) - area.left;
      const localY = positionOn(startY + y, edges.top, edges.bottom) - area.top;
      const alpha = still ? .85 : Math.min(1, phase * 8, (1 - phase) * 4);
      particle.node.setAttribute('opacity', alpha);
      particle.node.setAttribute('transform', 'translate(' + localX + ' ' + localY + ') scale(' + scale + ')');
    }
  }

  clear() {
    for (const run of this.#active) run.finish(false);
  }
}
