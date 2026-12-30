// Grocery lists, sorted by aisle and shared with family. They stay up to date while others change them.
import { html, useEffect, useRef, useState } from '../lib.js';
import { Button, Confirm, copyText, Dialog, Empty, Field, Icon, IconButton, Menu, PageHead, Photo, Problem, Spinner } from '../ui.js';
import { api, attempt, remember, say, session, useData } from '../store.js';
import { offline, tick as tickItem, unkept, unsure, unsureRead } from '../kept.js';
import { count } from '../logic/text.js';
import { NameWindow } from './folders.js';
import { PantryWindow } from './pantry.js';
import { People } from './people.js';

export function Groceries() {
  const lists = useData('/api/lists');
  const [picked, setPicked] = useState(remember.get('list', null));
  if (!lists.data) return lists.problem ? html`<${Problem} problem=${lists.problem} again=${lists.load} />` : html`<${Spinner} />`;
  const now = lists.data.find((list) => list.id === picked) ?? lists.data[0];
  if (!now) return html`<${Empty} icon="shopping-basket" title="No list yet" action=${html`<${Button} kind="main" onClick=${() => attempt(async () => { await api.post('/api/lists', { name: 'Groceries' }); await lists.load(); })}>Make a list</${Button}>`} />`;
  const pick = (id) => { remember.set('list', id); setPicked(id); };
  return html`<${List} key=${now.id} id=${now.id} lists=${lists} pick=${pick} />`;
}

function List({ id, lists, pick }) {
  const path = `/api/lists/${id}`;
  const { data: list, problem, load, change } = useData(path);
  const [text, setText] = useState('');
  const [open, setOpen] = useState(null);
  const [editing, setEditing] = useState(null);
  const [dish, setDish] = useState(null); // the dish the list is narrowed down to
  const box = useRef();
  const again = unsure.use();
  const openOnly = unkept.use();
  const sending = useRef(0); // ticks on their way: what the server says meanwhile is older
  useEffect(() => {
    const again = () => { if (!document.hidden && !sending.current && !offline.get()) load(); };
    const every = setInterval(again, 6000);
    document.addEventListener('visibilitychange', again);
    return () => { clearInterval(every); document.removeEventListener('visibilitychange', again); };
  }, [id]);
  if (!list) return problem ? html`<${Problem} problem=${problem} again=${load} />` : html`<${Spinner} />`;
  const me = session.get().user.id;
  const owner = list.role === 'owner';
  const dishes = list.dishes ?? [];
  const keyOf = (one) => one.id ?? one.title;
  const place = dishes.findIndex((one) => keyOf(one) === dish); // one that is off the list by now shows everything again
  const shown = place < 0 ? list.items : list.items.filter((item) => item.dishes.includes(place));
  const openItems = shown.filter((item) => !item.checked);
  const done = shown.filter((item) => item.checked);
  const left = list.items.filter((item) => !item.checked).length;
  const what = (item) => { // which dishes it is for, besides the one that's picked
    if (!item.dishes?.length) return item.recipe_title && html`For <bdi>${item.recipe_title}</bdi>`;
    const others = item.dishes.filter((n) => n !== place && dishes[n]);
    return others.length > 0 && html`${place < 0 ? 'For' : 'Also for'} ${others.map((n, i) => html`${i > 0 && ', '}<bdi>${dishes[n].title}</bdi>`)}`;
  };
  const aisles = list.categories.map((name) => [name, openItems.filter((item) => item.category === name)]).filter(([, items]) => items.length);
  const send = async (run) => {
    sending.current += 1;
    try { return await attempt(run); } finally { sending.current -= 1; if (!sending.current) load(); }
  };
  const add = async (event) => {
    event.preventDefault();
    if (!text.trim()) return;
    const words = text;
    setText('');
    const next = await attempt(() => api.post(`${path}/items`, { text: words.split(/\n|,(?!\d)/).join('\n') }));
    if (next) change(next); else setText(words);
    box.current?.focus();
  };
  const tick = (item) => {
    change((now) => ({ ...now, items: now.items.map((i) => (i.id === item.id ? { ...i, checked: !item.checked } : i)) }));
    send(() => tickItem(api, id, item, !item.checked));
  };
  const clear = (which) => send(() => api.post(`${path}/clear`, { which }));
  const row = (item) => html`<li key=${item.id} class=${item.checked ? 'done' : ''}><label><input type="checkbox" checked=${item.checked} onChange=${() => tick(item)} />
      <span><strong><bdi>${item.name}</bdi></strong>${item.amount && html`<b>${item.amount}</b>`}${what(item) && html`<small>${what(item)}</small>`}</span></label><${IconButton} icon="pencil" size=${16} label=${`Change ${item.name}`} onClick=${() => setEditing(item)} /></li>`;
  const others = list.members.filter((m) => m.id !== me).map((m) => m.display_name);
  const copy = async () => say(await copyText(aisles.map(([name, items]) => `${name}\n${items.map((i) => `- ${[i.amount, i.name].filter(Boolean).join(' ')}`).join('\n')}`).join('\n\n')) ? 'List copied.' : "This browser doesn't let the page copy.");
  return html`<div class="page groceries"><${PageHead} title=${list.name} note=${[left ? `${count(left, 'thing')} to buy` : 'Nothing to buy', others.length && `shared with ${others.join(', ')}`].filter(Boolean).join(', ')}>
      ${lists.data.length > 1 && html`<${Menu} trigger=${(props) => html`<${Button} icon="arrow-up-down" ...${props}>Other list</${Button}>`} items=${lists.data.map((other) => ({ icon: 'shopping-basket', label: other.name, on: other.id === id, run: () => pick(other.id) }))} />`}
      <${Button} icon="user-plus" onClick=${() => setOpen('people')}>Share</${Button}>
      <${Menu} items=${[{ icon: 'plus', label: 'New list', run: () => setOpen('new') }, { icon: 'copy', label: 'Copy as text', run: copy }, { icon: 'house', label: 'Always at home', run: () => setOpen('pantry') }, owner && { icon: 'pencil', label: 'Rename', run: () => setOpen('rename') }, null,
        { icon: 'trash-2', label: 'Empty the list', danger: true, run: () => setOpen('empty') }, owner ? lists.data.length > 1 && { icon: 'x', label: 'Delete this list', danger: true, run: () => setOpen('delete') } : { icon: 'log-out', label: 'Leave this list', danger: true, run: () => setOpen('leave') }]} /></${PageHead}>
    <form class="add-row big" onSubmit=${add}><${Icon} name="plus" size=${21} /><input ref=${box} value=${text} onInput=${(event) => setText(event.target.value)} placeholder="Add an item, like 2 lemons" aria-label="Add an item" enterkeyhint="done" /><${Button} kind="main" type="submit" disabled=${!text.trim()}>Add</${Button}></form>
    ${openOnly && html`<div class="again" role="status"><p><strong>Keep this page open until you're back online.</strong> This browser couldn't save what you ticked, so it would be lost.</p></div>`}
    ${again.length > 0 && html`<div class="again" role="status"><p><strong>Check these on the list: ${again.join(', ')}.</strong> You ticked or unticked them before Dishstash was updated, and it isn't certain that it arrived.</p><${Button} small onClick=${unsureRead}>OK</${Button}></div>`}
    ${!list.items.length && html`<${Empty} icon="shopping-basket" title="Your list is empty">Add things here, or open a recipe and add its ingredients. They're sorted by aisle.</${Empty}>`}
    ${dishes.length > 0 && html`<section class="dishes"><h2>Shopping for</h2><div>${dishes.map((one, n) => { const todo = list.items.filter((item) => !item.checked && item.dishes.includes(n)).length;
      return html`<button type="button" key=${keyOf(one)} class=${n === place ? 'on' : ''} aria-pressed=${n === place ? 'true' : 'false'} onClick=${() => setDish(n === place ? null : keyOf(one))}><${Photo} src=${one.image} /><span><strong><bdi>${one.title}</bdi></strong><small>${todo ? `${todo} to buy` : 'All in the basket'}</small></span></button>`; })}</div></section>`}
    <div class="aisles">${aisles.map(([name, items]) => html`<section key=${name}><h2>${name}<small>${items.length}</small></h2><ul>${items.map(row)}</ul></section>`)}</div>
    ${done.length > 0 && html`<section class="bought"><div class="section-head"><h2>In the basket</h2><${Button} small onClick=${() => clear('checked')}>Clear ${count(done.length, 'item')}</${Button}></div><ul>${done.map(row)}</ul></section>`}
    ${editing && html`<${EditItem} item=${editing} categories=${list.categories} onClose=${() => setEditing(null)} onSave=${(body) => send(() => api.put(`${path}/items/${editing.id}`, { ...body, uid: editing.uid }))} onDelete=${() => send(() => api.delete(`${path}/items/${editing.id}?uid=${editing.uid ?? ''}`))} />`}
    ${open === 'pantry' && html`<${PantryWindow} onClose=${() => setOpen(null)} />`}
    ${open === 'people' && html`<${People} what="list" path=${path} thing=${list} onClose=${() => setOpen(null)} onChange=${load} />`}
    ${open === 'new' && html`<${NameWindow} title="New list" label="Name" action="Make list" onClose=${() => setOpen(null)} onSave=${async (name) => { const made = await api.post('/api/lists', { name }); await lists.load(); pick(made.id); }} />`}
    ${open === 'rename' && html`<${NameWindow} title="Rename list" label="Name" value=${list.name} action="Save" onClose=${() => setOpen(null)} onSave=${async (name) => { await api.put(path, { name }); load(); lists.load(); }} />`}
    ${open === 'empty' && html`<${Confirm} title="Empty the list?" action="Empty it" onClose=${() => setOpen(null)} onConfirm=${() => clear('all')}>Everything on ${list.name} goes, also for the people you share it with.</${Confirm}>`}
    ${open === 'delete' && html`<${Confirm} title="Delete this list?" action="Delete list" onClose=${() => setOpen(null)} onConfirm=${async () => { await api.delete(path); await lists.load(); }}>${list.name} goes, also for the people you share it with.</${Confirm}>`}
    ${open === 'leave' && html`<${Confirm} title="Leave this list?" action="Leave" onClose=${() => setOpen(null)} onConfirm=${async () => { await api.delete(`${path}/members/${me}`); await lists.load(); }}>You won't see ${list.name} any more.</${Confirm}>`}</div>`;
}

function EditItem({ item, categories, onClose, onSave, onDelete }) {
  const [name, setName] = useState(item.name);
  const [amount, setAmount] = useState(item.amount);
  const [category, setCategory] = useState(item.category);
  const always = async () => {
    const now = await attempt(() => api.get('/api/me/pantry'));
    if (!now || !await attempt(() => api.put('/api/me/pantry', { foods: [...now.foods, item.name] }))) return;
    await onDelete();
    onClose();
    say(`${item.name} is always at home now, so recipes leave it off your list.`);
  };
  return html`<${Dialog} title="Change item" onClose=${onClose} actions=${html`<${Button} kind="plain" icon="trash-2" onClick=${async () => { await onDelete(); onClose(); }}>Take off</${Button}><${Button} kind="main" onClick=${async () => { await onSave({ name, amount, category }); onClose(); }}>Save</${Button}>`}>
    <${Field} label="Item" value=${name} onInput=${setName} /><${Field} label="Amount" value=${amount} onInput=${setAmount} />
    <label class="field"><span>Aisle</span><select value=${category} onChange=${(event) => setCategory(event.target.value)}>${categories.map((c) => html`<option value=${c}>${c}</option>`)}</select></label>
    <button type="button" class="always" onClick=${always}><${Icon} name="house" size=${18} />I always have this at home</button></${Dialog}>`;
}
