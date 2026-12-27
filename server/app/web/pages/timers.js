// Kitchen timers. They run on whatever page you're on, and survive a reload.
import { html, useEffect, useState } from '../lib.js';
import { Icon, IconButton } from '../ui.js';
import { api, place, remember, shared, say } from '../store.js';
import { apple, installed, log, secure } from '../log.js';
import { clock, shortTime } from '../logic/times.js';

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

export function startTimer(seconds, label, { quiet = false } = {}) {
  // asked for by a click, so the browser lets the page make a sound and show a message later
  sound ??= new (window.AudioContext ?? window.webkitAudioContext)();
  sound.resume?.();
  const id = `${Date.now()}${Math.floor(Math.random() * 1000)}`;
  const ends = Date.now() + seconds * 1000;
  keep((now) => [...now, { id, label, seconds, ends }].sort((a, b) => a.ends - b.ends));
  log.info(`Timer for ${shortTime(seconds)} started`, { source: 'timer', details: label });
  if (quiet) { tellServer(id, label, ends, false); return; }
  tellServer(id, label, ends, true).then((rings) => say(rings ? 'Timer started. It rings with the page closed too.' : 'Timer started. Keep this page open so it can ring.'));
}

export function stopTimer(id) {
  const timer = timers.get().find((t) => t.id === id);
  keep((now) => now.filter((t) => t.id !== id));
  return timer?.told && timer.ends > Date.now() ? api.delete(`/api/push/timers/${id}`).catch(() => {}) : undefined;
}

// Ringing with the page closed: this browser gives the server an address for messages, and the server writes to it when
// the time is over. iPhones only allow it once the page is on the home screen.

export const canRingClosed = () => secure && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window && (!apple || installed);
export const mayRingClosed = () => canRingClosed() && Notification.permission === 'granted';

const bytes = (text) => Uint8Array.from(atob(text.replaceAll('-', '+').replaceAll('_', '/')), (c) => c.charCodeAt(0));

/** This browser's address for messages. With [asking], the browser may ask the person first (only after a click). */
export async function address(asking) {
  if (!canRingClosed()) return null;
  if (Notification.permission === 'default' && asking) log.info(`Asked for notifications: ${await Notification.requestPermission()}`, { source: 'timer' });
  if (Notification.permission !== 'granted') return null;
  const worker = await Promise.race([navigator.serviceWorker.ready, new Promise((done) => { setTimeout(done, 5000); })]);
  if (!worker) return null;
  const { key } = await api.get('/api/push/key');
  const now = await worker.pushManager.getSubscription();
  if (now) {
    const old = now.options.applicationServerKey;
    const same = old && String(new Uint8Array(old)) === String(bytes(key));
    if (same) return now.toJSON();
    await now.unsubscribe(); // made for a server that was set up again
  }
  return (await worker.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes(key) })).toJSON();
}

// The evening before: the server writes to this browser when something has to be done for tomorrow's meals.

async function evenings() { // this browser's address, only when it already has one
  if (!mayRingClosed()) return null;
  const worker = await Promise.race([navigator.serviceWorker.ready, new Promise((done) => { setTimeout(done, 3000); })]);
  return (await worker?.pushManager.getSubscription())?.toJSON() ?? null;
}

/** The time this browser is reminded at ("19:00"), or null. */
export async function eveningTime() {
  const mine = await evenings();
  return mine ? (await api.post('/api/push/evening/now', { endpoint: mine.endpoint })).at : null;
}

/** False when the browser doesn't allow messages. */
export async function setEvening(at) {
  const subscription = await address(true);
  if (!subscription) return false;
  await api.put('/api/push/evening', { at, zone: Intl.DateTimeFormat().resolvedOptions().timeZone, subscription });
  return true;
}

export async function stopEvening() {
  const mine = await evenings();
  if (mine) await api.post('/api/push/evening/stop', { endpoint: mine.endpoint });
}

async function tellServer(id, label, ends, asking) {
  try {
    const subscription = await address(asking);
    const seconds = (ends - Date.now()) / 1000;
    if (!subscription || seconds <= 0 || !timers.get().some((t) => t.id === id)) return false;
    const [at] = place.get().split('?');
    await api.post('/api/push/timers', { key: id, label, seconds, place: at, subscription });
    keep((now) => now.map((t) => (t.id === id ? { ...t, told: true } : t)));
    return true;
  } catch (problem) {
    log.warning("This timer only rings with the page open", { source: 'timer', details: problem.message });
    return false;
  }
}

setInterval(() => {
  const now = Date.now();
  const done = timers.get().filter((timer) => timer.ends <= now);
  for (const timer of done) {
    if (timer.rang) continue;
    keep((all) => all.map((t) => (t.id === timer.id ? { ...t, rang: true } : t)));
    log.info('Timer done', { source: 'timer', details: timer.label });
    if (!timer.told && window.Notification?.permission === 'granted') {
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
