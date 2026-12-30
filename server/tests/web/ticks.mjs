// Grocery ticks made without a connection, in the browser: which item they are for, and that none is lost while the server is in
// trouble. The phone app's are in app/test/kept_test.dart. Run with: node server/tests/web/ticks.mjs
import assert from 'node:assert/strict';

const saved = new Map();
globalThis.localStorage = { getItem: (key) => saved.get(key) ?? null, setItem: (key, value) => saved.set(key, String(value)), removeItem: (key) => saved.delete(key) };
globalThis.addEventListener ??= () => {};
globalThis.document ??= { addEventListener() {}, documentElement: {}, hidden: false };
globalThis.matchMedia ??= () => ({ matches: false, addEventListener() {} });
globalThis.location ??= { pathname: '/', search: '', host: 'test', hostname: 'test', protocol: 'http:' };
globalThis.window ??= globalThis;
globalThis.screen ??= { width: 1, height: 1 };
let now = 1_000_000;
Date.now = () => now;
const timers = [];
globalThis.setTimeout = (run, wait) => { timers.push({ run, at: now + wait }); return timers.length; };
globalThis.clearTimeout = (id) => { if (timers[id - 1]) timers[id - 1].run = null; };
const later = async (ms) => { now += ms; for (const timer of [...timers]) if (timer.run && timer.at <= now) { const { run } = timer; timer.run = null; await run(); } };

Object.defineProperty(globalThis, 'navigator', { value: { userAgent: 'test', language: 'en', onLine: true }, configurable: true }); // as on http, without locks between tabs

const { sendTicks, tick, temporary, unsure, unsureRead, waiting, withTicks } = await import('../../app/web/kept.js');
const waits = () => JSON.parse(saved.get('ticks') ?? '[]');
const refuse = (status, wait) => Object.assign(new Error('no'), { status, wait });
const rice = { id: 1, uid: 'aaa', name: 'rice', checked: false };
const tea = { id: 2, uid: 'bbb', name: 'tea', checked: false };
const put = (...ticks) => saved.set('ticks', JSON.stringify(ticks));
const waitingTick = (item, checked = true) => ({ list: 7, item: item.id, uid: item.uid, was: item.name, checked });
const quiet = () => new Promise((done) => setImmediate(done));

// made without a connection: kept with what it was for
let answers = [refuse(0)];
const sent = [];
const api = { put: async (path, body) => { sent.push([path, body]); const next = answers.shift(); if (next) throw next; return { ok: true }; } };
await tick(api, 7, rice, true);
assert.deepEqual(waits().map(({ made, ...t }) => t), [waitingTick(rice)]);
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
assert.deepEqual(sent[2], ['/api/lists/7/items/1', { checked: true, uid: 'aaa', was: 'rice' }]);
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
put({ list: 7, item: 1, checked: true }, { list: 7, item: 2, was: 'tea', checked: true }, waitingTick(rice));
sent.length = 0;
await sendTicks(api);
assert.deepEqual([sent.length, waits().length, unsure.get()], [1, 0, ['something on a list', 'tea']]);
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
assert.deepEqual([400, 404, 409, 429, 500, 503].map(temporary), [false, false, false, true, true, true]);
console.log('Ticks reach the server once, and the right item.');
process.exit(0);
