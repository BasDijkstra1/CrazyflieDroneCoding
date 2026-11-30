const line = d => '<path d="' + d + '" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>';
const fill = d => '<path d="' + d + '"/>';
const digitalNumber = digit => '<text x="0" y="10" text-anchor="middle" font-family="monospace" font-weight="700" font-size="27">' + digit + '</text>';

const art = {
  default: '<ellipse rx="9" ry="14"/>',
  heart: fill('M0 11C-2 8-12 1-12-5a6.5 6.5 0 0 1 12-3 6.5 6.5 0 0 1 12 3c0 6-10 13-12 16z'),
  spiral: '<g class="eye-spin">' + line('M-.5 1c-3-1-1-6 2-5 5 0 6 7 2 9-6 4-12-2-10-8 2-8 14-9 18 0 4 8-3 16-11 15') + '</g>',
  star: fill('M0-13 3.6-4 13-4 5.8 2 8 12 0 6-8 12-5.8 2-13-4-3.6-4Z'),
  shock: '<ellipse rx="12" ry="15" fill="none" stroke="currentColor" stroke-width="2.5"/><circle r="3.5"/>',
  error: line('M-8-8 8 8M8-8-8 8'),
  spinner: '<circle r="10" fill="none" stroke="currentColor" stroke-width="2" opacity=".25"/><g class="eye-spin">' + line('M0-10a10 10 0 0 1 10 10') + '</g>',
  scan: '<rect x="-11" y="-12" width="22" height="24" rx="4" opacity=".18"/><path class="eye-sweep" d="M-10-7h20v4h-20z"/>',
  suspicious: line('M-11-3Q0 0 11 1Q0 9-10 2'),
  laugh: line('M-11 4Q0-12 11 4'),
  wink: line('M-10-1Q0 7 10-1'),
  sleepy: line('M-10 0Q0 8 10 0'),
  angry: fill('M-11-8 11-2 7 7Q-4 12-10 4Z'),
  pixel: fill('M-7-12H7V-9H11V9H7V12H-7V9H-11V-9H-7Z'),
  question: line('M-6-7c1-8 15-7 13 0-1 4-7 4-7 10m0 5v1'),
  exclamation: line('M0-10V2m0 6v1'),
  sunglasses: '<path d="M-14-7H14L9 8H-9Z" fill="#11202A" stroke="currentColor" stroke-width="2"/>' + line('M-7 1-2-4'),
  battery: '<rect x="-11" y="-7" width="20" height="14" rx="3" fill="none" stroke="currentColor" stroke-width="2"/>' +
    fill('M11-3h3v6h-3zM-8-4h4v8h-4zM-2-4h4v8h-4z'),
  ...Object.fromEntries(Array.from({ length: 10 }, (_, digit) => ['count-' + digit, digitalNumber(digit)])),
};

export const EYE_SHAPES = Object.freeze(Object.keys(art));
export const FACE_ACCENTS = Object.freeze(['blush', 'tears']);
export const BROWS = Object.freeze(['none', 'raised', 'inner-up', 'inner-down']);

export function eyeArt() {
  return EYE_SHAPES.map(name => '<g data-glyph="' + name + '"' +
    (name === 'default' ? '' : ' hidden=""') + '>' + art[name] + '</g>').join('');
}

export const accentArt = '<g data-accent="blush" hidden="" fill="#DB789A" opacity=".85">' +
  '<ellipse cx="131" cy="135" rx="8" ry="3"/><ellipse cx="229" cy="135" rx="8" ry="3"/></g>' +
  '<g data-accent="tears" hidden="" fill="#85CEE4"><g class="face-tears">' +
  '<path d="M140 120q-9 11-5 15c4 4 10 0 8-5zM220 120q9 11 5 15c-4 4-10 0-8-5z"/></g></g>';
