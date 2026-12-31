// The server's log (admin) and what this browser did, newest first, to read, copy or send along with a question.
import { html, useEffect, useMemo, useRef, useState } from '../lib.js';
import { Button, copyText, Empty, Icon, Pill, Segments, Spinner } from '../ui.js';
import { after, has, isProblem, isSaving, logEntries } from '../logic/entries.js';
import { api, say, session } from '../store.js';
import { browser, facts, hide, lines as own, log, system } from '../log.js';

const LEVELS = { warning: 'Problem', error: 'Error', critical: 'Error' };
const RESULTS = { saved: 'Saved', check: 'Check it', done: 'Done', already: 'Already saved', cancelled: 'Cancelled', failed: 'Not saved', working: 'Saving…' };
const badge = (one) => (isSaving(one) ? RESULTS : { ...RESULTS, failed: 'Failed', working: 'Working…' })[one.result];
const two = (n) => String(n).padStart(2, '0');
function clock(text) {
  const t = new Date(text);
  const today = t.toDateString() === new Date().toDateString();
  return `${today ? '' : `${t.getDate()}/${t.getMonth() + 1} `}${two(t.getHours())}:${two(t.getMinutes())}:${two(t.getSeconds())}`;
}
const stamp = (text) => { const t = new Date(text); return `${t.getFullYear()}-${two(t.getMonth() + 1)}-${two(t.getDate())} ${two(t.getHours())}:${two(t.getMinutes())}:${two(t.getSeconds())}`; };
const asText = (line) => { const [title, ...more] = line.message.split('\n'); return `${stamp(line.time)} ${line.level.toUpperCase()} ${line.source}: ${title}${line.count > 1 ? ` (×${line.count} since ${stamp(line.first)})` : ''}${more.map((l) => `\n    ${l}`).join('')}`; };

const entryText = (one) => [asText(one.head), ...one.steps.map((step) => `    ${after(one, step)} ${isProblem(step) ? 'PROBLEM ' : ''}${step.source}: ${step.message.replaceAll('\n', '\n        ')}`)].join('\n');

/** Saving or translating a recipe and the like: how it went, and a click away everything that happened on the way. */
function Task({ one, copy }) {
  const [title, ...more] = one.head.message.split('\n');
  return html`<li class=${`task ${one.result}`}><details><summary>
      <p class="log-meta"><b class="badge">${badge(one)}</b><time>${clock(one.head.time)}</time><span class="count">${one.steps.length === 1 ? '1 step' : `${one.steps.length} steps`}<${Icon} name="chevron-down" size=${17} /></span></p>
      <p class="log-title"><strong>${title}</strong></p>${more.length > 0 && html`<p class="log-more">${more.join('\n')}</p>`}</summary>
    <ol class="log-steps">${one.steps.map((step) => { const [what, ...under] = step.message.split('\n'); return html`<li key=${step.id} class=${step.level}><time>${after(one, step)}</time><div><p>${what}</p>${under.length > 0 && html`<p class="log-more">${under.join('\n')}</p>`}</div></li>`; })}</ol>
    <${Button} small icon="copy" onClick=${copy}>Copy this one</${Button}></details></li>`;
}

function useServerLog(wanted) {
  const [state, setState] = useState({ lines: [], about: {}, problem: null, loaded: false });
  const last = useRef(0);
  const started = useRef(); // which start of the server the numbers are from
  const busy = useRef(false);
  const load = async () => {
    if (busy.current) return;
    busy.current = true;
    try {
      const data = await api.get(`/api/logs?since=${last.current}&limit=2000`);
      const again = last.current > 0 && data.started !== started.current; // the server started again and counts from the beginning
      started.current = data.started;
      last.current = again ? 0 : data.last;
      setState((was) => ({ lines: again ? [] : [...was.lines, ...data.lines].slice(-4000), about: data.about ?? was.about, problem: null, loaded: true }));
    } catch (problem) { setState((was) => ({ ...was, problem })); }
    busy.current = false;
  };
  useEffect(() => {
    if (!wanted) return undefined;
    load();
    const every = setInterval(() => { if (!document.hidden) load(); }, 4000);
    return () => clearInterval(every);
  }, [wanted]);
  return state;
}

export function Logs() {
  const admin = session.use().user.is_admin;
  const [which, setWhich] = useState(admin ? 'server' : 'browser');
  const [problems, setProblems] = useState(false);
  const [saving, setSaving] = useState(false);
  const [q, setQ] = useState('');
  const [many, setMany] = useState(200);
  const server = useServerLog(admin && which === 'server');
  const mine = own.use();
  const here = facts.use();
  const all = which === 'server' ? server.lines : mine;
  const shown = useMemo(() => {
    const asked = q.trim();
    return logEntries(all).filter((one) => (!problems || one.problem) && (!saving || which !== 'server' || isSaving(one)) && (!asked || has(one, asked)));
  }, [all, problems, saving, which, q]);
  const about = which === 'server' ? server.about : here;
  const text = (some = shown) => hide(`${which === 'server' ? 'Dishstash server log' : `Dishstash web page log, ${browser} on ${system}`}, newest first\n${Object.entries(about).map(([name, value]) => `${name}: ${value}`).join('\n')}\n\n${some.map(entryText).join('\n')}\n`);
  const copy = async (some) => say(await copyText(text(some)) ? (some ? 'Copied, with its steps.' : 'Log copied.') : "This browser doesn't let the page copy.");
  const save = async () => {
    const file = new File([text()], `dishstash-${which}-log.txt`, { type: 'text/plain' });
    if (matchMedia('(pointer: coarse)').matches && navigator.canShare?.({ files: [file] })) { await navigator.share({ files: [file], title: 'Dishstash log' }).catch(() => {}); return; }
    const link = Object.assign(document.createElement('a'), { href: URL.createObjectURL(file), download: file.name });
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10000);
  };
  return html`<section class="logs"><p class="hint">Keys and passwords are hidden. Names, recipe titles and network addresses do show, so have a look before you send a log to someone.</p>
    <div class="log-bar">${admin && html`<${Segments} label="Which log" value=${which} onChange=${(next) => { setWhich(next); setMany(200); }} options=${[['server', 'Server'], ['browser', 'This browser']]} />`}<${Pill} on=${problems} icon="circle-alert" onClick=${() => setProblems(!problems)}>Problems</${Pill}>${which === 'server' && html`<${Pill} on=${saving} icon="utensils" onClick=${() => setSaving(!saving)}>Saved recipes</${Pill}>`}
      <${Button} small icon="copy" disabled=${!shown.length} onClick=${() => copy()}>Copy</${Button}><${Button} small icon="download" disabled=${!shown.length} onClick=${save}>Save</${Button}></div>
    <label class="search small"><input type="search" value=${q} onInput=${(event) => setQ(event.target.value)} placeholder="Search the log" aria-label="Search the log" /></label>
    ${which === 'server' && server.problem && html`<p class="problem">Couldn't read the server's log: ${server.problem.message}</p>`}
    ${Object.keys(about).length > 0 && html`<details class="log-about"><summary><span>${Object.values(about)[0]}</span><${Icon} name="chevron-down" size=${18} /></summary><dl>${Object.entries(about).slice(1).map(([name, value]) => html`<div><dt>${name}</dt><dd>${value}</dd></div>`)}</dl></details>`}
    ${which === 'server' && !server.loaded && !server.problem ? html`<${Spinner} />` : !shown.length ? html`<${Empty} icon="scroll-text" title=${problems ? 'No problems' : q ? 'Nothing found' : 'Nothing logged yet'}>${which === 'server' ? 'What people do, imports step by step, AI answers, sign-ins and failed requests show up here.' : 'What you change, what hands-free hears, timers, the connection and anything that went wrong show up here.'}</${Empty}>`
      : html`<ol class="log-lines">${shown.slice(0, many).map((one) => { if (one.result) return html`<${Task} key=${one.head.task} one=${one} copy=${() => copy([one])} />`; const line = one.head; const [title, ...more] = line.message.split('\n'); return html`<li key=${line.id} class=${line.level}><p class="log-meta">${LEVELS[line.level] && html`<b class="badge">${LEVELS[line.level]}</b>`}<time>${line.count > 1 ? `${clock(line.first)} to ` : ''}${clock(line.time)}</time>${line.count > 1 && html`<b>×${line.count}</b>`}<span>${line.source}</span></p><p class="log-title">${title}</p>${more.length > 0 && html`<pre>${more.join('\n')}</pre>`}</li>`; })}</ol>
        ${shown.length > many && html`<${Button} onClick=${() => setMany(many + 400)}>Show older lines</${Button}>`}`}
    ${which === 'browser' && mine.length > 0 && html`<${Button} kind="plain" onClick=${log.clear}>Clear this browser's log</${Button}>`}</section>`;
}
