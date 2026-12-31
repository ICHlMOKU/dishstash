// The log's entries on the web page: the same example as app/test/log_entries_test.dart. Run with: node server/tests/web/entries.mjs
import assert from 'node:assert/strict';
import { after, has, isSaving, logEntries } from '../../app/web/logic/entries.js';

const line = (second, message, more = {}) => ({ time: new Date(Date.UTC(2026, 11, 30, 5, 0, second, 240)).toISOString(), level: 'info', source: 'Saving', message, ...more });
const entries = logEntries([
  line(0, 'Dishstash started'),
  line(1, 'Saving a link for Sam', { task: 'a' }),
  line(2, 'Saving a link for Mina', { task: 'b' }),
  line(3, 'Claude gave no answer', { task: 'a', level: 'warning' }),
  line(4, 'Sam edited recipe 7'),
  line(125, 'Saved "Dip" for Sam\n9 ingredients', { task: 'a', result: 'saved' }),
  line(126, 'Found 6 of 6 steps in the video', { task: 'a' }),
]);
assert.deepEqual(entries.map((one) => one.head.message.split('\n')[0]), ['Saved "Dip" for Sam', 'Sam edited recipe 7', 'Saving a link for Mina', 'Dishstash started']);
const [dip, edited, mina] = entries;
assert.equal(dip.result, 'saved');
assert.equal(dip.problem, false);
assert.deepEqual(dip.steps.map((step) => after(dip, step)), ['+0.0 s', '+2.0 s', '+2 min 5 s']);
assert.ok(has(dip, 'claude DIP') && !has(dip, 'mina'));
assert.equal(mina.result, 'working');
assert.equal(edited.result, '');
for (const [result, problem] of [['saved', false], ['done', false], ['already', false], ['check', true], ['failed', true]]) assert.equal(logEntries([line(0, 'x', { task: 'a', result })])[0].problem, problem);
assert.equal(logEntries([line(0, 'x', { level: 'warning' })])[0].problem, true);
assert.deepEqual(['save-1', 'nutrition-1', undefined].map((task) => isSaving(logEntries([line(0, 'x', { task })])[0])), [true, false, false]);
assert.deepEqual(logEntries([]), []);
console.log('The log entries are right.');
