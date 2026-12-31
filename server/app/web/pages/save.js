// Saving a recipe: from a link, pasted text or photos of a page, and how the ones being read are doing.
import { html, useEffect, useRef, useState } from '../lib.js';
import { Button, Dialog, Field, Icon, IconButton, Photo, Segments } from '../ui.js';
import { api, attempt, go, jobs, recipesChanged, say, session, shared } from '../store.js';

const saving = shared(null); // {kind, text, folder} while the window is open
export const openSave = (start = {}) => saving.set({ kind: 'link', text: '', ...start });

const busy = (job) => job.status === 'queued' || job.status === 'working';
let timer;

/** Follows the recipes being read, until none is. */
export async function followJobs() {
  clearTimeout(timer);
  if (!session.get()?.user) return;
  let now;
  try {
    now = await api.get('/api/imports');
  } catch {
    timer = setTimeout(followJobs, 8000);
    return;
  }
  const before = new Map(jobs.get().map((job) => [job.id, job]));
  jobs.set(now);
  const finished = now.filter((job) => job.status === 'done' && before.has(job.id) && busy(before.get(job.id)));
  if (finished.length) {
    recipesChanged.set((n) => n + 1);
    const { recipe } = finished[0];
    if (recipe) say(`Saved “${recipe.title}”.`, { label: 'Open', to: `/recipes/${recipe.id}` });
  }
  if (now.some(busy)) timer = setTimeout(followJobs, document.hidden ? 6000 : 1800);
}

async function started(run) {
  const job = await attempt(run);
  if (!job) return false;
  jobs.set((now) => [job, ...now]);
  clearTimeout(timer);
  timer = setTimeout(followJobs, 900);
  return true;
}

const firstLink = (text) => /https?:\/\/[^\s<>"')\]]+/.exec(text)?.[0].replace(/[.,;)]+$/, '');

export function SaveWindow() {
  const now = saving.use();
  return now && html`<${Save} start=${now} key=${now} />`;
}

function Save({ start }) {
  const [kind, setKind] = useState(start.kind);
  const [link, setLink] = useState(start.kind === 'link' ? start.text : '');
  const [text, setText] = useState(start.kind === 'text' ? start.text : '');
  const [photos, setPhotos] = useState(start.photos ?? []);
  const [over, setOver] = useState(false);
  const files = useRef();
  const close = () => saving.set(null);
  const add = (list) => setPhotos((was) => [...was, ...[...list].filter((file) => file.type.startsWith('image/'))].slice(0, 6));
  const ready = kind === 'link' ? Boolean(firstLink(link) || /^[\w-]+(\.[\w-]+)+\//.test(link.trim())) : kind === 'text' ? text.trim().length > 10 : photos.length > 0;
  const save = async () => {
    const folder_id = start.folder ?? null;
    const done = await started(() => {
      if (kind === 'link') return api.post('/api/imports', { url: firstLink(link) ?? `https://${link.trim()}`, folder_id });
      if (kind === 'text') return api.post('/api/imports', { text, folder_id });
      const form = new FormData();
      photos.forEach((photo) => form.append('files', photo));
      if (folder_id) form.append('folder_id', folder_id);
      return api.post('/api/imports/photos', form);
    });
    if (!done) return;
    close();
    if (!['/', '/recipes'].includes(location.pathname)) say('Saving it. You can keep using the page.');
  };
  const submit = (event) => { if (event.key === 'Enter' && ready) { event.preventDefault(); save(); } };
  return html`<${Dialog} title="Save a recipe" onClose=${close} actions=${html`
      <${Button} kind="plain" icon="pen-line" onClick=${() => { close(); go(`/new${start.folder ? `?folder=${start.folder}` : ''}`); }}>Write it yourself</${Button}>
      <${Button} kind="main" disabled=${!ready} onClick=${save}>Save recipe</${Button}>`}>
    <${Segments} label="Where it comes from" value=${kind} onChange=${setKind} options=${[['link', 'Link'], ['text', 'Text'], ['photos', 'Photos']]} />
    ${kind === 'link' && navigator.clipboard?.readText && matchMedia('(pointer: coarse)').matches && !link && html`<${Button} icon="copy" class="paste" onClick=${async () => { const copied = await navigator.clipboard.readText().catch(() => ''); if (firstLink(copied)) setLink(firstLink(copied)); else say(copied ? "What you copied isn't a link." : 'Copy the link first, then paste it here.'); }}>Paste the link you copied</${Button}>`}
    ${kind === 'link' && html`<${Field} label="Link to the recipe" type="url" inputmode="url" value=${link} onInput=${setLink} onKeyDown=${submit} placeholder="https://" autofocus
      hint="From Instagram, TikTok, YouTube, Facebook, Pinterest or any website. The video is kept too." />`}
    ${kind === 'text' && html`<${Field} label="The recipe's text" area rows="9" value=${text} onInput=${setText} autofocus placeholder="Paste a caption, a message or an email" />`}
    ${kind === 'photos' && html`<div class=${`drop ${over ? 'over' : ''}`} onDragOver=${(event) => { event.preventDefault(); setOver(true); }} onDragLeave=${() => setOver(false)}
        onDrop=${(event) => { event.preventDefault(); setOver(false); add(event.dataTransfer.files); }}>
        ${photos.length ? html`<div class="drop-photos">${photos.map((photo, i) => html`<span key=${photo.name + i}><${Preview} file=${photo} /><${IconButton} icon="x" size=${15} label="Take this photo out" onClick=${() => setPhotos(photos.filter((p) => p !== photo))} /></span>`)}</div>`
          : html`<${Icon} name="camera" size=${32} /><p>Drop photos of a cookbook page here</p>`}
        ${photos.length < 6 && html`<${Button} onClick=${() => files.current.click()}>${photos.length ? 'Add another page' : 'Choose photos'}</${Button}>`}
        <input ref=${files} type="file" accept="image/*" multiple hidden onChange=${(event) => { add(event.target.files); event.target.value = ''; }} /></div>
      <p class="hint">Up to 6 photos, read as one recipe.</p>`}
  </${Dialog}>`;
}

function Preview({ file }) {
  const [url, setUrl] = useState('');
  useEffect(() => {
    const made = URL.createObjectURL(file);
    setUrl(made);
    return () => URL.revokeObjectURL(made);
  }, [file]);
  return url && html`<img src=${url} alt="" />`;
}

const from = (job) => { try { return new URL(job.input).hostname.replace(/^(www|m|vm|vt)\./, ''); } catch { return job.kind === 'photo' ? job.input : 'your text'; } };

/** The recipes being read now, and how the last ones went. */
export function JobStrip() {
  const all = jobs.use();
  const dismiss = (job) => { jobs.set((now) => now.filter((j) => j.id !== job.id)); api.delete(`/api/imports/${job.id}`).catch(() => {}); };
  const [stopping, setStopping] = useState(null);
  const cancel = async (job) => {
    setStopping(job.id);
    const answer = await attempt(() => api.delete(`/api/imports/${job.id}`));
    setStopping(null);
    if (!answer) return;
    if (answer.cancelled) { jobs.set((now) => now.filter((j) => j.id !== job.id)); say('Cancelled. Nothing was saved.'); } else { await followJobs(); say('It was too late to cancel. You can delete the recipe.'); }
  };
  const shown = all.filter((job) => busy(job) || job.status === 'failed' || job.message);
  if (!shown.length) return null;
  return html`<div class="jobs">${shown.map((job) => html`<div class=${`job ${job.status}`} key=${job.id}>
    ${busy(job) ? html`<span class="spin big" />` : job.recipe ? html`<${Photo} src=${job.recipe.image} />` : html`<span class="job-icon"><${Icon} name="circle-alert" size=${22} /></span>`}
    <div><strong>${busy(job) ? `Saving from ${from(job)}…` : job.recipe ? html`<a href=${`/recipes/${job.recipe.id}`}>${job.recipe.title}</a>` : "Couldn't save it"}</strong>
      <small>${busy(job) ? 'You can keep using the page.' : job.message}</small></div>
    ${busy(job) ? html`<${Button} small disabled=${stopping === job.id} onClick=${() => cancel(job)}>Cancel</${Button}>` : html`<${IconButton} icon="x" size=${18} label="Clear" onClick=${() => dismiss(job)} />`}</div>`)}</div>`;
}

// A link pasted anywhere on the page, or dropped on it, starts saving it.
document.addEventListener('paste', (event) => {
  if (!session.get()?.user || /INPUT|TEXTAREA/.test(event.target.tagName) || document.querySelector('dialog[open]')) return;
  const link = firstLink(event.clipboardData?.getData('text') ?? '');
  if (link) openSave({ text: link });
});
