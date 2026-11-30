import { milliseconds } from './config.js';

const neutral = { transform: 'none', opacity: 1 };
const gestures = {
  hover: [neutral, { transform: 'translateY(-7px)' }, neutral],
  think: [neutral, { transform: 'rotate(-5deg)' }, { transform: 'rotate(-5deg)' }, neutral],
  speak: [neutral, { transform: 'translateY(-3px)' }, neutral],
  celebrate: [neutral, { transform: 'translateY(-14px) rotate(-5deg)' }, { transform: 'translateY(-7px) rotate(4deg)' }, neutral],
  sleep: [neutral, { transform: 'translateY(6px) scale(.98)' }, neutral],
  'wake-up': [neutral, { transform: 'translateY(-5px) scale(1.015)' }, neutral],
  enter: [{ transform: 'translateY(22px) scale(.92)', opacity: 0 }, neutral],
  exit: [neutral, { transform: 'translateY(22px) scale(.92)', opacity: 0 }],
};

const durations = {
  hover: 1000, think: 850, speak: 420, celebrate: 850,
  sleep: 850, 'wake-up': 480, enter: 460, exit: 380,
};

export const ANIMATIONS = Object.freeze([
  'hover', 'blink', 'look-at', 'follow-cursor', 'think', 'speak',
  'celebrate', 'fly-to', 'sleep', 'wake-up', 'enter', 'exit',
]);

export class Animations {
  #jobs = new Map();

  get busy() {
    return [...this.#jobs.keys()].some(channel => channel !== 'blink');
  }

  constructor(onStart, onEnd) {
    this.onStart = onStart;
    this.onEnd = onEnd;
  }

  cancel(channel) {
    this.#jobs.get(channel)?.settle(false);
  }

  cancelAll() {
    for (const job of [...this.#jobs.values()]) job.settle(false);
  }

  finishAll() {
    for (const job of [...this.#jobs.values()]) job.settle(true);
  }

  play(name, channel, layers, keyframes, timing, { signal, onSettle } = {}) {
    if (signal?.aborted) return Promise.resolve(false);
    this.cancel(channel);
    if (this.#jobs.has(channel) || signal?.aborted) return Promise.resolve(false);
    const animations = timing.duration ? layers.map(layer => layer.animate(keyframes, timing)) : [];
    let resolve;
    const result = new Promise(done => { resolve = done; });
    const job = {
      settle: finished => {
        if (this.#jobs.get(channel) !== job) return;
        this.#jobs.delete(channel);
        signal?.removeEventListener('abort', abort);
        onSettle?.(finished);
        for (const animation of animations) animation.cancel();
        resolve(finished);
        this.onEnd(name, finished);
      },
    };
    const abort = () => job.settle(false);
    this.#jobs.set(channel, job);
    signal?.addEventListener('abort', abort, { once: true });
    Promise.all(animations.map(animation => animation.finished)).then(() => job.settle(true), abort);
    this.onStart(name);
    return result;
  }

  gesture(name, layer, instant, options) {
    const duration = instant ? 0 : milliseconds(options.duration, durations[name]);
    return this.play(name, 'gesture', [layer], gestures[name], { duration, fill: 'both', easing: 'ease-in-out' }, options);
  }

  blink(layers, instant, options = {}) {
    const duration = instant ? 0 : milliseconds(options.duration, 165);
    const keyframes = [
      { transform: 'scaleY(1)' },
      { transform: 'scaleY(.12)', offset: .42 },
      { transform: 'scaleY(1)' },
    ];
    return this.play('blink', 'blink', layers, keyframes, { duration, easing: 'ease-in-out' }, options);
  }
}
