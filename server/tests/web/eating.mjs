// A day's meals, food that goes off and stars, the same as in the app (app/test/eating_test.dart).
import assert from 'node:assert/strict';
import { against, dayTotal, goesOff, starsText, weekAverage } from '../../app/web/logic/eating.js';

const meal = (kcal, protein, carbs, fat = null) => ({ recipe: { serving: { kcal, protein, carbs, fat } } });
const day = dayTotal([meal(500, 30.5, 40), meal(700, 20, null, 10), { recipe: { serving: null } }, { recipe: null, note: 'Eating out' }]);
assert.deepEqual(day, { kcal: 1200, protein: 50.5, carbs: 40, fat: 10, meals: 2, left: 1 });
assert.deepEqual(against(day, { kcal: 1500, protein: 100, carbs: 20 }), [['kcal', '300 kcal left', false], ['protein', '50 g protein to go', false], ['carbs', '20 g net carbs over', true]]);
assert.deepEqual(against(day, { kcal: 1000, protein: 50, carbs: null }), [['kcal', '200 kcal over', true], ['protein', 'Enough protein', false]]);
assert.deepEqual(against(day, null), []);
assert.deepEqual(weekAverage([day, dayTotal([]), dayTotal([meal(800, 9.5, 0)])]), { kcal: 1000, protein: 30, carbs: 20, fat: 5, days: 2, left: 1 });
assert.equal(weekAverage([dayTotal([])]), null);
const today = '2027-02-27';
const said = (date) => goesOff(date, today).words;
assert.deepEqual(['2027-02-20', '2027-02-26', '2027-02-27', '2027-02-28', '2027-03-02', '2027-03-12', '2027-03-20'].map(said),
  ['Went off 7 days ago', 'Went off yesterday', 'Goes off today', 'Goes off tomorrow', 'Goes off in 3 days', 'Goes off in 13 days', 'Good for 3 weeks']);
assert.deepEqual(['2027-03-02', '2027-03-03'].map((date) => goesOff(date, today).soon), [true, false]);
assert.equal(goesOff(null, today), null);
assert.deepEqual([5, 3.5, null].map(starsText), ['5', '3.5', '']);
console.log('eating: fine');
