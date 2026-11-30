import { clamp } from './config.js';
import { readEffect } from './effects.js';
import { EXPRESSIONS, MOUTH_SHAPES, validateFace } from './expressions.js';
import { SCENES } from './scenes.js';

const headerKeys = ['version', 'name', 'label', 'duration', 'path', 'beats', 'linear', 'mask'];
const beatKeys = ['mood', 'gaze', 'lid', 'mouth', 'rotors', 'blink', 'effect', 'face', 'fx', 'speech', 'cue'];
const legacy = ['bulb', 'battery-low', 'battery-charge', 'battery-full', 'bug', 'clip', 'wave'];
const effectKeys = ['name', 'duration', 'intensity', 'count', 'color', 'attach', 'position', 'driftX', 'driftY'];
const pathLimits = [[0, 1], [-240, 240], [-180, 180], [-18, 18], [-720, 720], [-1, 1], [-24, 24], [0, 1]];

export function sceneSpeed(speed) {
  return Number.isFinite(speed) ? clamp(speed, .5, 12) : 1;
}

function record(value, keys) {
  if (!value || typeof value !== 'object' || Array.isArray(value) ||
    Object.keys(value).some(key => !keys.includes(key))) throw new TypeError('Ongeldige velden in de scène.');
}

function number(value, min, max) {
  if (!Number.isFinite(value) || value < min || value > max) throw new RangeError('Numerieke scènewaarde buiten bereik.');
  return value;
}

function rows(value, count, min, max, validate) {
  if (!Array.isArray(value) || value.length < min || value.length > max) throw new RangeError('Ongeldige scènerij.');
  let previous = -1;
  return value.map(row => {
    if (!Array.isArray(row) || row.length < count) throw new TypeError('Ongeldige scènerij.');
    const offset = number(row[0], 0, 1);
    if (offset < previous) throw new RangeError('Scènetijden moeten oplopen.');
    previous = offset;
    return validate(row);
  });
}

function choice(value, names) {
  if (!names.includes(value)) throw new RangeError('Onbekende waarde in de scène.');
  return value;
}

function readBeat(beat) {
  record(beat, beatKeys);
  const result = { ...beat };
  for (const [key, value] of Object.entries(beat)) {
    switch (key) {
      case 'mood': choice(value, EXPRESSIONS); break;
      case 'mouth': choice(value, [null, ...Object.keys(MOUTH_SHAPES)]); break;
      case 'effect': choice(value, [null, ...legacy]); break;
      case 'lid': number(value, .08, 1); break;
      case 'blink': choice(value, [true, false]); break;
      case 'gaze':
        if (!Array.isArray(value) || value.length !== 2) throw new TypeError('Een blik gebruikt twee coördinaten.');
        value.forEach(axis => number(axis, -9, 9));
        break;
      case 'rotors':
        if (Array.isArray(value) && value.length === 4) value.forEach(rate => number(rate, 0, 2));
        else number(value, 0, 2);
        break;
      case 'face': result.face = validateFace(value); break;
      case 'fx':
        if (!Array.isArray(value) || value.length > 3) throw new RangeError('Gebruik maximaal drie effecten per moment.');
        result.fx = value.map(effect => {
          record(effect, effectKeys);
          if (effect.position !== undefined) record(effect.position, ['x', 'y']);
          const { name, ...options } = effect;
          readEffect(name, options);
          return { name, ...options };
        });
        break;
      case 'speech':
        record(value, ['text', 'duration', 'typing']);
        if (typeof value.text !== 'string' || !value.text.trim() || value.text.length > 200) throw new RangeError('Gebruik maximaal 200 tekens voor spraak.');
        if (value.duration !== undefined) number(value.duration, 100, 9000);
        if (value.typing !== undefined) choice(value.typing, [true, false]);
        break;
      case 'cue':
        if (typeof value !== 'string' || !/^[a-z0-9-]{1,32}$/.test(value)) throw new TypeError('Ongeldig audiosignaal.');
        break;
    }
  }
  return result;
}

export function validateScene(definition) {
  record(definition, headerKeys);
  const { version, label, name, duration, path = [[0, 0, 0, 0], [1, 0, 0, 0]], beats, linear, mask } = definition;
  if (version !== 1 || typeof name !== 'string' || !/^[a-z][a-z0-9-]{0,39}$/.test(name) || name === '__proto__' ||
      typeof label !== 'string' || !label.trim() || label.length > 65) throw new TypeError('Gebruik versie 1, een geldige naam en een kort label.');
  number(duration, 250, 9000);
  if (linear !== undefined) choice(linear, [true, false]);
  const keyframes = rows(path, 4, 2, 72, row => {
    if (row.length > pathLimits.length) throw new RangeError('Te veel waardes in een bewegingsrij.');
    return row.map((value, index) => number(value, ...pathLimits[index]));
  });
  if (keyframes[0][0] !== 0 || keyframes.at(-1)[0] !== 1) throw new RangeError('Een pad begint bij 0 en eindigt bij 1.');
  const definitionBeats = rows(beats, 2, 0, 48, row => {
    if (row.length !== 2) throw new TypeError('Gebruik een tijd en één actie-object per moment.');
    return [row[0], readBeat(row[1])];
  });
  const checkedMask = mask === undefined ? undefined : rows(mask, 2, 2, 24, row => [row[0], number(row[1], 0, 50)]);
  return structuredClone({ version, name, label, duration, path: keyframes, beats: definitionBeats, linear, mask: checkedMask });
}

export function sceneDefinition(name) {
  if (!Object.hasOwn(SCENES, name)) throw new RangeError('Unknown Buzz scene: ' + name);
  const { label, duration, path, beats, linear, mask } = SCENES[name];
  return validateScene({ version: 1, name, label, duration, path, beats, linear, mask });
}
