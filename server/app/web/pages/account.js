// Signing in, the first account, invites, shared recipes, and your own settings.
import { html, useEffect, useState } from '../lib.js';
import { Button, Confirm, Dialog, Empty, Field, Icon, IconButton, PageHead, Problem, Segments, Spinner } from '../ui.js';
import { api, attempt, forget, go, jobs, loadSession, place, recipesChanged, Refused, remember, saveUnits, say, session, units, useData } from '../store.js';
import { followJobs } from './save.js';
import { Avatar } from './people.js';

function Welcome({ title, children, note }) {
  useEffect(() => { document.title = `${title} · Dishstash`; }, [title]);
  return html`<div class="welcome"><div class="welcome-art" aria-hidden="true"><img src=${new URL('../icons/plate.webp', import.meta.url).pathname} alt="" /></div>
    <main><div class="brand"><img src=${new URL('../icons/icon-192.png', import.meta.url).pathname} alt="" />Dishstash</div><h1>${title}</h1>${note && html`<p class="lead">${note}</p>`}${children}
      <footer>A self-hosted recipe app: save recipes from anywhere, plan meals and share grocery lists. <a href="/privacy" data-outside>Privacy policy</a> <a href="https://github.com/ICHlMOKU/dishstash" target="_blank" rel="noopener">Dishstash on GitHub</a></footer></main></div>`;
}

/** A form that shows what went wrong right above its button. */
function Form({ action, onSend, children }) {
  const [problem, setProblem] = useState('');
  const [busy, setBusy] = useState(false);
  const send = async (event) => {
    event.preventDefault();
    setBusy(true);
    setProblem('');
    try { await onSend(); } catch (failed) { setProblem(failed instanceof Refused ? failed.message : "That didn't work. Try again."); }
    setBusy(false);
  };
  return html`<form class="form" onSubmit=${send}>${children}${problem && html`<p class="problem" role="alert"><${Icon} name="circle-alert" size=${18} />${problem}</p>`}<${Button} kind="main" type="submit" busy=${busy}>${action}</${Button}></form>`;
}

const entered = async () => { forget(); await loadSession(); recipesChanged.set((n) => n + 1); followJobs(); };

export function SignIn() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  return html`<${Welcome} title="Sign in" note="Use the same username and password as in the Dishstash app.">
    <${Form} action="Sign in" onSend=${async () => { await api.post('/api/auth/login', { username, password }); await entered(); }}>
      <${Field} label="Username" value=${username} onInput=${setUsername} autocomplete="username" autocapitalize="none" spellcheck="false" required autofocus />
      <${Field} label="Password" type="password" value=${password} onInput=${setPassword} autocomplete="current-password" required /></${Form}>
    <p class="hint">No account? The admin of this server makes them, or invites you with a link.</p></${Welcome}>`;
}

function NewAccount({ action, onSend, children }) {
  const [name, setName] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  return html`<${Form} action=${action} onSend=${() => onSend({ display_name: name, username, password })}>${children}
    <${Field} label="Your name" value=${name} onInput=${setName} autocomplete="name" required maxlength="60" />
    <${Field} label="Username" value=${username} onInput=${setUsername} autocomplete="username" autocapitalize="none" spellcheck="false" required />
    <${Field} label="Password" type="password" value=${password} onInput=${setPassword} autocomplete="new-password" minlength="6" required hint="At least 6 characters." /></${Form}>`;
}

export function Setup() {
  const [code, setCode] = useState('');
  return html`<${Welcome} title="Set up your server" note="Make the first account. It's the admin of this server.">
    <${NewAccount} action="Make the admin account" onSend=${async (account) => { await api.post('/api/auth/setup', { ...account, setup_code: code }); await entered(); }}>
      <${Field} label="Setup code" value=${code} onInput=${setCode} required autofocus autocomplete="off" autocapitalize="characters" hint="It's in this server's log. On Unraid: click the Dishstash icon, then Logs." /></${NewAccount}></${Welcome}>`;
}

export function NewPassword() {
  const [old, setOld] = useState('');
  const [password, setPassword] = useState('');
  return html`<${Welcome} title="Choose your own password" note="The one you signed in with was made by the admin.">
    <${Form} action="Save password" onSend=${async () => { await api.put('/api/me/password', { current_password: old, new_password: password }); await entered(); }}>
      <${Field} label="The password you were given" type="password" value=${old} onInput=${setOld} autocomplete="current-password" required autofocus />
      <${Field} label="Your new password" type="password" value=${password} onInput=${setPassword} autocomplete="new-password" minlength="6" required hint="At least 6 characters." /></${Form}><${Button} kind="plain" onClick=${signOut}>Sign out</${Button}></${Welcome}>`;
}

export async function signOut() {
  await api.post('/api/auth/logout').catch(() => {});
  forget();
  jobs.set([]);
  session.set((now) => ({ ...now, user: null }));
  go('/', { replace: true });
}

const opened = (invite) => go(invite.kind === 'folder' ? `/folders/${invite.target_id}` : '/groceries', { replace: true });

export function Invite({ code, user }) {
  const { data, problem, load } = useData(`/api/invites/${encodeURIComponent(code)}`);
  const [having, setHaving] = useState(false);
  if (problem) return html`<${Welcome} title="This invite doesn't work"><p class="lead">${problem.message}</p><${Button} onClick=${() => go('/', { replace: true })}>Go to Dishstash</${Button}></${Welcome}>`;
  if (!data) return html`<${Spinner} />`;
  const accept = async () => { const invite = await api.post(`/api/invites/${encodeURIComponent(code)}/accept`); remember.set('list', invite.kind === 'folder' ? remember.get('list', null) : invite.target_id); forget(); opened(invite); };
  const title = `${data.inviter} shared ${data.kind === 'folder' ? 'a recipe folder' : 'a grocery list'} with you`;
  if (user) return html`<${Welcome} title=${title} note=${data.name}><${Button} kind="main" onClick=${() => attempt(accept)}>Join ${data.name}</${Button}></${Welcome}>`;
  if (having) return html`<${SignIn} />`;
  return html`<${Welcome} title=${title} note=${`Make an account to open ${data.name}.`}><${NewAccount} action="Make account and join" onSend=${async (account) => { const invite = await api.post('/api/auth/register', { ...account, invite: code }); await entered(); if (invite.kind !== 'folder') remember.set('list', invite.target_id); opened(invite); }} />
    <${Button} kind="plain" onClick=${() => setHaving(true)}>I already have an account</${Button}></${Welcome}>`;
}

/** Someone's shared recipe, on its way into your own. */
export function SaveShared({ token }) {
  const [problem, setProblem] = useState(null);
  useEffect(() => {
    api.post(`/api/shared/${encodeURIComponent(token)}/save`).then((saved) => { recipesChanged.set((n) => n + 1); go(`/recipes/${saved.id}`, { replace: true }); say('Saved to your recipes.'); }, setProblem);
  }, []);
  return problem ? html`<${Problem} problem=${problem} />` : html`<${Spinner} />`;
}

const ago = (text) => {
  const minutes = Math.round((Date.now() - new Date(text)) / 60000);
  if (minutes < 400) return 'today';
  const days = Math.round(minutes / 1440);
  return days < 1 ? 'today' : days === 1 ? 'yesterday' : days < 60 ? `${days} days ago` : new Date(text).toLocaleDateString('en-AU', { day: 'numeric', month: 'short', year: 'numeric' });
};

export function Settings() {
  const { user } = session.use();
  const measure = units.use();
  const devices = useData('/api/me/sessions');
  const health = useData('/api/health');
  const [look, setLook] = useState(document.documentElement.dataset.look ?? 'auto');
  const [name, setName] = useState(user.display_name);
  const [open, setOpen] = useState(null);
  const pickLook = (next) => {
    setLook(next);
    try { next === 'auto' ? localStorage.removeItem('look') : localStorage.setItem('look', next); } catch { /* private browsing */ }
    if (next === 'auto') delete document.documentElement.dataset.look; else document.documentElement.dataset.look = next;
  };
  const rename = async () => { if (await attempt(() => api.put('/api/me', { display_name: name }))) { await loadSession(); say('Name saved.'); } };
  return html`<div class="page settings"><${PageHead} title="Settings"><${Button} icon="log-out" onClick=${signOut}>Sign out</${Button}></${PageHead}>
    <section><h2>You</h2><div class="who"><${Avatar} name=${user.display_name} size=${56} /><div><strong>${user.display_name}</strong><small>${user.username}${user.is_admin ? ', admin' : ''}</small></div></div>
      <div class="inline"><${Field} label="Name" value=${name} onInput=${setName} maxlength="60" /><${Button} disabled=${!name.trim() || name === user.display_name} onClick=${rename}>Save</${Button}></div>
      <${Button} icon="key-round" onClick=${() => setOpen('password')}>Change password</${Button}></section>
    <section><h2>Units</h2><p class="hint">How amounts show in every recipe, here and in the app. The recipes keep their own words.</p><${Segments} label="Units" value=${measure} onChange=${saveUnits} options=${[['asWritten', 'As written'], ['metric', 'Metric'], ['us', 'US']]} /></section>
    <section><h2>Look</h2><${Segments} label="Look" value=${look} onChange=${pickLook} options=${[['auto', 'Like this device'], ['light', 'Light'], ['dark', 'Dark']]} /></section>
    <section><h2>Signed in on</h2>${devices.data ? html`<div class="people">${devices.data.map((device) => html`<div key=${device.id}><span class="device"><${Icon} name=${/ on (Mac|Windows|Linux)/.test(device.device) ? 'monitor' : 'smartphone'} /></span><span><strong>${device.device}</strong><small>${device.this_one ? 'This one' : `Last used ${ago(device.last_used)}`}</small></span>
        ${!device.this_one && html`<${IconButton} icon="log-out" size=${18} label=${`Sign out ${device.device}`} onClick=${() => attempt(async () => devices.change(await api.delete(`/api/me/sessions/${device.id}`)))} />`}</div>`)}</div>
        ${devices.data.length > 1 && html`<${Button} onClick=${() => setOpen('others')}>Sign out everywhere else</${Button}>`}` : html`<${Spinner} />`}</section>
    ${user.is_admin && html`<section><h2>Running the server</h2><p class="hint">AI, people, storage, backups and logs are set in the Dishstash app on your phone for now. They come to this page next.</p></section>`}
    <section><h2>About</h2><p>Dishstash ${(health.data?.version ?? '').split('-')[0]}, made by Armin (ICHlMOKU).</p><p class="links"><a href="https://github.com/ICHlMOKU/dishstash" target="_blank" rel="noopener">Dishstash on GitHub</a><a href="https://github.com/ICHlMOKU/dishstash/releases/latest" target="_blank" rel="noopener">Android app</a><a href="https://github.com/ICHlMOKU/dishstash/wiki" target="_blank" rel="noopener">Guide</a><a href="/privacy" data-outside>Privacy policy</a></p></section>
    ${open === 'password' && html`<${Password} onClose=${() => { setOpen(null); devices.load(); }} />`}
    ${open === 'others' && html`<${Confirm} title="Sign out everywhere else?" action="Sign them out" onClose=${() => setOpen(null)} onConfirm=${async () => devices.change(await api.delete('/api/me/sessions'))}>Your phone and other browsers have to sign in again.</${Confirm}>`}</div>`;
}

function Password({ onClose }) {
  const [old, setOld] = useState('');
  const [password, setPassword] = useState('');
  return html`<${Dialog} title="Change password" onClose=${onClose}><${Form} action="Save password" onSend=${async () => { await api.put('/api/me/password', { current_password: old, new_password: password }); onClose(); say('Password changed. Your other devices were signed out.'); }}>
    <${Field} label="Current password" type="password" value=${old} onInput=${setOld} autocomplete="current-password" required autofocus /><${Field} label="New password" type="password" value=${password} onInput=${setPassword} autocomplete="new-password" minlength="6" required hint="At least 6 characters." /></${Form}></${Dialog}>`;
}
