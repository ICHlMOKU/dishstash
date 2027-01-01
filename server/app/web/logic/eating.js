// What a day's meals add up to, when food goes off and how stars are written. The same rules as in the app (app/lib/util/eating.dart).
const DAY = 86400000;
const at = (day) => Date.UTC(...day.split('-').map((n, i) => Number(n) - (i === 1 ? 1 : 0)));

export const daysUntil = (day, today) => Math.round((at(day) - at(today)) / DAY);

/** One serving of each meal. `left` is how many recipes' nutrition isn't known. */
export function dayTotal(entries) {
  const total = { kcal: 0, protein: 0, carbs: 0, fat: 0, meals: 0, left: 0 };
  for (const { recipe } of entries) {
    if (!recipe) continue;
    if (!recipe.serving) { total.left += 1; continue; }
    total.meals += 1;
    for (const name of ['kcal', 'protein', 'carbs', 'fat']) total[name] += recipe.serving[name] ?? 0;
  }
  return total;
}

/** The average of the days that have something counted; null when none has. */
export function weekAverage(totals) {
  const counted = totals.filter((t) => t.meals);
  if (!counted.length) return null;
  const mean = (name) => counted.reduce((sum, t) => sum + t[name], 0) / counted.length;
  return { kcal: mean('kcal'), protein: mean('protein'), carbs: mean('carbs'), fat: mean('fat'), days: counted.length, left: totals.reduce((sum, t) => sum + t.left, 0) };
}

const NAMES = { kcal: 'kcal', protein: 'protein', carbs: 'net carbs' };
const much = (name, value) => (name === 'kcal' ? `${Math.round(value).toLocaleString('en')} kcal` : `${Math.round(value)} g ${NAMES[name]}`);

/** What's still to go in a day, or too much of it: "300 kcal left", "12 g protein to go", "8 g net carbs over". */
export function against(total, target) {
  const out = [];
  for (const name of ['kcal', 'protein', 'carbs']) {
    const aim = target?.[name];
    if (!aim) continue;
    const rest = Math.round(aim - total[name]);
    if (name === 'protein') out.push(rest > 0 ? [name, `${much(name, rest)} to go`, false] : [name, 'Enough protein', false]);
    else out.push(rest >= 0 ? [name, `${much(name, rest)} left`, false] : [name, `${much(name, -rest)} over`, true]);
  }
  return out;
}

/** In words, and whether it has to be used now. */
export function goesOff(day, today) {
  if (!day) return null;
  const n = daysUntil(day, today);
  const words = n < -1 ? `Went off ${-n} days ago` : n === -1 ? 'Went off yesterday' : n === 0 ? 'Goes off today' : n === 1 ? 'Goes off tomorrow' : n < 14 ? `Goes off in ${n} days` : `Good for ${Math.round(n / 7)} weeks`;
  return { days: n, words, soon: n <= 3 };
}

/** 4 → "4", 3.5 → "3.5" */
export const starsText = (stars) => (stars == null ? '' : Number.isInteger(stars) ? String(stars) : stars.toFixed(1));
