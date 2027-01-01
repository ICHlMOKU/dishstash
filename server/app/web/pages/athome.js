// What's in the kitchen, with the day it goes off: what can be cooked with it, and what has to be used first.
import { html, useEffect, useState } from '../lib.js';
import { Button, Dialog, Empty, Glance, Icon, PageHead, Photo, Problem, Spinner, Words } from '../ui.js';
import { api, attempt, useData } from '../store.js';
import { goesOff } from '../logic/eating.js';
import { addDays, dayKey } from '../logic/text.js';
import { PantryWindow } from './pantry.js';

const QUICK = [['Today', 0], ['Tomorrow', 1], ['3 days', 3], ['1 week', 7], ['2 weeks', 14]];

function When({ food, onSave, onRemove, onClose }) {
  const today = new Date();
  const pick = (day) => { onSave(day); onClose(); };
  return html`<${Dialog} title=${food.name} onClose=${onClose} actions=${html`<${Button} kind="plain" icon="trash-2" onClick=${() => { onRemove(); onClose(); }}>It's gone</${Button}>${food.goes_off && html`<${Button} onClick=${() => pick(null)}>No date</${Button}>`}`}>
    <h3 class="when-title">When does it go off?</h3>
    <div class="pills when">${QUICK.map(([name, days]) => { const day = dayKey(addDays(today, days)); return html`<button type="button" class=${`pill ${food.goes_off === day ? 'on' : ''}`} onClick=${() => pick(day)}>${name}</button>`; })}</div>
    <label class="field"><span>Or the day on the pack</span><input type="date" value=${food.goes_off ?? ''} min=${dayKey(addDays(today, -30))} onChange=${(event) => event.target.value && pick(event.target.value)} /></label></${Dialog}>`;
}

export function AtHome() {
  const { data, problem, load, change } = useData('/api/me/food');
  const [text, setText] = useState('');
  const [found, setFound] = useState(null);
  const [always, setAlways] = useState(0);
  const [open, setOpen] = useState(null);
  const today = dayKey(new Date());
  const food = [...(data?.food ?? [])].sort((a, b) => (a.goes_off ?? '9').localeCompare(b.goes_off ?? '9'));
  const names = food.map((f) => f.name);
  const soon = food.filter((f) => goesOff(f.goes_off, today)?.soon).map((f) => f.name);
  const asked = JSON.stringify([names, soon]);
  useEffect(() => {
    if (!names.length) { setFound(null); return; }
    let here = true;
    attempt(async () => { const answer = await api.post('/api/recipes/cookable', { have: names, soon }); if (here) setFound(answer.recipes); });
    return () => { here = false; };
  }, [asked, always]);
  const save = async (next) => {
    change({ food: next });
    const answer = await attempt(() => api.put('/api/me/food', { food: next }));
    answer ? change(answer) : load();
  };
  const add = (event) => {
    event.preventDefault();
    const words = text.split(/[,،;\n]|\s+and\s+/i).map((word) => word.trim()).filter(Boolean);
    if (words.length) save([...data.food, ...words.filter((w) => !names.some((n) => n.toLowerCase() === w.toLowerCase())).map((name) => ({ name, goes_off: null }))]);
    setText('');
  };
  if (!data) return problem ? html`<${Problem} problem=${problem} again=${load} />` : html`<${Spinner} />`;
  return html`<div class="page"><${PageHead} title="What's at home?" back="/" backLabel="Recipes" note="Type what you have. Tap a food to say when it goes off, and recipes that use it come first." />
    <form class="add-row" onSubmit=${add}><input value=${text} onInput=${(event) => setText(event.target.value)} placeholder="Chicken, rice, onions" aria-label="What you have at home" maxlength="300" autofocus />
      <${Button} kind="main" type="submit">Add</${Button}></form>
    ${food.length > 0 && html`<div class="pills foods">${food.map((f) => { const off = goesOff(f.goes_off, today); return html`<button type="button" class=${`pill ${off?.soon ? 'soon' : ''}`} key=${f.name} onClick=${() => setOpen(f)}>
      <span><b dir="auto">${f.name}</b>${off && html`<small>${off.words}</small>`}</span><${Icon} name=${off ? 'calendar-clock' : 'plus'} size=${16} />${!off && html`<span class="sr">a date</span>`}</button>`; })}</div>`}
    ${found && (found.length ? html`<div class="rows">${found.map((recipe) => html`<a class="row" key=${recipe.id} href=${`/recipes/${recipe.id}`}><${Photo} src=${recipe.image} />
        <span><${Words} as="strong">${recipe.title}</${Words}>${recipe.uses_soon?.length > 0 && html`<small class="use-up"><${Icon} name="calendar-clock" size=${15} />Uses up the ${recipe.uses_soon.slice(0, 3).join(', ')}</small>`}
          <small class=${recipe.missing.length ? '' : 'good'}>${recipe.missing.length ? `Missing ${recipe.missing.length}: ${recipe.missing.slice(0, 5).join(', ')}${recipe.missing.length > 5 ? '…' : ''}` : 'You have everything'}</small></span>
        <${Glance} recipe=${recipe} /></a>`)}</div>` : html`<${Empty} icon="refrigerator" title="Nothing fits yet">Add a few more things you have.</${Empty}>`)}
    ${!food.length && html`<${Empty} icon="refrigerator" title="Start with one ingredient">What you always have doesn't need to be typed.</${Empty}>`}
    <p class="always-line"><button type="button" class="always" onClick=${() => setAlways((n) => n + 1)}><${Icon} name="house" size=${18} />Change what's always at home</button>
      ${food.some((f) => f.goes_off) && html`<a class="always" href="/settings/device"><${Icon} name="bell" size=${18} />Remind me the evening before</a>`}</p>
    ${always % 2 === 1 && html`<${PantryWindow} onClose=${() => setAlways((n) => n + 1)} />`}
    ${open && html`<${When} food=${open} onClose=${() => setOpen(null)} onRemove=${() => save(data.food.filter((f) => f.name !== open.name))} onSave=${(goes_off) => save(data.food.map((f) => (f.name === open.name ? { ...f, goes_off } : f)))} />`}</div>`;
}
