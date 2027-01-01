// Each time you cooked it: stars, and a photo of how it turned out. Only you see them.
import { html, useRef, useState } from '../lib.js';
import { Button, Confirm, Dialog, Icon, IconButton, Photo } from '../ui.js';
import { api, attempt } from '../store.js';
import { dayLabel } from '../logic/text.js';

const WORDS = ['', 'Not again', 'Could be better', 'Good', 'Very good', 'The best'];

export function Stars({ value, onPick, size = 26 }) {
  const [over, setOver] = useState(0);
  const shown = over || value || 0;
  return html`<div class="stars" role="radiogroup" aria-label="Stars" onMouseLeave=${() => setOver(0)}>${[1, 2, 3, 4, 5].map((n) => html`
    <button type="button" role="radio" aria-checked=${n === value ? 'true' : 'false'} aria-label=${`${n} ${n === 1 ? 'star' : 'stars'}, ${WORDS[n].toLowerCase()}`} class=${n <= shown ? 'on' : ''}
      onMouseEnter=${() => setOver(n)} onClick=${() => onPick(n === value ? null : n)}><${Icon} name="star" size=${size} /></button>`)}</div>`;
}

const sendPhoto = (path, file) => { const form = new FormData(); form.append('file', file); return api.post(`${path}/image`, form); };

function PhotoButton({ busy, onPick, children }) {
  const picker = useRef();
  return html`<${Button} icon="camera" busy=${busy} onClick=${() => picker.current.click()}>${children}</${Button}>
    <input ref=${picker} type="file" accept="image/*" hidden onChange=${(event) => { const file = event.target.files[0]; event.target.value = ''; if (file) onPick(file); }} />`;
}

/** One time it was cooked: right after cooking, or looked at later. `onChange` gets the recipe's new marks. */
export function CookWindow({ recipe, cook, fresh, onChange, onClose }) {
  const path = `/api/recipes/${recipe.id}/cooked/${cook.id}`;
  const [now, setNow] = useState(cook);
  const [busy, setBusy] = useState(false);
  const [sure, setSure] = useState(false);
  const save = async (run) => {
    setBusy(true);
    const marks = await attempt(run);
    setBusy(false);
    if (!marks) return false;
    onChange(marks);
    setNow((was) => marks.cooks.find((c) => c.id === cook.id) ?? was);
    return true;
  };
  const rate = (stars) => { setNow((was) => ({ ...was, stars })); save(() => api.put(path, { stars })); };
  if (sure) {
    return html`<${Confirm} title="Remove this time?" action="Remove" onClose=${() => setSure(false)} onConfirm=${async () => { onChange(await api.delete(path)); onClose(); }}>It no longer counts as cooked. Its stars and photo go too.</${Confirm}>`;
  }
  return html`<${Dialog} title=${fresh ? 'How was it?' : dayLabel(new Date(cook.cooked_at))} onClose=${onClose}
      actions=${html`${fresh ? html`<${Button} kind="plain" onClick=${async () => { onChange(await attempt(() => api.delete(path)) || null); onClose(); }}>I didn't cook it</${Button}>` : html`<${Button} kind="plain" onClick=${() => setSure(true)}>Remove this time</${Button}>`}<${Button} kind="main" onClick=${onClose}>Done</${Button}>`}>
    <div class="how"><${Stars} value=${now.stars} onPick=${rate} size=${38} /><p>${WORDS[now.stars ?? 0] || 'Tap a star'}</p>
      ${now.photo && html`<img class="how-photo" src=${now.photo} alt="Your photo" />`}
      <div class="how-buttons"><${PhotoButton} busy=${busy} onPick=${(file) => save(() => sendPhoto(path, file))}>${now.photo ? 'Another photo' : 'Add your photo'}</${PhotoButton}>
        ${now.photo && html`<${Button} kind="plain" onClick=${() => save(() => api.delete(`${path}/image`))}>Remove photo</${Button}>`}</div>
      <p class="hint">Only you see your stars and photos.</p></div></${Dialog}>`;
}

export function Times({ recipe, onOpen }) {
  if (!recipe.cooks?.length) return null;
  return html`<div class="times"><h2>When you cooked it</h2><ul>${recipe.cooks.map((cook) => html`<li key=${cook.id}><button type="button" onClick=${() => onOpen(cook)}>
      ${cook.photo ? html`<${Photo} src=${cook.photo} />` : html`<span class="photo none"><${Icon} name="camera" /></span>`}
      <span><strong>${dayLabel(new Date(cook.cooked_at))} ${new Date(cook.cooked_at).getFullYear()}</strong>
        ${cook.stars ? html`<span class="stars small" role="img" aria-label=${`${cook.stars} of 5 stars`}>${[1, 2, 3, 4, 5].map((n) => html`<${Icon} name="star" size=${17} class=${n <= cook.stars ? 'on' : ''} />`)}</span>` : html`<small>No stars yet</small>`}</span></button></li>`)}</ul></div>`;
}
