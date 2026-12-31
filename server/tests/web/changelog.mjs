// What's new after an update, on the web page: the same as app/test/changelog_test.dart. Run with: node server/tests/web/changelog.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { since, versions } from '../../app/web/logic/changelog.js';

const all = versions(Array.from({ length: 9 }, (_, i) => `## [1.${9 - i}.0] - 2026-12-01\n\nWhy.\n\n### Added\n- One,\n  and more.\n- Two.\n`).join('\n'));
assert.deepEqual(all[0], { version: '1.9.0', date: '2026-12-01', lead: ' Why.', parts: [{ title: 'Added', points: ['One, and more.', 'Two.'] }] });
const after = (seen, now = '1.9.0') => since(all, seen, now).map((one) => one.version);
assert.deepEqual(after('1.8.0'), ['1.9.0']);
assert.deepEqual(after('1.6.0'), ['1.9.0', '1.8.0', '1.7.0']);
assert.equal(after('1.1.0').length, 5);
assert.deepEqual(after(null), ['1.9.0']);
assert.deepEqual([after('1.9.0'), after('1.9.0', '1.7.0'), after('1.8.0', 'dev')], [[], [], []]);
const real = versions(readFileSync(new URL('../../../CHANGELOG.md', import.meta.url), 'utf8'));
assert.ok(real.length > 40 && real.every((one) => one.parts.some((part) => part.points.length)));
console.log("What's new is right.");
