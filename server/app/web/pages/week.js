// Plan my week: say what you want, look at the ideas, change what you don't like, then put them on the plan.
import { html, useRef, useState } from '../lib.js';
import { Button, Dialog, Field, Icon, IconButton, Photo, Pill } from '../ui.js';
import { api, attempt, remember, say } from '../store.js';
import { DIETS } from '../logic/data.js';
import { addDays, dayKey, minutesText, weekday } from '../logic/text.js';

const SLOTS = ['Breakfast', 'Lunch', 'Dinner', 'Snack'];
const TIMES = [[0, 'Any time'], [20, '20 min'], [30, '30 min'], [45, '45 min'], [60, '1 hour']];
const flip = (list, one) => (list.includes(one) ? list.filter((x) => x !== one) : [...list, one]);

export function WeekWindow({ start, onClose, onDone, onGroceries }) {
  const today = dayKey(new Date());
  const all = Array.from({ length: 7 }, (_, i) => addDays(start, i));
  const [ask, setAskNow] = useState(() => ({ slots: ['Dinner'], diets: [], max_minutes: 0, ...remember.get('week-ask', {}), wish: '', days: all.map(dayKey).filter((day) => day >= today || dayKey(all[6]) < today) }));
  const setAsk = (change) => setAskNow((was) => { const next = { ...was, ...change }; remember.set('week-ask', { slots: next.slots, diets: next.diets, max_minutes: next.max_minutes }); return next; });
  const [found, setFound] = useState(null);
  const [allDiets, setAllDiets] = useState(false);
  const turnedDown = useRef([]);
  const find = async (fresh) => { // "All new" leaves out what was just shown, as long as there is something else
    const avoid = fresh ? [...new Set([...turnedDown.current, ...found.ideas.filter((i) => i.recipe).map((i) => i.recipe.id)])] : [];
    const answer = await attempt(() => api.post('/api/plan/ideas', { ...ask, avoid }));
    if (answer) { turnedDown.current = []; setFound(answer); }
  };
  const key = (idea) => `${idea.day} ${idea.slot}`;
  const another = async (idea) => {
    if (idea.recipe) turnedDown.current.push(idea.recipe.id);
    const others = found.ideas.filter((i) => i !== idea && i.recipe).map((i) => ({ day: i.day, recipe_id: i.recipe.id }));
    const answer = await attempt(() => api.post('/api/plan/ideas', { ...ask, days: [idea.day], slots: [idea.slot], others, avoid: turnedDown.current, quick: true }));
    const next = answer?.ideas[0];
    if (!next?.recipe) { if (answer) { say('That was the last one that fits. Starting over with the first.'); turnedDown.current = []; } return; }
    setFound((was) => ({ ...was, ideas: was.ideas.map((i) => (key(i) === key(idea) ? next : i)) }));
  };
  const drop = (idea) => setFound((was) => ({ ...was, ideas: was.ideas.filter((i) => i !== idea) }));
  const meals = found?.ideas.filter((i) => i.recipe) ?? [];
  const put = async () => {
    const answer = await attempt(() => api.post('/api/plan/many', { meals: meals.map((i) => ({ day: i.day, slot: i.slot, recipe_id: i.recipe.id })) }));
    if (!answer) return;
    onDone();
    onClose();
    say(`${meals.length} meal${meals.length === 1 ? '' : 's'} planned.`, { label: 'Put on groceries', run: onGroceries });
  };
  if (found) {
    const days = [...new Set(found.ideas.map((i) => i.day))];
    return html`<${Dialog} title="Ideas for your week" onClose=${onClose} actions=${html`<${Button} kind="plain" icon="arrow-left" onClick=${() => setFound(null)}>Change</${Button}><${Button} icon="refresh-cw" onClick=${() => find(true)}>All new</${Button}><${Button} kind="main" disabled=${!meals.length} onClick=${put}>Put on my plan</${Button}>`}>
      ${found.notes.map((note) => html`<p class="hint">${note}</p>`)}
      <div class="ideas">${days.map((day) => html`<section key=${day}><h3>${weekday(new Date(`${day}T12:00`))}</h3>${found.ideas.filter((i) => i.day === day).map((idea) => html`<div class="idea" key=${key(idea)}>
        ${idea.recipe ? html`<${Photo} src=${idea.recipe.image} /><span><strong dir="auto">${idea.recipe.title}</strong><small>${[ask.slots.length > 1 && idea.slot, minutesText(idea.recipe.total_minutes)].filter(Boolean).join(', ')}</small>${idea.why && html`<small class="why">${idea.why}</small>`}</span>`
          : html`<span class="photo none"><${Icon} name="calendar-days" /></span><span><strong>Left open</strong><small>${ask.slots.length > 1 ? idea.slot : 'Nothing planned'}</small></span>`}
        <${IconButton} icon="refresh-cw" size=${19} label=${`Another idea for ${weekday(new Date(`${day}T12:00`))}`} onClick=${() => another(idea)} /><${IconButton} icon="x" size=${19} label="Take this one out" onClick=${() => drop(idea)} /></div>`)}</section>`)}
        ${!found.ideas.length && html`<p>Every meal you picked is already planned.</p>`}</div></${Dialog}>`;
  }
  const names = Object.entries(DIETS);
  const shown = allDiets ? names : names.filter(([id], i) => i < 5 || ask.diets.includes(id));
  return html`<${Dialog} title="Plan my week" onClose=${onClose} actions=${html`<${Button} kind="main" icon="sparkles" disabled=${!ask.days.length || !ask.slots.length} onClick=${() => find()}>Show me ideas</${Button}>`}>
    <p>Picked from your own recipes. Meals you already planned stay.</p>
    <div class="choices"><h3>Days</h3><div class="day-row">${all.map((date) => { const day = dayKey(date); return html`<button type="button" class=${ask.days.includes(day) ? 'on' : ''} aria-pressed=${ask.days.includes(day) ? 'true' : 'false'} onClick=${() => setAsk({ days: flip(ask.days, day) })}><span>${weekday(date).slice(0, 3)}</span><b>${date.getDate()}</b></button>`; })}</div></div>
    <div class="choices"><h3>Meals</h3><div>${SLOTS.map((slot) => html`<${Pill} on=${ask.slots.includes(slot)} onClick=${() => setAsk({ slots: flip(ask.slots, slot) })}>${slot}</${Pill}>`)}</div></div>
    <div class="choices"><h3>At most</h3><div>${TIMES.map(([minutes, name]) => html`<${Pill} on=${ask.max_minutes === minutes} onClick=${() => setAsk({ max_minutes: minutes })}>${name}</${Pill}>`)}</div></div>
    <div class="choices"><h3>Diet</h3><div>${shown.map(([id, name]) => html`<${Pill} on=${ask.diets.includes(id)} onClick=${() => setAsk({ diets: flip(ask.diets, id) })}>${name}</${Pill}>`)}${!allDiets && html`<${Pill} onClick=${() => setAllDiets(true)}>More</${Pill}>`}</div></div>
    <${Field} label="Anything else?" value=${ask.wish} onInput=${(wish) => setAsk({ wish })} maxlength="400" placeholder="Something light on Monday, eating out Friday" onKeyDown=${(event) => event.key === 'Enter' && ask.days.length && find()} /></${Dialog}>`;
}
