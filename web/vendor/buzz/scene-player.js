import { bodyTransform, shadowFrame } from './depth.js';
import { mergeFace } from './expressions.js';

const canEaseOut = new Set(['interaction', 'command', 'interrupted', 'speaking', 'aborted']);

export class ScenePlayer {
  #settling = [];

  constructor({ parts, expressions, move, blink, rotors, effect, speech, placeSpeech, audio }) {
    this.parts = parts;
    this.expressions = expressions;
    this.move = move;
    this.blink = blink;
    this.rotors = rotors;
    this.effect = effect;
    this.speech = speech;
    this.placeSpeech = placeSpeech;
    this.audio = audio;
  }

  async play(scene, { name, source, signal, intensity, speed = 1 }) {
    if (signal.aborted) return Promise.resolve(false);
    this.stopSettling();
    const duration = scene.duration / speed;
    const { sceneFlight, sceneOrientation, sceneDepth, sceneShadow, sceneMask, divider, effects } = this.parts;
    const bug = effects.find(effect => effect.dataset.effect === 'bug');
    const animations = [];
    const timing = { duration, fill: 'both' };
    const easing = scene.linear ? 'linear' : 'ease-in-out';
    if (intensity > 0) {
      const path = scene.path.map(([offset, x, y, lean, , z = 0, pitch = 0, opacity = 1]) => ({
        offset, easing, ...this.move(x * intensity, y * intensity, z * intensity, lean * intensity), pitch, opacity,
      }));
      animations.push(sceneFlight.animate(path.map(({ offset, easing, x, y }) => ({
        offset, easing, transform: 'translate(' + x + 'px, ' + y + 'px)',
      })), timing));
      if (scene.path.some(row => row.length > 5) || path.some(frame => frame.scale < 1)) {
        animations.push(sceneDepth.animate(path.map(({ offset, easing, scale, pitch, opacity }) => ({
          offset, easing, opacity, transform: bodyTransform(scale, pitch * Math.min(1, intensity), 0),
        })), timing));
        animations.push(sceneShadow.animate(path.map(({ offset, easing, x, y, scale, opacity }) => ({
          ...shadowFrame((scale - 1) * 2, x, y), offset, easing, opacity: .3 + opacity * .7,
        })), timing));
      }
      animations.push(sceneOrientation.animate(scene.path.map(([offset, , , lean, yaw = 0]) => ({
        offset, easing, transform: 'rotate(' + lean * intensity + 'deg) rotateY(' + yaw + 'deg)',
      })), timing));
    }
    if (scene.mask) {
      animations.push(sceneMask.animate(scene.mask.map(([offset, amount]) => ({
        offset, easing: 'ease-in-out', clipPath: 'inset(-10% ' + amount + '% -10% -10%)',
      })), timing));
      animations.push(divider.animate([
        { opacity: 0 }, { offset: .19, opacity: .8 }, { offset: .65, opacity: .8 }, { offset: .83, opacity: 0 }, { opacity: 0 },
      ], timing));
    }

    return new Promise(resolve => {
      const timers = [];
      const pose = {};
      const cues = new AbortController();
      let completed = false;
      let blink;
      let speechFrame;
      const trackSpeech = () => {
        this.placeSpeech();
        speechFrame = requestAnimationFrame(trackSpeech);
      };
      const finish = result => {
        if (completed) return;
        completed = true;
        signal.removeEventListener('abort', abort);
        for (const timer of timers) clearTimeout(timer);
        cancelAnimationFrame(speechFrame);
        cues.abort();
        const settling = !result && intensity > 0 && canEaseOut.has(signal.reason)
          ? [sceneFlight, sceneOrientation, sceneDepth, sceneShadow].map(layer => [layer,
            getComputedStyle(layer).transform, getComputedStyle(layer).opacity])
          : [];
        for (const animation of animations) animation.cancel();
        for (const [layer, transform, opacity] of settling) {
          if (transform === 'none' && opacity === '1') continue;
          const animation = layer.animate({ transform: [transform, 'none'], opacity: [opacity, 1] },
            { duration: 170, easing: 'ease-out' });
          this.#settling.push(animation);
          void animation.finished.then(() => {
            this.#settling = this.#settling.filter(item => item !== animation);
          }, () => {});
        }
        blink?.abort();
        this.expressions.overlay('scene', null);
        for (const effect of effects) effect.setAttribute('hidden', '');
        bug.style.removeProperty('--buzz-bug-duration');
        this.rotors.set(1);
        resolve(result);
      };
      const abort = () => finish(false);
      signal.addEventListener('abort', abort, { once: true });
      for (const [at, { effect, rotors, blink: blinks, fx, speech, cue, face, ...change }] of scene.beats) {
        const beat = () => {
          Object.assign(pose, change);
          if (face !== undefined) pose.face = mergeFace(pose.face ?? {}, face);
          this.expressions.overlay('scene', pose);
          if (effect !== undefined) {
            if (effect === 'bug') bug.style.setProperty('--buzz-bug-duration', duration * .9 + 'ms');
            for (const item of effects) item.toggleAttribute('hidden', item.dataset.effect !== effect);
          }
          if (rotors !== undefined) this.rotors.set(rotors);
          if (fx) {
            for (const { name: effectName, ...options } of fx) {
              void this.effect(effectName, { ...options, duration: (options.duration ?? 1400) / speed, signal: cues.signal });
            }
          }
          if (cue) this.audio({ name: cue, scene: name, speed, signal: cues.signal });
          if (speech && source === 'manual') {
            const { text, duration: millis = 1600, ...options } = speech;
            this.speech(text, { ...options, duration: millis / speed, signal: cues.signal });
            if (!speechFrame) speechFrame = requestAnimationFrame(trackSpeech);
          }
          if (blinks) {
            blink?.abort();
            blink = new AbortController();
            void this.blink({ signal: blink.signal });
          }
        };
        if (at === 0) beat();
        else timers.push(setTimeout(beat, at * duration));
      }
      timers.push(setTimeout(() => finish(true), duration));
    });
  }

  stopSettling() {
    for (const animation of this.#settling) animation.cancel();
    this.#settling = [];
  }
}
