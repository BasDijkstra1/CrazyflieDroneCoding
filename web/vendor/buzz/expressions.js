import { BROWS, EYE_SHAPES, FACE_ACCENTS } from './face-art.js';

// Eye scales, mouth outline, eyebrow shapes, and status LED color.
export const EXPRESSIONS = Object.freeze([
  'friendly', 'thinking', 'excited', 'confused', 'concerned',
  'proud', 'hint', 'focused', 'sleeping',
]);

const smile = 'M170 143 Q180 154 190 143 Q180 157 170 143Z';
const arch = 'M-8 0 Q0 -5 8 0';
const tiltUp = 'M-8 3 Q0 -2 8 -5';
const tiltDown = 'M-8 -5 Q0 -2 8 3';
const eyes = {
  friendly: [[1, 1], [1, 1], smile],
  thinking: [[.94, .72], [1, .95], 'M174 146 Q180 144 186 146 Q180 147 174 146Z', '', arch, '#85CEE4'],
  excited: [[1.14, 1.16], [1.14, 1.16], 'M168 141 Q180 146 192 141 Q180 165 168 141Z', arch, arch],
  confused: [[1, .62], [1.1, 1.12], 'M172 145 Q179 139 188 146 Q179 142 172 145Z', tiltDown, arch, '#FFDD00'],
  concerned: [[.93, .86], [.93, .86], 'M171 149 Q180 138 189 149 Q180 141 171 149Z', tiltUp, tiltDown, '#FFDD00'],
  proud: [[1.04, .82], [1.04, .82], 'M167 143 Q180 151 194 140 Q183 158 167 143Z', '', arch],
  hint: [[1, .23], [1.02, 1.03], 'M171 145 Q181 153 188 141 Q183 155 171 145Z', arch],
  focused: [[1, .54], [1, .54], 'M174 145 Q180 145 186 145 Q180 146 174 145Z', tiltDown, tiltUp, '#85CEE4'],
  sleeping: [[1, .12], [1, .12], 'M176 145 Q180 139 184 145 Q180 151 176 145Z', '', '', '#C6C5BF'],
};

export const MOUTH_SHAPES = Object.freeze({
  smile,
  narrow: 'M173 145 Q180 142 187 145 Q180 149 173 145Z',
  round: 'M174 145 Q180 138 186 145 Q180 152 174 145Z',
  wide: 'M169 143 Q180 146 191 143 Q180 158 169 143Z',
  yawn: 'M170 145 Q180 132 190 145 Q180 161 170 145Z',
  laugh: 'M166 141 Q180 147 194 141 Q180 166 166 141Z',
  surprise: 'M173 146 Q180 132 187 146 Q180 160 173 146Z',
  frown: 'M171 149 Q180 139 189 149 Q180 142 171 149Z',
  flat: 'M172 146 Q180 145 188 146 Q180 147 172 146Z',
});

const center = Object.freeze([0, 0]);
const browPaths = { none: '', raised: arch, 'inner-up': tiltUp, 'inner-down': tiltDown };
const limits = { x: [-12, 12], y: [-9, 9], scale: [.45, 1.6], lid: [.08, 1] };

function checkedObject(value, keys, name) {
  if (!value || typeof value !== 'object' || Array.isArray(value) ||
      Object.keys(value).some(key => !keys.includes(key))) throw new TypeError('Invalid ' + name);
}

export function validateFace(value) {
  if (value === null) return null;
  checkedObject(value, ['left', 'right', 'mouth', 'accent'], 'face');
  const face = {};
  for (const [key, item] of Object.entries(value)) {
    if (item === null) {
      face[key] = null;
    } else if (key === 'left' || key === 'right') {
      checkedObject(item, ['shape', 'brow', ...Object.keys(limits)], 'eye');
      const eye = {};
      for (const [property, input] of Object.entries(item)) {
        if (property === 'shape' || property === 'brow') {
          if (!(property === 'shape' ? EYE_SHAPES : BROWS).includes(input)) throw new RangeError('Unknown ' + property);
        } else {
          const [min, max] = limits[property];
          if (!Number.isFinite(input) || input < min || input > max) throw new RangeError('Invalid eye ' + property);
        }
        eye[property] = input;
      }
      face[key] = eye;
    } else {
      const accepted = key === 'mouth' ? Object.keys(MOUTH_SHAPES) : FACE_ACCENTS;
      if (!accepted.includes(item)) throw new RangeError('Unknown face ' + key);
      face[key] = item;
    }
  }
  return face;
}

export function mergeFace(base, patch) {
  if (patch === null) return {};
  const result = { ...base, ...patch };
  for (const side of ['left', 'right']) {
    if (patch[side]) result[side] = { ...base[side], ...patch[side] };
  }
  return result;
}

export function pointOf(target) {
  if (target?.nodeType === 1 && target.isConnected) {
    const { left, top, width, height } = target.getBoundingClientRect();
    return { x: left + width / 2, y: top + height / 2 };
  }
  if (Number.isFinite(target?.x) && Number.isFinite(target?.y)) return target;
  throw new TypeError('Target must be a connected Element or finite viewport coordinates { x, y }');
}

export class Expressions {
  mood = 'friendly';
  gaze = { x: 0, y: 0 };
  view = [{ x: 0, y: 0, lid: 1 }, { x: 0, y: 0, lid: 1 }];
  #face = {};
  #baseGaze = center;
  #overlays = {};

  constructor(svg) {
    this.poses = [...svg.querySelectorAll('.eye-pose')];
    this.glyphs = this.poses.map(pose => [...pose.children]);
    this.accents = [...svg.querySelectorAll('[data-accent]')];
    this.gazes = [...svg.querySelectorAll('.gaze')];
    this.blinks = [...svg.querySelectorAll('.blink')];
    this.lids = [...svg.querySelectorAll('.lids')];
    this.brows = [...svg.querySelectorAll('.brow')];
    this.mouth = svg.querySelector('[data-part="mouth"]');
    this.led = svg.querySelector('[data-part="led"]');
    this.set('friendly');
  }

  get face() { return structuredClone(this.#face); }

  applyFace(patch, replace = false) {
    this.#face = mergeFace(replace ? {} : this.#face, patch);
    this.#paint();
    return this.face;
  }

  set(mood) {
    if (!Object.hasOwn(eyes, mood)) throw new RangeError('Unknown Buzz mood: ' + mood);
    this.mood = mood;
    this.#paint();
  }

  overlay(source, pose) {
    this.#overlays[source] = pose;
    this.#paint();
  }

  #paint() {
    const { idle, scene, reaction, speech, audio, cursor } = this.#overlays;
    const pose = Object.assign({ mood: this.mood, gaze: this.#baseGaze, lid: 1 },
      idle, scene, reaction, speech, audio, cursor);
    const face = mergeFace(mergeFace(this.#face, scene?.face ?? {}), reaction?.face ?? {});
    const moodStyle = eyes[pose.mood];
    const mouth = MOUTH_SHAPES[audio?.mouth ?? speech?.mouth ?? reaction?.mouth ??
      scene?.mouth ?? face.mouth] ?? moodStyle[2];
    if (this.mouth.getAttribute('d') !== mouth) this.mouth.setAttribute('d', mouth);
    this.gaze = { x: pose.gaze[0], y: pose.gaze[1] };
    for (const [index, side] of ['left', 'right'].entries()) {
      const { shape = 'default', x = 0, y = 0, scale = 1, lid = pose.lid, brow } = face[side] ?? {};
      const gaze = { x: this.gaze.x + x, y: this.gaze.y + y, lid };
      this.view[index] = gaze;
      this.gazes[index].style.transform = 'translate(' + gaze.x + 'px, ' + gaze.y + 'px)';
      this.lids[index].style.transform = 'scaleY(' + lid + ')';
      const [width, height] = shape === 'default' ? moodStyle[index] : [1, 1];
      const size = width * scale + ' ' + height * scale;
      if (this.poses[index].dataset.pose !== size) {
        this.poses[index].dataset.pose = size;
        this.poses[index].style.transform = 'scale(' + width * scale + ', ' + height * scale + ')';
      }
      if (this.poses[index].dataset.shape !== shape) {
        this.poses[index].dataset.shape = shape;
        for (const glyph of this.glyphs[index]) glyph.toggleAttribute('hidden', glyph.dataset.glyph !== shape);
      }
      const path = (brow === undefined ? moodStyle[index + 3] : browPaths[brow]) ?? '';
      if (this.brows[index].getAttribute('d') !== path) {
        this.brows[index].setAttribute('d', path);
        this.brows[index].setAttribute('opacity', path ? '1' : '0');
      }
    }
    for (const accent of this.accents) accent.toggleAttribute('hidden', face.accent !== accent.dataset.accent);
    this.led.setAttribute('fill', moodStyle[5] ?? '#A8E7D8');
  }

  look(target, anchor, source = 'base') {
    let x = 0;
    let y = 0;
    if (target) {
      const { x: left, y: top } = pointOf(target);
      x = 6 * Math.tanh((left - anchor.x) / 100);
      y = 4 * Math.tanh((top - anchor.y) / 100);
    }
    if (source !== 'base') {
      this.overlay(source, target ? { gaze: [x, y] } : null);
      return;
    }
    this.#baseGaze = [x, y];
    this.#paint();
  }
}
