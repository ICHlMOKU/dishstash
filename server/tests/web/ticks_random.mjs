// Shopping for thousands of days in which everything goes wrong at random: no answer, an answer that gets lost, a tick that arrives
// much later, a server in trouble, a browser that can't save, two tabs, pages closed and opened again, a clock that is put back.
// In the end, with all well again, the server has what was picked last for every item, nothing waits, and it wasn't asked
// again and again. Run with: node server/tests/web/ticks_random.mjs [how many] [the first one]
import assert from 'node:assert/strict';

const saved = new Map();
let room = 'ok'; // or 'full' (nothing can be added), or 'nothing' (nor taken away)
const cant = () => { throw new Error('no room'); };
globalThis.localStorage = { get length() { return saved.size; }, key: (i) => [...saved.keys()][i] ?? null, getItem: (key) => saved.get(key) ?? null,
  setItem: (key, value) => (room === 'ok' ? saved.set(key, String(value)) : cant()), removeItem: (key) => (room === 'nothing' ? cant() : saved.delete(key)) };
globalThis.addEventListener ??= () => {};
globalThis.document ??= { addEventListener() {}, documentElement: {}, hidden: false };
globalThis.matchMedia ??= () => ({ matches: false, addEventListener() {} });
globalThis.location ??= { pathname: '/', search: '', host: 'test', hostname: 'test', protocol: 'http:' };
globalThis.window ??= globalThis;
globalThis.screen ??= { width: 1, height: 1 };
Object.defineProperty(globalThis, 'navigator', { value: { userAgent: 'test', language: 'en', onLine: true }, configurable: true });
let now = 0;
Date.now = () => now;
let timers = [];
// a page's timers go with it: which one it was says the address of the module that asks
globalThis.setTimeout = (run, wait) => { const timer = { run, at: now + wait, page: Number(/kept\.js\?\d+-(\d+)/.exec(new Error().stack)?.[1]) }; timers.push(timer); return timer; };
globalThis.clearTimeout = (timer) => { timers = timers.filter((other) => other !== timer); };
console.log = () => {};
const say = (text) => process.stdout.write(`${text}\n`);

function dice(seed) { // mulberry32
  let a = seed * 0x9e3779b1;
  return () => { a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const refuse = (status, wait) => Object.assign(new Error('no'), { status, wait });

async function day(seed) {
  const roll = dice(seed);
  const chance = (p) => roll() < p;
  const one = (list) => list[Math.floor(roll() * list.length)];
  const story = [];
  // A browser that can't save forgets how far it counted, and when its clock is put back too nobody can tell what was later. Then
  // the last pick mostly counts, but only that nothing waits or goes on for ever is certain. That's one day in four.
  const both = seed % 4 === 0;
  const clocks = both || seed % 4 === 1;
  const fills = both || !clocks;
  saved.clear();
  timers = [];
  room = 'ok';
  now = 1_700_000_000_000;
  const items = [1, 2, 3].map((id) => ({ id, uid: `uid${id}`, name: `thing ${id}` }));
  // the server's rule, as in routes/groceries.py
  const has = new Map(items.map((item) => [item.id, false]));
  const latest = new Map();
  let asked = 0;
  function arrive(id, body) {
    const key = (device) => `${id} ${device}`;
    if (body.old) {
      const others = [...latest].filter(([name]) => name.startsWith(`${id} `) && name !== key(body.device)).map(([, seq]) => seq);
      if (others.includes(body.seq)) return { ok: true, newer: true };
      if (others.length && has.get(id) !== body.checked) return { ok: true, unsure: true };
    }
    if (body.seq <= (latest.get(key(body.device)) ?? 0)) return { ok: true, newer: true, seq: latest.get(key(body.device)), checked: has.get(id) };
    latest.set(key(body.device), body.seq);
    has.set(id, body.checked);
    return { ok: true };
  }
  const underWay = [];
  let well = false;
  let bad = 0.5;
  const never = new Promise(() => {}); // for a page that is closed nothing goes on
  const apiOf = (page) => ({ put: async (path, sent) => {
    if (!pages.includes(page)) return never;
    try { return await answer(path, sent); } catch (problem) { if (pages.includes(page)) throw problem; } finally { if (!pages.includes(page)) await never; }
    return never;
  } });
  const answer = async (path, sent) => {
    asked += 1;
    const id = Number(path.split('/').at(-1));
    const body = JSON.parse(JSON.stringify(sent));
    await null;
    if (well || !chance(bad)) { const told = arrive(id, body); story.push(`  ${id} ${body.checked} #${body.seq}: ${JSON.stringify(told)}`); return told; }
    const how = one(['lost', 'lost', 'answer lost', 'late', 'late', 'trouble', 'busy']);
    story.push(`  ${id} ${body.checked} #${body.seq}: ${how}`);
    if (how === 'answer lost') arrive(id, body);
    if (how === 'late') underWay.push(() => { story.push(`  ${id} ${body.checked} #${body.seq} arrives`); arrive(id, body); });
    throw how === 'trouble' ? refuse(500) : how === 'busy' ? refuse(429, 20000) : refuse(0);
  };
  let pages = [];
  let number = 0;
  const open = async () => { const page = { is: await import(`../../app/web/kept.js?${seed}-${(number += 1)}`), number }; pages.push(page); return page; };
  const at = (page, run) => run(page.is, page.api ??= apiOf(page));
  const close = (page) => { pages = pages.filter((other) => other !== page); timers = timers.filter((timer) => timer.page !== page.number); };
  const later = async (ms) => {
    now += ms;
    for (const timer of [...timers]) if (timer.at <= now && timers.includes(timer) && pages.some((page) => page.number === timer.page)) { timers = timers.filter((other) => other !== timer); await timer.run(); }
  };
  const wanted = new Map(); // what was picked last, and on which page
  if (chance(0.3)) { // from 1.34, which gave them no number; its clock can have been ahead
    const ahead = clocks ? one([0, 60_000, 3_600_000]) : 0;
    const list = items.filter(() => chance(0.6)).map((item) => ({ list: 7, item: item.id, uid: item.uid, was: item.name, checked: true, made: `${now - 5000 + ahead}-0.${item.id}` }));
    saved.set('ticks', JSON.stringify(list));
    for (const t of list) wanted.set(t.item, { checked: true, old: true });
    story.push(`1.34 left ${list.map((t) => t.item)}, clock ahead ${ahead}`);
  }
  await open();
  if (process.env.SHOW) say(`day ${seed}`);
  for (let step = 0; step < 30; step += 1) {
    now += 1 + Math.floor(roll() * 3000);
    const page = one(pages);
    const what = roll();
    if (what < 0.45) {
      const item = one(items);
      const checked = chance(0.5);
      story.push(`page ${page.number} picks ${item.id} ${checked} (${room})`);
      const pick = { checked, page };
      wanted.set(item.id, pick);
      const going = at(page, (is, api) => is.tick(api, 7, item, checked)).catch(() => {});
      if (chance(0.7)) await going; // or something else happens meanwhile
      pick.unsaved = room !== 'ok';
    } else if (what < 0.6) {
      await at(page, (is, api) => is.sendTicks(api));
    } else if (what < 0.7) {
      await later(one([1000, 16_000, 120_000, 600_000]));
    } else if (what < 0.78 && underWay.length) {
      underWay.splice(Math.floor(roll() * underWay.length), 1)[0]();
    } else if (what < 0.86) {
      story.push(`page ${page.number} closed`);
      close(page);
      for (const pick of wanted.values()) if (pick.page === page && pick.unsaved) pick.gone = true; // it said to keep the page open
      if (!pages.length) await open();
    } else if (what < 0.9 && pages.length < 2 && saved.has('device')) { // two tabs of a browser that saves nothing at all don't know of each other
      await open();
    } else if (what < 0.95 && fills) {
      const next = !saved.has('device') ? 'ok' : // one that never could save anything has another name for each page, so late ones can't be told apart
        one(['ok', 'ok', 'full', 'nothing']);
      story.push(`storage ${next}`);
      room = next;
      if (room === 'ok') for (const each of pages) { await at(each, (is, api) => is.sendTicks(api)); }
      if (room === 'ok') for (const pick of wanted.values()) if (!pick.gone) pick.unsaved = false;
    } else if (clocks) {
      story.push('clock put back');
      now -= one([60_000, 86_400_000]);
    }
    bad = chance(0.1) ? one([0, 0.5, 1]) : bad;
  }
  // all is well again
  well = true;
  if (room !== 'ok') { room = 'ok'; for (const each of pages) await at(each, (is, api) => is.sendTicks(api)); }
  for (let i = 0; i < 6; i += 1) { for (const page of pages) await at(page, (is, api) => is.sendTicks(api)); await later(400_000); }
  for (const page of [...pages]) close(page);
  const last = await open();
  for (let i = 0; i < 3; i += 1) { await at(last, (is, api) => is.sendTicks(api)); await later(400_000); }
  while (underWay.length) underWay.splice(Math.floor(roll() * underWay.length), 1)[0]();
  const look = new Set(JSON.parse(saved.get('ticks-unsure') ?? '[]'));
  const wrong = both ? [] : [...wanted].filter(([id, pick]) => !pick.gone && has.get(id) !== pick.checked && !(look.has(`thing ${id}`)));
  const left = [...saved.keys()].filter((key) => key.startsWith('tick:') || key === 'ticks');
  for (let i = 0; i < 5; i += 1) await new Promise((done) => { setImmediate(done); });
  if (wrong.length || left.length || last.is.waiting.get() || asked > 150) {
    say(`day ${seed}: ${wrong.map(([id, pick]) => `${id} should be ${pick.checked}`)} left ${left} asked ${asked}\n${story.join('\n')}`);
    return false;
  }
  return true;
}

const [many = 1500, first = 1] = process.argv.slice(2).map(Number);
let bad = 0;
for (let seed = first; seed < first + many && bad < 3; seed += 1) if (!(await day(seed))) bad += 1;
say(bad ? 'Some days went wrong.' : `${many} days of shopping, and every one ended with what was picked last.`);
process.exit(bad ? 1 : 0);
