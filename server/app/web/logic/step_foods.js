// Which ingredients a step talks about, and where. The same rules as the phone app's (app/lib/util/step_foods.dart).
import { splitAmount } from './amounts.js';

export const PLAIN = 'and und et y con mit avec the for with into from des aux del los las les den der die das una uno per della fresh freshly raw dry dried ground large small medium big ripe cold warm hot boiling room temperature extra virgin unsalted salted plain nonfat low-fat fat-free full-fat low-moisture reduced-fat lean boneless skinless bone-in skin-on top chopped sliced diced minced grated shredded crushed peeled cooked cubed softened melted toasted packed heaping level sifted beaten finely thinly roughly coarsely coarse fine thick thin whole half halved heavy light dark black white red green yellow golden brown blue purple pink sweet spicy smoked kosher sea instant active self-rising all-purpose baking cooking quality good your favorite favourite optional more extra each about cup cups tablespoon tablespoons teaspoon teaspoons tbsp tsp pinch handful bunch';
export const VAGUE = 'powder sauce paste seed leaf leave clove extract seasoning mix flake slice piece zest juice dressing sprig stalk stick head cube can jar pack packet bag bottle strip wedge chunk spray topping garnish serving taste';
export const CUTS = 'steak fillet filet breast thigh wing leg drumstick mince loin tenderloin shoulder belly rib chop roast cutlet cheese pasta yolk';

const plain = new Set(PLAIN.split(' ')), vague = new Set(VAGUE.split(' ')), cuts = new Set(CUTS.split(' '));
const WORD = /[\p{L}\p{M}]+(?:['’\u200c-][\p{L}\p{M}]+)*/gu;
const REST = /\s*(?:\(|,| - | – | for | to | with | in | at |\bplus\b).*$/s;
const PARTS = / (?:and|or|und|oder|et|ou|y|o|e) |[&+/]/;

function one(word) {
  let w = word.toLowerCase().replaceAll('’', "'");
  if (w.endsWith("'s")) w = w.slice(0, -2);
  if (w.length > 4 && w.endsWith('ies')) return `${w.slice(0, -3)}y`;
  if (w.length > 4 && w.endsWith('oes')) return w.slice(0, -2);
  if (w.length > 5 && /(?:ch|sh|ss|x)es$/.test(w)) return w.slice(0, -2);
  return w.length > 3 && w.endsWith('s') && !w.endsWith('ss') && !w.endsWith('us') ? w.slice(0, -1) : w;
}
const wordsOf = (text) => (text.match(WORD) ?? []).map(one);
const foodsOf = (text) => wordsOf(text).filter((w) => w.length > (/^[a-z]/.test(w) ? 2 : 1) && !plain.has(w) && !vague.has(w));

function nameOf(line) {
  let name = splitAmount(line)[1];
  const short = name.replace(REST, '');
  if (foodsOf(short).length) name = short;
  const every = wordsOf(name), names = new Set(), heads = new Set();
  let need = 1; // how many of its words a step has to say in a row
  for (const foods of name.split(PARTS).map(foodsOf)) {
    if (!foods.length) continue;
    const sure = foods.filter((w) => !cuts.has(w));
    const own = (sure.length ? sure : foods).at(-1);
    if (own === 'cream' && foods.at(-1) === 'cheese') need = 2; // cream cheese is not cream
    heads.add(own);
    for (const w of [own, ...foods.filter((food) => cuts.has(food))]) names.add(w);
  }
  if (!names.size) { // nothing but "baking powder" or "seasoning": it has to be said in full
    need = every.length < 2 ? 1 : 2;
    every.filter((w) => w.length > 2).forEach((w) => names.add(w));
  }
  return { all: new Set(every.filter((w) => w.length > 1)), said: new Set(every.filter((w) => !plain.has(w))), names, heads, need };
}

/** The foods named in a step, in order: where they are in it, and the ingredient lines each can be. */
export function foodsIn(step, lines, { group, groups = [] } = {}) {
  const names = lines.map(nameOf);
  const words = [...step.matchAll(WORD)].map((m) => ({ word: one(m[0]), start: m.index, end: m.index + m[0].length }));
  const joined = (a, b) => /^[\s-]+$/.test(step.slice(words[a].end, words[b].start));
  const found = [];
  let from = 0;
  for (let i = 0; i < words.length; i += 1) {
    let best = null, start = i, end = i, which = [];
    names.forEach((name, k) => {
      if (!name.names.has(words[i].word)) return;
      let a = i, b = i;
      while (a > from && name.all.has(words[a - 1].word) && joined(a - 1, a)) a -= 1;
      while (b + 1 < words.length && name.all.has(words[b + 1].word) && joined(b, b + 1)) b += 1;
      if (b - a + 1 < name.need) return;
      // lemon zest isn't the lemon juice, but it can be the lemon
      if (b + 1 < words.length && vague.has(words[b + 1].word) && joined(b, b + 1) && [...name.all].some((w) => vague.has(w))) return;
      const told = new Set(words.slice(a, b + 1).map((w) => w.word));
      const score = [b - a + 1, name.heads.has(words[i].word) ? 1 : 0, -[...name.said].filter((w) => !told.has(w)).length];
      const than = best ? score.map((n, at) => n - best[at]).find((d) => d !== 0) ?? 0 : 1;
      if (than < 0) return;
      if (than > 0) which = [];
      [best, start, end] = [score, a, b];
      which.push(k);
    });
    if (!which.length) continue;
    const here = group ? which.filter((k) => groups[k] === group) : [];
    found.push({ start: words[start].start, end: words[end].end, lines: here.length ? here : which });
    i = end;
    from = end + 1;
  }
  return found;
}

/** What each step needs, as small labels: the amount where an ingredient is used first, its name after that. */
export function needsOf(steps, foods, shown, pictures) {
  const seen = new Set();
  return steps.map((step, i) => {
    const needs = [], here = new Set();
    for (const food of foods[i]) {
      const said = step.slice(food.start, food.end);
      // one word for two lines with the same picture, such as the salt of the dough and of the sauce: no amount, it could be either
      const alike = food.lines.length > 1 && new Set(food.lines.map((k) => pictures[k])).size === 1;
      for (const k of alike ? food.lines.slice(0, 1) : food.lines) {
        if (here.has(k)) continue;
        here.add(k);
        const [much, what] = splitAmount(shown[k]);
        const amount = alike || seen.has(k) ? '' : much;
        needs.push({ line: k, amount, name: amount && food.lines.length > 1 ? what : said });
      }
      if (!alike) food.lines.forEach((k) => seen.add(k));
    }
    // the amount alone will do when the picture says what it is
    const clear = (k) => !pictures[k].includes('bowl') && needs.filter((need) => pictures[need.line] === pictures[k]).length === 1;
    return needs.map(({ line, amount, name }) => ({ line, label: !amount ? name.slice(0, 1).toUpperCase() + name.slice(1) : clear(line) ? amount : `${amount} ${name}` }));
  });
}
