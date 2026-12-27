// Kitchen timers. They run on whatever page you're on, and survive a reload.
import { html, useEffect, useState } from '../lib.js';
import { Icon, IconButton } from '../ui.js';
import { remember, shared, say } from '../store.js';
import { clock } from '../logic/times.js';

export const timers = shared(remember.get('timers', []).filter((timer) => timer.ends > Date.now() - 3600e3));
const keep = (next) => { timers.set(next); remember.set('timers', timers.get()); };

let sound;
let ringing;

function ring() {
  sound ??= new (window.AudioContext ?? window.webkitAudioContext)();
  sound.resume?.();
  const at = sound.currentTime;
  [0, 0.22, 0.44].forEach((wait, i) => {
    const tone = sound.createOscillator();
    const loud = sound.createGain();
    tone.frequency.value = [880, 1108, 1318][i];
    loud.gain.setValueAtTime(0.0001, at + wait);
    loud.gain.exponentialRampToValueAtTime(0.35, at + wait + 0.02);
    loud.gain.exponentialRampToValueAtTime(0.0001, at + wait + 0.5);
    tone.connect(loud).connect(sound.destination);
    tone.start(at + wait);
    tone.stop(at + wait + 0.55);
  });
}

export function startTimer(seconds, label) {
  // asked for by a click, so the browser lets the page make a sound and show a message later
  sound ??= new (window.AudioContext ?? window.webkitAudioContext)();
  sound.resume?.();
  if (window.Notification?.permission === 'default') Notification.requestPermission().catch(() => {});
  keep((now) => [...now, { id: `${Date.now()}`, label, seconds, ends: Date.now() + seconds * 1000 }].sort((a, b) => a.ends - b.ends));
  say(`Timer started. Keep this page open so it can ring.`);
}

export const stopTimer = (id) => keep((now) => now.filter((timer) => timer.id !== id));

setInterval(() => {
  const now = Date.now();
  const done = timers.get().filter((timer) => timer.ends <= now);
  for (const timer of done) {
    if (timer.rang) continue;
    keep((all) => all.map((t) => (t.id === timer.id ? { ...t, rang: true } : t)));
    if (window.Notification?.permission === 'granted') {
      try { new Notification('Your timer is done', { body: timer.label, icon: new URL('../icons/icon-192.png', import.meta.url).href }); } catch { /* phones only allow it from the installed app */ }
    }
  }
  if (done.length && !ringing) ringing = setInterval(ring, 1600);
  if (!done.length && ringing) { clearInterval(ringing); ringing = null; }
}, 500);

export function TimerBar() {
  const all = timers.use();
  const [, tick] = useState(0);
  useEffect(() => {
    if (!all.length) return undefined;
    const every = setInterval(() => tick((n) => n + 1), 500);
    return () => clearInterval(every);
  }, [all.length > 0]);
  if (!all.length) return null;
  return html`<div class="timers">${all.map((timer) => {
    const left = Math.max(0, Math.ceil((timer.ends - Date.now()) / 1000));
    return html`<div class=${`timer ${left ? '' : 'done'}`} key=${timer.id} role=${left ? undefined : 'alert'}><${Icon} name=${left ? 'timer' : 'bell'} size=${20} /><b>${left ? clock(left) : 'Done'}</b><span>${timer.label}</span>
      ${left ? html`<${IconButton} icon="x" size=${17} label="Stop this timer" onClick=${() => stopTimer(timer.id)} />` : html`<button type="button" class="button main small" onClick=${() => stopTimer(timer.id)}><span>Stop</span></button>`}</div>`; })}</div>`;
}
