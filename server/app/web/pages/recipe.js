// One recipe: its photo or video, ingredients beside the steps, and everything you can do with it.
import { html, useEffect, useRef, useState } from '../lib.js';
import { Button, Confirm, copyText, Dialog, Empty, Field, Icon, IconButton, Menu, Photo, picture, Pill, Problem, Segments, Spinner, Words } from '../ui.js';
import { api, attempt, back, go, recipesChanged, saveUnits, say, session, units, useData } from '../store.js';
import { CATEGORIES, DIETS } from '../logic/data.js';
import { showIngredient, showStep, splitAmount } from '../logic/amounts.js';
import { foodsIn, needsOf } from '../logic/step_foods.js';
import { shortTime, timesIn } from '../logic/times.js';
import { starsText } from '../logic/eating.js';
import { addDays, count, dayKey, dayLabel, direction, grouped, ingredientIcon, minutesText, neat, SOURCES } from '../logic/text.js';
import { startTimer } from './timers.js';
import { leftOut, NutritionCard, useNutrition } from './nutrition.js';
import { stayedOff } from './pantry.js';
import { SeeIt, StepVideo, useMoments } from './moments.js';
import { Subtitles } from './subtitles.js';
import { LanguageSwitch, useReading } from './language.js';
import { useWatched } from './watched.js';
import { CookWindow, Times } from './cooked.js';
import { printIt } from './print.js';

const SLOTS = ['Breakfast', 'Lunch', 'Dinner', 'Snack'];
const cooking = new Map(); // recipe → how much of it is being cooked, kept while you look around
export const amountFor = (id) => cooking.get(id) ?? 1;

const changed = () => recipesChanged.set((n) => n + 1);

export function Servings({ recipe, factor, onChange }) {
  const base = recipe.servings;
  const steps = [0.25, 0.5, 1, 1.5, 2, 3, 4, 5, 6, 8, 10];
  const now = base ? Math.round(base * factor) : factor;
  const less = base ? now - 1 : [...steps].reverse().find((n) => n < factor);
  const more = base ? now + 1 : steps.find((n) => n > factor);
  return html`<div class="stepper" role="group" aria-label="Servings"><${IconButton} icon="minus" size=${18} label="Less" disabled=${base ? now <= 1 : !less} onClick=${() => onChange(base ? less / base : less)} />
    <output>${base ? count(now, 'serving') : `${factor}×`}</output><${IconButton} icon="plus" size=${18} label="More" disabled=${base ? now >= 100 : !more} onClick=${() => onChange(base ? more / base : more)} /></div>`;
}

function Hero({ recipe }) {
  const [playing, setPlaying] = useState(false);
  const [broken, setBroken] = useState(false);
  const player = useRef();
  useEffect(() => { setPlaying(false); setBroken(false); }, [recipe.id]);
  useWatched(player, recipe.id, playing && !broken);
  if (playing && !broken) {
    return html`<div class="hero-video"><div class="hero playing"><video ref=${player} src=${recipe.video} poster=${recipe.image ?? ''} controls autoplay playsinline onError=${() => setBroken(true)} /></div><${Subtitles} recipe=${recipe.id} player=${player} /></div>`;
  }
  return html`<div class="hero"><${Photo} src=${recipe.image} eager />
    ${recipe.video && !broken && html`<button type="button" class="play" aria-label="Play the video" onClick=${() => setPlaying(true)}><${Icon} name="play" size=${30} /></button>`}
    ${broken && html`<p class="hero-note">This browser can't play this video. <a href=${recipe.video} data-outside download>Download it</a></p>`}</div>`;
}

export function Recipe({ id }) {
  const path = `/api/recipes/${id}`;
  const { data: original, problem, load, change } = useData(path);
  const [factor, setFactorNow] = useState(amountFor(id));
  const reading = useReading(original);
  const { told } = reading; // the translation being read
  const [open, setOpen] = useState(null); // which window is open
  const [tab, setTab] = useState('ingredients');
  const [picked, setPicked] = useState(new Set());
  const measure = units.use();
  const nutrition = useNutrition(original, change);
  const moments = useMoments(original, change, session.get()?.ai_enabled);
  const [cook, setCook] = useState(null); // the time it was cooked that's open
  const [seeing, setSeeing] = useState(null); // the step shown in the video
  const setFactor = (next) => { cooking.set(id, next); setFactorNow(next); };
  useEffect(() => { setPicked(new Set()); setFactorNow(amountFor(id)); setTab('ingredients'); }, [id]);
  useEffect(() => { document.title = original ? `${original.title} · Dishstash` : 'Dishstash'; }, [original?.title]);
  if (!original) return problem ? html`<${Problem} problem=${problem} again=${load} />` : html`<${Spinner} />`;
  const recipe = told ? { ...original, title: told.title, description: told.description, notes: told.notes,
    ingredients: original.ingredients.map((line, i) => told.ingredients[i] ?? line), steps: original.steps.map((line, i) => told.steps[i] ?? line) } : original;
  const mark = (body) => attempt(async () => { const marks = await api.put(`${path}/mark`, body); change((now) => ({ ...now, ...marks })); changed(); });
  const cooked = async () => {
    const marks = await attempt(() => api.post(`${path}/cooked`));
    if (!marks) return;
    change((now) => ({ ...now, ...marks }));
    changed();
    setCook({ ...marks.cooks[0], fresh: true });
  };
  const grams = new Map((original.nutrition_estimate?.items ?? []).map((item) => [item.text, item.grams]));
  // the pictures know foods by their English name, which a recipe in another language can have from its translation or nutrition
  const foods = new Map((original.nutrition_estimate?.items ?? []).map((item) => [item.text, item.food]));
  const pictureOf = (line, i) => picture('ingredients', ingredientIcon(original.ingredients[i]?.text ?? line.text, line.text, original.told?.en?.ingredients[i]?.text, foods.get(original.ingredients[i]?.text)));
  const amount = (line, i) => showIngredient(line.text, { factor, units: measure, grams: grams.get(original.ingredients[i]?.text) });
  const facts = [['Prep', minutesText(recipe.prep_minutes)], ['Cook', minutesText(recipe.cook_minutes)], ['Total', minutesText(recipe.total_minutes)],
    ['Cooked', recipe.cooked ? count(recipe.cooked, 'time') : ''], ['Your stars', recipe.stars ? `${starsText(recipe.stars)} of 5` : '']].filter(([, value]) => value);
  const ai = session.get()?.ai_enabled;
  // without its biggest ingredients the numbers would be far too low
  const eaten = original.nutrition_estimate && !leftOut(original.nutrition_estimate).length ? original.nutrition_estimate.per_serving : null;
  const showNutrition = () => { setTab('notes'); setTimeout(() => document.querySelector('.recipe .notes')?.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' })); };
  // as it is on the screen: these amounts, units and language
  const print = () => printIt(() => api.post(`${path}/print`, { title: recipe.title, description: recipe.description ?? '', notes: recipe.notes ?? '', ingredients: recipe.ingredients.map(amount),
    steps: recipe.steps.map((line) => showStep(line.text, { factor, units: measure })), servings: recipe.servings ? `Serves ${Math.round(recipe.servings * factor)}` : factor === 1 ? '' : `${factor}× the recipe` }));
  const menu = [
    { icon: 'folder-plus', label: 'Put it in a folder', run: () => setOpen('folders') },
    { icon: 'calendar-days', label: 'Plan it', run: () => setOpen('plan') },
    { icon: 'sticky-note', label: recipe.my_note ? 'Change your note' : 'Add a note', run: () => setOpen('note') },
    { icon: 'share-2', label: 'Share a link', run: () => setOpen('share') },
    { icon: 'printer', label: 'Print or save as PDF', run: print },
    null,
    ai && { icon: 'piggy-bank', label: 'Make it cheaper', run: () => setOpen('cheaper') },
    ai && (recipe.can_edit || !original.nutrition_estimate) && { icon: 'chart-pie', label: original.nutrition_estimate ? 'Work out nutrition again' : 'Nutrition', run: () => { nutrition.start(); setTab('notes'); } },
    ai && null,
    recipe.can_edit && { icon: 'sticky-note', label: 'Paste the recipe', run: () => setOpen('fill') },
    recipe.can_edit ? { icon: 'pencil', label: 'Edit', run: () => go(`/recipes/${id}/edit`) }
      : { icon: 'copy', label: 'Save a copy to your recipes', run: () => attempt(async () => { const copy = await api.post(`${path}/copy`); changed(); go(`/recipes/${copy.id}`); say('Copied to your recipes.'); }) },
    moments.start && !moments.working && { icon: 'play', label: 'Find the steps in the video', run: () => { moments.start(); setTab('steps'); } },
    recipe.can_edit && recipe.video && { icon: 'video-off', label: 'Delete the video', run: () => setOpen('video') },
    recipe.can_edit && { icon: 'trash-2', label: 'Delete recipe', danger: true, run: () => setOpen('delete') },
  ];
  const close = () => setOpen(null);
  const steps = recipe.steps.map((line) => showStep(line.text, { factor, units: measure }));
  const named = recipe.steps.map((line, i) => foodsIn(steps[i], recipe.ingredients.map((one) => one.text), { group: line.group, groups: recipe.ingredients.map((one) => one.group) }));
  const pictures = recipe.ingredients.map(pictureOf);
  const needs = needsOf(steps, named, recipe.ingredients.map(amount), pictures);
  return html`<article class="page recipe">
    <div class="recipe-bar"><button type="button" class="back" onClick=${() => back('/')}><${Icon} name="arrow-left" size=${18} />Back</button>
      <div><${IconButton} icon="heart" class=${recipe.favourite ? 'loved' : ''} label=${recipe.favourite ? 'Not a favourite any more' : 'Favourite'} aria-pressed=${recipe.favourite ? 'true' : 'false'} onClick=${() => mark({ favourite: !recipe.favourite })} />
      <${IconButton} icon="share-2" label="Share a link" onClick=${() => setOpen('share')} /><${Menu} items=${menu} /></div></div>
    <header class="recipe-head"><${Hero} recipe=${original} />
      <div class="recipe-words">
        ${recipe.source_kind !== 'manual' && html`<p class="source">${/^https?:/i.test(recipe.source_url) ? html`<a href=${recipe.source_url} target="_blank" rel="noopener noreferrer">${SOURCES[recipe.source_kind] ?? 'Website'}<${Icon} name="external-link" size=${14} /></a>` : SOURCES[recipe.source_kind]}${recipe.author && html`<span>${recipe.author}</span>`}</p>`}
        <${Words} as="h1">${recipe.title}</${Words}>
        ${recipe.description && html`<${Words} as="p" class="lead">${recipe.description}</${Words}>`}
        ${facts.length > 0 && html`<dl class="facts">${facts.map(([name, value]) => html`<div><dt>${name}</dt><dd>${value}</dd></div>`)}</dl>`}
        ${eaten?.kcal > 0 && html`<button type="button" class="eaten" title="Nutrition" onClick=${showNutrition}>${[['kcal', 'kcal each', ''], ['protein', 'Protein', 'g'], ['carbs', 'Carbs', 'g'], ['fat', 'Fat', 'g']].map(([name, label, unit]) => html`<span class=${name}><b>${Math.round(eaten[name] ?? 0)}${unit}</b>${label}</span>`)}</button>`}
        ${!(eaten?.kcal > 0) && (ai || original.nutrition_estimate) && html`<button type="button" class="eaten-ask" onClick=${showNutrition}><${Icon} name="chart-pie" size=${20} />Nutrition<${Icon} name="chevron-right" size=${20} /></button>`}
        <div class="recipe-kinds"><${Kind} image=${picture('categories', CATEGORIES[recipe.category] ? recipe.category : 'other')} onClick=${recipe.can_edit && (() => setOpen('category'))}>${CATEGORIES[recipe.category] ?? 'Other'}</${Kind}>
          ${recipe.diets.slice(0, 3).map((diet) => html`<${Kind} image=${picture('diets', diet)} onClick=${recipe.can_edit && (() => setOpen('diets'))}>${DIETS[diet]}</${Kind}>`)}
          ${(recipe.diets.length > 3 || (!recipe.diets.length && recipe.can_edit)) && html`<${Kind} onClick=${recipe.can_edit && (() => setOpen('diets'))}>${recipe.diets.length ? `${recipe.diets.length - 3} more` : 'Diets'}</${Kind}>`}</div>
        <div class="recipe-actions"><${Button} kind="main" icon="flame" onClick=${() => go(`/recipes/${id}/cook${told ? `?in=${told.language}` : ''}`)}>Start cooking</${Button}>
          <div class="rounds">${[['plan', 'calendar-days', 'Plan it', () => setOpen('plan')], ['folder', 'folder', 'Folder', () => setOpen('folders')], ['cooked', 'cooking-pot', 'I cooked it', cooked], ai && ['cheaper', 'piggy-bank', 'Cheaper', () => setOpen('cheaper'), 'Make it cheaper']].filter(Boolean)
            .map(([name, icon, label, run, title]) => html`<button type="button" class=${`round ${name}`} title=${title} onClick=${run}><span><${Icon} name=${icon} size=${24} /></span>${label}</button>`)}</div></div>
        ${recipe.my_note && html`<button type="button" class="my-note" onClick=${() => setOpen('note')}><${Icon} name="sticky-note" size=${18} /><${Words}>${recipe.my_note}</${Words}></button>`}
      </div></header>
    <div class="tabs"><${Segments} label="Part of the recipe" value=${tab} onChange=${setTab} options=${[['ingredients', 'shopping-basket', 'Ingredients'], ['steps', 'list-checks', 'Steps'], ['notes', 'sticky-note', 'Notes']].map(([part, icon, label]) => [part, html`<${Icon} name=${icon} size=${19} />${label}`])} /></div>
    <${LanguageSwitch} written=${original.language} reading=${reading} onMore=${() => setOpen('translate')} />
    <div class="recipe-body" data-tab=${tab}>
      <section class="ingredients" aria-label="Ingredients"><div class="ingredients-head"><h2>Ingredients</h2><${Servings} recipe=${recipe} factor=${factor} onChange=${setFactor} /></div>
        <${Segments} label="Measures" value=${measure} onChange=${saveUnits} options=${[['asWritten', 'As written'], ['metric', 'Metric'], ['us', 'US']]} />
        ${!recipe.ingredients.length && html`<p class="hint">No ingredients written down.${recipe.can_edit ? ' Did they send the recipe to you in a message? Copy it or take screenshots, and put it in here.' : ''}</p>
          ${recipe.can_edit && html`<p class="paste-it"><${Button} kind="main" icon="sticky-note" onClick=${() => setOpen('fill')}>Paste the recipe</${Button}></p>`}`}
        ${grouped(recipe.ingredients).map(([group, lines]) => html`${group && html`<${Words} as="h3">${group}</${Words}>`}<ul>${lines.map(([line, i]) => {
          const [much, what] = splitAmount(amount(line, i));
          return html`<li key=${i}><label><input type="checkbox" checked=${picked.has(i)} onChange=${() => setPicked((now) => { const next = new Set(now); next.has(i) ? next.delete(i) : next.add(i); return next; })} />
            <img src=${pictureOf(line, i)} alt="" loading="lazy" /><${Words} class="what">${what}</${Words}><b dir="auto">${neat(much)}</b></label></li>`; })}</ul>`)}
        ${recipe.ingredients.length > 0 && html`<${ToGroceries} recipe=${original} picked=${[...picked]} factor=${factor} language=${told?.language} done=${() => setPicked(new Set())} />`}
      </section>
      <section class="method" aria-label="Steps"><h2>Steps</h2>${moments.working ? html`<p class="finding"><span class="spin" />Finding each step in the video. You can keep reading.</p>` : moments.start && html`<button type="button" class="finding" onClick=${moments.start}><${Icon} name="play" size=${18} />Find each step in the video</button>`}${!recipe.steps.length && html`<p class="hint">No steps written down.${recipe.video ? ' The video shows how.' : ''}</p>`}
        ${grouped(recipe.steps).map(([group, lines]) => html`${group && html`<${Words} as="h3">${group}</${Words}>`}<ol>${lines.map(([line, i]) => html`<li key=${i} value=${i + 1}><p dir=${direction(steps[i])}>${inColour(steps[i], named[i])}</p>
          ${needs[i].map((need) => html`<span class="need"><img src=${pictures[need.line]} alt="" /><span>${neat(need.label)}</span></span>`)}<${SeeIt} small moment=${original.step_moments?.[i]} onClick=${() => setSeeing(i)} />${timesIn(line.text).slice(0, 3).map((seconds) => html`<${Button} small icon="timer" onClick=${() => startTimer(seconds, `Step ${i + 1}, ${recipe.title}`)}>Start ${shortTime(seconds)}</${Button}>`)}</li>`)}</ol>`)}</section>
      <section class="notes" aria-label="Notes">
        <${NutritionCard} estimate=${original.nutrition_estimate} written=${original.nutrition} factor=${factor} servings=${recipe.servings} working=${nutrition.working} onStart=${ai && nutrition.start} />
        ${recipe.notes && html`<div class="note-text"><h2>Notes</h2><${Words} as="p">${recipe.notes}</${Words}></div>`}
        <${Times} recipe=${recipe} onOpen=${setCook} />
        ${recipe.folders.length > 0 && html`<div class="in-folders"><h2>In your folders</h2><div class="pills">${recipe.folders.map((folder) => html`<a class="pill" href=${`/folders/${folder.id}`}><${Icon} name="folder" size=${17} /><span>${folder.name}</span></a>`)}</div></div>`}
        ${!recipe.can_edit && html`<p class="hint">This is ${recipe.owner_name}'s recipe. Save a copy to change it.</p>`}</section>
    </div>
    ${seeing != null && html`<${StepVideo} recipe=${original.id} video=${original.video} moment=${original.step_moments[seeing]} number=${seeing + 1} text=${showStep(recipe.steps[seeing].text, { factor, units: measure })} onClose=${() => setSeeing(null)} />`}
    ${cook && html`<${CookWindow} recipe=${original} cook=${cook} fresh=${cook.fresh} onClose=${() => setCook(null)} onChange=${(marks) => { if (marks) change((now) => ({ ...now, ...marks })); changed(); }} />`}
    ${open === 'folders' && html`<${Folders} recipe=${original} onClose=${close} onChange=${load} />`}
    ${open === 'plan' && html`<${PlanIt} recipe=${original} onClose=${close} />`}
    ${open === 'note' && html`<${Note} note=${recipe.my_note} onSave=${(note) => mark({ note })} onClose=${close} />`}
    ${open === 'share' && html`<${Share} recipe=${original} onClose=${close} onChange=${load} />`}
    ${open === 'translate' && html`<${Translate} recipe=${original} now=${told?.language} onPick=${(next) => { reading.show(next?.language ?? null, next); close(); }} onClose=${close} />`}
    ${open === 'cheaper' && html`<${Cheaper} recipe=${original} onClose=${close} onDone=${(next) => { change(next); changed(); close(); say('Swapped. The old lines are in Notes.'); }} />`}
    ${open === 'fill' && html`<${Fill} recipe=${original} onClose=${close} onDone=${(next) => { change(next); changed(); close(); }} />`}
    ${open === 'category' && html`<${PickCategory} recipe=${original} onClose=${close} onDone=${(next) => { change((now) => ({ ...now, ...next })); changed(); close(); load(); }} />`}
    ${open === 'diets' && html`<${PickDiets} recipe=${original} onClose=${close} onDone=${(next) => { change((now) => ({ ...now, ...next })); changed(); close(); }} />`}
    ${open === 'video' && html`<${Confirm} title="Delete the video?" action="Delete video" onClose=${close} onConfirm=${async () => { await api.delete(`${path}/video`); await load(); changed(); }}>The recipe stays. The saved video is removed and can't be brought back.</${Confirm}>`}
    ${open === 'delete' && html`<${Confirm} title="Delete this recipe?" action="Delete recipe" onClose=${close} onConfirm=${async () => { await api.delete(path); changed(); go('/', { replace: true }); say('Recipe deleted.'); }}>“${recipe.title}” goes for good, with its photo and video.</${Confirm}>`}
  </article>`;
}

/** A step's words, with the foods in it in colour. */
const inColour = (text, foods) => [...foods.flatMap((food, i) => [text.slice(foods[i - 1]?.end ?? 0, food.start), html`<b>${text.slice(food.start, food.end)}</b>`]), text.slice(foods.at(-1)?.end ?? 0)];

/** What kind of dish it is, or a diet it fits: a picture and its name. A button when you may change it. */
const Kind = ({ image, onClick, children }) => html`<${onClick ? 'button' : 'span'} type=${onClick ? 'button' : undefined} class=${image ? 'kind-tag' : 'kind-tag quiet'} onClick=${onClick || undefined}>${image && html`<img src=${image} alt="" />`}${children}</${onClick ? 'button' : 'span'}>`;

function ToGroceries({ recipe, picked, factor, language, done }) {
  const lists = useData('/api/lists');
  const [choosing, setChoosing] = useState(false);
  const add = async (list) => {
    setChoosing(false);
    const answer = await attempt(() => api.post(`/api/lists/${list.id}/recipes`, { recipe_id: recipe.id, factor, indexes: picked.length ? picked : null, language }));
    if (!answer) return;
    done();
    say(`${count(answer.added, 'item')} put on ${list.name}.${stayedOff(answer.at_home)}`, { label: 'Open', to: '/groceries' });
  };
  const all = lists.data ?? [];
  return html`<div class="to-groceries"><${Button} icon="shopping-basket" disabled=${!all.length} onClick=${() => (all.length > 1 ? setChoosing(true) : add(all[0]))}>${picked.length ? `Add ${picked.length} to groceries` : 'Add all to groceries'}</${Button}>
    ${choosing && html`<${Dialog} title="Which list?" onClose=${() => setChoosing(false)}><div class="pick-list">${all.map((list) => html`<button type="button" onClick=${() => add(list)}><${Icon} name="shopping-basket" /><span>${list.name}</span><small>${count(list.open_count, 'item')}</small></button>`)}</div></${Dialog}>`}</div>`;
}

function Folders({ recipe, onClose, onChange }) {
  const { data: folders, load } = useData('/api/folders');
  const [inside, setInside] = useState(new Set(recipe.folders.map((f) => f.id)));
  const [name, setName] = useState('');
  const copies = useRef(new Map()); // folder → your own copy that went in, when the recipe is someone else's
  const flip = (folder) => attempt(async () => {
    const was = inside.has(folder.id);
    if (was) await api.delete(`/api/folders/${folder.id}/recipes/${copies.current.get(folder.id) ?? recipe.id}`);
    else {
      const put = await api.post(`/api/folders/${folder.id}/recipes`, { recipe_id: recipe.id });
      if (put.copied) { copies.current.set(folder.id, put.recipe_id); changed(); say(`This is ${recipe.owner_name}'s recipe, so your own copy is in ${folder.name}.`); }
    }
    setInside((now) => { const next = new Set(now); was ? next.delete(folder.id) : next.add(folder.id); return next; });
    onChange();
  });
  const create = async (event) => {
    event.preventDefault();
    if (!name.trim()) return;
    const folder = await attempt(() => api.post('/api/folders', { name }));
    if (!folder) return;
    setName('');
    await flip(folder);
    load();
  };
  return html`<${Dialog} title="Folders" onClose=${onClose} actions=${html`<${Button} kind="main" onClick=${onClose}>Done</${Button}>`}>
    ${folders ? html`<div class="pick-list">${folders.map((folder) => html`<button type="button" key=${folder.id} aria-pressed=${inside.has(folder.id) ? 'true' : 'false'} onClick=${() => flip(folder)}><${Icon} name="folder" /><span>${folder.name}</span>
      ${inside.has(folder.id) && html`<${Icon} name="check" class="on" />`}</button>`)}${!folders.length && html`<p class="hint">No folders yet. Make the first one here.</p>`}</div>` : html`<${Spinner} />`}
    <form class="add-row" onSubmit=${create}><input value=${name} onInput=${(event) => setName(event.target.value)} placeholder="New folder" aria-label="Name of a new folder" maxlength="80" /><${Button} type="submit" icon="plus">Make</${Button}></form></${Dialog}>`;
}

function PlanIt({ recipe, onClose }) {
  const today = new Date();
  const [day, setDay] = useState(dayKey(today));
  const [slot, setSlot] = useState('Dinner');
  const add = async () => {
    const answer = await attempt(() => api.post('/api/plan', { day, slot, recipe_id: recipe.id }));
    if (!answer) return;
    onClose();
    say(`Planned for ${slot.toLowerCase()}.`, { label: 'See the plan', to: '/plan' });
  };
  return html`<${Dialog} title="Plan it" onClose=${onClose} actions=${html`<${Button} kind="main" onClick=${add}>Put it on the plan</${Button}>`}>
    <div class="choices"><h3>Day</h3><div>${Array.from({ length: 8 }, (_, i) => addDays(today, i)).map((date, i) => html`<${Pill} on=${day === dayKey(date)} onClick=${() => setDay(dayKey(date))}>${i === 0 ? 'Today' : i === 1 ? 'Tomorrow' : dayLabel(date)}</${Pill}>`)}</div></div>
    <div class="choices"><h3>Meal</h3><div>${SLOTS.map((name) => html`<${Pill} on=${slot === name} onClick=${() => setSlot(name)}>${name}</${Pill}>`)}</div></div>
    <${Field} label="Another day" type="date" value=${day} onInput=${(value) => value && setDay(value)} /></${Dialog}>`;
}

function Note({ note, onSave, onClose }) {
  const [text, setText] = useState(note ?? '');
  return html`<${Dialog} title="Your note" onClose=${onClose} actions=${html`<${Button} kind="main" onClick=${async () => { await onSave(text); onClose(); }}>Save note</${Button}>`}>
    <${Field} label="Only you see this" area rows="5" value=${text} onInput=${setText} placeholder="Less salt next time" autofocus /></${Dialog}>`;
}

function Share({ recipe, onClose, onChange }) {
  const [link, setLink] = useState(null);
  const asked = useRef(false);
  useEffect(() => {
    if (recipe.share_token && !asked.current) { asked.current = true; make(); }
  }, []);
  const make = () => attempt(async () => { setLink((await api.post(`/api/recipes/${recipe.id}/share`)).url); onChange(); });
  const stop = () => attempt(async () => { await api.delete(`/api/recipes/${recipe.id}/share`); onChange(); onClose(); say('The link stopped working.'); });
  return html`<${Dialog} title="Share this recipe" onClose=${onClose}>
    ${!recipe.can_edit && !recipe.share_token ? html`<p>This is ${recipe.owner_name || 'someone else'}'s recipe, so only they can make a link to it. Save a copy to your recipes, and share that.</p>`
      : link ? html`<p>Anyone with this link can read the recipe, without an account.</p><div class="copy"><input readonly value=${link} aria-label="Link" onFocus=${(event) => event.target.select()} />
        <${Button} kind="main" icon="copy" onClick=${async () => say(await copyText(link) ? 'Link copied.' : 'Select the link and copy it.')}>Copy</${Button}></div>
      ${recipe.can_edit && html`<${Button} kind="plain" onClick=${stop}>Stop sharing</${Button}>`}`
      : html`<p>Make a link that anyone can open to read this recipe. Your other recipes stay private, and you can stop sharing at any time.</p><${Button} kind="main" icon="link" onClick=${make}>Make a link</${Button}>`}</${Dialog}>`;
}

function Translate({ recipe, now, onPick, onClose }) {
  const { data } = useData('/api/languages');
  const [busy, setBusy] = useState(null);
  const pick = async (language) => {
    setBusy(language);
    const told = recipe.told?.[language] ?? await attempt(() => api.post(`/api/recipes/${recipe.id}/translate`, { language }));
    setBusy(null);
    if (told) onPick({ ...told, language });
  };
  const own = (code, name) => { try { return new Intl.DisplayNames([code], { type: 'language' }).of(code); } catch { return name; } };
  return html`<${Dialog} title="Translate" onClose=${onClose}><p>The recipe itself doesn't change. A translation is kept, so it opens at once next time.</p>
    ${now && html`<${Button} icon="undo-2" onClick=${() => onPick(null)}>Show the original</${Button}>`}
    ${data ? html`<div class="pick-list two">${Object.entries(data.languages).filter(([code]) => code !== recipe.language).map(([code, name]) => html`<button type="button" disabled=${busy} onClick=${() => pick(code)}><span><bdi class="cap">${own(code, name)}</bdi><small>${name.replace(/ \(.*/, '')}</small></span>
      ${busy === code ? html`<span class="spin" />` : recipe.translations.includes(code) && html`<${Icon} name="check" class="on" />`}</button>`)}</div>` : html`<${Spinner} />`}
    ${busy && html`<p class="hint">Translating. This can take half a minute.</p>`}</${Dialog}>`;
}

function Cheaper({ recipe, onClose, onDone }) {
  const [swaps, setSwaps] = useState(null);
  const [off, setOff] = useState(new Set());
  useEffect(() => {
    let here = true;
    attempt(() => api.post(`/api/recipes/${recipe.id}/cheaper`)).then((answer) => { if (here) answer ? setSwaps(answer.swaps) : onClose(); });
    return () => { here = false; };
  }, []);
  const wanted = (swaps ?? []).filter((swap) => !off.has(swap.index));
  const use = async () => {
    const mine = recipe.can_edit ? recipe : await attempt(() => api.post(`/api/recipes/${recipe.id}/copy`));
    const next = mine && await attempt(() => api.post(`/api/recipes/${mine.id}/cheaper/apply`, { swaps: wanted }));
    if (!next) return;
    if (recipe.can_edit) { onDone(next); return; }
    changed();
    go(`/recipes/${next.id}`);
    say('Saved as your own copy, with the swaps.');
  };
  return html`<${Dialog} title="Make it cheaper" onClose=${onClose} actions=${swaps?.length > 0 && html`<${Button} kind="main" disabled=${!wanted.length}
      onClick=${use}>${recipe.can_edit ? 'Use' : 'Save a copy with'} ${count(wanted.length, 'swap')}</${Button}>`}>
    ${!swaps ? html`<${Spinner} /><p class="hint center">Looking for cheaper ingredients.</p>` : !swaps.length ? html`<${Empty} icon="piggy-bank" title="Already a cheap one">Nothing here has a cheaper swap worth making.</${Empty}>`
      : html`<div class="swaps">${swaps.map((swap) => html`<label key=${swap.index}><input type="checkbox" checked=${!off.has(swap.index)} onChange=${() => setOff((now) => { const next = new Set(now); next.has(swap.index) ? next.delete(swap.index) : next.add(swap.index); return next; })} />
        <span><s>${swap.original}</s><strong>${swap.replacement}</strong><small>${swap.reason}</small></span></label>`)}</div>`}</${Dialog}>`;
}

/** Puts a pasted recipe into this one, such as the one a creator sends to who comments. */
function Fill({ recipe, onClose, onDone }) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const path = `/api/recipes/${recipe.id}`;
  const putBack = () => attempt(async () => onDone(await api.put(path, Object.fromEntries(['title', 'description', 'servings', 'prep_minutes', 'cook_minutes', 'total_minutes', 'ingredients', 'steps', 'notes'].map((name) => [name, recipe[name]])))));
  const picker = useRef(null);
  const use = async (photos) => {
    setBusy(true);
    const next = await attempt(() => {
      if (!photos) return api.post(`${path}/fill`, { text });
      const form = new FormData();
      for (const photo of photos) form.append('files', photo);
      return api.post(`${path}/fill/photos`, form);
    });
    setBusy(false);
    if (!next) return;
    onDone(next);
    say(`Put in ${count(next.ingredients.length, 'ingredient')} and ${count(next.steps.length, 'step')}.`, (recipe.ingredients.length || recipe.steps.length) ? { label: 'Undo', run: putBack } : undefined);
  };
  return html`<${Dialog} title="Paste the recipe" onClose=${onClose} actions=${html`<${Button} kind="line" icon="image" disabled=${busy} onClick=${() => picker.current.click()}>Use screenshots</${Button}>
      <${Button} kind="main" disabled=${busy || !text.trim()} onClick=${() => use()}>${busy ? 'Reading it…' : 'Put it in'}</${Button}>`}>
    <input ref=${picker} type="file" accept="image/*" multiple hidden onChange=${(event) => { const photos = [...event.target.files].slice(0, 6); event.target.value = ''; if (photos.length) use(photos); }} />
    <p class="hint">The recipe they sent you, or the link to it. If the message can't be copied, pick up to 6 screenshots of it. The video and photo stay.</p>
    <${Field} label="The recipe" area rows="10" value=${text} onInput=${setText} autofocus /></${Dialog}>`;
}

function PickCategory({ recipe, onClose, onDone }) {
  const pick = (category) => attempt(async () => onDone(await api.put(`/api/recipes/${recipe.id}/category`, { category })));
  return html`<${Dialog} title="What kind of dish is it?" wide onClose=${onClose} actions=${recipe.category_from === 'you' && html`<${Button} kind="line" onClick=${() => pick('')}>Let Dishstash pick</${Button}>`}>
    <div class="pills">${Object.entries(CATEGORIES).map(([id, name]) => html`<${Pill} on=${recipe.category === id} image=${picture('categories', id)} onClick=${() => pick(id)}>${name}</${Pill}>`)}</div></${Dialog}>`;
}

function PickDiets({ recipe, onClose, onDone }) {
  const [on, setOn] = useState(new Set(recipe.diets));
  const save = (diets) => attempt(async () => onDone(await api.put(`/api/recipes/${recipe.id}/diets`, { diets })));
  const flip = (id) => setOn((now) => { const next = new Set(now); next.has(id) ? next.delete(id) : next.add(id); return next; });
  return html`<${Dialog} title="Which diets does it fit?" wide onClose=${onClose} actions=${recipe.can_edit && html`${recipe.diets_from === 'you' && html`<${Button} kind="line" onClick=${() => save(null)}>Let Dishstash pick</${Button}>`}<${Button} kind="main" onClick=${() => save([...on])}>Save</${Button}>`}>
    <div class="pills">${Object.entries(DIETS).map(([id, name]) => html`<${Pill} on=${on.has(id)} image=${picture('diets', id)} onClick=${() => recipe.can_edit && flip(id)}>${name}</${Pill}>`)}</div>
    <p class="hint">Worked out from the ingredients. With an allergy, always read the labels yourself.</p></${Dialog}>`;
}
