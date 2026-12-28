// Settings: on a computer the list stays beside what's open; on a phone the list comes first.
import { html, useEffect, useRef, useState } from '../lib.js';
import { Button, Confirm, Dialog, Field, Icon, IconButton, PageHead, Problem, Segments, Spinner, Switch, Words } from '../ui.js';
import { api, attempt, loadSession, recipesChanged, say, saveUnits, session, units, useData } from '../store.js';
import { copyCount, sync, waiting } from '../kept.js';
import { apple, installed, log, secure } from '../log.js';
import { address, canRingClosed, eveningTime, mayRingClosed, setEvening, stopEvening } from './timers.js';
import { canListen } from './cook.js';
import { Form, signOut } from './account.js';
import { Avatar } from './people.js';
import { SmartImport } from './ai.js';
import { MyStorage, ServerStorage } from './storage.js';
import { Backups, ServerPeople } from './server.js';
import { Logs } from './logs.js';
import { HELP } from './guide.js';

const SECTIONS = [
  ['you', 'users', 'You', 'Name, password, units, look, where you are signed in', You],
  ['device', 'smartphone', 'This device', 'Home screen, timers, reminders and use without internet', Device],
  ['files', 'archive', 'Export and import', 'All your recipes in one file, and back', Files],
  ['smart-import', 'sparkles', 'Smart import', 'The AI that reads your recipes, and your sign-ins', SmartImport],
  ['my-storage', 'cloud', 'My storage', 'Your videos and photos in your own Google Drive, Dropbox or OneDrive', MyStorage],
  null,
  ['people', 'user-plus', 'People', 'Add accounts, limits, passwords', ServerPeople, true],
  ['server-storage', 'hard-drive', 'Server storage', "Where everyone's videos and photos are kept", ServerStorage, true],
  ['backups', 'database', 'Backups', 'Every night, and when you want one', Backups, true],
  null,
  ['guide', 'book-open', 'Guide', 'How everything works, step by step'],
  ['logs', 'scroll-text', 'Logs', 'What happened, and what went wrong', Logs],
  ['about', 'info', 'About', "Version, what's new and licences", About],
];

export function Settings({ section }) {
  const { user } = session.use();
  const shown = SECTIONS.filter((item) => item === null || !item[4] || !item[5] || user.is_admin);
  const list = shown.filter((item, i) => item !== null || (shown[i - 1] ?? null) !== null).map((item) => item);
  const now = list.find((item) => item?.[4] && item[0] === (section ?? 'you'));
  const Shown = now?.[4];
  useEffect(() => { document.title = `${section && now ? now[2] : 'Settings'} · Dishstash`; }, [section]);
  return html`<div class=${`page settings ${section ? 'inside' : ''}`}>
    <nav class="settings-menu" aria-label="Settings"><h1>Settings</h1>${list.map((item) => (item === null ? html`<hr />` : html`<a key=${item[0]} href=${item[4] ? `/settings/${item[0]}` : '/guide'} class=${now === item ? 'on' : ''} aria-current=${now === item ? 'page' : undefined}>
      <${Icon} name=${item[1]} size=${21} /><span>${item[2]}<small>${item[3]}</small></span><${Icon} name="chevron-right" size=${18} class="end" /></a>`))}
      <hr /><button type="button" onClick=${signOut}><${Icon} name="log-out" size=${21} /><span>Sign out</span></button></nav>
    <div class="settings-body">${section && html`<a class="back" href="/settings"><${Icon} name="arrow-left" size=${18} />Settings</a>`}
      ${now ? html`<div class="settings-top"><h2 class="settings-title">${now[2]}</h2>${HELP[now[0]] && html`<a class="icon-button" href=${`/guide/${HELP[now[0]][0]}?from=${now[0]}`} aria-label=${`How ${now[2]} works, in the guide`} title="How this works"><${Icon} name="message-circle-question-mark" size=${21} /></a>`}</div><${Shown} key=${now[0]} />` : html`<p class="hint">There's no such setting.</p>`}</div></div>`;
}

const ago = (text) => {
  const minutes = Math.round((Date.now() - new Date(text)) / 60000);
  if (minutes < 400) return 'today';
  const days = Math.round(minutes / 1440);
  return days < 1 ? 'today' : days === 1 ? 'yesterday' : days < 60 ? `${days} days ago` : new Date(text).toLocaleDateString('en-AU', { day: 'numeric', month: 'short', year: 'numeric' });
};

function You() {
  const { user } = session.use();
  const measure = units.use();
  const devices = useData('/api/me/sessions');
  const [look, setLook] = useState(document.documentElement.dataset.look ?? 'auto');
  const [name, setName] = useState(user.display_name);
  const [open, setOpen] = useState(null);
  const pickLook = (next) => {
    setLook(next);
    try { next === 'auto' ? localStorage.removeItem('look') : localStorage.setItem('look', next); } catch { /* private browsing */ }
    if (next === 'auto') delete document.documentElement.dataset.look; else document.documentElement.dataset.look = next;
  };
  const rename = async () => { if (await attempt(() => api.put('/api/me', { display_name: name }))) { await loadSession(); say('Name saved.'); } };
  return html`<section><div class="who"><${Avatar} name=${user.display_name} size=${56} /><div><strong>${user.display_name}</strong><small>${user.username}${user.is_admin ? ', admin' : ''}</small></div></div>
      <div class="inline"><${Field} label="Name" value=${name} onInput=${setName} maxlength="60" /><${Button} disabled=${!name.trim() || name === user.display_name} onClick=${rename}>Save</${Button}></div>
      <${Button} icon="key-round" onClick=${() => setOpen('password')}>Change password</${Button}></section>
    <section><h3>Units</h3><p class="hint">How amounts show in every recipe, here and in the app. The recipes keep their own words.</p><${Segments} label="Units" value=${measure} onChange=${saveUnits} options=${[['asWritten', 'As written'], ['metric', 'Metric'], ['us', 'US']]} /></section>
    <section><h3>Look</h3><${Segments} label="Look" value=${look} onChange=${pickLook} options=${[['auto', 'Like this device'], ['light', 'Light'], ['dark', 'Dark']]} /></section>
    <section><h3>Signed in on</h3>${devices.data ? html`<div class="people">${devices.data.map((device) => html`<div key=${device.id}><span class="device"><${Icon} name=${/ on (Mac|Windows|Linux)/.test(device.device) ? 'monitor' : 'smartphone'} /></span><span><strong>${device.device}</strong><small>${device.this_one ? 'This one' : `Last used ${ago(device.last_used)}`}</small></span>
        ${!device.this_one && html`<${IconButton} icon="log-out" size=${18} label=${`Sign out ${device.device}`} onClick=${() => attempt(async () => devices.change(await api.delete(`/api/me/sessions/${device.id}`)))} />`}</div>`)}</div>
        ${devices.data.length > 1 && html`<${Button} onClick=${() => setOpen('others')}>Sign out everywhere else</${Button}>`}` : devices.problem ? html`<p class="hint">${devices.problem.message}</p>` : html`<${Spinner} />`}</section>
    ${open === 'password' && html`<${Password} onClose=${() => { setOpen(null); devices.load(); }} />`}
    ${open === 'others' && html`<${Confirm} title="Sign out everywhere else?" action="Sign them out" onClose=${() => setOpen(null)} onConfirm=${async () => devices.change(await api.delete('/api/me/sessions'))}>Your phone and other browsers have to sign in again.</${Confirm}>`}`;
}

function Password({ onClose }) {
  const [old, setOld] = useState('');
  const [password, setPassword] = useState('');
  return html`<${Dialog} title="Change password" onClose=${onClose}><${Form} action="Save password" onSend=${async () => { await api.put('/api/me/password', { current_password: old, new_password: password }); onClose(); say('Password changed. Your other devices were signed out.'); }}>
    <${Field} label="Current password" type="password" value=${old} onInput=${setOld} autocomplete="current-password" required autofocus /><${Field} label="New password" type="password" value=${password} onInput=${setPassword} autocomplete="new-password" minlength="6" required hint="At least 6 characters." /></${Form}></${Dialog}>`;
}

// what the browser offers to install, kept until someone asks for it
let offer = null;
addEventListener('beforeinstallprompt', (event) => { event.preventDefault(); offer = event; });

function Device() {
  const waits = waiting.use();
  const copies = copyCount.use();
  const [rings, setRings] = useState(mayRingClosed());
  const [open, setOpen] = useState(null);
  const State = ({ ok, icon, title, children, action }) => html`<div class="state"><span class=${`state-icon ${ok ? 'ok' : ''}`}><${Icon} name=${ok ? 'check' : icon} size=${20} /></span><div><strong>${title}</strong><p>${children}</p>${action}</div></div>`;
  const allow = async () => {
    const got = await attempt(() => address(true));
    setRings(mayRingClosed());
    say(got ? 'Timers now ring with the page closed too.' : 'Notifications are blocked for this page. Allow them in the browser\'s or the phone\'s settings.');
  };
  const [evening, setEveningNow] = useState(null);
  useEffect(() => { eveningTime().then(setEveningNow, () => {}); }, []);
  const remind = async (at) => {
    if (at === null) { await attempt(stopEvening); setEveningNow(null); return; }
    const got = await attempt(() => setEvening(at));
    setRings(mayRingClosed());
    if (got) setEveningNow(at);
    else if (got === false) say('Notifications are blocked for this page. Allow them in the browser\'s or the phone\'s settings.');
  };
  const install = async () => { if (!offer) { setOpen('install'); return; } await offer.prompt(); offer = null; };
  return html`<section class="states">
    ${!secure && html`<p class="caution">This page was opened without https, so a browser doesn't allow the things below. Open Dishstash with your server's https address.</p>`}
    <${State} ok=${installed} icon="square-plus" title=${installed ? 'Installed' : 'Put it on your home screen'} action=${!installed && secure && html`<${Button} small onClick=${install}>${offer ? 'Install' : 'Show me how'}</${Button}>`}>${installed ? 'Dishstash opens in its own window, like an app.' : 'It gets its own icon and opens like an app. There is nothing to download from a store.'}</${State}>
    <${State} ok=${rings} icon="bell" title="Timers ring with the page closed" action=${!rings && canRingClosed() && html`<${Button} small onClick=${allow}>Allow notifications</${Button}>`}>${rings ? 'You get a message when a timer is over, even with the phone locked.' : apple && !installed ? 'On an iPhone or iPad this works once Dishstash is on the home screen.' : canRingClosed() ? 'Dishstash needs to be allowed to send you a message.' : "This browser can't do this. Timers ring while the page is open."}</${State}>
    <${State} ok=${evening} icon="moon" title="Reminder the evening before" action=${canRingClosed() && (evening ? html`<div class="evening"><input type="time" value=${evening} aria-label="When" onChange=${(event) => event.target.value && remind(event.target.value)} /><${Button} small onClick=${() => remind(null)}>Turn off</${Button}></div>` : html`<${Button} small icon="bell" onClick=${() => remind('19:00')}>Remind me</${Button}>`)}>${evening ? 'When a meal on tomorrow\'s plan has to be soaked, marinated or taken out of the freezer tonight, you get a message at this time.'
      : canRingClosed() ? 'A message in the evening when something on tomorrow\'s plan has to be soaked, marinated overnight or taken out of the freezer.' : apple && !installed ? 'On an iPhone or iPad this works once Dishstash is on the home screen.' : "This browser can't do this. The meal plan shows what to do the evening before."}</${State}>
    <${State} ok=${secure && 'serviceWorker' in navigator} icon="wifi-off" title="Use it without internet" action=${secure && html`<${Button} small icon="refresh-cw" onClick=${async () => { await sync(api); say('Up to date.'); }}>Bring up to date</${Button}>`}>${secure ? `Your recipes and lists open with no signal${copies ? `: ${copies} recipes are kept here` : ''}. Ticks are sent later${waits ? ` (${waits} waiting)` : ''}. Signing out removes them from this device.` : "Needs your server's https address."}</${State}>
    <${State} ok=${canListen()} icon="mic" title="Hands-free cooking">${canListen() ? 'While cooking, tap the microphone and say next, back or timer.' : "This browser can't listen. Chrome, Edge and Safari can, with your server's https address."}</${State}>
    ${apple && html`<${State} icon="share-2" title="Save from Instagram's Share button" action=${html`<${Button} small onClick=${() => setOpen('share')}>Show me how</${Button}>`}>A one-time setup of a minute, in the iPhone's own Shortcuts app.</${State}>`}</section>
    ${open === 'install' && html`<${Install} onClose=${() => setOpen(null)} />`}${open === 'share' && html`<${ShareSetup} onClose=${() => setOpen(null)} />`}`;
}

export function Install({ onClose }) {
  const steps = apple ? ['Open this page in Safari.', 'Tap the Share button, the square with the arrow up.', 'Scroll down and tap Add to Home Screen, then Add.', 'Open Dishstash from its new icon and sign in once more.']
    : ['Open this page in Chrome or Edge.', 'Open the browser\'s menu, the three dots.', 'Choose Install app, Install page as app or Add to home screen.'];
  return html`<${Dialog} title="Put Dishstash on your home screen" onClose=${onClose}><ol class="how">${steps.map((step) => html`<li>${step}</li>`)}</ol></${Dialog}>`;
}

function ShareSetup({ onClose }) {
  const link = `${location.origin}/save?url=`;
  return html`<${Dialog} title="Save from the Share button" onClose=${onClose}><p>After this, Dishstash is in the list when you tap Share in Instagram, TikTok or Safari.</p>
    <ol class="how"><li>Open the Shortcuts app, tap + for a new shortcut and name it Dishstash.</li><li>Open its details (the i) and turn on Show in Share Sheet. Close the details.</li>
      <li>Add the action URL Encode. It takes the Shortcut Input.</li><li>Add the action Open URLs. In it, paste the address below and put URL Encoded Text right behind it.</li></ol>
    <div class="copy"><input readonly value=${link} aria-label="Address" onFocus=${(event) => event.target.select()} /><${CopyButton} text=${link} /></div>
    <p class="hint">It opens in Safari, so sign in there once as well. Without this setup: copy the link in Instagram, open Dishstash, tap + and Paste.</p></${Dialog}>`;
}

export const CopyButton = ({ text, label = 'Copy' }) => html`<${Button} kind="main" icon="copy" onClick=${async () => { const { copyText } = await import('../ui.js'); say(await copyText(text) ? 'Copied.' : 'Select it and copy it.'); }}>${label}</${Button}>`;

/** Sends a big file with the part that's gone up. */
export function sendFile(path, file, onPart) {
  return new Promise((done, failed) => {
    const asked = new XMLHttpRequest();
    asked.open('POST', path);
    asked.setRequestHeader('Accept', 'application/json');
    asked.upload.onprogress = (event) => event.lengthComputable && onPart(event.loaded / event.total);
    asked.onerror = () => failed(new Error("Can't reach the server. Check your connection and try again."));
    asked.onload = () => {
      let data = null;
      try { data = JSON.parse(asked.responseText); } catch { /* a page instead of data */ }
      if (asked.status < 300 && data) done(data);
      else failed(new Error(data?.detail ?? (asked.status === 413 ? 'That file is too big.' : "That didn't work. Try again.")));
    };
    const form = new FormData();
    form.append('file', file);
    asked.send(form);
  });
}

export const Bar = ({ part }) => html`<progress class="bar" max="1" value=${part} />`;

const APPS = [
  ['Dishstash', 'The file from Download, above.'],
  ['Paprika', 'In Paprika: Settings, Export Recipes, Paprika Recipe Format. On a computer: File, Export. Its categories become folders.'],
  ['Mealie', 'As a Mealie admin: Settings, Admin settings, Backups. Make one and download it. Its categories become folders.'],
  ['Tandoor', 'In Tandoor: Export, with Default as the format. Choose the .zip here as it is.'],
];

function Files() {
  const [videos, setVideos] = useState(false);
  const [going, setGoing] = useState(null); // how much of the file has gone up
  const [result, setResult] = useState(null);
  const picker = useRef();
  const bring = async (file) => {
    setResult(null);
    setGoing(0);
    try {
      const { url } = await api.post('/api/me/import');
      const { lines } = await sendFile(url, file, setGoing);
      setResult({ lines });
      log.info('Imported a file', { source: 'page', details: lines.join(', ') });
      recipesChanged.set((n) => n + 1);
    } catch (problem) { setResult({ problem: problem.message }); }
    setGoing(null);
  };
  return html`<section><h3>Export my recipes</h3><p class="hint">One file with all your recipes, their photos, your folders, grocery lists and settings. Keep it somewhere safe.</p>
      <${Switch} on=${videos} onChange=${setVideos} label="Include videos" hint="A much bigger file" />
      <${Button} icon="download" onClick=${() => attempt(async () => { const { url } = await api.post('/api/me/export', { videos }); location.assign(url); say('Getting the file ready. A big one takes a while.'); })}>Download</${Button}></section>
    <section><h3>Import recipes</h3><p class="hint">A file from Dishstash, or from another recipe app. Recipes you already have are skipped, so nothing doubles up.</p>
      <ul class="apps">${APPS.map(([name, how]) => html`<li key=${name}><b>${name}</b><span>${how}</span></li>`)}</ul>
      <${Button} icon="upload" busy=${going != null} onClick=${() => picker.current.click()}>${going == null ? 'Choose the file' : going < 1 ? `Sending, ${Math.round(going * 100)}%` : 'Reading it'}</${Button}>
      ${going != null && html`<${Bar} part=${going} />`}
      ${result?.lines && html`<div class="done-box"><${Icon} name="check" size=${20} /><div><strong>Done</strong>${result.lines.map((line) => html`<p>${line}</p>`)}</div></div>`}
      ${result?.problem && html`<p class="problem" role="alert"><${Icon} name="circle-alert" size=${18} />${result.problem}</p>`}
      <input ref=${picker} type="file" accept=${apple ? undefined : '.zip,.paprikarecipes,.paprikarecipe,application/zip'} hidden onChange=${(event) => { if (event.target.files[0]) bring(event.target.files[0]); event.target.value = ''; }} /></section>`;
}

/** The changelog, as versions with their groups of points. */
function versions(text) {
  const out = [];
  for (const raw of text.split('\n')) {
    const head = /^## \[([^\]]+)\](?: - (.+))?/.exec(raw);
    if (head) out.push({ version: head[1], date: head[2] ?? '', parts: [] });
    else if (!out.length) continue;
    else if (raw.startsWith('### ')) out.at(-1).parts.push({ title: raw.slice(4), points: [] });
    else if (/^\s*- /.test(raw)) {
      if (!out.at(-1).parts.length) out.at(-1).parts.push({ title: '', points: [] });
      out.at(-1).parts.at(-1).points.push(raw.replace(/^\s*- /, ''));
    } else if (raw.trim()) {
      const points = out.at(-1).parts.at(-1)?.points;
      if (points?.length) points[points.length - 1] += ` ${raw.trim()}`;
      else if (!out.at(-1).parts.length) out.at(-1).lead = `${out.at(-1).lead ?? ''} ${raw.trim()}`;
    }
  }
  return out;
}
const rich = (text) => text.split(/(\*\*[^*]+\*\*|`[^`]+`)/).map((bit) => (bit.startsWith('**') ? html`<b>${bit.slice(2, -2)}</b>` : bit.startsWith('`') ? bit.slice(1, -1) : bit.replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')));

function About() {
  const health = useData('/api/health');
  const [news, setNews] = useState(null);
  const [many, setMany] = useState(3);
  useEffect(() => { fetch(new URL('../CHANGELOG.md', import.meta.url)).then((r) => (r.ok ? r.text() : ''), () => '').then((text) => setNews(versions(text))); }, []);
  return html`<section><div class="who"><img class="about-icon" src=${new URL('../icons/icon-192.png', import.meta.url).pathname} alt="" /><div><strong>Dishstash ${(health.data?.version ?? '').split('-')[0]}</strong><small>Made by Armin (ICHlMOKU)</small></div></div>
      <p class="links"><a href="https://github.com/ICHlMOKU/dishstash" target="_blank" rel="noopener">Dishstash on GitHub</a><a href="/guide">Guide</a><a href="https://github.com/ICHlMOKU/dishstash/releases/latest" target="_blank" rel="noopener">Android app</a><a href="https://github.com/ICHlMOKU/dishstash/issues/new" target="_blank" rel="noopener">Report a problem</a><a href="/privacy" data-outside>Privacy policy</a><a href=${new URL('../LICENSES.txt', import.meta.url).pathname} target="_blank">Licences</a></p></section>
    <section class="news"><h3>What's new</h3>${!news ? html`<${Spinner} />` : news.slice(0, many).map((v) => html`<article key=${v.version}><h4>${v.version}<small>${v.date && new Date(`${v.date}T12:00`).toLocaleDateString('en-AU', { day: 'numeric', month: 'long', year: 'numeric' })}</small></h4>${v.lead && html`<p>${rich(v.lead)}</p>`}
      ${v.parts.map((part) => html`${part.title && html`<h5>${part.title}</h5>`}<ul>${part.points.map((point) => html`<li>${rich(point)}</li>`)}</ul>`)}</article>`)}
      ${news?.length > many && html`<${Button} onClick=${() => setMany(many + 10)}>Older versions</${Button}>`}</section>`;
}
