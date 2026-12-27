// Signing in, the first account, invites, shared recipes, and your own settings.
import { html, useEffect, useState } from '../lib.js';
import { Button, Field, Icon, Problem, Spinner } from '../ui.js';
import { api, attempt, forget, go, jobs, loadSession, recipesChanged, Refused, remember, say, session, useData } from '../store.js';
import { leave } from '../kept.js';
import { followJobs } from './save.js';
import { stopEvening, stopTimer, timers } from './timers.js';

function Welcome({ title, children, note }) {
  useEffect(() => { document.title = `${title} · Dishstash`; }, [title]);
  return html`<div class="welcome"><div class="welcome-art" aria-hidden="true"><img src=${new URL('../icons/plate.webp', import.meta.url).pathname} alt="" /></div>
    <main><div class="brand"><img src=${new URL('../icons/icon-192.png', import.meta.url).pathname} alt="" />Dishstash</div><h1>${title}</h1>${note && html`<p class="lead">${note}</p>`}${children}
      <footer>A self-hosted recipe app: save recipes from anywhere, plan meals and share grocery lists. <a href="/privacy" data-outside>Privacy policy</a> <a href="https://github.com/ICHlMOKU/dishstash" target="_blank" rel="noopener">Dishstash on GitHub</a></footer></main></div>`;
}

/** A form that shows what went wrong right above its button. */
export function Form({ action, onSend, children }) {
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
  // the server forgets this browser's timers and reminders; without a connection that isn't waited for
  const told = Promise.allSettled([stopEvening(), ...timers.get().map((timer) => stopTimer(timer.id))]);
  await Promise.race([told, new Promise((done) => { setTimeout(done, 2000); })]);
  await Promise.race([api.post('/api/auth/logout').catch(() => {}), new Promise((done) => { setTimeout(done, 5000); })]);
  await leave();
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

/** Someone's shared recipe, on its way into your own. It is saved straight away from the page that shows it, where it was
 * just asked for; a link from anywhere else is asked about first. */
export function SaveShared({ token }) {
  const { data, problem } = useData(`/api/shared/${encodeURIComponent(token)}`);
  const [failed, setFailed] = useState(null);
  const save = async () => {
    try {
      const saved = await api.post(`/api/shared/${encodeURIComponent(token)}/save`);
      recipesChanged.set((n) => n + 1);
      go(`/recipes/${saved.id}`, { replace: true });
      say('Saved to your recipes.');
    } catch (wrong) { setFailed(wrong); }
  };
  const asked = document.referrer === `${location.origin}/s/${token}`;
  useEffect(() => { if (asked) save(); }, []);
  if (failed || problem) return html`<${Problem} problem=${failed ?? problem} />`;
  if (asked || !data) return html`<${Spinner} />`;
  return html`<${Welcome} title="Save this recipe?" note=${data.title}><p class="hint">Shared by ${data.shared_by}. You get your own copy.</p>
    <${Button} kind="main" icon="plus" onClick=${save}>Save to my recipes</${Button}> <${Button} kind="plain" onClick=${() => go('/', { replace: true })}>Not now</${Button}></${Welcome}>`;
}
