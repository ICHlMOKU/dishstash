// Your own folders, then everything sorted by kind of dish and by diet.
import { html, useRef, useState } from '../lib.js';
import { Button, Confirm, Dialog, Empty, Field, Icon, IconButton, Menu, PageHead, Photo, picture, Problem, RecipeGrid, Spinner } from '../ui.js';
import { api, attempt, go, recipesChanged, say, session, useData } from '../store.js';
import { CATEGORIES, DIETS } from '../logic/data.js';
import { categoriesOf, count, dietsOf } from '../logic/text.js';
import { openSave } from './save.js';
import { People } from './people.js';
import { printIt } from './print.js';

export function NameWindow({ title, label, value = '', action, onSave, onClose }) {
  const [name, setName] = useState(value);
  const save = async () => { if (name.trim() && await attempt(async () => { await onSave(name.trim()); return true; })) onClose(); };
  return html`<${Dialog} title=${title} onClose=${onClose} actions=${html`<${Button} kind="main" disabled=${!name.trim()} onClick=${save}>${action}</${Button}>`}>
    <${Field} label=${label} value=${name} onInput=${setName} maxlength="80" autofocus onKeyDown=${(event) => event.key === 'Enter' && save()} /></${Dialog}>`;
}

export function Folders() {
  const changed = recipesChanged.use();
  const folders = useData('/api/folders', changed);
  const recipes = useData('/api/recipes', changed);
  const [making, setMaking] = useState(false);
  if (!folders.data || !recipes.data) {
    const problem = folders.problem ?? recipes.problem;
    return problem ? html`<${Problem} problem=${problem} again=${() => { folders.load(); recipes.load(); }} />` : html`<${Spinner} />`;
  }
  const tile = (kind, id, name, n, to) => html`<a class=${`kind ${n ? '' : 'none'}`} key=${id} href=${to}><img src=${picture(kind, id)} alt="" loading="lazy" /><span>${name}</span><b>${n}</b></a>`;
  return html`<div class="page"><${PageHead} title="Folders"><${Button} icon="folder-plus" onClick=${() => setMaking(true)}>New folder</${Button}></${PageHead}>
    ${folders.data.length ? html`<div class="folders">${folders.data.map((folder) => html`<a class="folder" key=${folder.id} href=${`/folders/${folder.id}`}><${Photo} src=${folder.covers[0]} /><strong>${folder.name}</strong>
        <small>${count(folder.recipe_count, 'recipe')}${folder.shared && html`<${Icon} name="users" size=${15} /><span class="sr">Shared</span>`}${!folder.is_owner ? ` by ${folder.owner_name}` : ''}</small></a>`)}</div>`
      : html`<p class="hint">Folders are yours to fill: Sunday dinners, things to try, a trip. You can share one with family.</p>`}
    <h2 class="part">By dish</h2><div class="kinds">${categoriesOf(recipes.data).map(([id, n]) => tile('categories', id, CATEGORIES[id], n, `/dish/${id}`))}</div>
    <h2 class="part">By diet</h2><div class="kinds">${dietsOf(recipes.data).map(([id, n]) => tile('diets', id, DIETS[id], n, `/diet/${id}`))}</div>
    ${making && html`<${NameWindow} title="New folder" label="Name" action="Make folder" onClose=${() => setMaking(false)} onSave=${async (name) => { const folder = await api.post('/api/folders', { name }); folders.load(); go(`/folders/${folder.id}`); }} />`}</div>`;
}

export function Folder({ id }) {
  const changed = recipesChanged.use();
  const path = `/api/folders/${id}`;
  const { data: folder, problem, load } = useData(path, changed);
  const [open, setOpen] = useState(null);
  if (!folder) return problem ? html`<${Problem} problem=${problem} again=${load} />` : html`<${Spinner} />`;
  const owner = folder.role === 'owner';
  const me = session.get().user.id;
  const takeOut = (recipe) => attempt(async () => {
    await api.delete(`${path}/recipes/${recipe.id}`);
    load();
    say(`Taken out of ${folder.name}.`, recipe.owner_id === me && { label: 'Undo', run: () => attempt(async () => { await api.post(`${path}/recipes`, { recipe_id: recipe.id }); load(); }) });
  });
  return html`<div class="page"><${PageHead} title=${folder.name} back="/folders" backLabel="Folders" note=${`${count(folder.recipes.length, 'recipe')}${folder.members.length > 1 ? `, shared with ${folder.members.filter((m) => m.id !== me).map((m) => m.display_name).join(', ')}` : ''}`}>
      <${Button} icon="plus" onClick=${() => setOpen('add')}>Add recipes</${Button}><${Button} icon="user-plus" onClick=${() => setOpen('people')}>Share</${Button}>
      <${Menu} items=${[folder.recipes.length > 0 && { icon: 'printer', label: 'Print as a cookbook', run: () => printIt(() => api.get(`${path}/print`)) }, ...(owner ? [{ icon: 'pencil', label: 'Rename', run: () => setOpen('rename') }, { icon: 'trash-2', label: 'Delete folder', danger: true, run: () => setOpen('delete') }] : [{ icon: 'log-out', label: 'Leave this folder', danger: true, run: () => setOpen('leave') }])]} /></${PageHead}>
    ${folder.recipes.length ? html`<${RecipeGrid} recipes=${folder.recipes} extra=${(recipe) => recipe.can_remove && html`<${IconButton} icon="x" size=${16} class="take-out" label="Take it out of this folder" onClick=${() => takeOut(recipe)} />`} />`
      : html`<${Empty} icon="folder" title="Nothing in here yet" action=${html`<${Button} kind="main" icon="plus" onClick=${() => setOpen('add')}>Add recipes</${Button}>`}>Pick from your recipes, or save a new one straight into it.</${Empty}>`}
    ${open === 'add' && html`<${AddRecipes} folder=${folder} onClose=${() => { setOpen(null); load(); }} />`}
    ${open === 'people' && html`<${People} what="folder" path=${path} thing=${folder} onClose=${() => setOpen(null)} onChange=${load} />`}
    ${open === 'rename' && html`<${NameWindow} title="Rename folder" label="Name" value=${folder.name} action="Save" onClose=${() => setOpen(null)} onSave=${async (name) => { await api.put(path, { name }); load(); }} />`}
    ${open === 'delete' && html`<${Confirm} title="Delete this folder?" action="Delete folder" onClose=${() => setOpen(null)} onConfirm=${async () => { await api.delete(path); go('/folders', { replace: true }); }}>The recipes in it stay with whoever saved them.</${Confirm}>`}
    ${open === 'leave' && html`<${Confirm} title="Leave this folder?" action="Leave" onClose=${() => setOpen(null)} onConfirm=${async () => { await api.delete(`${path}/members/${me}`); go('/folders', { replace: true }); }}>You won't see ${folder.name} any more. ${folder.members[0].display_name} can invite you again.</${Confirm}>`}</div>`;
}

/** Ticks recipes for a folder, or picks one for a meal. */
export function RecipePicker({ picked, onPick }) {
  const { data } = useData('/api/recipes?scope=all'); // yours, and those in folders shared with you
  const [q, setQ] = useState('');
  if (!data) return html`<${Spinner} />`;
  const words = q.toLowerCase().split(/\s+/).filter(Boolean);
  const shown = data.filter((r) => words.every((word) => r.title.toLowerCase().includes(word))).slice(0, 100);
  return html`<label class="search small"><${Icon} name="search" size=${18} /><input type="search" value=${q} onInput=${(event) => setQ(event.target.value)} placeholder="Search your recipes" aria-label="Search your recipes" autofocus /></label>
    <div class="pick-list pictures">${shown.map((recipe) => html`<button type="button" key=${recipe.id} aria-pressed=${picked ? (picked.has(recipe.id) ? 'true' : 'false') : undefined} onClick=${() => onPick(recipe)}><${Photo} src=${recipe.image} /><span dir="auto">${recipe.title}</span>${picked?.has(recipe.id) && html`<${Icon} name="check" class="on" />`}</button>`)}
      ${!shown.length && html`<p class="hint">No recipe has that in its name.</p>`}</div>`;
}

function AddRecipes({ folder, onClose }) {
  const [inside, setInside] = useState(new Set(folder.recipes.map((r) => r.id)));
  const copies = useRef(new Map()); // someone else's recipe → your own copy, which is what goes in
  const flip = (recipe) => attempt(async () => {
    const was = inside.has(recipe.id);
    if (was) await api.delete(`/api/folders/${folder.id}/recipes/${copies.current.get(recipe.id) ?? recipe.id}`);
    else {
      const put = await api.post(`/api/folders/${folder.id}/recipes`, { recipe_id: recipe.id });
      if (put.copied) { copies.current.set(recipe.id, put.recipe_id); recipesChanged.set((n) => n + 1); say(`Your own copy of ${recipe.title} is in ${folder.name}.`); }
    }
    setInside((now) => { const next = new Set(now); was ? next.delete(recipe.id) : next.add(recipe.id); return next; });
  });
  return html`<${Dialog} title=${`Add to ${folder.name}`} onClose=${onClose} actions=${html`<${Button} kind="plain" icon="plus" onClick=${() => { onClose(); openSave({ folder: folder.id }); }}>Save a new one</${Button}><${Button} kind="main" onClick=${onClose}>Done</${Button}>`}>
    <${RecipePicker} picked=${inside} onPick=${flip} /></${Dialog}>`;
}
