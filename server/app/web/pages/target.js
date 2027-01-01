// What a day's and a week's meals add up to, next to your own target.
import { html, useState } from '../lib.js';
import { Button, Dialog, Field, Icon } from '../ui.js';
import { api, attempt } from '../store.js';
import { against, dayTotal, weekAverage } from '../logic/eating.js';
import { count } from '../logic/text.js';

const whole = (n) => Math.round(n).toLocaleString('en');

/** Under a day's meals. */
export function DaySum({ entries, target }) {
  const total = dayTotal(entries);
  if (!total.meals) return null;
  const rest = against(total, target);
  const aim = target?.kcal;
  return html`<div class="day-sum"><p><strong>${whole(total.kcal)} kcal</strong></p>
    ${aim && html`<span class=${`bar ${total.kcal > aim ? 'over' : ''}`}><i style=${`width:${Math.min(100, total.kcal * 100 / aim)}%`} /></span>`}
    ${rest.length ? rest.map(([name, words, over]) => html`<small key=${name} class=${over ? 'over' : ''}>${words}</small>`) : html`<small>${whole(total.protein)} g protein</small><small>${whole(total.carbs)} g net carbs</small>`}
    ${total.left > 0 && html`<small>${count(total.left, 'meal')} not counted</small>`}</div>`;
}

export function WeekSum({ days, target, onTarget }) {
  const mean = weekAverage(days.map(dayTotal));
  if (!mean) return null;
  const figure = (value, unit, name, aim) => html`<div><dt>${name}</dt><dd>${whole(value)}${unit}${aim ? html`<small> of ${whole(aim)}${unit}</small>` : ''}</dd></div>`;
  return html`<section class="week-sum" aria-label="This week's nutrition"><div><h2>A day on average</h2><p>One serving of each meal, over ${count(mean.days, 'planned day')}.${mean.left ? ` ${count(mean.left, 'meal')} not counted yet.` : ''}</p></div>
    <dl>${figure(mean.kcal, '', 'Calories', target?.kcal)}${figure(mean.protein, ' g', 'Protein', target?.protein)}${figure(mean.carbs, ' g', 'Net carbs', target?.carbs)}${figure(mean.fat, ' g', 'Fat')}</dl>
    <${Button} icon="target" onClick=${onTarget}>${target && Object.values(target).some(Boolean) ? 'Change target' : 'Set a target'}</${Button}></section>`;
}

export function TargetWindow({ target, onDone, onClose }) {
  const [form, setForm] = useState({ kcal: target?.kcal ?? '', protein: target?.protein ?? '', carbs: target?.carbs ?? '' });
  const set = (name) => (value) => setForm((was) => ({ ...was, [name]: value.replace(/\D/g, '') }));
  const save = async (values) => {
    const body = Object.fromEntries(Object.entries(values).map(([name, value]) => [name, value ? Number(value) : null]));
    const kept = await attempt(() => api.put('/api/me/target', body));
    if (kept) { onDone(kept); onClose(); }
  };
  return html`<${Dialog} title="Your target for a day" onClose=${onClose} actions=${html`<${Button} kind="plain" onClick=${() => save({})}>No target</${Button}><${Button} kind="main" onClick=${() => save(form)}>Save</${Button}>`}>
    <p>Fill in only what you count. Only you see it.</p>
    <div class="three"><${Field} label="Calories, at most" inputmode="numeric" placeholder="2000" maxlength="5" value=${form.kcal} onInput=${set('kcal')} /><${Field} label="Protein (g), at least" inputmode="numeric" placeholder="100" maxlength="4" value=${form.protein} onInput=${set('protein')} />
      <${Field} label="Net carbs (g), at most" inputmode="numeric" placeholder="150" maxlength="4" value=${form.carbs} onInput=${set('carbs')} /></div>
    <p class="hint">Net carbs are carbs without the fibre, as keto counts them. A meal counts once its nutrition is known: open the recipe and choose Nutrition.</p></${Dialog}>`;
}
