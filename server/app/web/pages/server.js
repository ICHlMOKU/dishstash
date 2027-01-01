// The admin's people and backups.
import { html, useRef, useState } from '../lib.js';
import { Button, Confirm, Dialog, Field, Icon, Menu, Problem, Spinner, Switch } from '../ui.js';
import { api, attempt, forget, go, loadSession, recipesChanged, say, useData } from '../store.js';
import { count } from '../logic/text.js';
import { Avatar } from './people.js';
import { Bar, sendFile } from './settings.js';
import { size } from './storage.js';
import { wipe } from '../kept.js';

const limitText = (mb) => size(mb * 1024 * 1024);
const usage = (p) => [p.ai_source === 'own' ? `${p.ai_used_today} AI uses today, own keys` : !p.ai_allowed && !p.is_admin ? 'Your AI is off for them' : p.ai_daily_limit == null || p.is_admin ? `${count(p.ai_used_today, 'AI use')} today` : `${p.ai_used_today} of ${p.ai_daily_limit} AI uses today`,
  p.storage_limit_mb == null || p.is_admin ? size(p.storage_used_bytes) : `${size(p.storage_used_bytes)} of ${limitText(p.storage_limit_mb)}`].join(', ');

export function ServerPeople() {
  const { data, problem, load } = useData('/api/users');
  const [open, setOpen] = useState(null); // [window, person]
  if (!data) return problem ? html`<${Problem} problem=${problem} again=${load} />` : html`<${Spinner} />`;
  const close = () => setOpen(null);
  const [what, person] = open ?? [];
  return html`<section><p class="hint">People can also join with an invite link to a folder or grocery list you share.</p><${Button} kind="main" icon="user-plus" onClick=${() => setOpen(['add'])}>Add a person</${Button}>
      <div class="people tall">${data.map((p) => html`<div key=${p.id}><${Avatar} name=${p.display_name} size=${44} /><span><strong>${p.display_name}${p.is_you ? ' (you)' : ''}</strong><small>${p.username}${p.is_admin ? ', admin' : ''}, ${count(p.recipe_count, 'recipe')}</small><small>${usage(p)}</small></span>
        ${!p.is_you && html`<${Menu} label=${`Change ${p.display_name}`} items=${[{ icon: 'chart-column', label: 'AI usage', run: () => go(`/settings/ai-usage?person=${p.id}`) }, !p.is_admin && { icon: 'sliders-horizontal', label: 'Limits', run: () => setOpen(['limits', p]) }, { icon: 'key-round', label: 'Set a new password', run: () => setOpen(['password', p]) }, null, { icon: 'trash-2', label: 'Delete account', danger: true, run: () => setOpen(['delete', p]) }]} />`}</div>`)}</div></section>
    ${what === 'add' && html`<${AddPerson} onClose=${close} onDone=${load} />`}${what === 'limits' && html`<${Limits} person=${person} onClose=${close} onDone=${load} />`}${what === 'password' && html`<${NewPassword} person=${person} onClose=${close} />`}
    ${what === 'delete' && html`<${Confirm} title=${`Delete ${person.display_name}?`} action="Delete account" onClose=${close} onConfirm=${async () => { await api.delete(`/api/users/${person.id}`); load(); }}>Their account, recipes, folders and lists are deleted for good.</${Confirm}>`}`;
}

function AddPerson({ onClose, onDone }) {
  const [name, setName] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const add = async () => {
    if (!await attempt(() => api.post('/api/users', { display_name: name.trim() || username.trim(), username: username.trim(), password }))) return;
    say(`${name.trim() || username.trim()} can now sign in as ${username.trim()}.`);
    onDone();
    onClose();
  };
  return html`<${Dialog} title="Add a person" onClose=${onClose} actions=${html`<${Button} kind="main" disabled=${!username.trim() || password.length < 6} onClick=${add}>Add person</${Button}>`}>
    <${Field} label="Name" value=${name} onInput=${setName} autocomplete="off" autofocus /><${Field} label="Username" value=${username} onInput=${setUsername} autocomplete="off" autocapitalize="none" spellcheck="false" />
    <${Field} label="Password" value=${password} onInput=${setPassword} autocomplete="off" autocapitalize="none" spellcheck="false" hint="At least 6 characters. They choose their own the first time they sign in." /></${Dialog}>`;
}

function NewPassword({ person, onClose }) {
  const [password, setPassword] = useState('');
  const save = async () => { if (await attempt(() => api.put(`/api/users/${person.id}/password`, { password }))) { say(`Password changed. Tell ${person.display_name} the new one.`); onClose(); } };
  return html`<${Dialog} title=${`New password for ${person.display_name}`} onClose=${onClose} actions=${html`<${Button} kind="main" disabled=${password.length < 6} onClick=${save}>Set password</${Button}>`}>
    <${Field} label="Password" value=${password} onInput=${setPassword} autocomplete="off" autocapitalize="none" spellcheck="false" hint="At least 6 characters. They're signed out everywhere, and choose their own when they sign in." autofocus /></${Dialog}>`;
}

function Limits({ person, onClose, onDone }) {
  const [allowed, setAllowed] = useState(person.ai_allowed);
  const [ai, setAi] = useState(person.ai_daily_limit == null ? '' : String(person.ai_daily_limit));
  const [storage, setStorage] = useState(person.storage_limit_mb == null ? '' : String(Number((person.storage_limit_mb / 1024).toFixed(2))));
  const uses = ai.trim() === '' ? null : /^\d+$/.test(ai.trim()) ? Number(ai) : NaN;
  const typed = storage.trim().replace(',', '.');
  const room = typed === '' ? null : Number(typed) >= 0 ? Math.round(Number(typed) * 1024) : NaN;
  const save = async (body) => { if (await attempt(() => api.put(`/api/users/${person.id}/limits`, body))) { say(`Limits saved for ${person.display_name}.`); onDone(); onClose(); } };
  return html`<${Dialog} title=${`Limits for ${person.display_name}`} onClose=${onClose} actions=${html`<${Button} kind="plain" onClick=${() => save({ ai_daily_limit: null, storage_limit_mb: null, ai_allowed: true })}>No limits</${Button}><${Button} kind="main" disabled=${Number.isNaN(uses) || Number.isNaN(room)} onClick=${() => save({ ai_daily_limit: uses, storage_limit_mb: room, ai_allowed: allowed })}>Save limits</${Button}>`}>
    <p>Now: ${usage(person)}</p><${Switch} on=${allowed} onChange=${setAllowed} label="Can use my AI" hint=${allowed ? 'Their recipes are read by your AI, with your keys.' : 'Off: their recipes are read without AI, unless they add their own keys.'} />
    <${Field} label="AI uses per day" inputmode="numeric" disabled=${!allowed} value=${ai} onInput=${setAi} placeholder="No limit" hint=${Number.isNaN(uses) ? 'Type a whole number, or leave it empty for no limit.' : 'One use is one recipe read, one nutrition estimate or one Make it cheaper. Over the limit, recipes are still saved but read without AI. It starts again at midnight.'} />
    <${Field} label="Storage in GB" inputmode="decimal" value=${storage} onInput=${setStorage} placeholder="No limit" hint=${Number.isNaN(room) ? 'Type a number of GB, like 1 or 0.5, or leave it empty.' : "Their videos and photos. When it's full, new recipes are still saved, without their video."} /></${Dialog}>`;
}

const KINDS = { auto: 'Nightly', manual: 'Made with Back up now', 'before-restore': 'Taken before a restore', uploaded: 'From a file' };

export function Backups() {
  const { data, problem, load, change } = useData('/api/backups');
  const [open, setOpen] = useState(null);
  const [going, setGoing] = useState(null);
  const picker = useRef();
  if (!data) return problem ? html`<${Problem} problem=${problem} again=${load} />` : html`<${Spinner} />`;
  const restored = async (told) => { await wipe(); forget(); await loadSession().catch(() => {}); recipesChanged.set((n) => n + 1); say(`Restored. Everyone signs in again, you too.${told?.reconnect?.length ? ` Their own AI, storage or Instagram sign-in has to be connected again: ${told.reconnect.join(', ')}.` : ''}${told?.kept === false ? " The server couldn't keep the file among its backups, so keep it yourself." : ''}`); };
  const download = (b) => attempt(async () => { const { url } = await api.post(`/api/backups/${b.name}/download`); location.assign(url); });
  const fromFile = async (file) => {
    setOpen(null);
    setGoing(0);
    await attempt(async () => { const { url } = await api.post('/api/backups/upload'); let told; try { told = await sendFile(url, file, setGoing); } catch (failed) { say(failed.message); return; } await restored(told); });
    setGoing(null);
  };
  return html`<section><p>The server copies its database every night after 3 am and keeps the last 7, plus a copy before every restore. With cloud storage connected, each copy goes there too. Photos and videos aren't part of backups: keep them in cloud storage, or on a disk you back up.</p>
      <p class="hint">Next nightly backup: ${data.next}</p>
      <div class="row-buttons"><${Button} kind="main" icon="database" onClick=${() => attempt(async () => { change(await api.post('/api/backups')); say('Backed up.'); })}>Back up now</${Button}><${Button} icon="upload" busy=${going != null} onClick=${() => picker.current.click()}>Restore from a file</${Button}></div>
      ${going != null && html`<${Bar} part=${going} />`}
      <input ref=${picker} type="file" accept=".db,application/octet-stream" hidden onChange=${(event) => { if (event.target.files[0]) setOpen({ file: event.target.files[0] }); event.target.value = ''; }} />
      ${!data.backups.length && html`<p class="hint">No backups yet.</p>`}
      <div class="people tall">${data.backups.map((b) => html`<div key=${b.name}><span class="device"><${Icon} name=${b.in_cloud ? 'cloud' : 'database'} /></span><span><strong>${b.when}</strong><small>${KINDS[b.kind] ?? b.kind}, ${size(b.size)}, ${[b.on_server && 'on the server', b.in_cloud && 'in cloud storage'].filter(Boolean).join(' and ')}</small></span>
        <${Menu} label=${`The backup of ${b.when}`} items=${[{ icon: 'undo-2', label: 'Restore this backup', run: () => setOpen({ backup: b }) }, { icon: 'download', label: 'Download', run: () => download(b) }]} /></div>`)}</div></section>
    ${open?.backup && html`<${Confirm} title=${`Restore ${open.backup.when}?`} action="Restore" onClose=${() => setOpen(null)} onConfirm=${async () => { await restored(await api.post(`/api/backups/${open.backup.name}/restore`)); }}>Everything on the server goes back to how it was then: every account, recipe, folder, list and setting. What changed since is lost, and everyone signs in again. The server is backed up first, so you can undo this.</${Confirm}>`}
    ${open?.file && html`<${Confirm} title="Restore from this file?" action="Restore" onClose=${() => setOpen(null)} onConfirm=${async () => { fromFile(open.file); }}>Everything on this server is replaced by ${open.file.name}: every account, recipe, folder and list. The server is backed up first. Everyone signs in again.</${Confirm}>`}`;
}
