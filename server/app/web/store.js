// What the whole page shares: who is signed in, where you are, messages, and talking to the server.
import { useEffect, useState } from './lib.js';
import { Refused, remember, shared } from './shared.js';
import { browser, log, system } from './log.js';
import { answer, keep, leave, offline, sendTicks, waiting, wipe, withTicks } from './kept.js';

export { shared, remember, Refused };

export const session = shared(null); // {setup_needed, user, ai_enabled, settings}
export const place = shared(location.pathname + location.search);
export const toast = shared(null);
export const jobs = shared([]);
export const recipesChanged = shared(0);
export const units = shared('asWritten');

const DEVICE = `${browser} on ${system}`;

const words = { POST: 'Sent', PUT: 'Changed', DELETE: 'Removed' };

/** What the server says was changed, with its details: "You changed your favourite or note on recipe 7 …". */
function said(response) {
  try {
    const [what, ...details] = decodeURIComponent(response.headers.get('x-dishstash-said') ?? '').split('\n');
    return [what && `You ${what.replace(/"[^"]*"|\btheir\b|\bthey\b/g, (word) => ({ their: 'your', they: 'you' })[word] ?? word)}`, ...details];
  } catch { return ['']; }
}

async function ask(method, path, body, { wait } = {}) {
  const form = body instanceof FormData;
  const began = performance.now();
  let response;
  const until = () => Math.min(Number(response?.headers.get('retry-after')) || 0, 3600) * 1000; // how long it asked to wait
  try {
    response = await fetch(path, {
      method,
      headers: { Accept: 'application/json', 'x-dishstash-device': DEVICE, ...(body && !form ? { 'Content-Type': 'application/json' } : {}) },
      body: form ? body : body ? JSON.stringify(body) : undefined,
      signal: wait ? AbortSignal.timeout(wait) : undefined,
    });
    // a proxy or tunnel answers for a server that's off
    if ([502, 503, 504, 521, 522, 523, 524, 530].includes(response.status) && !(response.headers.get('content-type') ?? '').includes('json')) throw new Error(`the address answers, the server doesn't (${response.status})`);
  } catch (problem) {
    lost(method, path, problem);
    throw new Refused("Can't reach the server. Check your connection and try again.", 0, until());
  }
  let data = null;
  let ours = true;
  try { data = await response.json(); } catch (problem) { ours = false; if (response.ok) lost(method, path, new Error(`something other than Dishstash answered (${problem.message})`)); }
  // a hotel's or proxy's own page, which says 200 too: as good as no answer, and nothing was saved
  if (response.ok && !ours) throw new Refused("Something other than your server answered. On a hotel's or shop's Wi-Fi, sign in to that Wi-Fi first.", 0);
  reached();
  const took = performance.now() - began;
  if (response.ok) {
    if (method !== 'GET' || took > 3000) {
      const [what, ...details] = said(response);
      log.info(what || `${words[method] ?? 'Slow answer'}: ${path}`, { source: 'server', details: [...details, `${Math.round(took)} ms`].join('\n') });
    }
    return data;
  }
  const detail = data?.detail;
  const message = typeof detail === 'string' ? detail : response.status === 413 ? 'That file is too big.' : "That didn't work. Try again.";
  log.warning(`${method} ${path} failed (${response.status})`, { source: 'server', details: message });
  if (response.status === 401 && session.get()?.user) {
    wipe();
    forget();
    session.set((now) => ({ ...now, user: null }));
    say('You were signed out. Sign in again.');
  }
  if (response.status === 403 && message.startsWith('Choose your own password')) loadSession();
  throw new Refused(message, response.status, until());
}

// Without a connection --------------------------------------------------------------------------------------------------

let watching;
let failedAt = 0;

function lost(method, path, problem) {
  failedAt = Date.now();
  log.warning(`No answer to ${method} ${path}`, { source: 'network', details: `${problem.message}${navigator.onLine ? '' : ' (this device says it has no internet)'}` });
  if (!session.get()?.user) return;
  if (!offline.get()) log.info('No connection to the server: showing the copy in this browser', { source: 'network' });
  offline.set(true);
  clearTimeout(watching);
  watching = setTimeout(look, 8000);
}

function reached() {
  failedAt = 0;
  if (!offline.get()) {
    if (waiting.get() && session.get()?.user) sendTicks(api); // from before the page was closed
    return;
  }
  offline.set(false);
  clearTimeout(watching);
  log.info('The server is back', { source: 'network' });
  sendTicks(api).then(() => { recipesChanged.set((n) => n + 1); if (session.get()?.from_copy) loadSession().catch(() => {}); });
}

const look = () => { if (offline.get()) ask('GET', '/api/health', undefined, { wait: 6000 }).catch(() => {}); };
addEventListener('online', () => { failedAt = 0; look(); });
document.addEventListener('visibilitychange', () => { if (!document.hidden) look(); });

/** From the server; when it can't be reached, from the copy in this browser. */
async function get(path) {
  if (failedAt && Date.now() - failedAt < 6000) { // it failed moments ago: asking again would only make you wait
    const copy = await answer(path);
    if (copy !== undefined) return copy;
  }
  try {
    const data = await ask('GET', path, undefined, { wait: 20000 });
    keep(path, data);
    return withTicks(path, data);
  } catch (problem) {
    const copy = problem.status === 0 ? await answer(path) : undefined;
    if (copy === undefined) throw problem;
    return copy;
  }
}

export const api = {
  get,
  post: (path, body = {}) => ask('POST', path, body),
  put: (path, body = {}, how) => ask('PUT', path, body, how),
  delete: (path) => ask('DELETE', path),
};

export async function loadSession() {
  let now;
  try {
    now = await ask('GET', '/api/auth/status', undefined, { wait: 12000 });
    const whose = remember.get('whose', null);
    if (now.user && whose != null && whose !== now.user.id) { await leave(); forget(); } // someone else used this browser
    else if (!now.user && whose != null) { await wipe(); forget(); } // signed out meanwhile: the copy goes, until they're back
    if (now.user) remember.set('whose', now.user.id);
    keep('/api/auth/status', now);
  } catch (problem) {
    const copy = problem.status === 0 ? await answer('/api/auth/status') : null;
    if (!copy?.user) throw problem;
    now = { ...copy, ai_enabled: false, from_copy: true };
    offline.set(true);
    clearTimeout(watching);
    watching = setTimeout(look, 8000);
  }
  units.set(now.settings?.units ?? 'asWritten');
  session.set(now);
  return now;
}

export function saveUnits(value) {
  units.set(value);
  api.put('/api/me/settings', { units: value }).catch(() => {});
}

let toastTimer;
/** A short message at the bottom; action: {label, run}. */
export function say(message, action) {
  clearTimeout(toastTimer);
  toast.set({ message, action, key: Date.now() });
  toastTimer = setTimeout(() => toast.set(null), action ? 7000 : 4000);
}

/** Runs something and says what went wrong. Gives undefined then. */
export async function attempt(run) {
  try {
    return await run();
  } catch (problem) {
    if (!(problem instanceof Refused)) { console.error(problem); log.error(problem.message, { source: 'crash', details: problem.stack }); }
    say(problem instanceof Refused ? problem.message : "That didn't work. Try again.");
    return undefined;
  }
}

// Places -----------------------------------------------------------------------------------------------------------------

const scrolls = new Map();

export function go(to, { replace = false } = {}) {
  if (to === place.get()) return;
  scrolls.set(history.state?.key ?? 'start', scrollY);
  history[replace ? 'replaceState' : 'pushState']({ key: `${Date.now()}`, inside: true }, '', to);
  place.set(to);
  scrollTo(0, 0);
}

/** Back to where you came from, or to [otherwise] when this page was opened directly. */
export const back = (otherwise = '/') => (history.state?.inside ? history.back() : go(otherwise, { replace: true }));

history.scrollRestoration = 'manual';
addEventListener('popstate', () => {
  place.set(location.pathname + location.search);
  const y = scrolls.get(history.state?.key ?? 'start') ?? 0;
  // the page draws first, and its lists may still come from the copy kept below
  let tries = 0;
  const restore = () => {
    scrollTo(0, y);
    if (Math.abs(scrollY - y) > 2 && (tries += 1) < 20) setTimeout(restore, 30);
  };
  requestAnimationFrame(restore);
});
addEventListener('scroll', () => scrolls.set(history.state?.key ?? 'start', scrollY), { passive: true });

document.addEventListener('click', (event) => {
  const link = event.target.closest?.('a[href]');
  if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  if (link.target || link.origin !== location.origin || link.hasAttribute('download') || link.dataset.outside != null) return;
  event.preventDefault();
  go(link.pathname + link.search);
});

// Data ---------------------------------------------------------------------------------------------------------------------

const kept = new Map();
export const forget = () => kept.clear();

/** Loads something for a page. What was there last time shows at once and is refreshed behind it. */
export function useData(path, ...again) {
  const [state, setState] = useState({ path, data: path ? kept.get(path) : undefined, problem: null });
  const load = async () => {
    if (!path) return;
    try {
      const data = await api.get(path);
      kept.set(path, data);
      setState({ path, data, problem: null });
    } catch (problem) {
      setState({ path, data: kept.get(path), problem });
    }
  };
  useEffect(() => {
    let here = true;
    if (path) {
      api.get(path).then(
        (data) => { kept.set(path, data); if (here) setState({ path, data, problem: null }); },
        (problem) => { if (here) setState({ path, data: kept.get(path), problem }); });
    }
    return () => { here = false; };
  }, [path, ...again]);
  const now = state.path === path ? state : { data: path ? kept.get(path) : undefined, problem: null };
  const change = (next) => setState((was) => {
    const data = typeof next === 'function' ? next(was.path === path ? was.data : kept.get(path)) : next;
    kept.set(path, data);
    return { path, data, problem: null };
  });
  return { data: now.data, problem: now.problem, load, change };
}
