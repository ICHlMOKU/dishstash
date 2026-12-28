// The guide's text read by the web page: the same pieces as the phone app reads (app/test/guide_test.dart), and nothing of
// the real guide left unread. Run with: node server/tests/web/guide.mjs
import { readdirSync, readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { blocks, contents, leads, runs, search, sections } from '../../app/web/logic/guide.js';

const read = (name) => readFileSync(new URL(`../../../${name}`, import.meta.url), 'utf8');
const sample = read('app/test/guide_sample.md');
const wanted = JSON.parse(read('app/test/guide_sample.json'));
const parts = sections({ page: 'Home', title: 'Start here', text: sample });
const got = {
  blocks: blocks(sample), contents: contents(sample), sections: parts,
  runs: Object.fromEntries(Object.keys(wanted.runs).map((text) => [text, runs(text)])),
  leads: Object.fromEntries(Object.keys(wanted.leads).map((link) => [link, leads(link, 'Home')])),
  search: Object.fromEntries(Object.keys(wanted.search).map((asked) => [asked, search(parts, asked)])),
};
assert.deepEqual(JSON.parse(JSON.stringify(got)), wanted);

const files = readdirSync(new URL('../../../wiki/', import.meta.url)).filter((name) => name.endsWith('.md') && !name.startsWith('_'));
const guide = Object.fromEntries(files.map((name) => [name.slice(0, -3), blocks(read(`wiki/${name}`))]));
assert.deepEqual(new Set(['Home', ...contents(read('wiki/Home.md')).map(({ page }) => page)]), new Set(Object.keys(guide)), 'every page is in the list on the first one');
const ids = Object.fromEntries(Object.entries(guide).map(([page, pieces]) => [page, pieces.filter(({ kind }) => kind === 'heading').map(({ id }) => id)]));
let links = 0;
for (const [page, pieces] of Object.entries(guide)) {
  assert.equal(new Set(ids[page]).size, ids[page].length, `${page}: two headings with one name`);
  for (const piece of pieces) {
    if (piece.kind === 'table') for (const row of piece.rows) assert.equal(row.length, piece.head.length, `${page}: ${row[0]}`);
    if (piece.kind === 'pictures') for (const { src, alt, width } of piece.pictures) assert.ok(src.startsWith('https://') && alt && width, `${page}: ${src}`);
    const lines = piece.kind === 'list' ? piece.items.map(({ text }) => text) : piece.kind === 'table' ? [...piece.head, ...piece.rows.flat()] : piece.kind === 'code' || !piece.text ? [] : [piece.text];
    for (const run of lines.flatMap((line) => runs(line))) {
      assert.ok(run.code || !/\*|\]\(|`|<img|&\w+;/.test(run.text), `${page}: marks left in "${run.text}"`);
      if (!run.link) continue;
      links += 1;
      const to = leads(run.link, page);
      assert.ok(to.url || (guide[to.page] && (!to.at || ids[to.page].includes(to.at))), `${page}: the link ${run.link} leads nowhere`);
    }
  }
}
console.log(`${files.length} pages, ${links} links`);
