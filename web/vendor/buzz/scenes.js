import { CINEMATIC_SCENES } from './cinematic-scenes.js';

// Paths use [time, x, y, lean, yaw, z, pitch, opacity].
// Beats specify the visual changes that persist until the next beat or scene end.
const rest = [0, 0, 0, 0];
const home = [1, 0, 0, 0];
const orbit = Array.from({ length: 25 }, (_, index) => {
  const fraction = index / 24;
  const angle = 2 * Math.PI * fraction;
  return [fraction, 33 * Math.sin(angle), 17 * (Math.cos(angle) - 1), 4 * Math.sin(angle)];
});

export const SCENES = Object.freeze({
  curious: {
    label: 'Nieuwsgierig', duration: 2800, weight: 5, cooldown: 85000,
    path: [rest, [.22, -4, -1, -5], [.52, 4, -2, 4], [.77, 0, -6, -2], home],
    beats: [
      [0, { mood: 'thinking', gaze: [-6, 0] }], [.31, { gaze: [6, 0] }],
      [.63, { gaze: [0, -4], blink: true }], [.88, { mood: 'friendly', gaze: [0, 0] }],
    ],
  },
  'flight-practice': {
    label: 'Vliegoefening', duration: 3300, weight: 3, cooldown: 120000,
    path: orbit, linear: true,
    beats: [[0, { mood: 'focused', rotors: 1.24, gaze: [4, -3] }], [.47, { gaze: [-5, 0] }],
      [.84, { mood: 'proud', rotors: 1, gaze: [0, 0] }]],
  },
  'system-check': {
    label: 'Systeemcheck', duration: 3600, weight: 4, cooldown: 105000,
    path: [rest, [.21, -2, 0, -3], [.42, 2, 0, 3], [.65, -2, 1, -3], [.82, 2, 1, 3], home],
    beats: [
      [0, { mood: 'focused', gaze: [-6, -4], rotors: [1.32, 1, 1, 1] }],
      [.21, { gaze: [6, -4], rotors: [1, 1.32, 1, 1] }],
      [.42, { gaze: [-6, 4], rotors: [1, 1, .72, 1] }],
      [.63, { gaze: [6, 4], rotors: [1, 1, 1, 1.32] }],
      [.83, { mood: 'proud', gaze: [0, 0], rotors: 1, blink: true }],
    ],
  },
  sleepy: {
    label: 'Slaperig', duration: 4450, weight: 2, cooldown: 150000,
    path: [rest, [.24, 0, 3, -2], [.58, 0, 17, -5], [.76, 0, 16, -5], [.91, 0, -4, 1], home],
    beats: [
      [0, { lid: .68 }], [.17, { lid: .35, mouth: 'yawn', rotors: .78, cue: 'yawn' }],
      [.43, { mood: 'sleeping', lid: 1, mouth: null, gaze: [0, 0], rotors: .48 }],
      [.76, { mood: 'friendly', lid: .22, rotors: .87 }], [.89, { lid: 1, blink: true, rotors: 1 }],
    ],
  },
  oops: {
    label: 'Oeps', duration: 2200, weight: 2, cooldown: 130000,
    path: [rest, [.19, 9, 8, 8], [.37, -8, 3, -7], [.55, 3, -4, 3], [.77, 0, 1, -1], home],
    beats: [[0, { mood: 'confused', rotors: .8 }], [.19, { mood: 'concerned', rotors: 1.36 }],
      [.58, { mood: 'proud', rotors: 1, blink: true }]],
  },
  'little-dance': {
    label: 'Dansje', duration: 2450, weight: 2, cooldown: 150000,
    path: [rest, [.17, -10, -8, -6], [.35, 7, -1, 5], [.5, 11, -11, 6],
      [.65, -7, -2, -4], [.82, 0, -14, 2], home],
    beats: [[0, { mood: 'excited', rotors: 1.11 }], [.35, { mood: 'hint' }],
      [.58, { mood: 'excited' }], [.84, { mood: 'proud', blink: true }]],
  },
  peekaboo: {
    label: 'Kiekeboe', duration: 3000, weight: 2, cooldown: 155000,
    path: [rest, [.28, 19, 2, 4], [.55, 17, 1, -4], [.75, 4, -4, -3], home],
    mask: [[0, 0], [.28, 34], [.42, 34], [.65, 26], [.83, 0], [1, 0]],
    beats: [[0, { gaze: [6, 0], mood: 'thinking' }],
      [.48, { gaze: [-5, -2], mood: 'hint' }], [.72, { mood: 'excited', blink: true }]],
  },
  eureka: {
    label: 'Eureka', duration: 2750, weight: 3, cooldown: 95000,
    path: [rest, [.37, -3, 0, -4], [.57, 0, -12, 1], [.78, 0, -5, 1], home],
    beats: [[0, { mood: 'thinking', gaze: [-3, -2] }],
      [.48, { mood: 'excited', gaze: [0, -4], effect: 'bulb', rotors: 1.13 }],
      [.82, { mood: 'proud', effect: null, rotors: 1 }]],
  },
  'gravity-glitch': {
    label: 'Zwaartekrachtstoring', rare: true, duration: 2400, weight: 1, cooldown: 900000,
    path: [rest, [.19, 2, -7, -3], [.31, 3, 24, 5], [.55, 0, -11, -3], [.81, 0, 3, 1], home],
    beats: [[0, { mood: 'confused', rotors: .5 }], [.32, { mood: 'concerned', rotors: 1.5 }],
      [.65, { mood: 'proud', rotors: 1 }]],
  },
  'full-flip': {
    label: 'Volledige flip', rare: true, duration: 2150, weight: 1, cooldown: 900000,
    path: [rest, [.23, 0, 2, -3, 0], [.48, 0, -13, 1, 180],
      [.73, 0, -7, 0, 360], [1, 0, 0, 0, 360]],
    beats: [[0, { mood: 'focused' }], [.73, { mood: 'excited', blink: true }]],
  },
  'low-battery': {
    label: 'Opladen', rare: true, duration: 4000, weight: 1, cooldown: 900000,
    path: [rest, [.37, 0, 16, -3], [.69, 0, 16, -3], home],
    beats: [[0, { mood: 'concerned', effect: 'battery-low', rotors: .48, lid: .7 }],
      [.44, { mood: 'sleeping', lid: 1, effect: 'battery-charge', rotors: .18 }],
      [.74, { mood: 'excited', effect: 'battery-full', rotors: 1.2 }],
      [.92, { effect: null, rotors: 1 }]],
  },
  'digital-bug': {
    label: 'Digitaal beestje', rare: true, duration: 3600, weight: 1, cooldown: 900000,
    path: [rest, [.24, 3, 0, 3], [.63, -3, -3, -3], home],
    beats: [[0, { mood: 'focused', effect: 'bug', gaze: [6, 4] }],
      [.28, { gaze: [6, -4] }], [.52, { gaze: [0, -4] }], [.69, { gaze: [-6, -2] }],
      [.87, { mood: 'hint', effect: null }]],
  },
  'paperclip-tribute': {
    label: 'Paperclip-eerbetoon', rare: true, duration: 2700, weight: 1, cooldown: 1200000,
    path: [rest, [.37, -3, -3, 3], [.67, 0, 0, -3], home],
    beats: [[0, { mood: 'thinking', effect: 'clip', gaze: [6, -4] }],
      [.45, { mood: 'hint' }], [.84, { effect: null, gaze: [0, 0] }]],
  },
  'welcome-back': {
    label: 'Welkom terug', rare: true, onReturn: true, duration: 2550, weight: 1, cooldown: 900000,
    path: [rest, [.25, -2, -8, -4], [.54, 2, -4, 3], [.77, 0, -6, -2], home],
    beats: [[0, { mood: 'excited', effect: 'wave' }], [.55, { mood: 'friendly', blink: true }],
      [.88, { effect: null }]],
  },
  ...CINEMATIC_SCENES,
});

export const PERSONALITIES = Object.freeze({
  calm: Object.freeze({ min: 55000, max: 105000, motion: .65, playfulness: .55 }),
  balanced: Object.freeze({ min: 20000, max: 60000, motion: 1, playfulness: 1 }),
  playful: Object.freeze({ min: 13000, max: 34000, motion: 1.2, playfulness: 1.6 }),
});

export const SCENE_CATALOG = Object.freeze(Object.fromEntries(
  Object.entries(SCENES).map(([name, { label, rare = false, weight, cooldown }]) =>
    [name, Object.freeze({ label, rare, weight, cooldown, cinematic: Object.hasOwn(CINEMATIC_SCENES, name) })]),
));
