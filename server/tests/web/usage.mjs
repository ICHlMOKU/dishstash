// The AI usage page's numbers, the same as in the app (app/test/usage_test.dart).
import assert from 'node:assert/strict';
import { bars, changed, short } from '../../app/web/logic/usage.js';

const days = (n) => Array.from({ length: n }, (_, i) => ({ day: new Date(Date.UTC(2027, 0, 1 - (n - 1 - i))).toISOString().slice(0, 10), uses: i === n - 1 ? 5 : 1 }));
const month = bars(days(30));
assert.deepEqual([month.length, month[0].tick, month[29].name, month[29].uses], [30, '3 Dec', 'today', 5]);
const long = bars(days(90));
assert.deepEqual([long.length, long[12].uses, long[12].name, long[0].uses], [13, 11, 'from 26 Dec to 1 Jan', 6]);
assert.equal(changed({ total: 12, before: 10 }, 7), '2 more than the 7 days before.');
assert.equal(changed({ total: 1, before: 10 }, 30), '9 fewer than the 30 days before.');
assert.equal(changed({ total: 3, before: 3 }, 30), 'As many as the 30 days before.');
assert.equal(changed({ total: 3, before: null }, 30), 'Nothing to compare it with yet.');
assert.deepEqual([0, 999, 1000, 1540, 12600, 999600, 2340000].map(short), ['0', '999', '1k', '1.5k', '13k', '1M', '2.3M']);
console.log('usage: fine');
