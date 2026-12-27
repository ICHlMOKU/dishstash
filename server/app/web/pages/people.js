// Who a folder or a grocery list is shared with, and the link that invites someone.
import { html, useState } from '../lib.js';
import { Button, copyText, Dialog, IconButton } from '../ui.js';
import { api, attempt, say, session } from '../store.js';

export const Avatar = ({ name, size = 38 }) => html`<span class="avatar" style=${`--size:${size}px`} aria-hidden="true">${(name ?? '?').trim()[0]?.toUpperCase()}</span>`;

export function People({ what, path, thing, onClose, onChange }) {
  const [link, setLink] = useState(null);
  const owner = thing.role === 'owner';
  const me = session.get().user.id;
  const invite = () => attempt(async () => setLink((await api.post(`${path}/invite`)).url));
  return html`<${Dialog} title=${`Share ${thing.name}`} onClose=${onClose}><div class="people">${thing.members.map((person) => html`<div key=${person.id}><${Avatar} name=${person.display_name} /><span><strong>${person.display_name}</strong><small>${person.is_owner ? 'Owner' : 'Can add and take out'}</small></span>
      ${owner && !person.is_owner && person.id !== me && html`<${IconButton} icon="x" size=${18} label=${`Remove ${person.display_name}`} onClick=${() => attempt(async () => { await api.delete(`${path}/members/${person.id}`); onChange(); })} />`}</div>`)}</div>
    ${!owner ? html`<p>Only ${thing.members.find((person) => person.is_owner)?.display_name ?? 'the owner'}, who owns this ${what}, can invite people.</p>` : link ? html`<p>Send this link to someone. It works for 14 days, and lets them make an account here if they don't have one.</p><div class="copy"><input readonly value=${link} aria-label="Invite link" onFocus=${(event) => event.target.select()} />
      <${Button} kind="main" icon="copy" onClick=${async () => say(await copyText(link) ? 'Link copied.' : 'Select the link and copy it.')}>Copy</${Button}></div>`
      : html`<p>Everyone you invite sees the same ${what} and can change what's in it.</p><${Button} kind="main" icon="link" onClick=${invite}>Make an invite link</${Button}>`}</${Dialog}>`;
}
