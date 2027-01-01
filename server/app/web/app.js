// The web page of a Dishstash server: which page to show, and the menu around it.
import { html, render, useEffect, useState } from './lib.js';
import { Button, Empty, Icon, Spinner, Toast } from './ui.js';
import { api, go, loadSession, place, recipesChanged, Refused, remember, say, session, shared } from './store.js';
import { AtHome } from './pages/athome.js';
import { AllRecipes, Home, Sorted } from './pages/recipes.js';
import { Recipe } from './pages/recipe.js';
import { Cook } from './pages/cook.js';
import { Edit } from './pages/edit.js';
import { Folder, Folders } from './pages/folders.js';
import { Groceries } from './pages/groceries.js';
import { Plan } from './pages/plan.js';
import { followJobs, openSave, SaveWindow } from './pages/save.js';
import { TimerBar } from './pages/timers.js';
import { Invite, NewPassword, SaveShared, Setup, SignIn } from './pages/account.js';
import { Install, Settings } from './pages/settings.js';
import { Guide } from './pages/guide.js';
import { opened, WhatsNew } from './pages/news.js';
import { offline, sync, waiting } from './kept.js';
import { apple, installed, log, secure } from './log.js';
import { Avatar } from './pages/people.js';
import { CATEGORIES, DIETS } from './logic/data.js';

const PAGES = [
  [/^\/$/, () => html`<${Home} hint=${html`<${HomeScreenHint} />`} />`, 'recipes'],
  [/^\/recipes$/, () => html`<${AllRecipes} />`, 'recipes'],
  [/^\/recipes\/(\d+)$/, (id) => html`<${Recipe} key=${id} id=${Number(id)} />`, 'recipes'],
  [/^\/recipes\/(\d+)\/edit$/, (id) => html`<${Edit} id=${Number(id)} />`, 'recipes'],
  [/^\/new$/, (_, query) => html`<${Edit} folder=${query.get('folder')} />`, 'recipes'],
  [/^\/at-home$/, () => html`<${AtHome} />`, 'recipes'],
  [/^\/folders$/, () => html`<${Folders} />`, 'folders'],
  [/^\/folders\/(\d+)$/, (id) => html`<${Folder} key=${id} id=${id} />`, 'folders'],
  [/^\/dish\/(\w+)$/, (id) => Object.hasOwn(CATEGORIES, id) && html`<${Sorted} key=${id} dish=${id} />`, 'folders'],
  [/^\/diet\/(\w+)$/, (id) => Object.hasOwn(DIETS, id) && html`<${Sorted} key=${id} diet=${id} />`, 'folders'],
  [/^\/plan$/, () => html`<${Plan} />`, 'plan'],
  [/^\/groceries$/, () => html`<${Groceries} />`, 'groceries'],
  [/^\/settings(?:\/([\w-]+))?$/, (section) => html`<${Settings} section=${section} />`, 'settings'],
  [/^\/guide(?:\/([\w-]+))?$/, (page, query) => html`<${Guide} page=${page} at=${query.get('at') ?? ''} from=${query.get('from')} />`, 'settings'],
  [/^\/shared\/([\w-]+)$/, (token) => html`<${SaveShared} token=${token} />`, 'recipes'],
];

const MENU = [['recipes', '/', 'house', 'Recipes'], ['folders', '/folders', 'folder', 'Folders'], ['plan', '/plan', 'calendar-days', 'Meal plan'], ['groceries', '/groceries', 'shopping-basket', 'Groceries']];

function Shell({ user, at, children }) {
  const item = ([id, to, icon, name]) => html`<a key=${id} href=${to} class=${at === id ? 'on' : ''} aria-current=${at === id ? 'page' : undefined}><${Icon} name=${icon} size=${22} /><span>${name}</span></a>`;
  return html`<div class="shell"><a class="skip" href="#main" data-outside>Skip to the page</a>
    <nav class="side" aria-label="Main"><a class="brand" href="/"><img src=${new URL('./icons/icon-192.png', import.meta.url).pathname} alt="" />Dishstash</a>
      <${Button} kind="main" icon="plus" onClick=${() => openSave()}>Save a recipe</${Button}><div class="side-menu">${MENU.map(item)}</div>
      <a class=${`me ${at === 'settings' ? 'on' : ''}`} href="/settings"><${Avatar} name=${user.display_name} /><span>${user.display_name}<small>Settings</small></span></a></nav>
    <main id="main" tabindex="-1"><${OfflineBar} />${at === 'recipes' && place.get() === '/' && html`<a class="me-phone" href="/settings" aria-label="Settings"><${Avatar} name=${user.display_name} size=${42} /></a>`}${children}</main>
    <nav class="tabs-bar" aria-label="Main">${MENU.slice(0, 2).map(item)}<button type="button" class="plus" aria-label="Save a recipe" onClick=${() => openSave()}><${Icon} name="plus" size=${28} /></button>${MENU.slice(2).map(item)}</nav></div>`;
}

/** What's shown is the copy in this browser. */
function OfflineBar() {
  const off = offline.use();
  const waits = waiting.use();
  if (!off) return null;
  return html`<p class="offline" role="status"><${Icon} name="wifi-off" size=${18} />No connection. This is the copy on this device.${waits ? ` ${waits} tick${waits === 1 ? '' : 's'} will be sent later.` : ''}</p>`;
}

/** On an iPhone in Safari, once: it can be an app too. */
function HomeScreenHint() {
  const [gone, setGone] = useState(remember.get('home-hint', false) || !apple || installed || !secure);
  const [how, setHow] = useState(false);
  const close = () => { remember.set('home-hint', true); setGone(true); };
  if (gone) return null;
  return html`<div class="home-hint"><${Icon} name="square-plus" size=${22} /><span>Put Dishstash on your home screen and it opens like an app.</span><${Button} small kind="main" onClick=${() => setHow(true)}>How</${Button}><button type="button" class="icon-button" aria-label="Not now" onClick=${close}><${Icon} name="x" size=${17} /></button>${how && html`<${Install} onClose=${() => { setHow(false); close(); }} />`}</div>`;
}

const failed = shared(null);

function App() {
  const now = session.use();
  const where = new URL(place.use(), location.origin);
  const trouble = failed.use();
  const signedIn = now?.user && !now.user.must_change_password;
  const changes = recipesChanged.use();
  useEffect(() => { if (signedIn) followJobs(); }, [now?.user?.id, signedIn]);
  useEffect(() => { // the copy for use without internet follows a moment behind
    if (!signedIn || !secure || now.from_copy) return undefined;
    const soon = setTimeout(() => sync(api), 5000);
    return () => clearTimeout(soon);
  }, [now?.user?.id, signedIn, changes, now?.from_copy]);
  useEffect(() => { // shared to the installed page from another app
    if (!signedIn || where.pathname !== '/save') return;
    const text = [where.searchParams.get('url'), where.searchParams.get('text'), where.searchParams.get('title')].filter(Boolean).join(' ');
    go('/', { replace: true });
    const link = /https?:\/\/\S+/.exec(text)?.[0];
    openSave(link ? { text: link } : { kind: 'text', text });
  }, [signedIn, where.pathname]);
  if (!now) return trouble ? html`<${Empty} icon="circle-alert" title="Can't reach the server" action=${html`<${Button} kind="main" onClick=${start}>Try again</${Button}>`}>${trouble}</${Empty}>` : html`<${Spinner} />`;
  if (now.setup_needed) return html`<${Setup} /><${Toast} />`;
  const invite = /^\/invite\/([\w-]+)$/.exec(where.pathname)?.[1];
  if (now.user?.must_change_password) return html`<${NewPassword} /><${Toast} />`;
  if (invite) return html`<${Invite} code=${invite} user=${now.user} /><${Toast} />`;
  if (!now.user) return html`<${SignIn} /><${Toast} />`;
  const cook = /^\/recipes\/(\d+)\/cook$/.exec(where.pathname)?.[1];
  if (cook) return html`<${Cook} id=${Number(cook)} language=${where.searchParams.get('in')} /><${TimerBar} /><${Toast} />`;
  let page = null;
  let at = '';
  for (const [pattern, show, menu] of PAGES) {
    const found = pattern.exec(where.pathname);
    if (found) { page = show(found[1], where.searchParams); at = menu; break; }
  }
  return html`<${Shell} user=${now.user} at=${at}>${page || (where.pathname === '/save' ? null : html`<${Empty} icon="search" title="There's no page here" action=${html`<${Button} href="/">Go to your recipes</${Button}>`} />`)}</${Shell}><${SaveWindow} />${where.pathname !== '/save' && html`<${WhatsNew} />`}<${TimerBar} /><${Toast} />`;
}

async function start() {
  failed.set(null);
  try {
    await loadSession();
    opened();
  } catch (problem) {
    failed.set(problem instanceof Refused ? problem.message : 'Something went wrong while starting.');
  }
}

render(html`<${App} />`, document.getElementById('app'));
start();
navigator.serviceWorker?.addEventListener('message', (event) => { if (/^\/(?!\/)/.test(event.data?.go ?? '')) go(event.data.go); }); // a message was tapped
if ('serviceWorker' in navigator && secure) navigator.serviceWorker.register('/sw.js').catch((problem) => log.warning("Use without internet couldn't be set up", { details: problem.message }));
