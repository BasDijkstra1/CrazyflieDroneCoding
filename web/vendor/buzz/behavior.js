export const STATES = Object.freeze({
  idle: 'friendly',
  thinking: 'thinking',
  'offering-help': 'hint',
  guiding: 'focused',
  celebrating: 'proud',
  sleeping: 'sleeping',
  hidden: 'friendly',
  quiet: 'friendly',
});

const resting = new Set(['idle', 'thinking', 'offering-help', 'guiding']);

export class Behavior {
  state = 'idle';
  resting = 'idle';
  beforeHidden = 'idle';

  set(state) {
    if (!Object.hasOwn(STATES, state)) throw new RangeError('Unknown Buzz state: ' + state);
    const previous = this.state;
    if (state === previous) return false;
    if (resting.has(state)) this.resting = state;
    if (state === 'hidden') this.beforeHidden = previous === 'celebrating' ? this.resting : previous;
    this.state = state;
    return true;
  }

  reset() {
    this.resting = this.beforeHidden = 'idle';
    return this.set('idle');
  }
}
