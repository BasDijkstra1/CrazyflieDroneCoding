// Vertaalt een antwoord van Buzz naar gezicht, gebaar en tekstballon van het figuurtje.
// Dit is de kant van het paneel: het paneel (de gastheer) beslist wat er op het scherm gebeurt.
// Een antwoord bevat alleen tekst, een gevoel en een gebaar; het kan zelf niets laten uitvoeren.
// Het figuurtje komt uit dcc-buzz (external/), alleen via zijn publieke methoden.

const MOODS = {
  neutral: 'friendly', friendly: 'friendly', curious: 'focused', thinking: 'thinking', confused: 'confused',
  excited: 'excited', proud: 'proud', concerned: 'concerned', surprised: 'excited', amused: 'friendly',
  sympathetic: 'concerned', shy: 'friendly',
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
    this.readTime = () => 8000;
    safe(() => buzz.configure({ boundary: stage, followCursor: true, audioEnabled: false }));
  }

  setPreset(personality) { safe(() => this.buzz.configure({ personality })); }

  // Buzz denkt na: kijkt bedachtzaam en laat zijn eigen scènes rusten.
  begin(id) {
    this.stop();
    const ticket = { id, motion: new AbortController(), speaking: false, onEnd: null };
    this.current = ticket;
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
    const reply = result.reply || {};
    safe(() => {
      buzz.cancelAnimations();
      buzz.setState(result.coaching ? 'guiding' : 'idle');
      buzz.setMood(MOODS[reply.emotion] || 'friendly');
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
      this.buzz.setState('idle');
      this.buzz.pauseAutonomy(false);
    });
  }
}
