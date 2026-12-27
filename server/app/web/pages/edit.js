// Writing a recipe, or changing one.
import { html, useEffect, useRef, useState } from '../lib.js';
import { Button, Field, PageHead, Photo, Problem, Spinner } from '../ui.js';
import { api, attempt, back, go, recipesChanged, say, useData } from '../store.js';
import { linesToText, textToLines } from '../logic/text.js';

const number = (text) => { const n = parseInt(text, 10); return n > 0 ? n : null; };

export function Edit({ id, folder }) {
  const { data, problem, load } = useData(id ? `/api/recipes/${id}` : null);
  if (id && !data) return problem ? html`<${Problem} problem=${problem} again=${load} />` : html`<${Spinner} />`;
  return html`<${Form} key=${id ?? 'new'} recipe=${data} folder=${folder} />`;
}

function Form({ recipe, folder }) {
  const [form, setForm] = useState(() => ({
    title: recipe?.title ?? '', description: recipe?.description ?? '', servings: `${recipe?.servings ?? ''}`, prep: `${recipe?.prep_minutes ?? ''}`, cook: `${recipe?.cook_minutes ?? ''}`,
    ingredients: linesToText(recipe?.ingredients ?? []), steps: linesToText(recipe?.steps ?? []).replace(/\n+/g, '\n\n'), notes: recipe?.notes ?? '', source: recipe?.source_url ?? '',
  }));
  const [photo, setPhoto] = useState(null); // a new file, or false for none
  const [preview, setPreview] = useState(recipe?.image);
  const files = useRef();
  const saved = useRef(false);
  const start = useRef(JSON.stringify(form));
  const dirty = JSON.stringify(form) !== start.current || photo !== null;
  const set = (name) => (value) => setForm((now) => ({ ...now, [name]: value }));
  useEffect(() => {
    if (!photo) return undefined;
    const url = URL.createObjectURL(photo);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [photo]);
  useEffect(() => {
    const leaving = (event) => { if (dirty && !saved.current) event.preventDefault(); };
    addEventListener('beforeunload', leaving);
    return () => removeEventListener('beforeunload', leaving);
  }, [dirty]);
  const save = async () => {
    if (!form.title.trim()) { say('Give the recipe a name.'); return; }
    const prep_minutes = number(form.prep);
    const cook_minutes = number(form.cook);
    const body = { title: form.title.trim(), description: form.description.trim(), servings: number(form.servings), prep_minutes, cook_minutes,
      ingredients: textToLines(form.ingredients), steps: textToLines(form.steps), notes: form.notes.trim(), source_url: form.source.trim() };
    const done = await attempt(async () => {
      // total time follows prep and cook; a recipe that only ever had a total keeps it
      const kept = recipe ? await api.put(`/api/recipes/${recipe.id}`, { ...body, total_minutes: prep_minutes || cook_minutes ? null : recipe.total_minutes })
        : await api.post('/api/recipes', { ...body, folder_id: folder ? Number(folder) : null });
      if (photo) {
        const data = new FormData();
        data.append('file', photo);
        await api.post(`/api/recipes/${kept.id}/image`, data);
      } else if (photo === false && recipe?.image) await api.delete(`/api/recipes/${kept.id}/image`);
      return kept;
    });
    if (!done) return;
    saved.current = true;
    recipesChanged.set((n) => n + 1);
    if (recipe) back(`/recipes/${recipe.id}`); else go(`/recipes/${done.id}`, { replace: true });
    say('Saved.');
  };
  return html`<div class="page edit"><${PageHead} title=${recipe ? 'Edit recipe' : 'New recipe'}><${Button} kind="line" onClick=${() => back(recipe ? `/recipes/${recipe.id}` : '/')}>Cancel</${Button}><${Button} kind="main" onClick=${save}>Save</${Button}></${PageHead}>
    <div class="edit-form"><div class="edit-side"><${Photo} src=${preview} /><div class="edit-photo"><${Button} icon="camera" onClick=${() => files.current.click()}>${preview ? 'Change photo' : 'Add a photo'}</${Button}>
        ${preview && html`<${Button} kind="plain" onClick=${() => { setPhoto(recipe?.image ? false : null); setPreview(null); }}>Remove</${Button}>`}</div>
        <input ref=${files} type="file" accept="image/*" hidden onChange=${(event) => { if (event.target.files[0]) setPhoto(event.target.files[0]); event.target.value = ''; }} />
        <div class="three"><${Field} label="Serves" inputmode="numeric" value=${form.servings} onInput=${set('servings')} /><${Field} label="Prep (min)" inputmode="numeric" value=${form.prep} onInput=${set('prep')} /><${Field} label="Cook (min)" inputmode="numeric" value=${form.cook} onInput=${set('cook')} /></div>
        <${Field} label="Link to the original" type="url" placeholder="https://" value=${form.source} onInput=${set('source')} /></div>
      <div class="edit-main"><${Field} label="Name" value=${form.title} onInput=${set('title')} autofocus=${!recipe} /><${Field} label="Short description" area rows="2" value=${form.description} onInput=${set('description')} />
        <div class="two"><${Field} label="Ingredients" area rows="14" dir="auto" value=${form.ingredients} onInput=${set('ingredients')} placeholder=${'2 cups basmati rice\n1 tsp salt'} hint="One per line. Start a group with a line like “Sauce:”." />
          <${Field} label="Steps" area rows="14" dir="auto" value=${form.steps} onInput=${set('steps')} placeholder="Rinse the rice until the water runs clear." hint="One step per line." /></div>
        <${Field} label="Notes" area rows="3" dir="auto" value=${form.notes} onInput=${set('notes')} /></div></div></div>`;
}
