// The pieces every page is built from.
import { html, useEffect, useLayoutEffect, useRef, useState } from './lib.js';
import { ICONS } from './icons.js';
import { attempt, go, toast } from './store.js';
import { starsText } from './logic/eating.js';
import { direction, minutesText } from './logic/text.js';

const base = new URL('.', import.meta.url).pathname;
export const picture = (kind, name) => `${base}pictures/${kind}/${name}.png`;

export const Icon = ({ name, size = 20, class: className = '' }) => html`<svg class=${`icon ${className}`} width=${size} height=${size}
  viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"
  dangerouslySetInnerHTML=${{ __html: ICONS[name] ?? '' }} />`;

/** kind: "main" (saffron), "quiet" (sage), "plain", "line". While [onClick] is working the button shows it. */
export function Button({ kind = 'quiet', icon, children, onClick, busy, disabled, href, small, class: className = '', ...rest }) {
  const [working, setWorking] = useState(false);
  const here = useRef(true);
  useEffect(() => () => { here.current = false; }, []);
  const waiting = busy || working;
  const classes = `button ${kind} ${small ? 'small' : ''} ${children ? '' : 'round'} ${className}`;
  const inside = html`${waiting ? html`<span class="spin" />` : icon && html`<${Icon} name=${icon} size=${small ? 17 : 19} />`}${children && html`<span>${children}</span>`}`;
  if (href) return html`<a class=${classes} href=${href} ...${rest}>${inside}</a>`;
  const click = async (event) => {
    const result = onClick?.(event);
    if (result?.then) {
      setWorking(true);
      try { await result; } finally { if (here.current) setWorking(false); }
    }
  };
  return html`<button type="button" class=${classes} disabled=${disabled || waiting} aria-busy=${waiting ? 'true' : undefined} onClick=${click} ...${rest}>${inside}</button>`;
}

export const IconButton = ({ icon, label, size = 20, class: className = '', ...rest }) =>
  html`<button type="button" class=${`icon-button ${className}`} aria-label=${label} title=${label} ...${rest}><${Icon} name=${icon} size=${size} /></button>`;

/** A photo that fades in, with a drawn plate when there is none or it doesn't load. */
export function Photo({ src, class: className = '', alt = '', eager }) {
  const [state, setState] = useState(src ? 'loading' : 'none');
  const image = useRef();
  useLayoutEffect(() => {
    setState(src ? (image.current?.complete && image.current.naturalWidth ? 'there' : 'loading') : 'none');
  }, [src]);
  return html`<span class=${`photo ${className} ${state}`}>
    ${state !== 'none' && html`<img ref=${image} src=${src} alt=${alt} loading=${eager ? 'eager' : 'lazy'} decoding="async"
      onLoad=${() => setState('there')} onError=${() => setState('none')} />`}
    ${state === 'none' && html`<${Icon} name="utensils" size=${34} />`}
  </span>`;
}

export const Spinner = () => html`<div class="waiting" role="status" aria-label="Loading"><span class="spin big" /></div>`;

export const Empty = ({ icon = 'utensils', title, children, action }) => html`<div class="empty">
  <span class="empty-icon"><${Icon} name=${icon} size=${30} /></span><h2>${title}</h2>${children && html`<p>${children}</p>`}${action}</div>`;

export const Problem = ({ problem, again }) => html`<${Empty} icon="circle-alert" title=${problem.status === 404 ? "It isn't here any more" : "That didn't load"}
  action=${problem.status !== 404 && html`<${Button} onClick=${again}>Try again</${Button}>`}>${problem.message}</${Empty}>`;

/** A window over the page. Escape, the cross and a click outside close it. */
export function Dialog({ title, children, onClose, wide, actions }) {
  const box = useRef();
  useEffect(() => {
    const dialog = box.current;
    dialog.showModal();
    document.documentElement.classList.add('still');
    return () => {
      dialog.close();
      if (!document.querySelector('dialog[open]')) document.documentElement.classList.remove('still');
    };
  }, []);
  const outside = useRef(false);
  return html`<dialog ref=${box} class=${`dialog ${wide ? 'wide' : ''}`} aria-label=${title}
    onCancel=${(event) => { if (event.target === box.current) { event.preventDefault(); onClose(); } }}
    onPointerDown=${(event) => { outside.current = event.target === box.current; }}
    onClick=${(event) => { if (outside.current && event.target === box.current) onClose(); }}>
    <div class="dialog-body">
      <header><h2>${title}</h2><${IconButton} icon="x" label="Close" onClick=${onClose} /></header>
      <div class="dialog-content">${children}</div>
      ${actions && html`<footer>${actions}</footer>`}
    </div>
  </dialog>`;
}

/** Asks before something that can't be undone. */
export function Confirm({ title, children, action, onConfirm, onClose, safe }) {
  return html`<${Dialog} title=${title} onClose=${onClose} actions=${html`<${Button} kind="line" onClick=${onClose}>Cancel</${Button}>
    <${Button} kind=${safe ? 'main' : 'danger'} onClick=${async () => { await attempt(onConfirm); onClose(); }}>${action}</${Button}>`}><p>${children}</p></${Dialog}>`;
}

/** A button that opens a short list: items are {icon, label, run, danger} or null for a line. */
export function Menu({ label = 'More', icon = 'ellipsis', items, class: className = '', trigger }) {
  const [open, setOpen] = useState(false);
  const box = useRef();
  useEffect(() => {
    if (!open) return undefined;
    const close = (event) => { if (event.type === 'keydown' ? event.key === 'Escape' : !box.current?.contains(event.target)) setOpen(false); };
    document.addEventListener('pointerdown', close);
    document.addEventListener('keydown', close);
    box.current?.querySelector('[role=menuitem]')?.focus({ preventScroll: true });
    return () => { document.removeEventListener('pointerdown', close); document.removeEventListener('keydown', close); };
  }, [open]);
  const move = (event) => {
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
    event.preventDefault();
    const all = [...box.current.querySelectorAll('[role=menuitem]')];
    all[(all.indexOf(document.activeElement) + (event.key === 'ArrowDown' ? 1 : -1) + all.length) % all.length]?.focus();
  };
  const props = { onClick: () => setOpen(!open), 'aria-haspopup': 'menu', 'aria-expanded': open ? 'true' : 'false' };
  return html`<div class=${`menu ${className}`} ref=${box} onKeyDown=${move}>
    ${trigger ? trigger(props) : html`<${IconButton} icon=${icon} label=${label} ...${props} />`}
    ${open && html`<div class="menu-list" role="menu">${items.filter((item) => item !== false && item !== undefined).map((item) => (item === null ? html`<hr />`
      : html`<button type="button" role="menuitem" class=${item.danger ? 'danger' : ''} onClick=${() => { setOpen(false); item.run(); }}>
          <${Icon} name=${item.icon} size=${18} /><span>${item.label}</span>${item.on && html`<${Icon} name="check" size=${17} class="end" />`}</button>`))}</div>`}
  </div>`;
}

/** A small button that can be on. */
export const Pill = ({ on, icon, image, count, children, ...rest }) => html`<button type="button" class=${`pill ${on ? 'on' : ''}`} aria-pressed=${on == null ? undefined : on ? 'true' : 'false'} ...${rest}>
  ${image && html`<img src=${image} alt="" />`}${icon && html`<${Icon} name=${icon} size=${17} />`}<span>${children}</span>${count != null && html`<b>${count}</b>`}</button>`;

export const Segments = ({ value, options, onChange, label }) => html`<div class="segments" role="radiogroup" aria-label=${label}>
  ${options.map(([id, name]) => html`<button type="button" role="radio" aria-checked=${value === id ? 'true' : 'false'} class=${value === id ? 'on' : ''} onClick=${() => onChange(id)}>${name}</button>`)}</div>`;

export const Field = ({ label, hint, area, value, onInput, ...rest }) => html`<label class="field"><span>${label}</span>
  ${area ? html`<textarea value=${value} onInput=${(event) => onInput(event.target.value)} ...${rest} />` : html`<input value=${value} onInput=${(event) => onInput(event.target.value)} ...${rest} />`}
  ${hint && html`<small>${hint}</small>`}</label>`;

/** On or off, taking effect at once. */
export const Switch = ({ on, onChange, label, hint, disabled, bare }) => html`<label class=${`switch ${bare ? 'bare' : ''}`}>${!bare && html`<span><strong>${label}</strong>${hint && html`<small>${hint}</small>`}</span>`}
  <input type="checkbox" role="switch" checked=${on} disabled=${disabled} aria-label=${bare ? label : undefined} onChange=${(event) => onChange(event.target.checked)} /></label>`;

/** Words in their own reading direction. */
export const Words = ({ as = 'span', children, ...rest }) => {
  const text = String(children ?? '');
  return html`<${as} dir=${direction(text)} ...${rest}>${text}</${as}>`;
};

/** What to know at a glance under a recipe's name. */
export const Glance = ({ recipe }) => (recipe.total_minutes || recipe.has_video || recipe.favourite || recipe.stars) ? html`<span class="glance">
  ${minutesText(recipe.total_minutes) && html`<span>${minutesText(recipe.total_minutes)}</span>`}
  ${recipe.has_video && html`<${Icon} name="circle-play" size=${16} /><span class="sr">With video</span>`}
  ${recipe.stars && html`<span class="given"><${Icon} name="star" size=${15} />${starsText(recipe.stars)}<span class="sr"> of 5 stars</span></span>`}
  ${recipe.favourite && html`<${Icon} name="heart" size=${15} class="loved" /><span class="sr">Favourite</span>`}</span>` : null;

export const RecipeCard = ({ recipe, extra }) => html`<article class="card">
  <a href=${`/recipes/${recipe.id}`}><${Photo} src=${recipe.image} /><${Words} as="h3">${recipe.title}</${Words}><${Glance} recipe=${recipe} /></a>${extra}</article>`;

export const RecipeGrid = ({ recipes, extra }) => html`<div class="grid">${recipes.map((recipe) => html`<${RecipeCard} key=${recipe.id} recipe=${recipe} extra=${extra?.(recipe)} />`)}</div>`;

export function PageHead({ title, note, children, back: to, backLabel = 'Back' }) {
  useEffect(() => { document.title = title ? `${title} · Dishstash` : 'Dishstash'; }, [title]);
  return html`<header class="page-head">${to && html`<a class="back" href=${to}><${Icon} name="arrow-left" size=${18} />${backLabel}</a>`}
    <div class="page-title"><div><h1>${title}</h1>${note && html`<p>${note}</p>`}</div><div class="page-actions">${children}</div></div></header>`;
}

export function Toast() {
  const now = toast.use();
  const place = useRef();
  useEffect(() => { // shown again for every message, which puts it above a window that's open
    const at = place.current;
    if (!at?.showPopover) return;
    try { at.hidePopover(); } catch { /* wasn't shown */ }
    if (now) try { at.showPopover(); } catch { /* an older browser shows it in the page */ }
  }, [now?.key]);
  return html`<div class="toast-place" popover="manual" ref=${place} role="status" aria-live="polite">${now && html`<div class="toast" key=${now.key}><span>${now.message}</span>
    ${now.action && html`<button type="button" onClick=${() => { toast.set(null); now.action.to ? go(now.action.to) : now.action.run(); }}>${now.action.label}</button>`}</div>`}</div>`;
}

export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch { // a page without https has no clipboard: the old way
    const box = document.createElement('textarea');
    box.value = text;
    box.style.cssText = 'position:fixed;opacity:0';
    (document.querySelector('dialog[open]') ?? document.body).append(box);
    box.select();
    const done = document.execCommand('copy');
    box.remove();
    return done;
  }
}
