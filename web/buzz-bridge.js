// Vertaalt een antwoord van Buzz naar gezicht, gebaar en tekstballon van het figuurtje.
// Dit is de kant van het paneel: het paneel (de gastheer) beslist wat er op het scherm gebeurt.
// Een antwoord bevat alleen tekst, een gevoel en een gebaar; het kan zelf niets laten uitvoeren.
// Het figuurtje komt uit dcc-buzz (external/), alleen via zijn publieke methoden.

// Per gevoel een of meer buien; ze wisselen per antwoord zodat Buzz niet steeds hetzelfde gezicht trekt.
const MOODS = {
  neutral: ['friendly'], friendly: ['friendly'], curious: ['hint', 'focused'], thinking: ['thinking'],
  confused: ['confused'], excited: ['excited'], proud: ['proud'], concerned: ['concerned'],
  surprised: ['excited'], amused: ['friendly', 'hint'], sympathetic: ['concerned', 'friendly'], shy: ['friendly'],
};
// Extra gezichten bij sterke gevoelens (alleen bij intensiteit vanaf 0,5)
const FACES = {
  surprised: { left: { shape: 'shock' }, right: { shape: 'shock' } },
  amused: { left: { shape: 'laugh' }, right: { shape: 'laugh' } },
  shy: { accent: 'blush' },
};
const GESTURES = { tilt: 'think', nod: 'hover', blink: 'blink' };

// Elke aanroep van het figuurtje mag falen zonder dat het paneel er last van heeft.
const safe = fn => { try { return fn(); } catch (e) { return undefined; } };

export class CharacterBridge {
  constructor(buzz, { stage, avoid, targets }) {
    this.buzz = buzz;
    this.avoid = avoid;
    this.targets = targets;
    this.current = null;
    this.turn = 0;
    this.quiet = false;
    this.readTime = () => 8000;
    safe(() => buzz.configure({ boundary: stage, followCursor: true, audioEnabled: false }));
  }

  // Een foute waarde mag de rest niet tegenhouden: eerst alles tegelijk, anders per instelling
  configure(options) {
    try { this.buzz.configure(options); return; } catch (_) { /* per instelling opnieuw proberen */ }
    for (const [key, value] of Object.entries(options)) safe(() => this.buzz.configure({ [key]: value }));
  }

  // Stil (bijvoorbeeld tijdens het vliegen): geen beweging, geen scenes, geen spraak uit zichzelf
  setQuiet(quiet) {
    this.quiet = quiet;
    this.stop();
  }

  setPreset(personality) { safe(() => this.buzz.configure({ personality })); }

  // Buzz denkt na: kijkt bedachtzaam en laat zijn eigen scènes rusten.
  begin(id) {
    this.stop();
    const ticket = { id, motion: new AbortController(), speaking: false, onEnd: null };
    this.current = ticket;
    if (this.quiet) return ticket;                       // stil: het antwoord staat alleen in het chatvenster
    safe(() => {
      this.buzz.wakeUp();
      this.buzz.pauseAutonomy(true);
      this.buzz.setState('thinking');
      void this.buzz.playAnimation('think', { signal: ticket.motion.signal });
    });
    return ticket;
  }

  // Toont het antwoord. Een verlopen aanvraag (een nieuwe vraag stond ertussen) wordt overgeslagen.
  speak(ticket, result, events) {
    const buzz = this.buzz;
    if (ticket !== this.current) return;
    if (this.quiet) { this.stop(); return; }
    const reply = result.reply || {};
    safe(() => {
      buzz.cancelAnimations();
      buzz.setState(result.coaching ? 'guiding' : 'idle');
      const moods = Object.hasOwn(MOODS, reply.emotion) ? MOODS[reply.emotion] : MOODS.neutral;
      buzz.setMood(moods[this.turn++ % moods.length]);
      buzz.setFace(reply.intensity >= 0.5 && Object.hasOwn(FACES, reply.emotion) ? FACES[reply.emotion] : null);
      const target = this.targets[reply.attention];
      if (target && target.getClientRects().length) buzz.lookAt(target);
      const gesture = reply.intensity >= 0.5 ? GESTURES[reply.gesture] : null;
      if (gesture) void buzz.playAnimation(gesture, { signal: ticket.motion.signal });
    });
    ticket.speaking = true;
    ticket.onEnd = () => { if (this.current === ticket) this.stop(); };
    safe(() => buzz.addEventListener(events.speechEnd, ticket.onEnd, { once: true }));
    const text = reply.message || '';
    const spoken = safe(() => buzz.speak(text, {
      duration: this.readTime(text), typing: true, avoid: this.avoid, signal: ticket.motion.signal,
    }));
    if (!spoken) this.stop();
  }

  stop() {
    const ticket = this.current;
    this.current = null;
    if (ticket) {
      ticket.motion.abort();
      if (ticket.speaking) safe(() => this.buzz.dismissSpeech());
    }
    safe(() => {
      this.buzz.setFace(null);
      this.buzz.lookAt(null);
      this.buzz.setState(this.quiet ? 'quiet' : 'idle');
      this.buzz.pauseAutonomy(this.quiet);
    });
  }
}
