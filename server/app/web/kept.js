// This browser's own copy of your recipes, folders, plan and grocery lists, for when there is no internet or the server
// is off. The server is always asked first. Ticks made meanwhile wait here and are sent when it's back. Signing out
// wipes all of it.
import { remember, shared } from './shared.js';
import { log } from './log.js';
import { dayKey, startOfWeek } from './logic/text.js';

export const offline = shared(false);
export const waiting = shared(remember.get('ticks', []).length);
export const copyCount = shared(0);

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
export const isIt = (tick, item) => item.id === tick.item && (!tick.uid || !item.uid || tick.uid === item.uid) && (tick.was === undefined || tick.was === item.name);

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

/** A tick on a grocery list that reaches the server now, or later. */
export async function tick(api, list, item, checked) {
  if (ticks().some((t) => t.item === item.id)) saveTicks(ticks().filter((t) => t.item !== item.id)); // this one is newer
  try {
    await api.put(`/api/lists/${list}/items/${item.id}`, { checked, uid: item.uid });
  } catch (problem) {
    if (problem.status !== 0) throw problem;
    saveTicks([...ticks().filter((t) => t.item !== item.id), { list, item: item.id, uid: item.uid, was: item.name, checked }]);
  }
}

/** The server is there and may well do it when it's asked again: it's in trouble, or has too much to do. */
export const temporary = (status) => [408, 425, 429].includes(status) || status >= 500;

let sending = false;
let refusals = 0;
let notBefore = 0;
let again;
/** Sends what waits, oldest first. What can't be sent now stays, and is tried again: when the connection is back or, when the
 * server is there but in trouble, after a pause that gets longer. */
export async function sendTicks(api) {
  if (sending || !ticks().length || Date.now() < notBefore) return;
  sending = true;
  clearTimeout(again);
  let sent = 0;
  try {
    for (const t of await named(ticks())) {
      try {
        await api.put(`/api/lists/${t.list}/items/${t.item}`, { checked: t.checked, uid: t.uid, was: t.was });
      } catch (problem) {
        if (problem.status === 0 || problem.status === 401) break; // the rest wait for next time
        if (temporary(problem.status)) {
          const pause = Math.max(Math.min(15000 * 2 ** refusals, 300000), problem.wait ?? 0);
          refusals += 1;
          notBefore = Date.now() + pause;
          again = setTimeout(() => sendTicks(api), pause + 50);
          break;
        }
        log.info("A tick made without a connection wasn't used", { source: 'copy', details: `${t.was ?? ''}: ${problem.message}` }); // gone, or another by now
      }
      refusals = 0;
      notBefore = 0;
      // the same item may have been ticked again meanwhile: only this tick is dealt with
      saveTicks(ticks().filter((other) => !(other.item === t.item && other.checked === t.checked)));
      sent += 1;
    }
  } finally {
    sending = false;
  }
  if (sent) log.info(`Sent ${sent} grocery tick${sent === 1 ? '' : 's'} made without a connection`, { source: 'copy' });
}

/** Ticks of a version that kept only the item's number: the copy they were made on says what it was called. One that isn't on it
 * can't be told from another item any more, so it goes. */
async function named(all) {
  if (all.every((t) => t.uid || t.was !== undefined)) return all;
  const next = [];
  for (const t of all) {
    if (t.uid || t.was !== undefined) { next.push(t); continue; }
    const list = await work('answers', 'readonly', (store) => store.get(`/api/lists/${t.list}`));
    const item = list?.items?.find((one) => one.id === t.item);
    if (item) next.push({ ...t, was: item.name });
  }
  saveTicks(next);
  return next;
}

/** The copy of the account in this browser goes. */
export async function wipe() {
  saveTicks([]);
  clearTimeout(again);
  refusals = 0;
  notBefore = 0;
  remember.set('tags', {});
  copyCount.set(0);
  await work('answers', 'readwrite', (store) => store.clear());
  await work('recipes', 'readwrite', (store) => store.clear());
  if (window.caches) await caches.delete('dishstash-photos').catch(() => {});
}

const MINE = ['ticks', 'tags', 'list', 'at-home', 'week-ask', 'timers', 'log', 'whose'];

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
