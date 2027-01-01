// The week's meals. On a computer the whole week is beside each other and meals can be dragged to another day.
import { html, useEffect, useRef, useState } from '../lib.js';
import { Button, Dialog, Field, Icon, IconButton, Menu, PageHead, Photo, Problem, Segments, Spinner, Words } from '../ui.js';
import { api, attempt, go, say, useData } from '../store.js';
import { addDays, count, dayKey, startOfWeek, weekday, weekLabel } from '../logic/text.js';
import { RecipePicker } from './folders.js';
import { stayedOff } from './pantry.js';
import { DaySum, TargetWindow, WeekSum } from './target.js';
import { WeekWindow } from './week.js';

const SLOTS = ['Breakfast', 'Lunch', 'Dinner', 'Snack'];
let week = null;

export function Plan() {
  const [start, setStartNow] = useState(week ?? startOfWeek(new Date()));
  const setStart = (day) => { week = day; setStartNow(day); };
  const { data, problem, load, change } = useData(`/api/plan?start=${dayKey(start)}&days=7`);
  const lists = useData('/api/lists');
  const [adding, setAdding] = useState(null);
  const [listing, setListing] = useState(false);
  const [over, setOver] = useState(null);
  const [filling, setFilling] = useState(false);
  const [aiming, setAiming] = useState(false);
  const shown = useRef(false);
  useEffect(() => { // on a phone the days are under each other, so start at today
    if (!data || shown.current) return;
    shown.current = true;
    if (innerWidth <= 760 && scrollY === 0) document.querySelector('.days .today')?.scrollIntoView();
  }, [data]);
  if (!data && problem) return html`<${Problem} problem=${problem} again=${load} />`;
  const today = dayKey(new Date());
  const thisWeek = dayKey(start) === dayKey(startOfWeek(new Date()));
  const move = (id, day, slot) => {
    const entry = data.entries.find((e) => e.id === id);
    if (!entry || (entry.day === day && entry.slot === (slot ?? entry.slot))) return;
    change((now) => ({ ...now, entries: now.entries.map((e) => (e.id === id ? { ...e, day, slot: slot ?? e.slot } : e)) }));
    attempt(() => api.put(`/api/plan/${id}`, { day, slot })).then(load);
  };
  const remove = (entry) => {
    change((now) => ({ ...now, entries: now.entries.filter((e) => e.id !== entry.id) }));
    attempt(() => api.delete(`/api/plan/${entry.id}`)).then(load);
    say('Taken off the plan.', { label: 'Undo', run: () => attempt(async () => { await api.post('/api/plan', { day: entry.day, slot: entry.slot, recipe_id: entry.recipe?.id, note: entry.note }); load(); }) });
  };
  const toList = async (list) => {
    setListing(false);
    const answer = await attempt(() => api.post('/api/plan/to-list', { start: dayKey(start), days: 7, list_id: list.id }));
    if (answer) say(`${count(answer.items, 'ingredient')} from ${count(answer.recipes, 'meal')} put on ${list.name}.${stayedOff(answer.at_home)}`, { label: 'Open', to: '/groceries' });
  };
  const all = lists.data ?? [];
  const planned = data?.entries.filter((e) => e.recipe).length;
  const meal = (entry) => html`<article class="meal" key=${entry.id} draggable="true" onDragStart=${(event) => { event.dataTransfer.setData('text/plain', `meal:${entry.id}`); event.dataTransfer.effectAllowed = 'move'; }}>
    <small>${entry.slot}</small>${entry.recipe ? html`<a href=${`/recipes/${entry.recipe.id}`} draggable="false"><${Photo} src=${entry.recipe.image} /><strong dir="auto">${entry.recipe.title}</strong></a>` : html`<strong dir="auto">${entry.note}</strong>`}
    ${entry.ahead?.length > 0 && html`<p class="ahead" title=${entry.ahead.join('\n')}><${Icon} name="moon" size=${14} /><${Words}>${`The evening before: ${entry.ahead.join(' ')}`}</${Words}></p>`}
    <${Menu} icon="ellipsis" label=${`Change ${entry.recipe?.title ?? entry.note}`} items=${[...SLOTS.filter((slot) => slot !== entry.slot).map((slot) => ({ icon: 'clock', label: `Make it ${slot.toLowerCase()}`, run: () => move(entry.id, entry.day, slot) })),
      { icon: 'arrow-right', label: 'Move to the next day', run: () => move(entry.id, dayKey(addDays(new Date(`${entry.day}T12:00`), 1))) }, null, { icon: 'trash-2', label: 'Take it off the plan', danger: true, run: () => remove(entry) }]} /></article>`;
  const groceries = () => (all.length > 1 ? setListing(true) : all[0] && toList(all[0]));
  return html`<div class="page plan"><${PageHead} title="Meal plan" note=${thisWeek ? `This week, ${weekLabel(start)}` : weekLabel(start)}>
      <div class="week"><${IconButton} icon="chevron-left" label="The week before" onClick=${() => setStart(addDays(start, -7))} />${!thisWeek && html`<${Button} small onClick=${() => setStart(startOfWeek(new Date()))}>This week</${Button}>`}<${IconButton} icon="chevron-right" label="The next week" onClick=${() => setStart(addDays(start, 7))} /></div>
      <${Button} icon="shopping-basket" disabled=${!planned || !all.length} onClick=${groceries}>Put on groceries</${Button}>
      <${Button} kind="main" icon="sparkles" onClick=${() => setFilling(true)}>Plan my week</${Button}></${PageHead}>
    ${!data ? html`<${Spinner} />` : html`<${WeekSum} days=${Array.from({ length: 7 }, (_, i) => data.entries.filter((e) => e.day === dayKey(addDays(start, i))))} target=${data.target} onTarget=${() => setAiming(true)} /><div class="days">${Array.from({ length: 7 }, (_, i) => addDays(start, i)).map((date) => {
      const key = dayKey(date);
      const meals = data.entries.filter((e) => e.day === key).sort((a, b) => SLOTS.indexOf(a.slot) - SLOTS.indexOf(b.slot));
      return html`<section key=${key} class=${`${key === today ? 'today' : ''} ${over === key ? 'over' : ''}`} onDragOver=${(event) => { event.preventDefault(); if (over !== key) setOver(key); }} onDragLeave=${(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setOver(null); }}
          onDrop=${(event) => { event.preventDefault(); setOver(null); const id = /^meal:(\d+)$/.exec(event.dataTransfer.getData('text/plain'))?.[1]; if (id) move(Number(id), key); }}>
        <h2><span>${weekday(date)}</span><b>${date.getDate()}</b></h2>${meals.map(meal)}<${DaySum} entries=${meals} target=${data.target} /><button type="button" class="add-meal" onClick=${() => setAdding(date)}><${Icon} name="plus" size=${17} /><span>Add a meal</span></button></section>`; })}</div>`}
    ${data?.entries.some((e) => e.ahead?.length) && html`<p class="always-line"><a class="always" href="/settings/device"><${Icon} name="bell" size=${18} />Remind me the evening before</a></p>`}
    ${aiming && html`<${TargetWindow} target=${data.target} onClose=${() => setAiming(false)} onDone=${(target) => change((now) => ({ ...now, target }))} />`}
    ${filling && html`<${WeekWindow} start=${start} onClose=${() => setFilling(false)} onDone=${load} onGroceries=${groceries} />`}
    ${adding && html`<${AddMeal} date=${adding} onClose=${() => setAdding(null)} onDone=${load} />`}
    ${listing && html`<${Dialog} title="Which list?" onClose=${() => setListing(false)}><div class="pick-list">${all.map((list) => html`<button type="button" onClick=${() => toList(list)}><${Icon} name="shopping-basket" /><span>${list.name}</span></button>`)}</div></${Dialog}>`}</div>`;
}

function AddMeal({ date, onClose, onDone }) {
  const [slot, setSlot] = useState('Dinner');
  const [note, setNote] = useState('');
  const add = async (body) => {
    if (await attempt(() => api.post('/api/plan', { day: dayKey(date), slot, ...body }))) { onDone(); onClose(); }
  };
  return html`<${Dialog} title=${`${weekday(date)} ${date.getDate()}`} onClose=${onClose}><${Segments} label="Meal" value=${slot} onChange=${setSlot} options=${SLOTS.map((name) => [name, name])} />
    <${RecipePicker} onPick=${(recipe) => add({ recipe_id: recipe.id })} />
    <form class="add-row" onSubmit=${(event) => { event.preventDefault(); if (note.trim()) add({ note }); }}><input value=${note} onInput=${(event) => setNote(event.target.value)} placeholder="Or type something, like Eating out" aria-label="A meal without a recipe" maxlength="200" /><${Button} type="submit">Add</${Button}></form></${Dialog}>`;
}
