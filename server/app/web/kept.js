// This browser's own copy of your recipes, folders, plan and grocery lists, for when there is no internet or the server
// is off. The server is always asked first. Ticks made meanwhile wait here and are sent when it's back. Signing out
// wipes all of it.
import { remember, shared } from './shared.js';
import { log } from './log.js';
import { dayKey, startOfWeek } from './logic/text.js';

export const offline = shared(false);
export const waiting = shared(remember.get('ticks', []).length);
export const copyCount = shared(0);
/** What was ticked without a connection before an update, and couldn't be sent: those ticks don't say for sure which item they
 * were for. Shown on the lists until it's been read. */
export const unsure = shared(remember.get('ticks-unsure', []));
export const unsureRead = () => { remember.set('ticks-unsure', []); unsure.set([]); };

const KEEP = /^\/api\/(auth\/status|recipes|lists|lists\/\d+|folders|folders\/\d+|plan\?start=[\d-]+&days=7)$/;
const RECIPE = /^\/api\/recipes\/(\d+)$/;
const LIST = /^\/api\/lists\/(\d+)$/;

let opening;
const open = () => (opening ??= new Promise((done) => {
  try {
    const asked = indexedDB.open('dishstash', 1);
    asked.onupgradeneeded = () => { asked.result.createObjectStore('answers'); asked.result.createObjectStore('recipes'); };
    asked.onsuccess = () => done(asked.result);
    asked.onerror = () => { log.warning("This browser can't keep a copy for use without internet", { details: asked.error?.message }); done(null); };
  } catch { done(null); }
}));

async function work(store, mode, run) {
  const db = await open();
  if (!db) return undefined;
  return new Promise((done) => {
    try {
      const all = db.transaction(store, mode);
      const asked = run(all.objectStore(store));
      all.oncomplete = () => done(asked?.result);
      all.onerror = all.onabort = () => { log.warning("The copy in this browser couldn't be saved or read", { details: all.error?.message }); done(undefined); };
    } catch { done(undefined); }
  });
}

const ticks = () => remember.get('ticks', []);
const saveTicks = (next) => { remember.set('ticks', next); waiting.set(next.length); };

/** Ticks that haven't reached the server yet, put on what it says. */
export function withTicks(path, data) {
  const list = LIST.exec(path)?.[1];
  const mine = list && data?.items ? ticks().filter((t) => t.list === Number(list)) : [];
  if (!mine.length) return data;
  return { ...data, items: data.items.map((item) => { const tick = mine.find((t) => isIt(t, item)); return tick ? { ...item, checked: tick.checked } : item; }) };
}

/** Whether this is the item that was ticked, not another one that got its number since. */
export const isIt = (tick, item) => item.id === tick.item && (tick.uid ?? '') === (item.uid ?? '') && (tick.was === undefined || tick.was === item.name);

/** Keeps what the server said, when it's something to keep. */
export function keep(path, data) {
  const recipe = RECIPE.exec(path)?.[1];
  if (recipe) work('recipes', 'readwrite', (store) => store.put(data, Number(recipe)));
  else if (KEEP.test(path)) work('answers', 'readwrite', (store) => store.put(data, path));
}

/** What this browser can answer itself, or undefined. */
export async function answer(path) {
  const recipe = RECIPE.exec(path)?.[1];
  if (recipe) return work('recipes', 'readonly', (store) => store.get(Number(recipe)));
  const [address, query] = path.split('?');
  if (address === '/api/recipes' && query) return search(new URLSearchParams(query).get('q') ?? '');
  if (!KEEP.test(path)) return undefined;
  return withTicks(path, await work('answers', 'readonly', (store) => store.get(path)));
}

async function search(q) {
  const all = await work('answers', 'readonly', (store) => store.get('/api/recipes'));
  if (!all) return undefined;
  const words = q.toLowerCase().split(/\s+/).filter(Boolean);
  const full = new Map((await work('recipes', 'readonly', (store) => store.getAll()) ?? []).map((r) => [r.id, r]));
  return all.filter((r) => {
    const more = full.get(r.id);
    const text = [r.title, more?.description, more?.author, ...(more?.ingredients ?? []).map((i) => i.text)].join(' ').toLowerCase();
    return words.every((word) => text.includes(word));
  });
}

let syncing = false;
/** Brings the recipes nobody opened here yet, or that changed since. */
export async function sync(api) {
  if (syncing || !(await open())) return;
  syncing = true;
  try {
    const { recipes: index } = await api.get('/api/offline');
    const tags = remember.get('tags', {});
    const here = new Set(await work('recipes', 'readonly', (store) => store.getAllKeys()) ?? []);
    const now = new Set(index.map((r) => r.id));
    const gone = [...here].filter((id) => !now.has(id));
    if (gone.length) await work('recipes', 'readwrite', (store) => { for (const id of gone) store.delete(id); });
    const missing = index.filter((r) => tags[r.id] !== r.tag || !here.has(r.id)).map((r) => r.id);
    for (let i = 0; i < missing.length; i += 100) {
      const { recipes } = await api.post('/api/offline', { ids: missing.slice(i, i + 100) });
      await work('recipes', 'readwrite', (store) => { for (const { tag, ...recipe } of recipes) store.put(recipe, recipe.id); });
      for (const recipe of recipes) tags[recipe.id] = recipe.tag;
      remember.set('tags', tags); // what is here already isn't fetched again when this is cut short
    }
    remember.set('tags', Object.fromEntries(index.filter((r) => tags[r.id]).map((r) => [r.id, tags[r.id]])));
    // the pages that show them too, opened here before or not
    const lists = await api.get('/api/lists');
    const folders = await api.get('/api/folders');
    for (const path of ['/api/recipes', ...lists.map((l) => `/api/lists/${l.id}`), ...folders.map((f) => `/api/folders/${f.id}`), `/api/plan?start=${dayKey(startOfWeek(new Date()))}&days=7`]) await api.get(path);
    copyCount.set(index.length);
    log.fact('Copy', `${index.length} recipes kept in this browser`);
    if (missing.length) log.info(`Kept ${missing.length} new or changed recipe${missing.length === 1 ? '' : 's'} for use without internet`, { source: 'copy' });
  } catch (problem) {
    log.warning("The recipes for use without internet couldn't be brought up to date", { source: 'copy', details: problem.message });
  } finally {
    syncing = false;
  }
}

/** The server is there and may well do it when it's asked again: it's in trouble, or has too much to do. */
export const temporary = (status) => [408, 425, 429].includes(status) || status >= 500;

const turns = new Map();
/** One after the other for each item, in all of the browser's tabs: two on their way at once could arrive the wrong way round. */
function inTurn(item, run) {
  if (globalThis.navigator?.locks) return navigator.locks.request(`dishstash-tick-${item}`, run);
  const mine = (turns.get(item) ?? Promise.resolve()).then(run); // no locks on a home-network address without https
  const over = mine.catch(() => {}).then(() => { if (turns.get(item) === over) turns.delete(item); });
  turns.set(item, over);
  return mine;
}

const same = (one, other) => one.item === other.item && one.uid === other.uid && one.checked === other.checked && one.made === other.made;
const waits = (t) => ticks().some((other) => same(t, other));
const settle = (t) => saveTicks(ticks().filter((other) => !same(t, other)));
const now = new Set(); // ticks being sent right after they were made

/** A tick on a grocery list. It's kept until the server has it: also when the page is closed or the connection goes in the middle
 * of sending it. The last one for an item counts. */
export async function tick(api, list, item, checked) {
  const t = { list, item: item.id, uid: item.uid, was: item.name, checked, made: `${Date.now()}-${Math.random()}` };
  now.add(t.made);
  saveTicks([...ticks().filter((other) => other.item !== t.item), t]);
  try {
    await inTurn(t.item, async () => {
      if (!waits(t)) return; // ticked again before it was its turn
      try {
        await api.put(`/api/lists/${t.list}/items/${t.item}`, { checked: t.checked, uid: t.uid });
      } catch (problem) {
        if (problem.status === 0 || problem.status === 401) return;
        if (temporary(problem.status)) { later(api, problem.wait); return; }
        settle(t); // the item is gone: the page says so
        throw problem;
      }
      settle(t);
    });
  } finally {
    now.delete(t.made);
  }
}

let sending = false;
let refusals = 0;
let notBefore = 0;
let again;
function later(api, wait = 0) {
  const pause = Math.max(Math.min(15000 * 2 ** refusals, 300000), wait);
  refusals += 1;
  notBefore = Date.now() + pause;
  clearTimeout(again);
  again = setTimeout(() => sendTicks(api), pause + 50);
}

/** Sends what waits, oldest first. What can't be sent now stays, and is tried again: when the connection is back or, when the
 * server is there but in trouble, after a pause that gets longer. */
export async function sendTicks(api) {
  if (sending || !ticks().length || Date.now() < notBefore) return;
  sending = true;
  clearTimeout(again);
  let sent = 0;
  try {
    await setAsideUnsure();
    // looked up anew each time: another tab can have sent it, and what is ticked meanwhile is newer
    for (let t = next(); t; t = next()) {
      const went = await inTurn(t.item, async () => {
        if (!waits(t)) return true;
        try {
          await api.put(`/api/lists/${t.list}/items/${t.item}`, { checked: t.checked, uid: t.uid, was: t.was });
        } catch (problem) {
          if (problem.status === 0 || problem.status === 401) return false; // the rest wait for next time
          if (temporary(problem.status)) { later(api, problem.wait); return false; }
          log.info("A tick wasn't used", { source: 'copy', details: `${t.was ?? ''}: ${problem.message}` }); // gone, or another by now
        }
        refusals = 0;
        notBefore = 0;
        settle(t);
        sent += 1;
        return true;
      });
      if (!went) break;
    }
  } finally {
    sending = false;
  }
  if (sent) log.info(`Sent ${sent} waiting grocery tick${sent === 1 ? '' : 's'}`, { source: 'copy' });
}
const next = () => ticks().find((t) => !now.has(t.made));

/** A tick that doesn't say which item it was for (from a version before 1.33, or made on a copy from then) isn't guessed: the item
 * with that number and even that name can be another one by now. The person is asked to look instead. */
async function setAsideUnsure() {
  const old = ticks().filter((t) => !t.uid && !now.has(t.made));
  if (!old.length) return;
  const names = [];
  for (const t of old) {
    const list = t.was === undefined && await work('answers', 'readonly', (store) => store.get(`/api/lists/${t.list}`));
    names.push(t.was ?? (list?.items?.find((one) => one.id === t.item)?.name || 'something on a list'));
  }
  saveTicks(ticks().filter((t) => !old.some((one) => same(one, t))));
  unsure.set([...new Set([...unsure.get(), ...names])]);
  remember.set('ticks-unsure', unsure.get());
  log.info(`${old.length} tick${old.length === 1 ? '' : 's'} from before the update weren't sent`, { source: 'copy', details: names.join(', ') });
}

/** The copy of the account in this browser goes. */
export async function wipe() {
  saveTicks([]);
  unsureRead();
  clearTimeout(again);
  refusals = 0;
  notBefore = 0;
  remember.set('tags', {});
  copyCount.set(0);
  await work('answers', 'readwrite', (store) => store.clear());
  await work('recipes', 'readwrite', (store) => store.clear());
  if (window.caches) await caches.delete('dishstash-photos').catch(() => {});
}

const MINE = ['ticks', 'ticks-unsure', 'tags', 'list', 'at-home', 'week-ask', 'timers', 'log', 'whose'];

/** Signing out, or someone else signing in: nothing of the account stays in this browser, and it gets no more messages
 * that were meant for them. */
export async function leave() {
  await wipe();
  log.clear();
  for (const key of MINE) try { localStorage.removeItem(key); } catch { /* private browsing */ }
  try {
    const worker = await Promise.race([navigator.serviceWorker?.ready, new Promise((done) => { setTimeout(done, 1500); })]);
    await (await worker?.pushManager?.getSubscription())?.unsubscribe();
  } catch { /* it never had an address */ }
}
