// What the whole page shares: who is signed in, where you are, messages, and talking to the server.
import { useEffect, useState } from './lib.js';

/** A value every part of the page can watch. */
export function shared(value) {
  const watchers = new Set();
  return {
    get: () => value,
    set(next) {
      value = typeof next === 'function' ? next(value) : next;
      for (const watcher of [...watchers]) watcher(value);
    },
    use() {
      const [now, setNow] = useState(value);
      useEffect(() => {
        const watcher = (next) => setNow(() => next);
        watchers.add(watcher);
        if (value !== now) setNow(() => value);
        return () => watchers.delete(watcher);
      }, []);
      return now;
    },
  };
}

export const session = shared(null); // {setup_needed, user, ai_enabled, settings}
export const place = shared(location.pathname + location.search);
export const toast = shared(null);
export const jobs = shared([]);
export const recipesChanged = shared(0);
export const units = shared('asWritten');

const agent = navigator.userAgent;
const browser = /Edg\//.test(agent) ? 'Edge' : /OPR\//.test(agent) ? 'Opera' : /Firefox\//.test(agent) ? 'Firefox' : /Chrome\//.test(agent) ? 'Chrome' : /Safari\//.test(agent) ? 'Safari' : 'Browser';
const system = /iPhone/.test(agent) ? 'iPhone' : /iPad/.test(agent) ? 'iPad' : /Android/.test(agent) ? 'Android' : /Mac/.test(agent) ? 'Mac' : /Windows/.test(agent) ? 'Windows' : /Linux/.test(agent) ? 'Linux' : 'web';
const DEVICE = `${browser} on ${system}`;

export class Refused extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function ask(method, path, body) {
  const form = body instanceof FormData;
  let response;
  try {
    response = await fetch(path, {
      method,
      headers: { 'x-dishstash-device': DEVICE, ...(body && !form ? { 'Content-Type': 'application/json' } : {}) },
      body: form ? body : body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Refused("Can't reach the server. Check your connection and try again.", 0);
  }
  const data = await response.json().catch(() => null);
  if (response.ok) return data;
  const detail = data?.detail;
  const message = typeof detail === 'string' ? detail : response.status === 413 ? 'That file is too big.' : "That didn't work. Try again.";
  if (response.status === 401 && session.get()?.user) {
    session.set((now) => ({ ...now, user: null }));
    say('You were signed out. Sign in again.');
  }
  if (response.status === 403 && message.startsWith('Choose your own password')) loadSession();
  throw new Refused(message, response.status);
}

export const api = {
  get: (path) => ask('GET', path),
  post: (path, body = {}) => ask('POST', path, body),
  put: (path, body = {}) => ask('PUT', path, body),
  delete: (path) => ask('DELETE', path),
};

export async function loadSession() {
  const now = await api.get('/api/auth/status');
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
    if (!(problem instanceof Refused)) console.error(problem);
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

/** Something this browser remembers for itself. */
export const remember = {
  get(key, otherwise) {
    try { return JSON.parse(localStorage.getItem(key)) ?? otherwise; } catch { return otherwise; }
  },
  set(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* private browsing */ }
  },
};
