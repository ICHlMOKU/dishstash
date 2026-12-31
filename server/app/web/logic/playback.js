// How a video ran in this browser: how much of it was seen in how much time, and how often it stopped to wait for the server. The
// phone app counts the same way (app/lib/util/playback.dart).
export class Playback {
  /** [now]: a clock in seconds that only goes forward. */
  constructor(now) {
    this.now = now;
    Object.assign(this, { played: 0, took: 0, waits: 0, waited: 0, began: 0, last: null, since: null });
  }

  /** The first picture is there. */
  ready() { this.began = this.now(); }

  take({ position, playing, waiting }) {
    const now = this.now();
    if (playing && waiting) {
      if (this.since == null) { this.since = now; this.waits += 1; }
    } else if (this.since != null) {
      this.waited += now - this.since;
      this.since = null;
    }
    if (!playing || waiting) { this.last = null; return; }
    if (this.last) {
      const seen = position - this.last.position;
      const passed = now - this.last.at;
      if (seen === 0 && passed < 1) return; // it said twice where it is
      // somebody jumped to another place, or it started over: that says nothing about how it runs
      if (seen >= 0 && seen < passed * 2 + 0.6) { this.played += seen; this.took += passed; }
    }
    this.last = { position, at: now };
  }

  get result() {
    const round = (value) => Math.round(value * 1000) / 1000;
    return { played: round(this.played), took: round(this.took), waits: this.waits, waited: round(this.waited), began: round(this.began) };
  }
}
