// Grocery ticks made without a connection, in the browser: which item they are for, and that none is lost while the server is in
// trouble. The phone app's are in app/test/kept_test.dart. Run with: node server/tests/web/ticks.mjs
import assert from 'node:assert/strict';

const saved = new Map();
globalThis.localStorage = { get length() { return saved.size; }, key: (i) => [...saved.keys()][i] ?? null, getItem: (key) => saved.get(key) ?? null, setItem: (key, value) => saved.set(key, String(value)), removeItem: (key) => saved.delete(key) };
globalThis.addEventListener ??= () => {};
globalThis.document ??= { addEventListener() {}, documentElement: {}, hidden: false };
globalThis.matchMedia ??= () => ({ matches: false, addEventListener() {} });
globalThis.location ??= { pathname: '/', search: '', host: 'test', hostname: 'test', protocol: 'http:' };
globalThis.window ??= globalThis;
globalThis.history ??= {};
globalThis.screen ??= { width: 1, height: 1 };
let now = 1_000_000;
Date.now = () => now;
const timers = [];
globalThis.setTimeout = (run, wait) => { timers.push({ run, at: now + wait }); return timers.length; };
globalThis.clearTimeout = (id) => { if (timers[id - 1]) timers[id - 1].run = null; };
const later = async (ms) => { now += ms; for (const timer of [...timers]) if (timer.run && timer.at <= now) { const { run } = timer; timer.run = null; await run(); } };

Object.defineProperty(globalThis, 'navigator', { value: { userAgent: 'test', language: 'en', onLine: true }, configurable: true }); // as on http, without locks between tabs

const { leave, offline, sendTicks, tick, temporary, unkept, unsure, unsureRead, waiting, withTicks } = await import('../../app/web/kept.js');
const mine = () => [...saved.keys()].filter((key) => key.startsWith('tick:'));
const waits = () => [...JSON.parse(saved.get('ticks') ?? '[]'), ...mine().sort().map((key) => JSON.parse(saved.get(key))).sort((a, b) => a.seq - b.seq)]; // in the browser
const refuse = (status, wait) => Object.assign(new Error('no'), { status, wait });
const rice = { id: 1, uid: 'aaa', name: 'rice', checked: false };
const tea = { id: 2, uid: 'bbb', name: 'tea', checked: false };
const put = (...ticks) => saved.set('ticks', JSON.stringify(ticks));
let made = 0;
/** As 1.34 kept them: all in one list, and without a number. */
const waitingTick = (item, checked = true) => ({ list: 7, item: item.id, uid: item.uid, was: item.name, checked, made: `${now - 1000 + (made += 1)}-0.5` });
const quiet = () => new Promise((done) => setImmediate(done));

// made without a connection: kept with what it was for
let answers = [refuse(0)];
const sent = [];
const api = { put: async (path, body) => { sent.push([path, body]); const next = answers.shift(); if (next) throw next; return { ok: true }; } };
await tick(api, 7, rice, true);
assert.deepEqual(waits().map(({ made, device, seq, ...t }) => t), [{ list: 7, item: 1, uid: 'aaa', was: 'rice', checked: true }]);
const [{ device, seq }] = waits(); // which browser, and the number of the tick
assert.ok(device.length === 24 && seq >= now);
const seen = (item) => withTicks('/api/lists/7', { items: [item] }).items[0].checked;
assert.equal(seen(rice), true);
assert.equal(seen({ ...rice, uid: 'bbb', name: 'coffee' }), false, "not on the item that has rice's number now");
assert.equal(seen({ ...rice, uid: 'bbb' }), false, 'also when it is called the same');

// an error of the server, then too much to do, then it works: one tick, kept until then
answers = [refuse(500), refuse(429, 60000)];
sent.length = 0;
await sendTicks(api);
assert.equal(waiting.get(), 1);
await sendTicks(api);
assert.equal(sent.length, 1, 'not again at once');
await later(16000);
assert.equal(sent.length, 2);
await later(31000);
assert.equal(sent.length, 2, 'the server said a minute');
await later(30000);
assert.equal(sent.length, 3);
assert.deepEqual(sent[2], ['/api/lists/7/items/1', { checked: true, uid: 'aaa', was: 'rice', device, seq }]);
assert.deepEqual(sent[0], sent[2], 'the same number each time');
assert.equal(waiting.get(), 0);

// one that is gone doesn't hold up the others, signed out keeps them all
put(waitingTick(rice), waitingTick(tea));
answers = [refuse(401)];
await sendTicks(api);
assert.equal(waits().length, 2);
answers = [refuse(404)];
await sendTicks(api);
assert.equal(waits().length, 0);

// from a version that didn't keep which item it was: never guessed, the person is told
put({ list: 7, item: 9, checked: true }, { list: 7, item: 2, was: 'tea', checked: true }, waitingTick(rice));
sent.length = 0;
await sendTicks(api);
assert.deepEqual([sent.length, waits().length, unsure.get()], [1, 0, ['tea', 'something on a list']]);
assert.deepEqual(JSON.parse(saved.get('ticks-unsure')), unsure.get(), 'also after the page is closed');
unsureRead();
assert.deepEqual([unsure.get(), saved.get('ticks-unsure')], [[], '[]']);

// a server that takes its time: what it has in the end is what was picked last, whatever was on its way
const slow = () => {
  const open = [];
  const has = new Map();
  return { open, has, put: (path, { checked }) => new Promise((done, failed) => {
    const id = Number(path.split('/').at(-1));
    open.push({ id, checked, answer: () => { has.set(id, checked); done({ ok: true }); }, fail: (status) => failed(refuse(status)) });
  }) };
};
let server = slow();
put(waitingTick(tea), waitingTick(rice));
let replay = sendTicks(server);
await quiet();
assert.deepEqual(server.open.map((one) => one.id), [2]);
const unticked = tick(server, 7, rice, false); // while tea is still on its way
await quiet();
server.open[1].answer();
await unticked;
server.open[0].answer();
await replay;
assert.deepEqual([[...server.has].sort(), server.open.length, waits().length], [[[1, false], [2, true]], 2, 0]);

// the same item, ticked again while it is on its way itself
server = slow();
put(waitingTick(rice));
replay = sendTicks(server);
await quiet();
const more = [tick(server, 7, rice, false), tick(server, 7, rice, true), tick(server, 7, rice, false)];
await quiet();
assert.equal(server.open.length, 1, 'one after the other');
server.open[0].answer();
await quiet(); await quiet();
server.open[1].answer();
await Promise.all([replay, ...more]);
assert.deepEqual([server.open.map((one) => one.checked), server.has.get(1), waits().length], [[true, false], false, 0], 'and what was picked over in between is skipped');

// the page is closed, or the connection goes, in the middle of it: it isn't lost, and the last one counts
server = slow();
const first = tick(server, 7, rice, true);
await quiet();
const last = tick(server, 7, rice, false);
await quiet();
assert.deepEqual(waits().map((t) => t.checked), [false]);
server.open[0].fail(0);
await quiet(); await quiet();
server.open[1].fail(500);
await Promise.all([first, last]);
assert.deepEqual(waits().map((t) => t.checked), [false]);
const retried = later(400000);
await quiet(); await quiet();
server.open[2].answer();
await retried;
assert.deepEqual([server.open.map((one) => one.checked), server.has.get(1), waits().length], [[true, false, false], false, 0]);

// an item that is gone: said at once, and nothing waits
answers = [refuse(404)];
await assert.rejects(tick(api, 7, rice, true));
assert.equal(waits().length, 0);

// an item of a copy from before 1.33 doesn't say which one it is for good: neither sent nor kept
sent.length = 0;
await assert.rejects(tick(api, 7, { id: 1, name: 'rice', checked: false }, true), /Tick this again/);
assert.deepEqual([sent.length, waits().length], [0, 0]);

// a higher number for each newer one, also when the clock is put back
now -= 86_400_000;
await tick(api, 7, rice, true);
await tick(api, 7, rice, false);
const numbers = sent.map(([, body]) => body.seq);
assert.ok(numbers[0] > seq && numbers[1] > numbers[0]);
now += 86_400_000;

// one that gave no answer and arrives after a newer one: the server knows which is newer
{
  const applied = [];
  let latest = 0;
  const arrives = (body) => { if (body.seq > latest) { latest = body.seq; applied.push(body.checked); } };
  let slowOne;
  const net = { put: async (path, body) => { if (!slowOne) { slowOne = body; throw refuse(0); } arrives(body); return { ok: true }; } };
  await tick(net, 7, rice, true);
  await tick(net, 7, rice, false);
  arrives(slowOne);
  assert.deepEqual([applied, waits().length], [[false], 0]);
}

// a browser that can't save ------------------------------------------------------------------------------------------------
const { setItem, removeItem } = localStorage;
const full = (key) => { if (/^tick(s$|:)/.test(key)) throw new Error('storage full'); };
const broken = () => { localStorage.setItem = (key, value) => { full(key); setItem(key, value); }; localStorage.removeItem = (key) => { full(key); removeItem(key); }; };
const repaired = () => Object.assign(localStorage, { setItem, removeItem });
const state = () => [waits().length, waiting.get(), unkept.get()];

// with a connection it's sent, once, and that's it
sent.length = 0;
broken();
await tick(api, 7, rice, true);
assert.deepEqual([sent.map(([, body]) => body.checked), state()], [[true], [0, 0, false]]);

// without one this page knows it, says that it has to stay open, and sends the last one when it can
answers = [refuse(0), refuse(0)];
await tick(api, 7, rice, true);
assert.deepEqual([state(), seen(rice)], [[0, 1, true], true]);
await tick(api, 7, rice, false);
assert.deepEqual([state(), seen({ ...rice, checked: true })], [[0, 1, true], false]);
sent.length = 0;
await sendTicks(api);
await sendTicks(api);
assert.deepEqual([sent.map(([, body]) => body.checked), state()], [[false], [0, 0, false]]);

// one that is saved, was sent and can't be taken away isn't sent again and again, nor shown
repaired();
answers = [refuse(0)];
await tick(api, 7, rice, true);
assert.deepEqual(state(), [1, 1, false]);
broken();
sent.length = 0;
for (let i = 0; i < 3; i += 1) await sendTicks(api);
await later(400000);
assert.deepEqual([sent.length, state(), seen(rice)], [1, [1, 0, false], false]);
// a newer one goes before what is still saved
answers = [refuse(0)];
await tick(api, 7, rice, false);
assert.deepEqual([state(), seen({ ...rice, checked: true })], [[1, 1, true], false]);
await tick(api, 7, tea, true);
assert.deepEqual([sent.length, state()], [3, [1, 1, true]]);
// it can save again: what waits is saved, and what is over goes
repaired();
answers = [refuse(0)];
await sendTicks(api);
assert.deepEqual([waits().map((t) => t.checked), state()], [[false], [1, 1, false]]);
await later(16000);
assert.deepEqual(state(), [0, 0, false]);

// the page opened again, and two tabs ------------------------------------------------------------------------------------------
let pages = 0;
/** What another tab, or the page after a reload, has: all of it new, over the same storage. */
const page = () => import(`../../app/web/kept.js?${(pages += 1)}`);
/** The server's rule (routes/groceries.py), for one person. */
const shop = () => {
  const has = new Map();
  const latest = new Map();
  const arrived = [];
  return { has, arrived, put: async (path, body) => {
    const item = Number(path.split('/').at(-1));
    const by = latest.get(item) ?? latest.set(item, new Map()).get(item);
    arrived.push([item, body.checked]);
    if (body.old && [...by].some(([other, number]) => other !== body.device && number >= body.seq)) return { ok: true, newer: true };
    if (body.seq <= (by.get(body.device) ?? 0)) return { ok: true, newer: true };
    by.set(body.device, body.seq);
    has.set(item, body.checked);
    return { ok: true };
  } };
};
const nowhere = { put: async () => { throw refuse(0); } };
const nothing = () => { throw new Error('no room'); };

// a tick of 1.34 is sent once after the update
saved.clear();
put(waitingTick(rice), waitingTick(tea));
let store = shop();
await (await page()).sendTicks(store);
await (await page()).sendTicks(store);
assert.deepEqual([store.arrived, waits(), saved.has('ticks')], [[[1, true], [2, true]], [], false]);

// a browser that can't take it away, and the page opened again after every step: it never passes for the newest. Also when the
// browser can't save anything at all, and for one of 1.33, that doesn't say when it was made
for (const cant of [full, nothing]) {
  for (const from of [waitingTick(rice), { ...waitingTick(rice), made: undefined }]) {
    saved.clear();
    put(from);
    store = shop();
    Object.assign(localStorage, { setItem: (key, value) => { cant(key); setItem(key, value); }, removeItem: (key) => { cant(key); removeItem(key); } });
    await (await page()).sendTicks(store);
    assert.equal(store.has.get(1), true);
    await (await page()).tick(store, 7, rice, false);
    await (await page()).sendTicks(store);
    assert.equal(store.has.get(1), false);
    repaired();
    for (let i = 0; i < 2; i += 1) await (await page()).sendTicks(store);
    assert.deepEqual([store.has.get(1), waits()], [false, []]);
  }
}
// the same for one that has a number, of which the server never heard
saved.clear();
await (await page()).tick(nowhere, 7, rice, true);
store = shop();
saved.delete('device');
Object.assign(localStorage, { setItem: nothing, removeItem: nothing });
await (await page()).tick(store, 7, rice, false);
repaired();
await (await page()).sendTicks(store);
assert.deepEqual([store.has.get(1), waits()], [false, []]);

/** [one] in a tab, while another tab does [other] at every possible moment: before the first time the one reads or writes what
 * the browser keeps, before the second, and so on. */
async function atEveryMoment(before, one, other, after) {
  let moments = 0;
  for (let at = 1; ; at += 1) {
    saved.clear();
    await before();
    const [a, b] = [await page(), await page()];
    const real = { getItem: localStorage.getItem, setItem, removeItem };
    let count = 0;
    let meanwhile;
    for (const [name, call] of Object.entries(real)) localStorage[name] = (...what) => {
      count += 1;
      if (count === at) { Object.assign(localStorage, real); meanwhile = other(b); }
      return call(...what);
    };
    await one(a);
    Object.assign(localStorage, real);
    if (!meanwhile) break;
    await meanwhile;
    moments += 1;
    await after(at);
  }
  assert.ok(moments > 5);
}
const names = () => waits().map((t) => `${t.was} ${t.checked}`).sort();

await atEveryMoment(() => {}, (a) => a.tick(nowhere, 7, rice, true), (b) => b.tick(nowhere, 7, tea, true), async (at) => {
  assert.deepEqual(names(), ['rice true', 'tea true'], `two different ones, at ${at}`);
  store = shop();
  await (await page()).sendTicks(store);
  assert.deepEqual([[...store.has].sort(), waits()], [[[1, true], [2, true]], []]);
});
await atEveryMoment(() => {}, (a) => a.tick(nowhere, 7, rice, true), (b) => b.tick(nowhere, 7, rice, false), async (at) => {
  const best = waits().at(-1); // the highest number, whichever tab that was
  store = shop();
  await (await page()).sendTicks(store);
  assert.deepEqual([store.arrived, waits()], [[[1, best.checked]], []], `the same one, at ${at}`);
});
for (const from134 of [false, true]) {
  const before = async () => (from134 ? put(waitingTick(rice), waitingTick(tea)) : (await page()).tick(nowhere, 7, rice, true));
  await atEveryMoment(before, (a) => { store = shop(); return a.sendTicks(store); }, (b) => b.tick(nowhere, 7, rice, false), async (at) => {
    if (store.has.get(1) !== false) assert.ok(names().includes('rice false'), `a new one while an old one is done, at ${at}`);
    await (await page()).sendTicks(store);
    assert.deepEqual([store.has.get(1), store.has.get(2), waits()], [false, from134 ? true : undefined, []]);
  });
}
// two tabs that both send what waits: it counts once
await atEveryMoment(() => put(waitingTick(rice), waitingTick(tea)), (a) => { store = shop(); return a.sendTicks(store); }, (b) => b.sendTicks(store), async () => {
  assert.deepEqual([[...store.has].sort(), waits()], [[[1, true], [2, true]], []]);
});

// one made by a clock that was ahead, and put right since: the next one is still above it, also after the page was opened again
// and when the browser can't save
for (const [cant, restart, sentFirst] of [[null, false, true], [null, true, true], [null, true, false], [full, false, true], [full, true, true], [full, true, false]]) {
  saved.clear();
  put({ ...waitingTick(rice), made: `${now + 60000}-0.5` });
  store = shop();
  if (cant) Object.assign(localStorage, { setItem: (key, value) => { cant(key); setItem(key, value); }, removeItem: (key) => { cant(key); removeItem(key); } });
  let one = await page();
  if (sentFirst) await one.sendTicks(store);
  if (restart) one = await page();
  await one.tick(store, 7, rice, false);
  assert.deepEqual([store.has.get(1), one.waiting.get()], [false, 0]);
  repaired();
  await (await page()).sendTicks(store);
  assert.deepEqual([store.has.get(1), waits()], [false, []]);
}

// one that never gets an answer doesn't hold up the others, and isn't asked for again and again
for (const status of [0, 500]) {
  saved.clear();
  const one = await page();
  await one.tick(nowhere, 7, rice, true);
  await one.tick(nowhere, 7, tea, true);
  store = shop();
  let stuck = 0;
  const net = { put: (path, body) => { if (path.endsWith('/1') && stuck >= 0) { stuck += 1; throw refuse(status); } return store.put(path, body); } };
  for (let i = 0; i < 10; i += 1) await one.sendTicks(net); // as when something else is answered ten times
  assert.deepEqual([store.arrived, waits().map((t) => t.was)], [[[2, true]], ['rice']]);
  assert.ok(stuck <= 2, `${stuck} times in one moment`);
  await later(3_600_000);
  assert.ok(stuck <= 4);
  await one.tick(net, 7, rice, false).catch(() => {});
  stuck = -1;
  await later(300_100);
  await later(300_100);
  assert.deepEqual([store.has.get(1), store.arrived.length, waits()], [false, 2, []], 'the newer one took its place');
}
// when it's everything, it stops at the second
{
  saved.clear();
  const one = await page();
  const many = [3, 4, 5, 6, 7, 8].map((id) => ({ id, uid: `u${id}`, name: `thing ${id}` }));
  for (const item of many) await one.tick(nowhere, 7, item, true);
  let asked = 0;
  const down = { put: async () => { asked += 1; throw refuse(500); } };
  for (let i = 0; i < 10; i += 1) await one.sendTicks(down);
  assert.equal(asked, 2);
  await one.leave();
}

// errors with one that arrives in between are about those two, not about the server
{
  saved.clear();
  const one = await page();
  const four = [1, 2, 3, 4].map((id) => ({ id, uid: `u${id}`, name: `thing ${id}` }));
  for (const item of four) await one.tick(nowhere, 7, item, true);
  const attempted = [];
  await one.sendTicks({ put: async (path) => { const n = Number(path.split('/').at(-1)); attempted.push(n); if (n % 2) throw refuse(500); return { ok: true }; } });
  assert.deepEqual([attempted, waits().map((t) => t.item)], [[1, 2, 3, 4], [1, 3]]);
  await one.leave();
}

// only the server's own "ok" counts, on each of the ways one is sent
for (const answer of [{ login_required: true }, null, { ok: false }, undefined, 'ok', { newer: true, seq: 1, checked: true }]) {
  saved.clear();
  const one = await page();
  const seqs = [];
  let says = answer;
  const net = { put: async (path, body) => { seqs.push(body.seq); return says; } };
  await one.tick(net, 7, rice, true);
  assert.equal(one.waiting.get(), 1, `ticked: ${JSON.stringify(answer)}`);
  await later(16_000);
  assert.deepEqual([one.waiting.get(), seqs.length], [1, 2], 'and sent again');
  for (let i = 0; i < 5; i += 1) await one.sendTicks(net);
  assert.equal(seqs.length, 2, 'not at once');
  says = { ok: true };
  await later(61_000);
  assert.deepEqual([one.waiting.get(), new Set(seqs).size, seqs.length], [0, 1, 3]);
}
{ // the second try, with a new number, too
  saved.clear();
  const one = await page();
  let asked = 0;
  await one.tick({ put: async () => { asked += 1; return asked === 1 ? { ok: true, newer: true, seq: now + 9e9, checked: false } : { login_required: true }; } }, 7, rice, true);
  assert.deepEqual([asked, one.waiting.get()], [2, 1]);
  await one.leave();
}

// a pause the server asked for holds for what is ticked meanwhile too, and one that was on its way already doesn't end it
for (const status of [429, 503]) {
  saved.clear();
  const one = await page();
  const asked = [];
  let slow;
  let busy = true;
  const net = { put: (path) => { asked.push(path.at(-1)); if (path.endsWith('/9')) return new Promise((done) => { slow = done; }); if (busy) throw refuse(status, 60_000); return { ok: true }; } };
  const early = one.tick(net, 7, { id: 9, uid: 'zzz', name: 'salt' }, true);
  await quiet();
  await one.tick(net, 7, rice, true);
  slow({ ok: true });
  await early;
  await one.tick(net, 7, tea, true);
  await one.tick(net, 7, tea, false);
  await one.tick(net, 7, tea, true);
  await later(59_000);
  await one.sendTicks(net);
  assert.deepEqual([asked, one.waiting.get()], [['9', '1'], 2], `${status}`);
  busy = false;
  await later(2_000);
  assert.deepEqual([asked, one.waiting.get()], [['9', '1', '2', '1'], 0]);
}
{ // as the page asks: something in front of a server that's off says how long, and the server being back doesn't make it shorter
  const net = await import('../../app/web/store.js');
  net.session.set({ user: { id: 1 } });
  for (const [status, type] of [[429, 'application/json'], [503, 'application/json'], [503, 'text/html']]) {
    saved.clear();
    await later(4_000_000);
    const calls = [];
    globalThis.fetch = async (url) => { calls.push(url); return new Response(type.includes('json') ? '{"detail":"busy"}' : '<p>busy', { status, headers: { 'Content-Type': type, 'Retry-After': '60' } }); };
    await tick(net.api, 7, rice, true);
    await tick(net.api, 7, tea, true);
    await sendTicks(net.api);
    assert.deepEqual([calls.filter((url) => url.includes('items')).length, waiting.get()], [1, 2], `${status} ${type}`);
    globalThis.fetch = async (url) => { calls.push(url); return new Response('{"ok":true}', { headers: { 'Content-Type': 'application/json' } }); };
    offline.set(false);
    await later(61_000);
    await sendTicks(net.api);
    assert.equal(waiting.get(), 0);
  }
}

// 1.34's tick on this browser and another one on the phone: nobody can say which was later, so the person looks
saved.clear();
put(waitingTick(rice), waitingTick(tea));
{
  const one = await page();
  await one.sendTicks({ put: async (path) => (path.endsWith('/1') ? { ok: true, unsure: true } : { ok: true }) });
  assert.deepEqual([one.unsure.get(), waits()], [['rice'], []]);
}

// signing out: another browser from then on, as far as the server can tell
saved.clear();
await tick(nowhere, 7, tea, true);
await leave();
assert.deepEqual([...saved.keys()].filter((key) => /tick|device/.test(key)), []);
await tick(api, 7, rice, true);
assert.ok(sent.at(-1)[1].device.length === 24 && sent.at(-1)[1].device !== device);
assert.deepEqual([400, 404, 409, 429, 500, 503].map(temporary), [false, false, false, true, true, true]);
console.log('Ticks reach the server once, and the right item.');
process.exit(0);
