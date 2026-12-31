// How a video ran, as the web page counts it: the same cases as app/test/playback_test.dart. Run with: node server/tests/web/playback.mjs
import assert from 'node:assert/strict';
import { Playback } from '../../app/web/logic/playback.js';

let clock;
let it;
const begin = () => { clock = 0; it = new Playback(() => clock); };
const play = (seconds, from = 0, speed = 1) => {
  for (let i = 0; i <= seconds * 10; i += 1) { it.take({ position: from + i * 0.1 * speed, playing: true, waiting: false }); clock += 0.1; }
  return from + seconds * speed;
};
const near = (a, b) => assert.ok(Math.abs(a - b) < 0.35, `${a} should be about ${b}`);

begin();
clock = 0.9;
it.ready();
play(10);
near(it.result.played, 10); near(it.result.took, 10);
assert.deepEqual([it.result.waits, it.result.began], [0, 0.9]);

begin(); // in slow motion
play(20, 0, 0.5);
near(it.result.played, 10); near(it.result.took, 20);

begin(); // waiting for the server is counted apart, and so is a pause and a jump
const at = play(4);
it.take({ position: at, playing: true, waiting: true }); clock += 1.5;
it.take({ position: at, playing: true, waiting: true }); clock += 0.5;
play(4, at);
it.take({ position: at, playing: false, waiting: false }); clock += 300;
play(2, 200);
it.take({ position: 0, playing: true, waiting: false }); // it started over
play(2);
assert.equal(it.result.waits, 1); near(it.result.waited, 2);
near(it.result.played, 12); near(it.result.took, 12);
console.log('How a video ran is counted right.');
