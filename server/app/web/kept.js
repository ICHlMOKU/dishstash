// This browser's own copy of your recipes, folders, plan and grocery lists, for when there is no internet or the server
// is off. The server is always asked first. Ticks made meanwhile wait here and are sent when it's back. Signing out
// wipes all of it.
import { Refused, remember, shared } from './shared.js';
import { log } from './log.js';
import { dayKey, startOfWeek } from './logic/text.js';

export const offline = shared(false);
export const copyCount = shared(0);
/** What was ticked without a connection before an update, and couldn't be sent: those ticks don't say for sure which item they
 * were for. Shown on the lists until it's been read. */
export const unsure = shared(remember.get('ticks-unsure', []));
export const unsureRead = () => { remember.set('ticks-unsure', []); unsure.set([]); };

const KEEP = /^\/api\/(auth\/status|recipes|lists|lists\/\d+|folders|folders\/\d+|me\/food|plan\?start=[\d-]+&days=7)$/;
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

// Ticks that wait -------------------------------------------------------------------------------------------------------
//
// Each one is saved by itself, under a name that is never used again, and only ever added or removed: two tabs can't write over
// each other's, whatever they do at the same moment. The newest one for an item counts.
const WAITS = 'tick:';
const nameOf = (t) => `${WAITS}${t.item}:${t.seq}:${t.made ?? ''}`;
const order = (one, other) => one.seq - other.seq || (nameOf(one) < nameOf(other) ? -1 : nameOf(one) > nameOf(other) ? 1 : 0);
const unsaved = new Map(); // what the browser couldn't save, which only this page knows
const over = new Set(); // names of ticks that are done, also when the browser can't remove them
const tries = new Map(); // names of ticks that couldn't be sent: how often, and not before when they're tried again
/** Ticks are waiting that go when the page is closed. */
export const unkept = shared(false);

let device = '';
/** Which browser this is. When it couldn't be saved, what is still waiting tells. */
function thisDevice() {
  const known = remember.get('device', '') || device || [...remember.keys(WAITS).map((name) => remember.get(name, null)), ...inOneList()].find((t) => t?.device)?.device
    || [...crypto.getRandomValues(new Uint8Array(12))].map((byte) => byte.toString(16).padStart(2, '0')).join('');
  if (remember.get('device', '') !== known) remember.set('device', known);
  device = remember.get('device', known); // another tab can have been quicker
  return device;
}

let last = 0;
const isNumber = (n) => Number.isSafeInteger(n) && n > 0 && n < 2 ** 52;
/** Never goes below [seq] again, also after the page is closed. Whether the browser could save that. */
function countedTo(seq) {
  const saved = remember.get('tick-seq', 0);
  last = Math.max(last, seq, isNumber(saved) ? saved : 0);
  return saved === last || remember.set('tick-seq', last);
}

/** Which browser this is and a number that only goes up, for every tick: the server leaves an older one alone when it arrives after
 * a newer one, or twice. The time is part of the number, so it also goes up when the browser can't save it; and it's above all
 * that still wait, so also when the clock was put back. */
function numbered(t) {
  countedTo(Math.max(0, ...every().map((one) => one.seq)));
  countedTo(Math.max(last + 1, Date.now()));
  const next = { ...t, device: thisDevice(), seq: last };
  ofThisPage.add(nameOf(next));
  return next;
}
const ofThisPage = new Set(); // names of ticks made since the page was opened

/** The server has a newer one from this browser. Mostly that's so: another tab, or the same one again. But a number that is higher
 * than this browser ever counted, and than its clock, means that the count was lost: it couldn't be saved, and the clock was put
 * back. Then one that was made on this page is the newest after all, and this gives it again with a number above. Of an older
 * one nobody can say. */
function numberedAgain(t, told) {
  if (!told?.newer || !isNumber(told.seq)) return null;
  const saved = remember.get('tick-seq', 0);
  const here = ofThisPage.has(nameOf(t));
  const known = Math.max(last, isNumber(saved) ? saved : 0);
  // numbers are times: one that is still to come was given by a clock that was ahead of this one, not by another tab just now
  const lost = told.seq > Date.now() && (told.seq > known || (here && told.seq === t.seq && !tries.has(nameOf(t))));
  countedTo(told.seq);
  if (!lost || !waits(t)) return null;
  if (here) return numbered({ ...t, old: undefined });
  if (told.checked !== t.checked) lookAgain([t.was ?? 'something on a list']);
  return null;
}

/** Until 1.35 all of them were in one list. It is only read, and goes as a whole when all in it are done. One from before 1.35 has no
 * number. It always gets the same one here, from when it was made, however often the page is opened: so it can never pass for
 * newer than what was ticked since. The server is told that it's such an [old] one. */
const inOneList = () => { const list = remember.get('ticks', []); return Array.isArray(list) ? list : []; };
function withNumber(t) {
  if (isNumber(t.seq)) return t;
  const made = Number.parseInt(t.made, 10);
  return { ...t, device: thisDevice(), seq: isNumber(made) ? made : 1, old: true };
}

const every = () => [...unsaved.values(), ...remember.keys(WAITS).map((name) => remember.get(name, null)).filter((t) => t && isNumber(t.seq)), ...inOneList().map(withNumber)];

/** The newest one for each item, oldest first. */
function ticks() {
  const newest = new Map();
  for (const t of every()) if (!over.has(nameOf(t)) && !(newest.has(t.item) && order(newest.get(t.item), t) >= 0)) newest.set(t.item, t);
  return [...newest.values()].sort(order);
}

function told() {
  waiting.set(ticks().length);
  if (!unsaved.size) unkept.set(false);
}

function add(t) {
  if (!remember.set(nameOf(t), t)) unsaved.set(nameOf(t), t);
  drop((other) => other.item === t.item && order(other, t) < 0);
}

/** These are done, or something newer took their place. Never one that was made since. */
function drop(which) {
  for (const t of every().filter(which)) {
    over.add(nameOf(t));
    unsaved.delete(nameOf(t));
    tries.delete(nameOf(t));
  }
  clear();
}

/** Takes out of the browser what is done, and saves what couldn't be saved before. Nothing changes when it still can't. */
function clear() {
  // the count first: a tick only goes when the next one is sure to have a higher number
  countedTo(last);
  for (const name of remember.keys(WAITS)) if (over.has(name) && countedTo(remember.get(name, null)?.seq ?? 0)) remember.drop(name);
  const old = inOneList().map(withNumber);
  if (remember.get('ticks', null) !== null && old.every((t) => over.has(nameOf(t))) && countedTo(Math.max(0, ...old.map((t) => t.seq)))) remember.drop('ticks');
  for (const [name, t] of unsaved) if (remember.set(name, t)) unsaved.delete(name);
  told();
}

export const waiting = shared(ticks().length);
addEventListener('storage', (event) => { if (event.key === null || event.key.startsWith('tick')) told(); }); // another tab

const said = (t) => ({ checked: t.checked, uid: t.uid, device: t.device, seq: t.seq, ...(t.old ? { old: true } : {}) });
const PATIENCE = { wait: 20000 }; // a server that says nothing doesn't hold up the ticks after it: arriving late does no harm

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

/** Asks the server to tick it. Only its own "ok" says that it did: a hotel's sign-in or something else in between answers in its own
 * words, also with 200 and also as JSON, and then nothing was saved. That's no answer. */
async function ask(api, t, more) {
  const told = await api.put(`/api/lists/${t.list}/items/${t.item}`, { ...said(t), ...more }, PATIENCE);
  if (told?.ok !== true) throw new Refused('Something other than your server answered.', 0);
  return told;
}

const waits = (t) => ticks().some((other) => nameOf(other) === nameOf(t));
const settle = (t) => drop((other) => other.item === t.item && order(other, t) <= 0);
const now = new Set(); // names of ticks being sent right after they were made

/** A tick on a grocery list. It's kept until the server has it: also when the page is closed or the connection goes in the middle
 * of sending it. The last one for an item counts. */
export async function tick(api, list, item, checked) {
  // from a copy of before 1.33: which one it is now can't be said, so the person looks at the list as it is and ticks it there
  if (!item.uid) throw new Refused(offline.get() ? 'This list is from before an update. Tick this when you\'re back online.' : 'The list was brought up to date. Tick this again.', 409);
  let t = numbered({ list, item: item.id, uid: item.uid, was: item.name, checked, made: `${Date.now()}-${Math.random()}` });
  now.add(nameOf(t));
  add(t);
  try {
    await inTurn(t.item, async () => {
      if (!waits(t)) return; // ticked again before it was its turn
      if (early(notBefore)) { again(api); return; } // the server asked for a pause: it waits here with the others
      const before = pauses;
      try {
        const next = numberedAgain(t, await ask(api, t));
        if (next) {
          now.delete(nameOf(t));
          t = next;
          now.add(nameOf(t));
          add(t);
          await ask(api, t);
        }
        fine(before);
      } catch (problem) {
        if (problem.status === 401) return;
        if (problem.status === 0 || temporary(problem.status)) {
          failed(t, problem.status);
          if (everything(problem)) later(problem.wait);
          again(api);
          return;
        }
        settle(t); // the item is gone: the page says so
        throw problem;
      }
      settle(t);
    });
  } finally {
    unkept.set(unsaved.size > 0);
    now.delete(nameOf(t));
  }
}

let sending = false;
let refusals = 0;
let notBefore = 0;
let pauses = 0; // how often the server asked for one
let timer;
/** Whether it's too early. A time that is further off than any pause is from before the clock was put back. */
const early = (time) => time > Date.now() && time - Date.now() <= 3_600_000;
const pause = (times) => Math.min(15000 * 2 ** (times - 1), 300000);

/** The server says it has too much to do, so it isn't about the one tick. */
const everything = ({ status, wait }) => status === 429 || status === 503 || (status === 0 && wait > 0);

/** All of them wait, also what is ticked meanwhile. Never shorter than it was already. */
function later(wait = 0) {
  refusals += 1;
  pauses += 1;
  notBefore = Math.max(early(notBefore) ? notBefore : 0, Date.now() + Math.max(pause(refusals), wait));
}

/** One arrived that was sent when there had been [before] pauses. One that was on its way already when the server asked for a pause
 * doesn't end it. */
function fine(before) {
  if (pauses === before) refusals = 0;
}

/** This one couldn't be sent. It goes behind the others, so that what only goes wrong for one doesn't hold them all up, and waits
 * longer each time. When there was no answer it's mostly the connection: the first time it's tried again as soon as that's back. */
function failed(t, status) {
  const times = (tries.get(nameOf(t))?.times ?? 0) + 1;
  tries.set(nameOf(t), { times, from: status === 0 && times === 1 ? 0 : Date.now() + pause(Math.max(1, times - 1)) });
}

/** Tries again when it's time to. Without a connection it's the connection coming back that does. */
function again(api) {
  clearTimeout(timer);
  const left = ticks();
  if (!left.length) return;
  const first = early(notBefore) ? notBefore : Math.min(...left.map((t) => tries.get(nameOf(t))?.from ?? 0));
  timer = setTimeout(() => { if (!offline.get()) return sendTicks(api); }, Math.max(early(first) ? first - Date.now() : 0, 15000) + 50);
}

/** Sends what waits, oldest first and what didn't work before last. What can't be sent now stays, and is tried again: when the
 * connection is back or, when the server is there but in trouble, after a pause that gets longer. */
export async function sendTicks(api) {
  clear(); // perhaps the browser can by now
  if (sending || !ticks().length || early(notBefore)) return;
  sending = true;
  let sent = 0;
  let trouble = 0;
  try {
    await setAsideUnsure();
    // looked up anew each time: another tab can have sent it, and what is ticked meanwhile is newer
    for (let t = next(); t; t = next()) {
      const goOn = await inTurn(t.item, async () => {
        if (!waits(t)) return true;
        if (early(notBefore)) return false; // since this began
        const before = pauses;
        try {
          const told = await ask(api, t, { was: t.was });
          if (told?.unsure) lookAgain([t.was ?? 'something on a list']);
          const again = numberedAgain(t, told);
          if (again) { add(again); return true; } // its turn comes next
        } catch (problem) {
          if (problem.status === 401) return false; // the rest wait for next time
          if (problem.status === 0 || temporary(problem.status)) {
            failed(t, problem.status);
            trouble += 1;
            if (everything(problem) || (problem.status !== 0 && trouble >= 2)) later(problem.wait);
            else if (problem.status !== 0) return true;
            return false;
          }
          log.info("A tick wasn't used", { source: 'copy', details: `${t.was ?? ''}: ${problem.message}` }); // gone, or another by now
        }
        fine(before);
        trouble = 0; // it's about the ones that fail, not about all
        settle(t);
        sent += 1;
        return true;
      });
      if (!goOn) break;
    }
  } finally {
    sending = false;
    again(api);
  }
  if (sent) log.info(`Sent ${sent} waiting grocery tick${sent === 1 ? '' : 's'}`, { source: 'copy' });
}
const timesOf = (t) => tries.get(nameOf(t))?.times ?? 0;
const next = () => ticks().filter((t) => !now.has(nameOf(t)) && !early(tries.get(nameOf(t))?.from ?? 0)).sort((a, b) => timesOf(a) - timesOf(b) || order(a, b))[0];

function lookAgain(names) {
  unsure.set([...new Set([...unsure.get(), ...names])]);
  remember.set('ticks-unsure', unsure.get());
}

/** A tick that doesn't say which item it was for (from a version before 1.33, or made on a copy from then) isn't guessed: the item
 * with that number and even that name can be another one by now. The person is asked to look instead. */
async function setAsideUnsure() {
  const old = ticks().filter((t) => !t.uid && !now.has(nameOf(t)));
  if (!old.length) return;
  const names = [];
  for (const t of old) {
    const list = t.was === undefined && await work('answers', 'readonly', (store) => store.get(`/api/lists/${t.list}`));
    names.push(t.was ?? (list?.items?.find((one) => one.id === t.item)?.name || 'something on a list'));
  }
  const aside = new Set(old.map(nameOf));
  drop((t) => aside.has(nameOf(t)));
  lookAgain(names);
  log.info(`${old.length} tick${old.length === 1 ? '' : 's'} from before the update weren't sent`, { source: 'copy', details: names.join(', ') });
}

/** The copy of the account in this browser goes. */
export async function wipe() {
  drop(() => true);
  unsureRead();
  clearTimeout(timer);
  refusals = 0;
  notBefore = 0;
  remember.set('tags', {});
  copyCount.set(0);
  await work('answers', 'readwrite', (store) => store.clear());
  await work('recipes', 'readwrite', (store) => store.clear());
  if (window.caches) await caches.delete('dishstash-photos').catch(() => {});
}

const MINE = ['ticks', 'ticks-unsure', 'tick-seq', 'device', 'tags', 'list', 'at-home', 'week-ask', 'timers', 'log', 'whose', 'reading'];

/** Signing out, or someone else signing in: nothing of the account stays in this browser, and it gets no more messages
 * that were meant for them. */
export async function leave() {
  await wipe();
  log.clear();
  for (const key of MINE) remember.drop(key);
  device = '';
  try {
    const worker = await Promise.race([navigator.serviceWorker?.ready, new Promise((done) => { setTimeout(done, 1500); })]);
    await (await worker?.pushManager?.getSubscription())?.unsubscribe();
  } catch { /* it never had an address */ }
}
