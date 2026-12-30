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

const { sendTicks, tick, temporary, waiting, withTicks } = await import('../../app/web/kept.js');
const waits = () => JSON.parse(saved.get('ticks') ?? '[]');
const refuse = (status, wait) => Object.assign(new Error('no'), { status, wait });
const rice = { id: 1, uid: 'aaa', name: 'rice', checked: false };

// made without a connection: kept with what it was for
let answers = [refuse(0)];
const sent = [];
const api = { put: async (path, body) => { sent.push([path, body]); const next = answers.shift(); if (next) throw next; return { ok: true }; } };
await tick(api, 7, rice, true);
assert.deepEqual(waits(), [{ list: 7, item: 1, uid: 'aaa', was: 'rice', checked: true }]);
const seen = (item) => withTicks('/api/lists/7', { items: [item] }).items[0].checked;
assert.equal(seen(rice), true);
assert.equal(seen({ ...rice, uid: 'bbb', name: 'coffee' }), false, "not on the item that has rice's number now");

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
saved.set('ticks', JSON.stringify([{ list: 7, item: 1, uid: 'a', was: 'rice', checked: true }, { list: 7, item: 2, uid: 'b', was: 'tea', checked: true }]));
answers = [refuse(401)];
await sendTicks(api);
assert.equal(waits().length, 2);
answers = [refuse(404)];
await sendTicks(api);
assert.equal(waits().length, 0);

// from a version that only kept the number, and no copy says what it was: it isn't guessed
saved.set('ticks', JSON.stringify([{ list: 7, item: 1, checked: true }]));
sent.length = 0;
await sendTicks(api);
assert.deepEqual([sent.length, waits().length], [0, 0]);

// ticked again with a connection: the one that waited is older
saved.set('ticks', JSON.stringify([{ list: 7, item: 1, uid: 'aaa', was: 'rice', checked: true }]));
await tick(api, 7, rice, false);
assert.equal(waits().length, 0);
assert.deepEqual([400, 404, 409, 429, 500, 503].map(temporary), [false, false, false, true, true, true]);
console.log('Ticks reach the server once, and the right item.');
process.exit(0);
