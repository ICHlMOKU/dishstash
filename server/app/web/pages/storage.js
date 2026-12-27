// Where videos and photos are kept: the server's own (admin), and each person's Google Drive, Dropbox or OneDrive.
import { html, useEffect, useRef, useState } from '../lib.js';
import { Button, Confirm, Dialog, Field, Icon, Pill, Problem, Spinner, Switch } from '../ui.js';
import { api, attempt, loadSession, say, session, useData } from '../store.js';
import { CopyButton } from './settings.js';

const DRIVES = { gdrive: 'Google Drive', dropbox: 'Dropbox', onedrive: 'OneDrive' };
const CHOICES = { b2: 'Backblaze', r2: 'Cloudflare R2', s3: 'Other S3', ...DRIVES };
const ADDRESSES = { b2: 's3.us-west-004.backblazeb2.com', r2: 'https://<account id>.r2.cloudflarestorage.com', s3: 'https://s3.example.com' };
const HOW = {
  b2: 'In Backblaze, create a private bucket, then under Application Keys add a key for that bucket with Read and Write. The address is the Endpoint shown with the bucket.',
  r2: 'In Cloudflare, create an R2 bucket, then an R2 API token with Object Read & Write for it. The address is the S3 address Cloudflare shows, ending in r2.cloudflarestorage.com.',
  s3: 'Any storage that works like Amazon S3: its address, a bucket, and a key that may read and write it.',
};

const trim = (n) => n.toFixed(1).replace(/\.0$/, '');
export function size(bytes) {
  const mb = 1024 * 1024;
  if (bytes < mb) return bytes ? `${Math.ceil(bytes / 1024)} KB` : '0 MB';
  return bytes < 1024 * mb ? `${Math.round(bytes / mb)} MB` : `${trim(bytes / (1024 * mb))} GB`;
}
const gb = (text) => { const n = Number(String(text).trim().replace(',', '.')); return Number.isFinite(n) ? n : NaN; };

const Used = ({ part }) => html`<div class=${`used ${part >= 0.8 ? 'high' : ''}`}><span style=${`width:${Math.min(100, Math.round(part * 100))}%`} /></div>`;

/** Loads again while files are moving. */
function useMoving(state, load) {
  const working = state?.moving?.state === 'working';
  useEffect(() => {
    if (!working) return undefined;
    const every = setInterval(() => { if (!document.hidden) load(); }, 2500);
    return () => clearInterval(every);
  }, [working]);
  return working;
}

const Moving = ({ moving, working }) => (working ? html`<p>Moving files: ${moving.done} of ${moving.total}</p><progress class="bar" max=${Math.max(1, moving.total)} value=${moving.done} />` : moving?.message ? html`<p class="hint">${moving.message}</p>` : null);

const signIn = (provider, to) => attempt(async () => { const { url } = await api.post('/api/storage/connect', { provider, to, web: true }); location.assign(url); });

function Limit({ value, none, onSave, onClose }) {
  const [typed, setTyped] = useState(value == null ? '' : String(Number(value.toFixed(2))));
  const [problem, setProblem] = useState('');
  const save = async () => {
    const n = typed.trim() === '' && none ? 0 : gb(typed);
    if (!(n > 0 || (none && n === 0))) { setProblem('Type the limit in GB, for example 10.'); return; }
    if (await onSave(n)) onClose();
  };
  return html`<${Dialog} title="Limit" onClose=${onClose} actions=${html`<${Button} kind="main" onClick=${save}>Save</${Button}>`}><${Field} label="GB" inputmode="decimal" value=${typed} onInput=${setTyped} placeholder=${none ? 'No limit' : '10'} hint=${problem || (none ? 'Empty for no limit.' : '')} autofocus onKeyDown=${(event) => event.key === 'Enter' && save()} /></${Dialog}>`;
}

export function ServerStorage() {
  const { data, problem, load, change } = useData('/api/storage');
  const [editing, setEditing] = useState(false);
  const [open, setOpen] = useState(null);
  const working = useMoving(data, load);
  if (!data) return problem ? html`<${Problem} problem=${problem} again=${load} />` : html`<${Spinner} />`;
  const call = async (run) => { const next = await attempt(run); if (next) { change(next); loadSession().catch(() => {}); } return next; };
  const drive = DRIVES[data.provider];
  const close = () => setOpen(null);
  return html`<section><p>Recipe videos and photos are kept on this server, or in cloud storage if you like. The recipes themselves always stay here. Nothing goes up past your limit, so the cloud never charges more than you chose.</p>
      <div class="totals"><div><strong>${size(data.server_bytes)}</strong><small>On this server</small></div>${data.connected && html`<div><strong>${size(data.cloud_bytes)}</strong><small>In the cloud, of ${trim(data.limit_gb)} GB</small><${Used} part=${data.cloud_bytes / (data.limit_gb * 1024 ** 3)} /></div>`}</div>
      ${data.note && html`<p class="problem"><${Icon} name="circle-alert" size=${18} />${data.note}</p>`}</section>
    ${data.connected && !editing ? html`<section><h3>${drive ? data.label : `${data.providers[data.provider]}, ${data.bucket}`}</h3><p class="hint">${drive ? "Only Dishstash's own folder in it is used." : `${data.endpoint}, key ${data.key_id}`}</p>
        <${Switch} on=${data.on} label="Keep new videos and photos in the cloud" hint="They're saved here first, then moved up in the background." onChange=${(on) => call(() => api.put('/api/storage', { on }))} />
        <div class="setting-row"><span><strong>Limit: ${trim(data.limit_gb)} GB</strong><small>You get a warning at 80%.${drive ? '' : ' Backblaze and Cloudflare each give 10 GB free.'}</small></span><${Button} small onClick=${() => setOpen('limit')}>Change</${Button}></div>
        <${Moving} moving=${data.moving} working=${working} />
        <div class="row-buttons"><${Button} icon="upload" disabled=${working} onClick=${() => setOpen('cloud')}>Move all to the cloud</${Button}><${Button} icon="download" disabled=${working || !data.cloud_files} onClick=${() => setOpen('server')}>Bring all back</${Button}>
          <${Button} kind="plain" onClick=${() => setEditing(true)}>Change storage</${Button}><${Button} kind="plain" disabled=${working || data.cloud_files > 0} onClick=${() => setOpen('disconnect')}>Disconnect</${Button}></div>
        ${data.cloud_files > 0 && html`<p class="hint">To disconnect, bring everything back first.</p>`}</section>`
      : html`<${Connect} data=${data} took=${(next) => { change(next); setEditing(false); loadSession().catch(() => {}); }} onCancel=${data.connected && (() => setEditing(false))} />`}
    <section><h3>Sign-in apps</h3><p class="hint">Before anyone can connect Google Drive, Dropbox or OneDrive, for the server or for themselves, this server needs its own sign-in app for it. That's a one-time setup of about five minutes each.</p>
      <div class="people">${Object.entries(DRIVES).map(([id, name]) => html`<div key=${id}><span class="device"><${Icon} name=${data.apps[id].ready ? 'check' : 'key-round'} /></span><span><strong>${name}</strong><small>${data.apps[id].ready ? 'Set up' : 'Not set up'}</small></span><${Button} small onClick=${() => setOpen(id)}>${data.apps[id].ready ? 'Change' : 'Set up'}</${Button}></div>`)}</div></section>
    ${open === 'limit' && html`<${Limit} value=${data.limit_gb} onClose=${close} onSave=${(limit_gb) => call(() => api.put('/api/storage', { limit_gb }))} />`}
    ${open === 'cloud' && html`<${Confirm} title="Move all to the cloud?" action="Move" safe onClose=${close} onConfirm=${async () => change(await api.post('/api/storage/move', { to: 'cloud' }))}>Every video and photo on this server goes up, as far as your limit allows, and is then removed from the server.</${Confirm}>`}
    ${open === 'server' && html`<${Confirm} title="Bring all back?" action="Bring back" safe onClose=${close} onConfirm=${async () => change(await api.post('/api/storage/move', { to: 'server' }))}>Every video and photo in the cloud comes back to this server and is then deleted from the cloud.</${Confirm}>`}
    ${open === 'disconnect' && html`<${Confirm} title="Disconnect cloud storage?" action="Disconnect" onClose=${close} onConfirm=${async () => change(await api.delete('/api/storage'))}>New videos and photos stay on this server. The keys or the sign-in are forgotten.</${Confirm}>`}
    ${DRIVES[open] && html`<${SignInApp} id=${open} app=${data.apps[open]} onClose=${close} took=${(next) => { change(next); say(`${DRIVES[open]} is set up. It can be connected now.`); close(); }} forget=${() => call(() => api.delete(`/api/storage/apps/${open}`)).then((next) => next && close())} />`}`;
}

function Connect({ data, took, onCancel }) {
  const [provider, setProvider] = useState(data.connected ? data.provider : 'b2');
  const [form, setForm] = useState({ endpoint: data.endpoint, bucket: data.bucket, key_id: data.key_id, secret: '', region: data.region });
  const [problem, setProblem] = useState('');
  const set = (name) => (value) => setForm((now) => ({ ...now, [name]: value }));
  const drive = DRIVES[provider];
  const ready = data.apps[provider]?.ready;
  const connect = async () => {
    if (!form.endpoint.trim() || !form.bucket.trim() || !form.key_id.trim()) { setProblem('Fill in the address, the bucket and the key ID.'); return; }
    if (!form.secret.trim() && !data.secret_hint) { setProblem('Paste the secret key.'); return; }
    setProblem('');
    try { took(await api.post('/api/storage/test', { provider, ...form })); say('Connected. A test file went up, was read back and deleted.'); } catch (failed) { setProblem(failed.message); }
  };
  return html`<section><h3>Connect cloud storage</h3><div class="pills">${Object.entries(CHOICES).map(([id, name]) => html`<${Pill} on=${provider === id} onClick=${() => { setProvider(id); setProblem(''); }}>${name}</${Pill}>`)}</div>
    ${drive ? html`<p class="hint">${ready ? `Sign in with the account whose ${drive} should keep everyone's videos and photos. Dishstash only uses its own folder in it.` : `${drive} needs this server's own sign-in app first. Set it up below.`}</p>
        <${Button} kind="main" icon="log-in" disabled=${!ready} onClick=${() => signIn(provider, 'server')}>Connect ${drive}</${Button}>`
      : html`<p class="hint">${HOW[provider]}</p><${Field} label="Address" value=${form.endpoint} onInput=${set('endpoint')} placeholder=${ADDRESSES[provider]} autocapitalize="none" spellcheck="false" />
        <div class="two"><${Field} label="Bucket" value=${form.bucket} onInput=${set('bucket')} autocapitalize="none" spellcheck="false" /><${Field} label="Key ID" value=${form.key_id} onInput=${set('key_id')} autocomplete="off" autocapitalize="none" spellcheck="false" /></div>
        <${Field} label="Secret key" type="password" autocomplete="off" value=${form.secret} onInput=${set('secret')} hint=${data.secret_hint && `Saved ${data.secret_hint}. Leave empty to keep it.`} />
        ${provider === 's3' && html`<${Field} label="Region" value=${form.region} onInput=${set('region')} placeholder="us-east-1" />`}
        ${problem && html`<p class="problem" role="alert"><${Icon} name="circle-alert" size=${18} />${problem}</p>`}<${Button} kind="main" onClick=${connect}>Test and connect</${Button}>`}
    ${onCancel && html`<${Button} kind="plain" onClick=${onCancel}>Cancel</${Button}>`}</section>`;
}

/** The admin's one-time steps in each service's developer site, with this server's own addresses filled in. */
function setupSteps(id, address) {
  const back = html`<code>${address}/api/storage/callback</code>`;
  const labels = new URL(address).hostname.split('.');
  const domain = labels.length > 2 ? labels.slice(-2).join('.') : labels.join('.');
  if (id === 'gdrive') return ['Open console.cloud.google.com and make a project (any name, such as Dishstash).', 'APIs & Services, Library: turn on the Google Drive API.',
    html`Google Auth Platform, Branding: the app name (Dishstash) and your email. Home page <code>${address}</code>, privacy policy <code>${address}/privacy</code>, authorized domain <code>${domain}</code>. Your email again under Developer contact. Save.`,
    'Audience: External, then Publish app, so it is In production. In Testing, Google signs Dishstash out every 7 days.', html`Data access, Add or remove scopes: add <code>…/auth/drive.file</code> (only the files Dishstash makes).`,
    html`Clients, Create client, Web application. Under Authorized redirect URIs add ${back}`, 'Copy the Client ID and the Client secret into the boxes below.'];
  if (id === 'dropbox') return ['Open dropbox.com/developers/apps, Create app, Scoped access, App folder, and give it a name nobody has used (such as Dishstash Sam).', 'Permissions: tick files.content.write and files.content.read, then Submit.',
    html`Settings, Redirect URIs: add ${back}`, 'Settings, Development users: Enable additional users, so other people on your server can connect too (up to 500).', 'Copy the App key and the App secret into the boxes below.'];
  return [html`Open entra.microsoft.com, App registrations, New registration. Name: Dishstash. Supported account types: accounts in any organizational directory and personal Microsoft accounts. Redirect URI: Web, ${back}`,
    'API permissions, Add a permission, Microsoft Graph, Delegated: Files.ReadWrite.AppFolder, User.Read and offline_access.', 'Certificates & secrets, New client secret (it lasts up to 24 months; make a new one before it runs out) and copy its Value.',
    'Copy the Application (client) ID from Overview and the secret Value into the boxes below.'];
}

function SignInApp({ id, app, onClose, took, forget }) {
  const [clientId, setClientId] = useState(app.client_id);
  const [secret, setSecret] = useState('');
  const [problem, setProblem] = useState('');
  const address = location.origin;
  const https = address.startsWith('https://');
  const save = async () => {
    if (!clientId.trim() || (!secret.trim() && !app.secret_hint)) { setProblem('Paste the client ID and the client secret.'); return; }
    try { took(await api.put(`/api/storage/apps/${id}`, { client_id: clientId, client_secret: secret, address })); } catch (failed) { setProblem(failed.message); }
  };
  return html`<${Dialog} title=${`${app.name} sign-in app`} wide onClose=${onClose} actions=${html`${app.ready && html`<${Button} kind="plain" onClick=${forget}>Remove</${Button}>`}<${Button} kind="main" disabled=${!https} onClick=${save}>Save</${Button}>`}>
    ${!https && html`<p class="caution">${app.name} only sends people back to an https address. Open this page with your server's https address first.</p>`}
    <ol class="how">${setupSteps(id, address).map((step) => html`<li>${step}</li>`)}</ol><p><${CopyButton} text=${`${address}/api/storage/callback`} label="Copy the redirect address" /></p>
    <${Field} label=${id === 'dropbox' ? 'App key' : 'Client ID'} value=${clientId} onInput=${setClientId} autocomplete="off" spellcheck="false" />
    <${Field} label=${id === 'dropbox' ? 'App secret' : 'Client secret'} type="password" autocomplete="off" value=${secret} onInput=${setSecret} hint=${app.secret_hint && `Saved ${app.secret_hint}. Leave empty to keep it.`} />
    ${problem && html`<p class="problem" role="alert"><${Icon} name="circle-alert" size=${18} />${problem}</p>`}</${Dialog}>`;
}

export function MyStorage() {
  const { user } = session.use();
  const { data, problem, load, change } = useData('/api/me/storage');
  const [open, setOpen] = useState(null);
  const working = useMoving(data, load);
  if (!data) return problem ? html`<${Problem} problem=${problem} again=${load} />` : html`<${Spinner} />`;
  const call = async (run) => { const next = await attempt(run); if (next) change((now) => ({ ...next, usage: next.usage ?? now.usage })); return next; };
  const close = () => setOpen(null);
  const { name } = data;
  return html`<section><p>Keep your recipes' videos and photos in your own Google Drive, Dropbox or OneDrive. The recipes themselves stay on the server, and what's in your account doesn't count toward a limit the admin set for you.</p>
    ${!data.connected ? html`<p><strong>Now: ${data.server_cloud ? `in the server's cloud storage (${data.server_cloud})` : 'on the server'}.</strong></p>
        ${!data.available.length ? html`<p class="hint">${user.is_admin ? 'Set up Google Drive, Dropbox or OneDrive first, in Server storage under Sign-in apps.' : "The admin hasn't set up Google Drive, Dropbox or OneDrive on this server yet."}</p>`
          : html`<div class="row-buttons">${data.available.map((s) => html`<${Button} kind="main" icon="log-in" onClick=${() => signIn(s.id, 'me')}>Connect ${s.name}</${Button}>`)}</div><p class="hint">You sign in on its own page and come back here. Dishstash only uses its own folder in your account.</p>`}`
      : html`<div class="totals"><div><strong>${size(data.bytes)}</strong><small>Yours in ${name}, ${data.files} files</small></div>${data.usage?.total > 0 && html`<div><strong>${size(data.usage.used)}</strong><small>Used in the whole account, of ${size(data.usage.total)}</small><${Used} part=${data.usage.used / data.usage.total} /></div>`}</div>
        ${data.account && html`<p class="hint">${data.account}</p>`}${data.note && html`<p class="problem"><${Icon} name="circle-alert" size=${18} />${data.note}</p>`}
        <${Switch} on=${data.on} label=${`Keep my new videos and photos in ${name}`} hint="They're saved on the server first, then moved up in the background." onChange=${(on) => call(() => api.put('/api/me/storage', { on }))} />
        <div class="setting-row"><span><strong>${data.limit_gb ? `Limit: ${trim(data.limit_gb)} GB` : 'No limit'}</strong><small>${data.limit_gb ? 'Past this, new videos and photos stay on the server.' : "Only your account's own space. Set one to keep room for the rest of your account."}</small></span><${Button} small onClick=${() => setOpen('limit')}>Change</${Button}></div>
        <${Moving} moving=${data.moving} working=${working} />
        <div class="row-buttons"><${Button} icon="upload" disabled=${working} onClick=${() => setOpen('cloud')}>Move mine to ${name}</${Button}><${Button} icon="download" disabled=${working || !data.files} onClick=${() => setOpen('server')}>Bring them back</${Button}>
          <${Button} kind="plain" disabled=${working || data.files > 0} onClick=${() => setOpen('disconnect')}>Disconnect</${Button}></div>${data.files > 0 && html`<p class="hint">To disconnect, bring them back to the server first.</p>`}`}</section>
    ${open === 'limit' && html`<${Limit} none value=${data.limit_gb} onClose=${close} onSave=${(limit_gb) => call(() => api.put('/api/me/storage', { limit_gb }))} />`}
    ${open === 'cloud' && html`<${Confirm} title=${`Move them to ${name}?`} action="Move" safe onClose=${close} onConfirm=${async () => change(await api.post('/api/me/storage/move', { to: 'cloud' }))}>Every video and photo of your recipes that's on the server goes up to your ${name}, and is then removed from the server.</${Confirm}>`}
    ${open === 'server' && html`<${Confirm} title="Bring them back?" action="Bring back" safe onClose=${close} onConfirm=${async () => change(await api.post('/api/me/storage/move', { to: 'server' }))}>Every video and photo in your ${name} comes back to the server and is then deleted from ${name}.</${Confirm}>`}
    ${open === 'disconnect' && html`<${Confirm} title=${`Disconnect ${name}?`} action="Disconnect" onClose=${close} onConfirm=${async () => change(await api.delete('/api/me/storage'))}>Your new videos and photos stay on the server again. Dishstash forgets the sign-in.</${Confirm}>`}`;
}
