// AI usage: how much AI you used and on what; the admin also sees everyone's.
import { html, useMemo, useRef, useState } from '../lib.js';
import { Icon, Pill, Problem, Segments, Spinner } from '../ui.js';
import { session, useData } from '../store.js';
import { count } from '../logic/text.js';
import { bars, changed, short } from '../logic/usage.js';

const ICONS = { recipe: 'book-open', nutrition: 'chart-pie', translate: 'languages', subtitles: 'captions', moments: 'film', aloud: 'volume-2', question: 'message-circle-question-mark',
  cheaper: 'piggy-bank', week: 'calendar-days', sorting: 'tag', earlier: 'clock' };
const PERIODS = [[7, '7 days'], [30, '30 days'], [90, '90 days']];

export function AiUsage() {
  const { user } = session.use();
  const [days, setDays] = useState(30);
  const [who, setWho] = useState(user.is_admin ? Number(new URLSearchParams(location.search).get('person')) || 'all' : user.id); // from People: that person
  const everyone = who === 'all';
  const { data: now, problem, load } = useData(`/api/ai-usage?days=${days}${everyone ? '&everyone=true' : who === user.id ? '' : `&person=${who}`}`);
  const all = useData(user.is_admin ? '/api/ai-usage?days=90&everyone=true' : null).data;
  const last = useRef(null); // stays on the page while another time or person loads
  if (now) last.current = { data: now, days, who };
  const data = last.current?.data;
  const you = last.current?.who === user.id;
  if (!data) return problem ? html`<${Problem} problem=${problem} again=${load} />` : html`<${Spinner} />`;
  return html`<section class="usage">
    ${all?.people.length > 1 && html`<div class="pills" role="group" aria-label="Whose"><${Pill} on=${everyone} onClick=${() => setWho('all')}>Everyone</${Pill}>${[...all.people].sort((a, b) => (b.id === user.id) - (a.id === user.id)).map((p) => html`<${Pill} key=${p.id} on=${who === p.id} onClick=${() => setWho(p.id)}>${p.id === user.id ? 'You' : p.name}</${Pill}>`)}</div>`}
    <${Today} data=${data} everyone=${!!data.people} you=${you} />
    <div class="usage-head"><h3>${count(data.total, 'use')} <span>in ${data.days.length} days</span></h3><${Segments} label="How far back" value=${days} options=${PERIODS} onChange=${setDays} /></div>
    <p class="hint">${changed(data, data.days.length)}</p>
    <${Chart} data=${data} />
    ${data.total === 0 && html`<p class="hint">Nothing used AI in this time. Save a recipe or translate one, and it shows up here.</p>`}
    ${data.what.length > 0 && html`<h3>What it went on</h3><ul class="usage-list">${data.what.map((w) => html`<${Row} key=${w.kind} icon=${ICONS[w.kind] ?? 'sparkles'} label=${w.label} uses=${w.uses} most=${data.what.reduce((m, x) => Math.max(m, x.uses), 1)} quiet=${w.kind === 'earlier'} />`)}</ul>`}
    ${data.people && data.total > 0 && html`<h3>Who used it</h3><ul class="usage-list">${data.people.filter((p) => p.uses > 0).map((p) => html`<li key=${p.id}><button type="button" onClick=${() => setWho(p.id)}><${Line} icon="user" label=${p.id === user.id ? `${p.name} (you)` : p.name} uses=${p.uses} most=${data.people[0].uses} /></button></li>`)}</ul>`}
    ${data.ais.length > 0 && html`<h3>Which AI answered</h3><ul class="usage-ais">${data.ais.map((a) => html`<li key=${a.model + a.own}><span><strong>${a.name}</strong><small>${a.model}${a.own ? ', own key' : ''}</small></span>
      <span><strong>${count(a.answers, 'answer')}</strong><small>${a.sent + a.received > 0 ? `${short(a.sent)} tokens in, ${short(a.received)} out` : 'Tokens not told'}</small></span></li>`)}</ul>`}
    <p class="hint">One use is one recipe read, one translation, one nutrition estimate and so on; an AI can need several answers for it. When an AI fails, the use is given back.</p></section>`;
}

const Line = ({ icon, label, uses, most }) => html`<${Icon} name=${icon} size=${20} /><span class="usage-label">${label}</span><strong>${uses.toLocaleString('en')}</strong><span class="usage-bar" aria-hidden="true"><i style=${{ width: `${Math.max(2, (uses / most) * 100)}%` }} /></span>`;
const Row = ({ quiet, ...line }) => html`<li class=${quiet ? 'quiet' : ''}><div><${Line} ...${line} /></div></li>`;

function Today({ data, everyone, you }) {
  const limited = data.limit != null;
  const [big, small] = everyone ? [`${data.today} today`, 'Everyone together']
    : limited ? [data.left ? `${data.left} left today` : 'Used up for today', `${data.today} of ${data.limit} used. It starts again at midnight.`]
      : [`${data.today} today`, data.source === 'own' ? (you ? 'You use your own keys, so there is no limit' : 'Uses their own keys, so there is no limit') : !data.allowed ? (you ? 'The admin turned off their AI for you' : 'Your AI is off for them') : 'No daily limit'];
  return html`<div class="usage-today"><${Bowl} full=${limited ? data.left / Math.max(1, data.limit) : 1} /><div><strong>${big}</strong><span>${small}</span></div></div>`;
}

/** Dishstash's own bowl: it empties as the day's uses go. */
function Bowl({ full }) {
  const top = 46 + (1 - Math.max(0, Math.min(1, full))) * 46;
  return html`<svg class="bowl" viewBox="0 0 120 108" width="120" height="108" aria-hidden="true">
    <defs><clipPath id="bowl"><path d="M8 44h104c0 32-22 50-52 50S8 76 8 44z" /></clipPath></defs>
    ${full > 0 && html`<g class="steam"><path d="M42 32c-6-7 6-11 0-19" /><path d="M60 32c-6-8 6-13 0-24" /><path d="M78 32c-6-7 6-11 0-19" /></g>`}
    <path class="bowl-in" d="M8 44h104c0 32-22 50-52 50S8 76 8 44z" />
    ${full > 0 && html`<g clip-path="url(#bowl)"><rect class="soup" x="0" y=${top} width="120" height="60" /></g>`}
    <path class="bowl-line" d="M8 44h104c0 32-22 50-52 50S8 76 8 44z" /><path class="bowl-line" d="M42 101h36" /></svg>`;
}

function Chart({ data }) {
  const shown = useMemo(() => bars(data.days), [data]);
  const [at, setAt] = useState(null);
  const most = Math.max(1, ...shown.map((b) => b.uses));
  const picked = shown[at];
  if (data.total === 0) return null;
  return html`<div class="usage-chart"><p class="usage-said" aria-live="polite">${picked ? html`<strong>${count(picked.uses, 'use')}</strong> ${picked.name}` : html`Most in a ${data.days.length > 31 ? 'week' : 'day'}: <strong>${most}</strong>`}</p>
    <div class="usage-bars" onMouseLeave=${() => setAt(null)}>${shown.map((b, i) => html`<button key=${b.day} type="button" class=${at === i ? 'on' : ''} aria-label=${`${b.name}: ${count(b.uses, 'use')}`} onMouseEnter=${() => setAt(i)} onFocus=${() => setAt(i)} onClick=${() => setAt(i)}><i style=${{ height: `${(b.uses / most) * 100}%` }} /></button>`)}</div>
    <div class="usage-axis" aria-hidden="true"><span>${shown[0].tick}</span><span>${shown[Math.floor((shown.length - 1) / 2)].tick}</span><span>${data.days.length > 31 ? 'This week' : 'Today'}</span></div></div>`;
}
