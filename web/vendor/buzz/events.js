export const BUZZ_EVENTS = Object.freeze({
  state: 'buzz-statechange',
  mood: 'buzz-moodchange',
  animationStart: 'buzz-animationstart',
  animationEnd: 'buzz-animationend',
  position: 'buzz-positionchange',
  speechStart: 'buzz-speechstart',
  speechEnd: 'buzz-speechend',
  sceneStart: 'buzz-scenestart',
  sceneEnd: 'buzz-sceneend',
  sceneSchedule: 'buzz-sceneschedule',
  face: 'buzz-facechange',
  depth: 'buzz-depthchange',
  reaction: 'buzz-reaction',
  interact: 'buzz-interact',
});

export function emit(host, event, detail) {
  host.dispatchEvent(new CustomEvent(event, {
    detail: Object.freeze(detail),
    bubbles: true,
    composed: true,
  }));
}
