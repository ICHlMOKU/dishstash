// What changed in each version: under Settings → About, and by itself once after an update.
import { html, useEffect, useState } from '../lib.js';
import { Button, Dialog } from '../ui.js';
import { go, remember, session } from '../store.js';
import { since, versions } from '../logic/changelog.js';

const rich = (text) => text.split(/(\*\*[^*]+\*\*|`[^`]+`)/).map((bit) => (bit.startsWith('**') ? html`<b>${bit.slice(2, -2)}</b>` : bit.startsWith('`') ? bit.slice(1, -1) : bit.replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')));

export const changelog = () => fetch(new URL('../CHANGELOG.md', import.meta.url)).then((r) => (r.ok ? r.text() : ''), () => '').then(versions);

export const Version = ({ v }) => html`<article><h4>${v.version}<small>${v.date && new Date(`${v.date}T12:00`).toLocaleDateString('en-AU', { day: 'numeric', month: 'long', year: 'numeric' })}</small></h4>${v.lead && html`<p>${rich(v.lead)}</p>`}
  ${v.parts.map((part) => html`${part.title && html`<h5>${part.title}</h5>`}<ul>${part.points.map((point) => html`<li>${rich(point)}</li>`)}</ul>`)}</article>`;

const PAGE = new URL('..', import.meta.url).pathname; // the version is in the address
let known = false;
/** Called once, when the page has just opened: somebody who was signed in already has used an earlier version here. */
export const opened = () => { known = !!session.get()?.user; };

/** After an update, once in each browser: what's new. */
export function WhatsNew() {
  const [news, setNews] = useState([]);
  useEffect(() => {
    if (remember.get('news-page', '') === PAGE) return; // nothing was updated since
    changelog().then((all) => {
      if (!all.length) return; // no connection: next time
      const seen = remember.get('news-seen', null);
      remember.set('news-page', PAGE);
      // a browser that can't remember it isn't told each time
      if (remember.set('news-seen', all[0].version) && (seen || known)) setNews(since(all, seen, all[0].version));
    });
  }, []);
  if (!news.length) return null;
  const close = () => setNews([]);
  return html`<${Dialog} title="What's new" onClose=${close} actions=${html`<${Button} onClick=${() => { close(); go('/settings/about'); }}>All versions</${Button}><${Button} kind="main" onClick=${close}>Got it</${Button}>`}>
    <div class="news">${news.map((v) => html`<${Version} key=${v.version} v=${v} />`)}</div></${Dialog}>`;
}
