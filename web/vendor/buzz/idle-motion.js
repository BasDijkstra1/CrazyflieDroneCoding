import { PERSONALITIES } from './scenes.js';
import { clamp } from './config.js';

const between = (min, max) => min + (max - min) * Math.random();

export class Rotors {
  constructor(svg) {
    this.blades = [...svg.querySelectorAll('.blades')];
  }

  set(speed) {
    this.blades.forEach((blade, index) => {
      const rate = Array.isArray(speed) ? speed[index] : speed;
      for (const animation of blade.getAnimations()) {
        if (animation.animationName === 'spin') animation.updatePlaybackRate(rate);
      }
    });
  }
}

export class IdleMotion {
  #drift;
  #blinkTimer;
  #glanceTimer;
  #blink;
  #signature;
  #active = false;

  constructor(parts, expressions, move, blink, rotors) {
    this.parts = parts;
    this.expressions = expressions;
    this.move = move;
    this.blink = blink;
    this.rotors = rotors;
  }

  update(settings, enabled, immediate) {
    const { personality, motionIntensity, hoverSpeed, hoverAmplitude, blink, autonomous } = settings;
    const key = enabled
      ? [personality, motionIntensity, hoverSpeed, hoverAmplitude, blink, autonomous].join(':')
      : String(immediate);
    if (key === this.#signature) return;
    this.#signature = key;
    this.stop(immediate);
    if (!enabled) return;
    this.#active = true;
    const amplitude = Math.min(12, hoverAmplitude * motionIntensity * PERSONALITIES[personality].motion);
    if (amplitude && hoverSpeed) this.#float({ x: 0, y: 0 }, amplitude, hoverSpeed);
    if (blink) this.#queueBlink();
    if (autonomous && motionIntensity) this.#queueGlance(personality);
  }

  #float(previous, amplitude, speed) {
    const point = this.move(between(-.82, .82) * amplitude, between(-1, .42) * amplitude);
    const lean = clamp((point.x - previous.x) * .53, -3.3, 3.3);
    this.parts.tilt.style.setProperty('--buzz-idle-tilt', lean + 'deg');
    this.rotors.set(1 + clamp((previous.y - point.y) * .032, -.12, .16));
    const translate = ({ x, y }) => 'translate(' + x + 'px, ' + y + 'px)';
    const duration = Math.min(8500, between(1550, 3200) / speed);
    this.#drift?.cancel();
    const animation = this.parts.ambient.animate(
      [ { transform: translate(previous) }, { transform: translate(point) } ],
      { duration, easing: 'cubic-bezier(.45,.08,.42,.97)', fill: 'both' },
    );
    this.#drift = animation;
    void animation.finished.then(() => {
      if (this.#active && this.#drift === animation) this.#float(point, amplitude, speed);
    }, () => {});
  }

  #queueBlink() {
    this.#blinkTimer = setTimeout(async () => {
      if (!this.#active) return;
      const blink = new AbortController();
      this.#blink = blink;
      await this.blink({ signal: blink.signal, duration: between(130, 200) });
      if (!this.#active || blink.signal.aborted) return;
      if (Math.random() < .19) {
        this.#blinkTimer = setTimeout(() => {
          if (!this.#active) return;
          void this.blink({ signal: blink.signal, duration: 135 });
          this.#queueBlink();
        }, between(105, 180));
      } else this.#queueBlink();
    }, between(2700, 7900));
  }

  #queueGlance(personality) {
    this.#glanceTimer = setTimeout(() => {
      const direction = Math.random() < .5 ? -1 : 1;
      const pose = { gaze: [direction * between(2, 4.6), between(-3, 2)] };
      if (this.expressions.mood === 'friendly' && Math.random() < .32) pose.mood = 'thinking';
      this.expressions.overlay('idle', pose);
      this.#glanceTimer = setTimeout(() => {
        this.expressions.overlay('idle', null);
        this.#queueGlance(personality);
      }, between(480, 1300));
    }, between(4900, 11400) / PERSONALITIES[personality].motion);
  }

  stop(immediate = true) {
    this.#active = false;
    this.#blink?.abort();
    clearTimeout(this.#blinkTimer);
    clearTimeout(this.#glanceTimer);
    this.parts.tilt.style.removeProperty('--buzz-idle-tilt');
    this.expressions.overlay('idle', null);
    if (!this.#drift) return;
    const { ambient } = this.parts;
    const transform = immediate ? 'none' : getComputedStyle(ambient).transform;
    this.#drift.cancel();
    this.#drift = null;
    this.rotors.set(1);
    if (transform && transform !== 'none') {
      const animation = ambient.animate({ transform: [transform, 'none'] }, { duration: 230, easing: 'ease-out' });
      this.#drift = animation;
      void animation.finished.then(() => {
        if (this.#drift === animation) this.#drift = null;
      }, () => {});
    }
  }
}
