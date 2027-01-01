// The guide: the same pages as the wiki, kept with this server, so it fits the version that's installed and opens without internet.
import { html, useEffect, useMemo, useState } from '../lib.js';
import { Button, copyText, Empty, Icon, Spinner } from '../ui.js';
import { say } from '../store.js';
import { log } from '../log.js';
import { blocks, contents, leads, plain, runs, search, sections, shape } from '../logic/guide.js';

const WIKI = 'https://github.com/ICHlMOKU/dishstash/wiki';
const FIRST = { page: 'Home', title: 'Start here', about: 'What Dishstash is, its two parts, and why to switch on an AI.' };
const ICON = { Home: 'house', 'Install-the-server': 'hard-drive', 'Install-the-app': 'smartphone', 'Use-it-in-a-browser': 'monitor', 'Save-recipes': 'download', 'Smart-import': 'sparkles',
  Cook: 'cooking-pot', 'Groceries-meal-plan-and-folders': 'shopping-basket', People: 'users', Storage: 'cloud', Backups: 'database', 'Logs-and-troubleshooting': 'scroll-text' };

/** The page of the guide that belongs to a page of the settings, and what that page is called. */
export const HELP = { device: ['Use-it-in-a-browser', 'This device'], files: ['Backups', 'Export and import'], 'smart-import': ['Smart-import', 'Smart import'], 'ai-usage': ['Smart-import', 'AI usage'], 'my-storage': ['Storage', 'My storage'],
  people: ['People', 'People'], 'server-storage': ['Storage', 'Server storage'], backups: ['Backups', 'Backups'], logs: ['Logs-and-troubleshooting', 'Logs'] };

let kept = null; // read once
async function load() {
  const read = async (page) => {
    const answer = await fetch(new URL(`../guide/${page}.md`, import.meta.url));
    if (!answer.ok) throw new Error(`${page}: ${answer.status}`);
    return answer.text();
  };
  const home = await read(FIRST.page);
  const pages = contents(home);
  const texts = await Promise.all(pages.map(({ page }) => read(page)));
  return [{ ...FIRST, text: home }, ...pages.map((page, i) => ({ ...page, text: texts[i] }))];
}

const address = ({ page, at }) => `/guide/${page}${at ? `?at=${at}` : ''}`;
const show = (id) => document.getElementById(id)?.scrollIntoView({ block: 'start' });

/** A line's text with its links, inside the guide or out of it. */
function Text({ text, page }) {
  return text.split('\n').map((line, i) => html`${i > 0 && html`<br />`}${runs(line).map((run) => {
    let shown = run.code ? html`<code>${run.text}</code>` : run.text;
    if (run.italic) shown = html`<em>${shown}</em>`;
    if (run.bold) shown = html`<strong>${shown}</strong>`;
    if (!run.link) return shown;
    const to = leads(run.link, page);
    if (to.url) return html`<a href=${to.url} target="_blank" rel="noopener">${shown}</a>`;
    // a heading on the page that's open: it goes there every time, also when the address stays the same
    return html`<a href=${address(to)} onClick=${() => to.at && to.page === page && show(to.at)}>${shown}</a>`;
  })}`);
}

function Picture({ src, alt, width }) {
  const [gone, setGone] = useState(false);
  const size = { aspectRatio: shape(src), width: width.endsWith('%') ? undefined : `${width}px` };
  if (gone) return html`<span class="guide-gone"><${Icon} name="wifi-off" size=${22} />${alt}</span>`;
  return html`<img src=${src} alt=${alt} style=${size} loading="lazy" decoding="async" onError=${() => setGone(true)} />`;
}

function Block({ piece, page }) {
  const words = (text) => html`<${Text} text=${text} page=${page} />`;
  if (piece.kind === 'heading') return piece.level > 2 ? html`<h4 id=${piece.id}>${words(piece.text)}</h4>` : html`<h3 id=${piece.id}>${words(piece.text)}</h3>`;
  if (piece.kind === 'quote') return html`<p class="guide-note">${words(piece.text)}</p>`;
  if (piece.kind === 'pictures') return html`<div class=${`guide-pictures ${piece.pictures[0].width.endsWith('%') ? '' : 'drawn'}`}>${piece.pictures.map((picture) => html`<${Picture} key=${picture.src} ...${picture} />`)}</div>`;
  if (piece.kind === 'code') return html`<div class="guide-code"><pre tabindex="0">${piece.text}</pre><${Button} small icon="copy" onClick=${async () => say(await copyText(piece.text) ? 'Copied.' : 'Select it and copy it.')}>Copy</${Button}></div>`;
  if (piece.kind === 'list') return html`<ul class="guide-list">${piece.items.map((item) => html`<li class=${`${item.number ? 'step' : 'point'} ${item.depth ? 'under' : ''}`}>${item.number && html`<b class="number">${item.number}</b>`}<span>${words(item.text)}</span></li>`)}</ul>`;
  if (piece.kind === 'table') return html`<table class="guide-table"><thead><tr>${piece.head.map((cell) => html`<th scope="col">${words(cell)}</th>`)}</tr></thead>
    <tbody>${piece.rows.map((row) => html`<tr>${row.map((cell, i) => html`<td data-label=${i && row.length > 2 && cell ? plain(piece.head[i] ?? '') : undefined}>${words(cell)}</td>`)}</tr>`)}</tbody></table>`;
  return html`<p>${words(piece.text)}</p>`;
}

export function Guide({ page, at, from }) {
  const [pages, setPages] = useState(kept);
  const [problem, setProblem] = useState(false);
  const [asked, setAsked] = useState('');
  const start = () => {
    setProblem(false);
    return load().then((all) => { kept = all; setPages(all); }, (why) => { log.warning("The guide didn't load", { source: 'page', details: why.message }); setProblem(true); });
  };
  useEffect(() => { if (!kept) start(); }, []);
  const open = pages?.find((one) => one.page === (page ?? FIRST.page));
  const pieces = useMemo(() => (open ? blocks(open.text) : []), [open]);
  const parts = useMemo(() => pages?.flatMap(sections) ?? [], [pages]);
  const found = useMemo(() => (asked.trim() ? search(parts, asked) : null), [parts, asked]);
  const headings = pieces.filter((piece) => piece.kind === 'heading' && piece.level === 2);
  useEffect(() => { document.title = `${page && open ? `${open.title} · ` : ''}Guide · Dishstash`; if (page && open) log.info(`Read the guide: ${open.title}`, { source: 'page' }); }, [page, open]);
  useEffect(() => { if (open && at) show(at); }, [open, at]);
  if (problem) return html`<${Empty} icon="book-open" title="The guide didn't load" action=${html`<${Button} kind="main" onClick=${start}>Try again</${Button}>`}>It is on <a href=${WIKI} target="_blank" rel="noopener">GitHub</a> too.</${Empty}>`;
  if (!pages) return html`<${Spinner} />`;
  const number = pages.indexOf(open);
  const asker = HELP[from] && [`/settings/${from}`, HELP[from][1]]; // opened from a page of the settings: back leads there
  const back = asker || ['/guide', 'Guide'];
  const inPage = (heading) => html`<a href=${address({ page: open.page, at: heading.id })} onClick=${() => show(heading.id)}>${plain(heading.text)}</a>`;
  return html`<div class=${`page settings guide ${page ? 'inside' : ''}`}>
    <nav class="settings-menu" aria-label="Guide"><a class="back" href=${asker ? asker[0] : '/settings'}><${Icon} name="arrow-left" size=${18} />${asker ? asker[1] : 'Settings'}</a><h1>Guide</h1>
      <label class="search small"><${Icon} name="search" size=${19} /><input type="search" value=${asked} placeholder="Search the guide" aria-label="Search the guide" onInput=${(event) => setAsked(event.target.value)} /></label>
      ${found ? html`<div class="guide-found" role="status">${found.length ? found.map((part) => html`<a key=${`${part.page}#${part.at}`} href=${address(part)} onClick=${() => part.at && show(part.at)}><strong>${part.heading || part.title}</strong>${part.heading && html`<em>${part.title}</em>`}<span>${part.text}</span></a>`) : html`<p class="hint">Nothing in the guide has “${asked.trim()}”. Try one word.</p>`}</div>`
        : pages.map((one) => html`<a key=${one.page} href=${address(one)} class=${one === open ? 'on' : ''} aria-current=${one === open ? 'page' : undefined}><${Icon} name=${ICON[one.page] ?? 'book-open'} size=${21} /><span>${one.title}<small>${one.about}</small></span><${Icon} name="chevron-right" size=${18} class="end" /></a>
          ${one === open && headings.length > 1 && html`<div class="guide-inside">${headings.map(inPage)}</div>`}`)}</nav>
    <div class="settings-body">${page && html`<a class="back" href=${back[0]}><${Icon} name="arrow-left" size=${18} />${back[1]}</a>`}
      ${!open ? html`<${Empty} icon="search" title="The guide has no such page" action=${html`<${Button} href="/guide">Open the guide</${Button}>`} />` : html`<article class="guide-page" key=${open.page}><h2 class="settings-title">${open.title}</h2>
        ${headings.length > 2 && html`<details class="guide-toc"><summary>On this page<${Icon} name="chevron-down" size=${18} /></summary>${headings.map(inPage)}</details>`}
        ${pieces.map((piece, i) => html`<${Block} key=${i} piece=${piece} page=${open.page} />`)}
        <footer>${pages[number - 1] && html`<a href=${address(pages[number - 1])}><small>Before</small>${pages[number - 1].title}</a>`}${pages[number + 1] && html`<a class="next" href=${address(pages[number + 1])}><small>Next</small>${pages[number + 1].title}</a>`}</footer></article>`}</div></div>`;
}
