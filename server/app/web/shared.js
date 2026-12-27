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
  set(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* private browsing */ }
  },
};
