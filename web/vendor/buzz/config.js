import { PERSONALITIES, SCENE_CATALOG } from './scenes.js';

export const DEFAULTS = Object.freeze({
  hoverSpeed: 1,
  hoverAmplitude: 4,
  rotorSpeed: 1.15,
  tilt: 0,
  scale: 1,
  followCursor: false,
  reducedMotion: false,
  blink: true,
  boundary: null,
  autonomous: true,
  personality: 'balanced',
  activityLevel: 1,
  motionIntensity: 1,
  sceneInterval: null,
  sceneWeights: Object.freeze({}),
  sceneCooldowns: Object.freeze({}),
  easterEggs: true,
  audioEnabled: false,
  audioAdapter: null,
  reactions: false,
});

const ranges = {
  hoverSpeed: [0, 3],
  hoverAmplitude: [0, 12],
  rotorSpeed: [0, 5],
  tilt: [-14, 14],
  scale: [0.4, 1.25],
  activityLevel: [0, 2],
  motionIntensity: [0, 1.5],
};

export function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}

export function readOptions(current, options) {
  const next = { ...current };
  for (const [key, value] of Object.entries(options)) {
    if (!Object.hasOwn(DEFAULTS, key)) throw new TypeError('Unknown Buzz option: ' + key);
    if (Object.hasOwn(ranges, key)) {
      if (!Number.isFinite(value)) throw new TypeError(key + ' must be a finite number');
      next[key] = clamp(value, ...ranges[key]);
    } else if (key === 'personality') {
      if (!Object.hasOwn(PERSONALITIES, value)) throw new RangeError('Unknown Buzz personality: ' + value);
      next[key] = value;
    } else if (key === 'sceneInterval') {
      if (value !== null && (!Number.isFinite(value?.min) || !Number.isFinite(value?.max) ||
        value.min < 1000 || value.max < value.min || value.max > 3600000)) {
        throw new RangeError('sceneInterval must be null or { min, max } between 1000 and 3600000 ms');
      }
      next[key] = value === null ? null : Object.freeze({ min: value.min, max: value.max });
    } else if (key === 'sceneWeights' || key === 'sceneCooldowns') {
      if (!value || typeof value !== 'object' || Array.isArray(value)) throw new TypeError(key + ' must be a scene map');
      const entries = Object.entries(value);
      const max = key === 'sceneWeights' ? 100 : 3600000;
      for (const [scene, amount] of entries) {
        if (!Object.hasOwn(SCENE_CATALOG, scene) || !Number.isFinite(amount) || amount < 0 || amount > max) {
          throw new RangeError('Invalid ' + key + ' entry: ' + scene);
        }
      }
      next[key] = Object.freeze(Object.fromEntries(entries));
    } else if (key === 'audioAdapter') {
      if (value !== null && (typeof value?.play !== 'function' && typeof value?.cue !== 'function')) {
        throw new TypeError('audioAdapter must expose play() or cue(), or be null');
      }
      next[key] = value;
    } else if (key === 'boundary') {
      if (value !== null && value?.nodeType !== 1) throw new TypeError('boundary must be an Element or null');
      next[key] = value;
    } else {
      if (typeof value !== 'boolean') throw new TypeError(key + ' must be a boolean');
      next[key] = value;
    }
  }
  return next;
}

export function milliseconds(value, fallback, max = 60000) {
  return Number.isFinite(value) ? clamp(value, 0, max) : fallback;
}
