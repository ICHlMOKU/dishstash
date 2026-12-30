// Small things every part of the page uses.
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
      const [now, setNow] = useState(() => value);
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

/** Something this browser remembers for itself. */
export const remember = {
  get(key, otherwise) {
    try { return JSON.parse(localStorage.getItem(key)) ?? otherwise; } catch { return otherwise; }
  },
  /** Whether it could: not when the browser has no room left, or keeps nothing (private browsing). */
  set(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); return true; } catch { return false; }
  },
  drop(key) {
    try { localStorage.removeItem(key); return true; } catch { return false; }
  },
  /** Every key that begins with this. */
  keys(start) {
    try { return Array.from({ length: localStorage.length }, (_, i) => localStorage.key(i)).filter((key) => key?.startsWith(start)); } catch { return []; }
  },
};

/** Something couldn't be done, with a message for the person. */
export class Refused extends Error {
  constructor(message, status, wait = 0) {
    super(message);
    this.status = status;
    this.wait = wait; // how long the server said to wait, in ms
  }
}
