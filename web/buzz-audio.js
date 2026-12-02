// Geluid voor Buzz, helemaal zelf gemaakt met de Web Audio API (geen geluidsbestanden nodig).
// Buzz roept `play` aan voor tekst en `cue` voor scenes. De browser start geluid pas na een klik of toets.

export function createAudio(getSettings) {
  let ctx = null;
  const settings = () => getSettings();

  function context() {
    if (!ctx) {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return null;
      ctx = new Ctx();
    }
    if (ctx.state === 'suspended') ctx.resume().catch(() => {});
    return ctx;
  }
  const unlock = () => { context(); };
  window.addEventListener('pointerdown', unlock, { once: true });
  window.addEventListener('keydown', unlock, { once: true });

  const gainFor = (level = 1) => Math.max(0.0001, settings().volume * 0.25 * level);

  // één toontje: frequentie (of van→naar), duur in seconden, golfvorm, eventueel later beginnen
  function tone(freq, dur, { type = 'square', to = null, at = 0, level = 1 } = {}) {
    const c = context();
    if (!c || c.state !== 'running') return;
    const t0 = c.currentTime + at;
    const osc = c.createOscillator(), amp = c.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, t0);
    if (to) osc.frequency.exponentialRampToValueAtTime(Math.max(20, to), t0 + dur);
    amp.gain.setValueAtTime(0.0001, t0);
    amp.gain.exponentialRampToValueAtTime(gainFor(level), t0 + 0.012);
    amp.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    osc.connect(amp).connect(c.destination);
    osc.start(t0);
    osc.stop(t0 + dur + 0.03);
  }

  function noise(dur, { at = 0, level = 0.6, from = 1800, to = 300 } = {}) {
    const c = context();
    if (!c || c.state !== 'running') return;
    const t0 = c.currentTime + at;
    const buf = c.createBuffer(1, Math.ceil(c.sampleRate * dur), c.sampleRate);
    const data = buf.getChannelData(0);
    for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
    const src = c.createBufferSource(), filter = c.createBiquadFilter(), amp = c.createGain();
    src.buffer = buf;
    filter.type = 'lowpass';
    filter.frequency.setValueAtTime(from, t0);
    filter.frequency.exponentialRampToValueAtTime(to, t0 + dur);
    amp.gain.setValueAtTime(gainFor(level), t0);
    amp.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    src.connect(filter).connect(amp).connect(c.destination);
    src.start(t0);
  }

  const P = () => settings().pitch;
  const notes = [523, 659, 784, 1047, 1319];            // C-majeur: vrolijk

  const CUES = {
    chirp: () => { tone(880 * P(), 0.08, { type: 'triangle' }); tone(1175 * P(), 0.1, { type: 'triangle', at: 0.09 }); },
    surprise: () => tone(500 * P(), 0.14, { type: 'triangle', to: 1400 * P() }),
    bump: () => { tone(140, 0.16, { type: 'sine', to: 60, level: 1.6 }); noise(0.1, { level: 0.5, from: 900, to: 200 }); },
    yawn: () => tone(520 * P(), 0.9, { type: 'sine', to: 160 * P() }),
    'rotor-acceleration': () => { tone(90, 0.7, { type: 'sawtooth', to: 420 }); noise(0.7, { level: 0.25, from: 400, to: 2500 }); },
    countdown: () => [0, 0.5, 1].forEach((at, i) => tone((i === 2 ? 1046 : 660) * P(), 0.18, { at, type: 'square' })),
    rocket: () => { noise(1.4, { level: 1, from: 2500, to: 150 }); tone(70, 1.4, { type: 'sawtooth', to: 220 }); },
    reboot: () => notes.slice(0, 4).forEach((n, i) => tone(n * P(), 0.1, { at: i * 0.09, type: 'square' })),
    glitch: () => { for (let i = 0; i < 6; i++) tone(200 + Math.random() * 1600, 0.04, { at: i * 0.05, type: 'square' }); },
    celebration: () => {
      notes.forEach((n, i) => tone(n * P(), 0.16, { at: i * 0.08, type: 'triangle' }));
      tone(1568 * P(), 0.5, { at: 0.45, type: 'triangle', level: 1.2 });
    },
    sparkle: () => [1319, 1568, 2093].forEach((n, i) => tone(n * P(), 0.07, { at: i * 0.05, type: 'sine' })),
    error: () => { tone(330 * P(), 0.14, { type: 'square' }); tone(247 * P(), 0.22, { type: 'square', at: 0.15 }); },
    puff: () => noise(0.35, { level: 0.5, from: 1200, to: 200 }),
  };

  function cue({ name, signal }) {
    const s = settings();
    if (!s.enabled || !s.cues || signal?.aborted) return;
    (CUES[name] || CUES.chirp)();
  }

  // Tekst: blipjes per letter (Animal Crossing-achtig) of de voorleesstem van de browser
  function play({ text, lang, signal, onMouth }) {
    const s = settings();
    if (!s.enabled || signal?.aborted) return Promise.resolve();
    if (s.voice === 'speech' && 'speechSynthesis' in window) return speak(text, lang, signal, onMouth, s);
    return blips(text, signal, onMouth);
  }

  function blips(text, signal, onMouth) {
    const letters = [...text].slice(0, 220);
    let i = 0;
    const shapes = ['narrow', 'round', 'wide', 'round'];
    return new Promise(resolve => {
      const timer = setInterval(() => {
        if (signal?.aborted || i >= letters.length) {
          clearInterval(timer);
          onMouth?.(null);
          resolve();
          return;
        }
        const ch = letters[i++];
        if (/\s/.test(ch)) { onMouth?.(null); return; }
        if (/[.,!?;:]/.test(ch)) { onMouth?.(null); return; }
        const base = 260 + (ch.toLowerCase().charCodeAt(0) % 12) * 38;
        tone(base * P(), 0.05, { type: 'square', level: 0.6 });
        onMouth?.(shapes[i % shapes.length]);
      }, 58);
      signal?.addEventListener('abort', () => { clearInterval(timer); onMouth?.(null); resolve(); }, { once: true });
    });
  }

  function speak(text, lang, signal, onMouth, s) {
    return new Promise(resolve => {
      const u = new SpeechSynthesisUtterance(text);
      u.lang = lang === 'nl' ? 'nl-NL' : lang || 'nl-NL';
      u.volume = Math.min(1, s.volume);
      u.pitch = Math.min(2, Math.max(0.5, s.pitch));
      const shapes = ['round', 'wide', 'narrow'];
      let n = 0;
      u.onboundary = () => onMouth?.(shapes[n++ % shapes.length]);
      u.onend = u.onerror = () => { onMouth?.(null); resolve(); };
      signal?.addEventListener('abort', () => { speechSynthesis.cancel(); resolve(); }, { once: true });
      speechSynthesis.cancel();
      speechSynthesis.speak(u);
    });
  }

  // Losse geluidjes voor het paneel zelf (bijvoorbeeld bij confetti)
  const effectSound = name => { if (settings().enabled && settings().cues) (CUES[name] || CUES.chirp)(); };
  const test = () => { unlock(); effectSound('chirp'); setTimeout(() => effectSound('celebration'), 350); };

  return { play, cue, effectSound, test, unlock, names: Object.keys(CUES) };
}
