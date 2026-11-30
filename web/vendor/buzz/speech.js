import { clamp, milliseconds } from './config.js';
import { MOUTH_SHAPES } from './expressions.js';

const margin = 12;
const segmenter = typeof Intl.Segmenter === 'function' ? new Intl.Segmenter() : null;

function speechTimeline(text) {
  const graphemes = segmenter ? [...segmenter.segment(text)].map(item => item.segment) : Array.from(text);
  let elapsed = 0;
  const points = graphemes.map((letter, index) => {
    const sentence = /[.!?…\n]/u.test(letter);
    const pause = sentence || /[,:;–—]/u.test(letter);
    const mouth = pause || /\s/u.test(letter) ? null
      : /[ouoeóú]/iu.test(letter) ? 'round'
        : /[aeáé]/iu.test(letter) ? 'wide' : 'narrow';
    const point = { elapsed, sentence: pause && index < graphemes.length - 1, mouth };
    elapsed += sentence ? 7 : pause ? 4 : mouth ? 1 : .85;
    if (index === graphemes.length - 1) point.mouth = null;
    return point;
  });
  return { points, elapsed, graphemes };
}

function overlap(a, b) {
  return Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left)) *
    Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
}

export class Speech {
  #message = null;
  #expiry;
  #typingFrame;

  constructor(parts, onStart, onEnd, onPose, onAudioPose) {
    this.parts = parts;
    this.onStart = onStart;
    this.onEnd = onEnd;
    this.onPose = onPose;
    this.onAudioPose = onAudioPose;
    this.popover = typeof parts.bubble.showPopover === 'function';
    if (this.popover) parts.bubble.setAttribute('popover', 'manual');
  }

  get active() {
    return this.#message !== null;
  }

  show(text, { duration, typing, proactive, avoid, signal }, still, audio) {
    if (signal?.aborted) return false;
    this.dismiss('replaced');
    const lifetime = milliseconds(duration, 7500);
    const abort = () => this.dismiss('cancelled');
    const avoidElements = [avoid].flat().filter(element => element?.nodeType === 1);
    const session = { text, proactive, avoidElements, signal, abort, still };
    this.#message = session;
    const { bubble, message, announcement } = this.parts;
    signal?.addEventListener('abort', abort, { once: true });
    bubble.hidden = false;
    if (this.popover) bubble.showPopover();
    announcement.textContent = text;
    // Measure the final text before starting the visual reveal.
    message.textContent = text;
    message.style.minHeight = '';
    bubble.style.minWidth = '';
    if (typing && !still) {
      bubble.style.minWidth = bubble.getBoundingClientRect().width + 'px';
      message.style.minHeight = message.getBoundingClientRect().height + 'px';
    }
    if (!still) this.#perform(text, lifetime, Boolean(typing));
    this.place();
    if (lifetime) this.#expiry = setTimeout(() => this.dismiss('timeout'), lifetime);
    this.onStart({ proactive: Boolean(proactive) });
    if (this.#message === session && audio) this.#startAudio(session, audio);
    return true;
  }

  #perform(text, lifetime, typing) {
    const { points, elapsed, graphemes } = speechTimeline(text);
    const max = typing ? 2750 : 1250;
    const duration = Math.min(elapsed * 28, lifetime ? lifetime * .74 : max, max);
    const start = performance.now();
    let index = 0;
    let revealed = '';
    if (typing) this.parts.message.textContent = '';
    const show = now => {
      const progress = (now - start) / duration * elapsed;
      const previous = index;
      while (index < points.length && progress >= points[index].elapsed) {
        if (typing) revealed += graphemes[index];
        index++;
      }
      if (index !== previous) {
        if (typing) this.parts.message.textContent = revealed;
        const pose = points[index - 1];
        this.onPose({ mouth: pose.mouth, ...(pose.sentence ? { mood: 'thinking' } : {}) });
      }
      if (progress < elapsed) this.#typingFrame = requestAnimationFrame(show);
      else this.onPose(null);
    };
    this.#typingFrame = requestAnimationFrame(show);
  }

  #startAudio(session, { adapter, lang }) {
    const controller = new AbortController();
    session.audio = controller;
    const onMouth = shape => {
      if (!controller.signal.aborted && !session.still && this.#message === session) {
        this.onAudioPose(Object.hasOwn(MOUTH_SHAPES, shape) ? { mouth: shape } : null);
      }
    };
    void Promise.resolve().then(() => {
      if (controller.signal.aborted) return;
      return adapter.play({ text: session.text, lang, signal: controller.signal, onMouth });
    }).catch(() => {
      // Speech remains readable if the optional adapter fails.
    }).finally(() => {
      if (this.#message === session && session.audio === controller) {
        session.audio = null;
        controller.abort();
        this.onAudioPose(null);
      }
    });
  }

  stopAudio() {
    const controller = this.#message?.audio;
    if (controller) {
      this.#message.audio = null;
      controller.abort();
    }
    this.onAudioPose(null);
  }

  finishTyping() {
    cancelAnimationFrame(this.#typingFrame);
    if (!this.active) return;
    this.#message.still = true;
    this.onPose(null);
    this.onAudioPose(null);
    this.parts.message.textContent = this.#message.text;
    this.parts.message.style.minHeight = '';
    this.parts.bubble.style.minWidth = '';
    this.place();
  }

  quiet() {
    this.stopAudio();
    if (this.#message?.proactive) this.dismiss('quiet');
    else this.finishTyping();
  }

  dismiss(reason = 'dismissed') {
    if (!this.active) return false;
    const { signal, abort } = this.#message;
    const { bubble, button, dismiss, message, announcement } = this.parts;
    const restoreFocus = reason === 'dismissed' && dismiss.matches(':focus');
    this.stopAudio();
    this.#message = null;
    clearTimeout(this.#expiry);
    cancelAnimationFrame(this.#typingFrame);
    this.onPose(null);
    signal?.removeEventListener('abort', abort);
    if (this.popover && bubble.matches(':popover-open')) bubble.hidePopover();
    bubble.hidden = true;
    announcement.textContent = message.textContent = '';
    if (restoreFocus) button.focus({ preventScroll: true });
    this.onEnd({ reason });
    return true;
  }

  place() {
    if (!this.active) return;
    const { bubble, svg } = this.parts;
    const viewport = bubble.ownerDocument.documentElement;
    const anchor = svg.querySelector('[data-part="tilt"]').getBoundingClientRect();
    const { width, height } = bubble.getBoundingClientRect();
    const x = (anchor.left + anchor.right - width) / 2;
    const y = (anchor.top + anchor.bottom - height) / 2;
    const controls = this.#message.avoidElements.filter(element => element.isConnected);
    const occupied = [anchor, ...controls.map(element => element.getBoundingClientRect())];
    const candidates = [
      [x, anchor.top - height - margin],
      [x, anchor.bottom + margin],
      [anchor.right + margin, y],
      [anchor.left - width - margin, y],
    ].map(([left, top]) => {
      const rect = {
        left: clamp(left, margin, Math.max(margin, viewport.clientWidth - width - margin)),
        top: clamp(top, margin, Math.max(margin, viewport.clientHeight - height - margin)),
      };
      rect.right = rect.left + width;
      rect.bottom = rect.top + height;
      const score = occupied.reduce((total, area) => total + overlap(rect, area), 0);
      return { ...rect, score };
    });
    const best = candidates.reduce((choice, candidate) => candidate.score < choice.score ? candidate : choice);
    bubble.style.left = best.left + 'px';
    bubble.style.top = best.top + 'px';
  }
}
