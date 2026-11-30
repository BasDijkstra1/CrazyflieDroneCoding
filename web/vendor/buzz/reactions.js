export const REACTION_POSES = Object.freeze({
  hover: { gaze: [0, -2], mouth: 'smile' },
  click: { mood: 'excited' },
  'double-click': { face: { left: { shape: 'laugh' }, right: { shape: 'laugh' }, mouth: 'laugh' } },
  rapid: { face: { left: { shape: 'shock' }, right: { shape: 'shock' }, mouth: 'surprise' } },
  playful: { face: { left: { shape: 'wink' }, right: { shape: 'star' }, mouth: 'smile' } },
  nearby: { face: { left: { brow: 'raised' }, right: { shape: 'suspicious' } }, gaze: [2, -1] },
  drop: { mood: 'proud' },
  wake: { face: { left: { shape: 'default', lid: .65 }, mouth: 'yawn' } },
});

export class Reactions {
  #listeners;
  #hover;
  #nearby;
  #pointer;
  #origin;
  #last;
  #reversals = [];
  #near = false;
  #dragged = false;
  #dropClickUntil = 0;
  #passiveAt = -Infinity;
  #frame = 0;
  #point;

  constructor(button, actor, react, drag) {
    this.button = button;
    this.actor = actor;
    this.react = react;
    this.drag = drag;
  }

  update(enabled) {
    if (!enabled) return this.stop();
    if (this.#listeners) return;
    const controller = new AbortController();
    const { signal } = controller;
    this.#listeners = controller;
    const view = this.button.ownerDocument.defaultView;
    this.button.addEventListener('pointerenter', event => {
      if (event.pointerType !== 'touch') this.#hover = setTimeout(() => this.#try('hover'), 230);
    }, { signal });
    this.button.addEventListener('pointerleave', () => clearTimeout(this.#hover), { signal });
    this.button.addEventListener('dblclick', () => this.react('double-click'), { signal });
    this.button.addEventListener('pointerdown', event => {
      if (event.button !== 0 || this.#pointer !== undefined) return;
      this.#pointer = event.pointerId;
      const actor = this.actor();
      this.#origin = { x: event.clientX, y: event.clientY,
        offsetX: event.clientX - (actor.left + actor.width / 2),
        offsetY: event.clientY - (actor.top + actor.height / 2) };
      this.#dragged = false;
      this.#dropClickUntil = 0;
    }, { signal });
    view.addEventListener('pointermove', event => this.#move(event), { passive: true, signal });
    view.addEventListener('pointerup', event => this.#release(event, false), { signal });
    view.addEventListener('pointercancel', event => this.#release(event, true), { signal });
    view.addEventListener('blur', () => this.#release({ pointerId: this.#pointer }, true), { signal });
    this.button.ownerDocument.documentElement.addEventListener('pointerleave', () => this.#leave(), { signal });
  }

  #try(name) {
    const now = performance.now();
    if (this.#pointer !== undefined || now - this.#passiveAt < 2620) return;
    if (this.react(name)) this.#passiveAt = now;
  }

  #move(event) {
    const { clientX: x, clientY: y, pointerId } = event;
    if (this.#pointer !== undefined && pointerId === this.#pointer && this.#origin) {
      const { x: originX, y: originY, offsetX, offsetY } = this.#origin;
      if (!this.#dragged && Math.hypot(x - originX, y - originY) > 9) {
        this.#dragged = true;
        try { this.button.setPointerCapture(pointerId); } catch { /* The pointer may already have ended. */ }
        this.drag('start');
      }
      if (this.#dragged) {
        this.#point = { x: x - offsetX, y: y - offsetY };
        if (!this.#frame) this.#frame = requestAnimationFrame(() => this.#flush());
      }
      return;
    }
    if (event.pointerType === 'touch') return;
    const time = performance.now();
    const last = this.#last;
    if (last && time - last.time < 34) return;
    const box = this.actor();
    const distance = Math.max(box.left - x, x - box.right, box.top - y, y - box.bottom, 0);
    if (distance > 65) { this.#leave(); return; }
    if (!this.#near) {
      this.#near = true;
      this.#nearby = setTimeout(() => this.#try('nearby'), 1550);
    }
    const dx = last ? x - last.x : 0;
    if (last && time - last.time < 400 && Math.abs(dx) >= 10) {
      this.#reversals = this.#reversals.filter(at => time - at < 1050);
      if (last.dx && Math.sign(last.dx) !== Math.sign(dx)) this.#reversals.push(time);
      if (this.#reversals.length >= 3) {
        this.#try('playful');
        this.#reversals = [];
      } else if (Math.hypot(dx, y - last.y) / (time - last.time) > 1.35 && distance < 38) this.#try('rapid');
    }
    this.#last = { x, y, dx, time };
  }

  #leave() {
    clearTimeout(this.#nearby);
    clearTimeout(this.#hover);
    this.#near = false;
    this.#last = undefined;
    this.#reversals = [];
  }

  #flush() {
    cancelAnimationFrame(this.#frame);
    this.#frame = 0;
    if (this.#point) this.drag('move', this.#point);
    this.#point = undefined;
  }

  #release(event, cancelled) {
    if (this.#pointer === undefined || this.#pointer !== event.pointerId) return;
    if (this.button.hasPointerCapture(this.#pointer)) this.button.releasePointerCapture(this.#pointer);
    this.#pointer = undefined;
    this.#origin = undefined;
    if (!this.#dragged) return;
    if (!cancelled) this.#flush();
    else {
      cancelAnimationFrame(this.#frame);
      this.#frame = 0;
      this.#point = undefined;
    }
    this.#dragged = false;
    this.#dropClickUntil = performance.now() + 300;
    this.drag(cancelled ? 'cancel' : 'end');
  }

  consumeClick() {
    if (performance.now() > this.#dropClickUntil) return false;
    this.#dropClickUntil = 0;
    return true;
  }

  stop() {
    if (!this.#listeners) return;
    this.#listeners.abort();
    this.#listeners = null;
    this.#leave();
    this.#release({ pointerId: this.#pointer }, true);
    cancelAnimationFrame(this.#frame);
    this.#frame = 0;
  }
}
