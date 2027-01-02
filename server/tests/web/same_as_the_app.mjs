// Runs the phone app's own tests for amounts, units, times and pictures (app/test/*.dart) on the web page's version of
// the same rules, so a recipe reads the same on both. The Dart is simple enough to be read as JavaScript after a few
// replacements. Run with: node server/tests/web/same_as_the_app.mjs
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import * as amounts from '../../app/web/logic/amounts.js';
import * as times from '../../app/web/logic/times.js';
import * as text from '../../app/web/logic/text.js';
import * as voice from '../../app/web/logic/voice.js';
import * as stepFoods from '../../app/web/logic/step_foods.js';

const dart = (name) => readFileSync(new URL(`../../../app/test/${name}_test.dart`, import.meta.url), 'utf8');
let checked = 0;
const failed = [];
const options = (rest) => Object.assign({}, ...rest);

const world = {
  test: (name, run) => run(),
  expect(actual, expected) {
    checked += 1;
    try { assert.deepEqual(actual, expected); } catch { failed.push(`expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`); }
  },
  isNull: null, isEmpty: [], Units: { metric: 'metric', us: 'us', asWritten: 'asWritten' },
  showIngredient: (line, ...rest) => amounts.showIngredient(line, options(rest)),
  showStep: (line, ...rest) => amounts.showStep(line, options(rest)),
  scaleIngredient: amounts.scaleIngredient, splitAmount: amounts.splitAmount, showTemperatures: amounts.showTemperatures,
  parseNumber: amounts.parseNumber, formatAmount: amounts.formatAmount, ingredientIconName: text.ingredientIcon,
  _seconds: times.timesIn, shortTime: times.shortTime, clock: times.clock,
  Duration: ({ hours = 0, minutes = 0, seconds = 0 }) => hours * 3600 + minutes * 60 + seconds,
};

function run(name, { helpers = {}, cut, change = (code) => code } = {}) {
  let code = dart(name);
  code = code.slice(code.indexOf('void main() {'));
  if (cut) code = code.slice(0, code.indexOf(cut)) + (cut.startsWith('    ') ? '});}' : '}'); // the rest is about the phone only
  code = code.replace('void main() {', '{')
    .replace(/^ +String \w+\(String [\s\S]*?;$/gm, '') // the test's own short names, given as helpers
    .replace(/\(\) \{/g, '() => {')
    .replace(/const Duration/g, 'Duration')
    .replace(/Duration\(([^)]*)\)/g, 'Duration({$1})')
    .replace(/, (factor|grams|units): ([\w.]+)/g, ', {$1: $2}')
    .replace(/,\s*reason: ('(?:[^'\\]|\\.)*'|"[^"]*"|\w+)/g, '')
    .replace(/, \(('(?:[^'\\]|\\.)*'|"[^"]*"), ('(?:[^'\\]|\\.)*'|"[^"]*")\)\);/g, ', [$1, $2]);')
    .replace(/expected\.forEach\(\((\w+), (\w+)\) =>/g, 'Object.entries(expected).forEach(([$1, $2]) =>');
  code = change(code);
  const scope = { ...world, ...helpers };
  new Function(...Object.keys(scope), code)(...Object.values(scope));
}

const line = (units) => (value, ...rest) => amounts.showIngredient(value, { units, ...options(rest) });
const step = (units) => (value, ...rest) => amounts.showStep(value, { units, ...options(rest) });
run('units', { helpers: { metric: line('metric'), us: line('us') }, cut: "  test('the saved choice'" });
run('eastern_amounts', { helpers: { metric: line('metric'), us: line('us') } });
run('step_amounts', { helpers: { metric: step('metric'), us: step('us'), scaled: (value, factor) => amounts.showStep(value, { factor }) }, cut: "  group('nutrition" });
run('ingredients', { cut: "    expect(ingredientIcon('1 onion')" });
run('step_times', { helpers: { spokenTime: times.spokenTime, timeInWords: times.timeInWords }, cut: "    expect(timeInWords(const Duration(minutes: 90), persian" });
run('voice_commands', { helpers: {
  noVoice: voice.noVoice, isTrue: true, isFalse: false,
  commandIn: voice.commandIn, commandOver: voice.commandOver, timerIn: (heard, ...rest) => voice.timerIn(heard, options(rest)), questionIn: (heard, ...rest) => voice.questionIn(heard, options(rest)), followUp: (heard, ...rest) => voice.followUp(heard, options(rest)),
  VoiceCommand: new Proxy({}, { get: (_, name) => name }),
  VoiceEar: () => { const ear = new voice.Ear(); return { take: (heard, ...rest) => ear.take(heard, options(rest)) }; },
  Heard: (session, texts, finished) => ({ session, texts, ...finished }),
}, change: (code) => code.replace(/const Heard\(/g, 'Heard(').replace(/, finished: (\w+)/g, ', {finished: $1}').replace(/, reading: ('[^']*'|\w+)/g, ', {reading: $1}')
  .replace(/\?\.\$1/g, '?.[0]').replace(/final ear/g, 'const ear') });

run('step_foods', { helpers: {
  _pizza: null, _bake: null,
  _named: (step, lines) => stepFoods.foodsIn(step, lines).map((food) => `${step.slice(food.start, food.end)}: ${food.lines.join(',')}`),
  foodsIn: (step, lines, ...rest) => { const foods = stepFoods.foodsIn(step, lines, options(rest)); return Object.assign(foods, { single: foods[0] }); }, needsOf: stepFoods.needsOf,
  ...Object.fromEntries([...dart('step_foods').matchAll(/^const (_\w+) = (\[.*\]);$/gm)].map(([, name, list]) => [name, new Function(`return ${list}`)()])),
}, change: (code) => code.replace(/const \[/g, '[').replace(/final (foods|needs|both)/g, 'const $1').replace(/, (group|groups): ('[^']*'|\w+)/g, ', {$1: $2}')
  .replace(/\[for \(final (\w+) in ([\w[\]]+)\) ([^\]]+)\]/g, '$2.map(($1) => $3)') });
const theirs = readFileSync(new URL('../../../app/lib/util/step_foods.dart', import.meta.url), 'utf8');
for (const [name, mine] of [['plainWords', stepFoods.PLAIN], ['vagueWords', stepFoods.VAGUE], ['cutWords', stepFoods.CUTS]]) {
  const said = theirs.match(new RegExp(`const ${name} = ((?:'[^']*'\\s*)+);`))[1];
  assert.equal([...said.matchAll(/'([^']*)'/g)].map(([, part]) => part).join(''), mine, name);
}

assert.equal(text.direction('سینه مرغ نصف'), 'rtl');
assert.equal(text.direction('2 cups flour'), 'ltr');
const monday = text.startOfWeek(new Date(2026, 11, 17));
assert.deepEqual([text.dayKey(monday), text.dayLabel(new Date(2026, 11, 17)), text.weekLabel(monday)], ['2026-12-14', 'Thu 17 Dec', '14–20 Dec']);
const written = 'Sauce:\n2 cups milk\n\nTop:\n1 egg';
assert.equal(text.linesToText(text.textToLines(written)), written);

if (failed.length) {
  console.error(failed.join('\n'));
  process.exit(1);
}
assert.ok(checked > 120, `only ${checked} examples were read from the app's tests`);
console.log(`${checked} examples from the app's tests give the same on the web page`);
