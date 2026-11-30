import { PERSONALITIES, SCENES } from './scenes.js';
import { sceneSpeed } from './scene-definition.js';

const rareInterval = 10 * 60 * 1000;
const rareChance = .025;
const lively = new Set(['little-dance', 'oops', 'peekaboo', 'flight-practice']);
const parkImmediately = new Set(['not-visible', 'hidden', 'disconnected', 'quiet', 'reduced-motion', 'sleeping']);

export class Personality {
  #last = null;
  #recent = new Map();
  #lastRare = -Infinity;
  #returnUntil = 0;
  #session = null;
  #timer;
  #nextAt = null;
  #settings;
  #blocked = 'disconnected';
  #scheduleKey;

  constructor(player, notify) {
    this.player = player;
    this.notify = notify;
  }

  get scene() { return this.#session?.name ?? null; }
  get nextAt() { return this.#nextAt; }
  get progress() {
    return this.#session ? Math.min(1, (performance.now() - this.#session.start) / this.#session.duration) : 0;
  }
  get status() {
    if (this.#session) return 'running';
    if (this.#nextAt !== null) return 'scheduled';
    return this.#settings?.autonomous && this.#settings.activityLevel > 0 ? 'paused' : 'disabled';
  }

  #weight(name) {
    const config = this.#settings;
    const weight = config.sceneWeights[name] ?? SCENES[name].weight;
    return weight * (lively.has(name) ? PERSONALITIES[config.personality].playfulness : 1);
  }

  #eligible(rare, scheduled, now) {
    return Object.keys(SCENES).filter(name => {
      const scene = SCENES[name];
      return Boolean(scene.rare) === rare && name !== this.#last && this.#weight(name) > 0 &&
        (!scheduled || (this.#availableAt(name) <= now && (!scene.onReturn || now < this.#returnUntil)));
    });
  }

  #availableAt(name) {
    const cooldown = this.#settings.sceneCooldowns[name] ?? SCENES[name].cooldown;
    return (this.#recent.get(name) ?? -Infinity) + cooldown;
  }

  #pick(names) {
    if (!names.length) return null;
    let remaining = Math.random() * names.reduce((total, name) => total + this.#weight(name), 0);
    for (const name of names) {
      remaining -= this.#weight(name);
      if (remaining < 0) return name;
    }
    return names.at(-1);
  }

  #announceSchedule() {
    const detail = { status: this.status, nextAt: this.#nextAt, reason: this.#blocked };
    const key = JSON.stringify(detail);
    if (key === this.#scheduleKey) return;
    this.#scheduleKey = key;
    this.notify('schedule', detail);
  }

  #clearTimer() {
    clearTimeout(this.#timer);
    this.#nextAt = null;
  }

  update(settings, blocked, reschedule = false) {
    this.#settings = settings;
    this.#blocked = blocked;
    if (this.#session && (blocked || ((!settings.autonomous || !settings.activityLevel) && this.#session.source === 'autonomous'))) {
      this.cancel(blocked ?? 'disabled');
    }
    if (parkImmediately.has(blocked)) this.player.stopSettling?.();
    if (reschedule || blocked || !settings.autonomous || !settings.activityLevel) this.#clearTimer();
    this.#schedule();
  }

  #schedule() {
    const config = this.#settings;
    if (config?.autonomous && config.activityLevel > 0 && !this.#blocked && !this.scene && this.#nextAt === null) {
      const candidates = this.#eligible(false, false);
      if (candidates.length) {
        const now = Date.now();
        const { min, max } = config.sceneInterval ?? PERSONALITIES[config.personality];
        const interval = Math.max(1000, (min + Math.random() * (max - min)) / config.activityLevel);
        const firstReady = Math.min(...candidates.map(name => this.#availableAt(name)));
        this.#nextAt = Math.ceil(Math.max(now + interval, firstReady));
        this.#timer = setTimeout(() => this.#runScheduled(), this.#nextAt - now);
      }
    }
    this.#announceSchedule();
  }

  #runScheduled() {
    this.#clearTimer();
    if (this.#blocked || !this.#settings.autonomous || !this.#settings.activityLevel) return this.#schedule();
    const now = Date.now();
    let name = null;
    if (this.#settings.easterEggs && now - this.#lastRare >= rareInterval && Math.random() < rareChance) {
      name = this.#pick(this.#eligible(true, true, now));
    }
    name ??= this.#pick(this.#eligible(false, true, now));
    if (name) void this.play(name, {}, 'autonomous');
    else this.#schedule();
  }

  returned() { this.#returnUntil = Date.now() + 90000; }

  random(options) {
    if (!this.#settings) return Promise.resolve(false);
    const name = this.#pick(this.#eligible(false, false));
    return name ? this.play(name, options) : Promise.resolve(false);
  }

  play(name, options = {}, source = 'manual') {
    if (!Object.hasOwn(SCENES, name)) throw new RangeError('Unknown Buzz scene: ' + name);
    return this.#play(name, SCENES[name], options, source);
  }

  playDefinition(definition, options = {}) {
    return this.#play(definition.name, definition, options, 'manual');
  }

  #play(name, scene, options, source) {
    if (this.#blocked || options.signal?.aborted) return Promise.resolve(false);
    this.cancel('replaced');
    if (this.#session || this.#blocked || options.signal?.aborted) return Promise.resolve(false);
    this.#clearTimer();
    const controller = new AbortController();
    const now = Date.now();
    this.#last = name;
    this.#recent.set(name, now);
    if (scene.rare && source === 'autonomous') this.#lastRare = now;
    const abort = () => this.cancel('aborted');
    options.signal?.addEventListener('abort', abort, { once: true });
    const speed = sceneSpeed(options.speed);
    const session = { name, label: scene.label, source, controller, start: performance.now(),
      duration: scene.duration / speed, detach: () => options.signal?.removeEventListener('abort', abort) };
    this.#session = session;
    this.notify('start', { name, source, label: scene.label });
    if (this.#session !== session) return Promise.resolve(false);
    this.#announceSchedule();
    const { motionIntensity, personality } = this.#settings;
    const intensity = Math.min(1.5, motionIntensity * PERSONALITIES[personality].motion);
    return this.player.play(scene, { name, source, intensity, speed, signal: controller.signal }).then(
      finished => {
        this.#finish(session, finished, finished ? 'completed' : 'cancelled');
        return finished && !controller.signal.aborted;
      },
      () => {
        controller.abort('error');
        this.#finish(session, false, 'error');
        return false;
      },
    );
  }

  #finish(session, finished, reason) {
    if (this.#session !== session) return;
    this.#session = null;
    session.detach();
    this.notify('end', { name: session.name, source: session.source, label: session.label,
      status: finished ? 'finished' : 'cancelled', reason });
    this.#schedule();
  }

  cancel(reason = 'interrupted') {
    const session = this.#session;
    if (!session) return false;
    session.controller.abort(reason);
    this.#finish(session, false, reason);
    return true;
  }

  reset() {
    this.#blocked = 'reset';
    this.#clearTimer();
    this.cancel('reset');
    this.player.stopSettling?.();
    this.#last = null;
    this.#recent.clear();
    this.#lastRare = -Infinity;
    this.#returnUntil = 0;
  }
}
