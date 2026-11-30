import { clamp, milliseconds } from './config.js';
import { pointOf } from './expressions.js';

const origin = { x: 0, y: 0 };

function translate({ x, y }) {
  return 'translate(' + x + 'px, ' + y + 'px)';
}

function boundedCenter(value, min, max, half) {
  return max - min < 2 * half ? (min + max) / 2 : clamp(value, min + half, max - half);
}

export class Movement {
  offset = origin;
  #flying = false;

  constructor(surface, layer, animations, onPosition, onFrame) {
    this.surface = surface;
    this.layer = layer;
    this.animations = animations;
    this.onPosition = onPosition;
    this.onFrame = onFrame;
  }

  anchor() {
    return pointOf(this.surface);
  }

  bounds(boundary) {
    const viewport = this.surface.ownerDocument.documentElement;
    const bounds = boundary?.isConnected ? boundary.getBoundingClientRect() : null;
    const left = clamp(bounds?.left ?? 0, 0, viewport.clientWidth);
    const top = clamp(bounds?.top ?? 0, 0, viewport.clientHeight);
    const right = clamp(bounds?.right ?? viewport.clientWidth, left, viewport.clientWidth);
    const bottom = clamp(bounds?.bottom ?? viewport.clientHeight, top, viewport.clientHeight);
    return { left, top, right, bottom };
  }

  footprint(hoverAmplitude, rotation = 0) {
    const { width, height } = this.surface.getBoundingClientRect();
    const bank = width * .002 * Math.max(0, Math.abs(rotation) - 17);
    return { halfWidth: width / 2 + 4, halfHeight: height / 2 + width / 18 + bank + Math.max(hoverAmplitude + 14, 22) };
  }

  availableScale({ x, y }, { boundary, hoverAmplitude, rotation }) {
    const { left, right, top, bottom } = this.bounds(boundary);
    const { halfWidth, halfHeight } = this.footprint(hoverAmplitude, rotation);
    return Math.max(0, Math.min((x - left) / halfWidth, (right - x) / halfWidth,
      (y - top) / halfHeight, (bottom - y) / halfHeight));
  }

  limit(target, { boundary, hoverAmplitude, scale, rotation }) {
    const { left, right, top, bottom } = this.bounds(boundary);
    const { halfWidth, halfHeight } = this.footprint(hoverAmplitude, rotation);
    const home = this.anchor();
    return {
      x: boundedCenter(target.x, left, right, halfWidth * scale) - home.x,
      y: boundedCenter(target.y, top, bottom, halfHeight * scale) - home.y,
    };
  }

  position() {
    const home = this.anchor();
    const { x, y } = this.offset;
    return { x: home.x + x, y: home.y + y };
  }

  relative(x, y, settings) {
    const position = this.position();
    const bounded = this.limit({ x: position.x + x, y: position.y + y }, settings);
    // At an edge, reduce movement in that direction without shifting its resting position.
    return {
      x: clamp(bounded.x - this.offset.x, Math.min(0, x), Math.max(0, x)) / settings.scale,
      y: clamp(bounded.y - this.offset.y, Math.min(0, y), Math.max(0, y)) / settings.scale,
    };
  }

  place(offset) {
    this.offset = offset;
    this.layer.style.transform = translate(offset);
  }

  cancel() {
    this.animations.cancel('movement');
  }

  reset() {
    this.cancel();
    this.place(origin);
    this.onFrame();
  }

  constrain(settings) {
    if (!this.#flying && this.offset.x === 0 && this.offset.y === 0) return;
    this.cancel();
    const offset = this.limit(this.position(), settings);
    if (offset.x !== this.offset.x || offset.y !== this.offset.y) {
      this.place(offset);
      this.onFrame();
      this.onPosition(this.position());
    }
  }

  fly(target, settings, instant, options) {
    const point = pointOf(target);
    if (options.signal?.aborted) return Promise.resolve(false);
    this.cancel();
    if (this.#flying || options.signal?.aborted) return Promise.resolve(false);
    const destination = this.limit(point, settings);
    const duration = instant ? 0 : milliseconds(options.duration, 560);
    let frame;
    const track = () => {
      this.onFrame();
      frame = requestAnimationFrame(track);
    };
    if (duration) frame = requestAnimationFrame(track);
    this.#flying = true;
    return this.animations.play('fly-to', 'movement', [this.layer], [
      { transform: translate(this.offset) },
      { transform: translate(destination) },
    ], { duration, fill: 'both', easing: 'cubic-bezier(.22,.72,.24,1)' }, {
      signal: options.signal,
      onSettle: finished => {
        this.#flying = false;
        cancelAnimationFrame(frame);
        if (finished) this.place(destination);
        else {
          const matrix = new DOMMatrixReadOnly(getComputedStyle(this.layer).transform);
          this.place({ x: matrix.m41, y: matrix.m42 });
        }
        queueMicrotask(() => {
          if (!this.surface.isConnected) return;
          this.onFrame();
          this.onPosition(this.position());
        });
      },
    });
  }
}
