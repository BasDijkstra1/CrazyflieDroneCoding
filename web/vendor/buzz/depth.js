import { clamp, milliseconds } from './config.js';

export const FLAT = Object.freeze({ z: 0, pitch: 0, roll: 0 });

export function readDepth(input, base = FLAT) {
  if (!input || typeof input !== 'object' || Array.isArray(input)) throw new TypeError('Depth must be an object');
  const next = { ...base };
  for (const [key, value] of Object.entries(input)) {
    if (!Object.hasOwn(FLAT, key) || !Number.isFinite(value)) throw new TypeError('Invalid depth ' + key);
    const limit = key === 'z' ? 1 : 24;
    next[key] = clamp(value, -limit, limit);
  }
  return next;
}

export function perspectiveScale(z) {
  return 1 + z * (z < 0 ? .5 : .48);
}

export function bodyTransform(scale, pitch, roll) {
  return 'perspective(850px) scale(' + scale + ') rotateX(' + pitch + 'deg) rotateZ(' + roll + 'deg)';
}

export function shadowFrame(z, x = 0, y = 0) {
  return {
    transform: 'translate(' + x * .7 + 'px, ' + (y * .3 + z * 9) + 'px) scale(' + (1 - z * .22) + ')',
    opacity: 1 - Math.max(0, z) * .46,
  };
}

export class Depth {
  #session = null;
  #pose = FLAT;
  scale = 1;

  constructor(parts, fit, notify) {
    this.parts = parts;
    this.fit = fit;
    this.notify = notify;
  }

  get pose() { return { ...this.#pose }; }
  get active() { return this.#session !== null; }

  #body(pose) {
    const scale = this.fit(perspectiveScale(pose.z), pose.roll);
    return { transform: bodyTransform(scale, pose.pitch, pose.roll) };
  }

  reflow() {
    this.scale = this.fit(perspectiveScale(this.#pose.z), this.#pose.roll);
    this.parts.depth.style.transform = bodyTransform(this.scale, this.#pose.pitch, this.#pose.roll);
    Object.assign(this.parts.depthShadow.style, shadowFrame(this.#pose.z));
  }

  move(input, { duration, overshoot = true, signal } = {}, still) {
    const target = readDepth(input, this.#pose);
    if (signal?.aborted) return Promise.resolve(false);
    this.cancel();
    const time = still ? 0 : milliseconds(duration, 560, 4500);
    if (!time) {
      this.#pose = target;
      this.reflow();
      this.notify(true);
      return Promise.resolve(true);
    }
    const [start, end] = [this.#pose, target];
    const frames = [start, end];
    if (overshoot && Math.abs(end.z - start.z) > .08) {
      frames.splice(1, 0, { ...end, offset: .77, z: clamp(end.z + (end.z - start.z) * .12, -1, 1) });
    }
    const frame = (pose, data) => ({ ...data, offset: pose.offset, easing: 'ease-in-out' });
    const timing = { duration: time, fill: 'both' };
    const animations = [
      this.parts.depth.animate(frames.map(pose => frame(pose, this.#body(pose))), timing),
      this.parts.depthShadow.animate(frames.map(pose => frame(pose, shadowFrame(pose.z))), timing),
    ];
    return new Promise(resolve => {
      const finish = result => {
        if (this.#session !== finish) return;
        this.#session = null;
        signal?.removeEventListener('abort', abort);
        if (result) this.#pose = target;
        this.reflow();
        for (const animation of animations) animation.cancel();
        this.notify(result);
        resolve(result);
      };
      const abort = () => finish(false);
      this.#session = finish;
      signal?.addEventListener('abort', abort, { once: true });
      Promise.all(animations.map(animation => animation.finished)).then(() => finish(true), abort);
      this.notify(null);
    });
  }

  cancel() { this.#session?.(false); }

  reset() {
    this.cancel();
    this.#pose = FLAT;
    this.reflow();
  }
}
