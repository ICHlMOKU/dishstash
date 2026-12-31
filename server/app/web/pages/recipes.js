// The first page, all recipes, folders by dish and diet: finding a recipe among a few or a thousand.
import { html, useEffect, useMemo, useRef, useState } from '../lib.js';
import { Button, Dialog, Empty, Glance, Icon, IconButton, PageHead, Photo, picture, Pill, Problem, RecipeGrid, Spinner, Words } from '../ui.js';
import { api, attempt, go, recipesChanged, session, useData } from '../store.js';
import { CATEGORIES, DIETS, DIET_MEANINGS, DIET_WARNINGS } from '../logic/data.js';
import { categoriesOf, count, dietsOf, minutesText, SOURCES } from '../logic/text.js';
import { PantryWindow } from './pantry.js';
import { openSave, JobStrip } from './save.js';
import { ServerUpdate } from './news.js';

const SORTS = { new: 'Newest first', old: 'Oldest first', az: 'A to Z', quick: 'Quickest first', cooked: 'Most cooked' };
const SHOWS = { favourite: ['heart', 'Favourites', (r) => r.favourite], video: ['circle-play', 'With video', (r) => r.has_video],
  quick: ['clock', '30 minutes or less', (r) => r.total_minutes > 0 && r.total_minutes <= 30] };
const FEW = 8;

function sorted(recipes, sort) {
  const list = [...recipes]; // the server gives the newest first
  if (sort === 'old') list.reverse();
  if (sort === 'az') list.sort((a, b) => a.title.localeCompare(b.title, undefined, { sensitivity: 'base', numeric: true }));
  if (sort === 'quick') list.sort((a, b) => (a.total_minutes || 1e9) - (b.total_minutes || 1e9));
  if (sort === 'cooked') list.sort((a, b) => b.cooked - a.cooked);
  return list;
}

const chosen = { home: { sort: 'new', show: null, from: null, q: '' }, all: { sort: 'az', show: null, from: null, dish: null, q: '' } };

/** What's picked on a page. It's still there when you come back from a recipe. */
function usePicks(page) {
  const [picks, setPicks] = useState(chosen[page]);
  return [picks, (next) => setPicks((was) => (chosen[page] = { ...was, ...next }))];
}

function Filter({ recipes, picks, pick, usual, onClose }) {
  const sources = [...new Set(recipes.map((r) => r.source_kind))];
  const row = (title, options, value, key, none) => html`<section class="choices"><h3>${title}</h3><div>${options.map(([id, name, icon]) => html`
    <${Pill} on=${value === id} icon=${icon} onClick=${() => pick({ [key]: value === id ? none : id })}>${name}</${Pill}>`)}</div></section>`;
  return html`<${Dialog} title="Filter and sort" onClose=${onClose} actions=${html`
      <${Button} kind="line" onClick=${() => pick({ show: null, from: null, dish: null, sort: usual })}>Clear</${Button}>
      <${Button} kind="main" onClick=${onClose}>Done</${Button}>`}>
    ${row('Show', Object.entries(SHOWS).map(([id, [icon, name]]) => [id, name, icon]), picks.show, 'show', null)}
    ${sources.length > 1 && row('Saved from', sources.map((id) => [id, SOURCES[id] ?? 'Website']), picks.from, 'from', null)}
    ${row('Sort by', Object.entries(SORTS), picks.sort, 'sort', usual)}
  </${Dialog}>`;
}

function Search({ value, onInput }) {
  const box = useRef();
  useEffect(() => {
    const slash = (event) => {
      if (event.key !== '/' || /INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName) || document.querySelector('dialog[open]')) return;
      event.preventDefault();
      box.current?.focus();
    };
    document.addEventListener('keydown', slash);
    return () => document.removeEventListener('keydown', slash);
  }, []);
  return html`<label class="search"><${Icon} name="search" size=${21} /><input ref=${box} type="search" placeholder="Search your recipes" aria-label="Search recipes or ingredients"
    value=${value} onInput=${(event) => onInput(event.target.value)} autocomplete="off" enterkeyhint="search" />
    ${value && html`<${IconButton} icon="x" label="Clear the search" size=${18} onClick=${() => { onInput(''); box.current?.focus(); }} />`}</label>`;
}

/** All recipes, and the ones that fit the search: the server looks through the ingredients too. */
function useRecipes(q) {
  const changed = recipesChanged.use();
  const all = useData('/api/recipes', changed);
  const [found, setFound] = useState(null);
  const words = q.trim();
  useEffect(() => {
    if (!words) { setFound(null); return undefined; }
    let here = true;
    const timer = setTimeout(() => attempt(async () => {
      const ids = new Set((await api.get(`/api/recipes?q=${encodeURIComponent(words)}`)).map((r) => r.id));
      if (here) setFound(ids);
    }), 180);
    return () => { here = false; clearTimeout(timer); };
  }, [words, changed]);
  const recipes = words && found ? all.data?.filter((r) => found.has(r.id)) : all.data;
  return { ...all, recipes, searching: Boolean(words) };
}

const fits = (picks) => (r) => (!picks.show || SHOWS[picks.show][2](r)) && (!picks.from || r.source_kind === picks.from) && (!picks.dish || r.category === picks.dish);
const pickedWords = (picks, usual) => [picks.show && SHOWS[picks.show][1], picks.from && (SOURCES[picks.from] ?? 'Website'), picks.sort !== usual && SORTS[picks.sort]].filter(Boolean);

function Latest({ recipe }) {
  return html`<a class="latest" href=${`/recipes/${recipe.id}`}>
    <span class="latest-back"><${Photo} src=${recipe.image} eager /></span>
    <span class="latest-photo"><${Photo} src=${recipe.image} eager /></span>
    <span class="latest-words"><em>Just saved</em><${Words} as="strong">${recipe.title}</${Words}>
      <span class="latest-facts">${minutesText(recipe.total_minutes) && html`<span><${Icon} name="clock" size=${18} />${minutesText(recipe.total_minutes)}</span>`}
        ${recipe.has_video && html`<span><${Icon} name="circle-play" size=${18} />Video</span>`}</span>
      <span class="button main latest-open">See the recipe</span></span></a>`;
}

export function Home({ hint }) {
  const [picks, pick] = usePicks('home');
  const [filtering, setFiltering] = useState(false);
  const { data: all, recipes, problem, load, searching } = useRecipes(picks.q);
  const picked = pickedWords(picks, 'new');
  const shown = useMemo(() => recipes && sorted(recipes.filter(fits(picks)), picks.sort), [recipes, picks]);
  useEffect(() => { document.title = 'Dishstash'; }, []);
  if (!all) return problem ? html`<${Problem} problem=${problem} again=${load} />` : html`<${Spinner} />`;
  if (!all.length) {
    return html`<div class="page home"><h1>Recipes</h1><${ServerUpdate} /><${JobStrip} />${hint}<${Empty} icon="cooking-pot" title="Save your first recipe" action=${html`<${Button} kind="main" icon="plus" onClick=${() => openSave()}>Save a recipe</${Button}>`}>
      Paste a link from Instagram, TikTok, YouTube or any website, and Dishstash turns it into a clean recipe.</${Empty}></div>`;
  }
  const plain = !searching && !picked.length;
  const latest = plain && all.length > 1 ? all.find((r) => r.image) : null;
  const rest = shown.filter((r) => r !== latest);
  const listed = plain ? rest.slice(0, FEW) : rest;
  return html`<div class="page home"><h1>Recipes</h1>
    ${latest && html`<${Latest} recipe=${latest} />`}
    <div class="find"><${Search} value=${picks.q} onInput=${(q) => pick({ q })} />
      <${IconButton} icon="sliders-horizontal" label="Filter and sort" class=${`big ${picked.length ? 'on' : ''}`} onClick=${() => setFiltering(true)} /></div>
    <${ServerUpdate} /><${JobStrip} />${plain && hint}
    <div class="section-head"><h2>${picked.length ? picked.join(', ') : searching ? 'Found' : rest.length > FEW ? 'Saved lately' : 'Your recipes'}</h2>
      ${picked.length ? html`<${Button} small icon="x" onClick=${() => pick({ show: null, from: null, sort: 'new' })}>Show all</${Button}>`
        : !searching && html`<${Button} small icon="refrigerator" href="/at-home">What's at home?</${Button}>`}</div>
    ${listed.length ? html`<${RecipeGrid} recipes=${listed} />` : html`<${Empty} icon="search" title=${searching ? 'Nothing found' : 'Nothing fits this filter'}>${searching ? 'Try another word, or one ingredient.' : 'Pick fewer things, or show all recipes.'}</${Empty}>`}
    ${plain && rest.length > FEW && html`<div class="see-all"><${Button} kind="line" href="/recipes">See all ${count(all.length, 'recipe')}</${Button}></div>`}
    ${filtering && html`<${Filter} recipes=${all} picks=${picks} pick=${pick} usual="new" onClose=${() => setFiltering(false)} />`}
  </div>`;
}

/** Every letter the names start with, at the edge of the page: one click gets you there. */
function Letters({ groups }) {
  if (groups.length < 4) return null;
  const jump = (letter) => document.getElementById(`letter-${letter}`)?.scrollIntoView({ block: 'start' });
  const drag = (event) => {
    const under = document.elementFromPoint(event.clientX, event.clientY)?.closest?.('.letters button');
    if (under) jump(under.dataset.letter);
  };
  return html`<nav class="letters" aria-label="Jump to a letter" onPointerDown=${(event) => { event.target.releasePointerCapture?.(event.pointerId); drag(event); }}
    onPointerMove=${(event) => event.buttons && drag(event)}>${groups.map(([letter]) => html`<button type="button" data-letter=${letter} onClick=${() => jump(letter)}>${letter}</button>`)}</nav>`;
}

const PAGE = 60;

export function AllRecipes() {
  const [picks, pick] = usePicks('all');
  const [filtering, setFiltering] = useState(false);
  const { data: all, recipes, problem, load, searching } = useRecipes(picks.q);
  const shown = useMemo(() => recipes && sorted(recipes.filter(fits(picks)), picks.sort), [recipes, picks]);
  const byLetter = picks.sort === 'az' && !searching;
  const groups = useMemo(() => {
    const out = [];
    for (const recipe of byLetter && shown ? shown : []) {
      const first = recipe.title.trim().normalize('NFD')[0]?.toUpperCase() ?? '#';
      const letter = /\p{L}/u.test(first) ? first : '#';
      if (out.at(-1)?.[0] !== letter) out.push([letter, []]);
      out.at(-1)[1].push(recipe);
    }
    // names starting with an accent or a digit can come back later: one group for each letter
    const joined = new Map();
    for (const [letter, list] of out) joined.set(letter, [...(joined.get(letter) ?? []), ...list]);
    return [...joined];
  }, [shown, byLetter]);
  if (!all) return problem ? html`<${Problem} problem=${problem} again=${load} />` : html`<${Spinner} />`;
  const picked = pickedWords(picks, 'az');
  return html`<div class="page all"><${PageHead} title="All recipes" note=${count(shown.length, 'recipe')} />
    <div class="find"><${Search} value=${picks.q} onInput=${(q) => pick({ q })} />
      <${IconButton} icon="sliders-horizontal" label="Filter and sort" class=${`big ${picked.length ? 'on' : ''}`} onClick=${() => setFiltering(true)} /></div>
    <div class="pills scroll">${categoriesOf(all).map(([id, n]) => html`<${Pill} key=${id} on=${picks.dish === id} image=${picture('categories', id)} count=${n}
      onClick=${() => pick({ dish: picks.dish === id ? null : id })}>${CATEGORIES[id]}</${Pill}>`)}</div>
    ${picked.length > 0 && html`<div class="section-head"><h2>${picked.join(', ')}</h2><${Button} small icon="x" onClick=${() => pick({ show: null, from: null, sort: 'az' })}>Show all</${Button}></div>`}
    ${!shown.length ? html`<${Empty} icon="search" title="Nothing found">Try another word, or pick fewer things.</${Empty}>`
      : byLetter ? html`${groups.map(([letter, list]) => html`<section class="letter" id=${`letter-${letter}`} key=${letter}><h2>${letter}</h2><${RecipeGrid} recipes=${list} /></section>`)}<${Letters} groups=${groups} />`
      : html`<${More} recipes=${shown} />`}
    ${filtering && html`<${Filter} recipes=${all} picks=${picks} pick=${pick} usual="az" onClose=${() => setFiltering(false)} />`}
  </div>`;
}

/** A long list, drawn a piece at a time as you scroll. */
function More({ recipes, extra }) {
  const [until, setUntil] = useState(PAGE);
  const end = useRef();
  useEffect(() => {
    const watch = new IntersectionObserver(([entry]) => entry.isIntersecting && setUntil((n) => n + PAGE), { rootMargin: '900px' });
    if (end.current) watch.observe(end.current);
    return () => watch.disconnect();
  }, [until < recipes.length]);
  return html`<${RecipeGrid} recipes=${recipes.slice(0, until)} extra=${extra} />${until < recipes.length && html`<div ref=${end} class="more" />`}`;
}

/** The recipes of one kind of dish or one diet, narrowed down with the other. */
export function Sorted({ dish, diet }) {
  const changed = recipesChanged.use();
  const { data: all, problem, load } = useData('/api/recipes', changed);
  const [other, setOther] = useState(null);
  if (!all) return problem ? html`<${Problem} problem=${problem} again=${load} />` : html`<${Spinner} />`;
  const mine = all.filter((r) => (dish ? r.category === dish : r.diets?.includes(diet)));
  const pills = dish ? dietsOf(mine).filter(([, n]) => n) : categoriesOf(mine);
  const shown = mine.filter((r) => !other || (dish ? r.diets?.includes(other) : r.category === other));
  const name = dish ? CATEGORIES[dish] : DIETS[diet];
  return html`<div class="page"><${PageHead} title=${name} back="/folders" backLabel="Folders" note=${mine.length ? count(shown.length, 'recipe') : ''} />
    ${pills.length > 1 && html`<div class="pills scroll">${pills.map(([id, n]) => html`<${Pill} key=${id} on=${other === id} image=${picture(dish ? 'diets' : 'categories', id)} count=${n}
      onClick=${() => setOther(other === id ? null : id)}>${(dish ? DIETS : CATEGORIES)[id]}</${Pill}>`)}</div>`}
    ${diet && mine.length > 0 && DIET_WARNINGS[diet] && html`<p class="caution">${DIET_WARNINGS[diet]}</p>`}
    ${shown.length ? html`<${More} recipes=${shown} />` : html`<${Empty} title=${`No ${name.toLowerCase()} recipes yet`}>${diet ? `What fits: ${DIET_MEANINGS[diet]}` : 'Recipes land here by themselves when you save them.'}</${Empty}>`}</div>`;
}

/** What can be cooked with what's in the kitchen. */
export function AtHome() {
  const [have, setHave] = useState(() => { try { return JSON.parse(sessionStorage.getItem('at-home')) ?? []; } catch { return []; } });
  const [text, setText] = useState('');
  const [found, setFound] = useState(null);
  const [always, setAlways] = useState(false);
  const keep = (next) => {
    setHave(next);
    sessionStorage.setItem('at-home', JSON.stringify(next));
  };
  useEffect(() => {
    if (!have.length) { setFound(null); return; }
    attempt(async () => setFound((await api.post('/api/recipes/cookable', { have })).recipes));
  }, [have]);
  const add = (event) => {
    event.preventDefault();
    const words = text.split(/,|\n|\band\b|;/i).map((word) => word.trim()).filter(Boolean);
    if (words.length) keep([...new Set([...have, ...words])]);
    setText('');
  };
  return html`<div class="page"><${PageHead} title="What's at home?" back="/" backLabel="Recipes" note="Type what you have, and see which of your recipes fit, fewest missing first." />
    <form class="add-row" onSubmit=${add}><input value=${text} onInput=${(event) => setText(event.target.value)} placeholder="Chicken, rice, onions" aria-label="What you have at home" autofocus />
      <${Button} kind="main" type="submit" onClick=${undefined}>Add</${Button}></form>
    ${have.length > 0 && html`<div class="pills">${have.map((word) => html`<button type="button" class="pill" key=${word} onClick=${() => keep(have.filter((w) => w !== word))} aria-label=${`Remove ${word}`}><span>${word}</span><${Icon} name="x" size=${15} /></button>`)}</div>`}
    ${found && (found.length ? html`<div class="rows">${found.map((recipe) => html`<a class="row" key=${recipe.id} href=${`/recipes/${recipe.id}`}><${Photo} src=${recipe.image} />
        <span><${Words} as="strong">${recipe.title}</${Words}><small class=${recipe.missing.length ? '' : 'good'}>${recipe.missing.length ? `Missing ${recipe.missing.length}: ${recipe.missing.slice(0, 5).join(', ')}${recipe.missing.length > 5 ? '…' : ''}` : 'You have everything'}</small></span>
        <${Glance} recipe=${recipe} /></a>`)}</div>` : html`<${Empty} icon="refrigerator" title="Nothing fits yet">Add a few more things you have.</${Empty}>`)}
    ${!have.length && html`<${Empty} icon="refrigerator" title="Start with one ingredient">What you always have doesn't need to be typed.</${Empty}>`}
    <p class="always-line"><button type="button" class="always" onClick=${() => setAlways(true)}><${Icon} name="house" size=${18} />Change what's always at home</button></p>
    ${always && html`<${PantryWindow} onClose=${() => { setAlways(false); setHave((now) => [...now]); }} />`}</div>`;
}
