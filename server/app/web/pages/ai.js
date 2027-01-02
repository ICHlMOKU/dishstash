// Smart import: which AIs read recipes and in what order, and the sign-ins imports use.
import { html, useRef, useState } from '../lib.js';
import { Button, Dialog, Field, Icon, IconButton, Problem, Segments, Spinner, Switch } from '../ui.js';
import { api, attempt, loadSession, say, session, useData } from '../store.js';

export function SmartImport() {
  const { user } = session.use();
  const { data, problem, load, change } = useData('/api/settings');
  if (!data) return problem ? html`<${Problem} problem=${problem} again=${load} />` : html`<${Spinner} />`;
  const took = async (next) => { change(next); await loadSession().catch(() => {}); };
  const admin = user.is_admin;
  const providers = data.ai_providers;
  const reorder = (from, to) => {
    const order = providers.map((p) => p.kind);
    order.splice(to, 0, ...order.splice(from, 1));
    change((now) => ({ ...now, ai_providers: order.map((kind) => now.ai_providers.find((p) => p.kind === kind)) }));
    return attempt(async () => took(await api.put('/api/settings/ai-order', { order }))).then((r) => r ?? load());
  };
  const listening = (body) => { change((now) => ({ ...now, ...body })); return attempt(() => api.put('/api/settings', body)); };
  const listener = (who) => { const was = data.listener; change((now) => ({ ...now, listener: who })); return attempt(async () => { change(await api.put('/api/settings', { listener: who })); return true; }).then((done) => { if (!done) change((now) => ({ ...now, listener: was })); }); };
  const firstOn = providers.findIndex((p) => p.enabled && p.ready);
  const serverLine = !data.ai_allowed ? 'The admin has turned off their AI for you. Choose My own keys to use your own.' : !data.server_ai_ready ? 'The server has no AI set up yet. Choose My own keys to use your own.'
    : "Your recipes are read by the AI the admin set up. There's nothing to set here.";
  return html`<section><p>AI turns messy captions, videos and scanned pages into clean recipes, works out nutrition, translates and reads steps aloud. Turn on one or several: the top one that's on is asked first, and the next takes over if it fails.</p>
      ${admin ? html`<p class="hint">Everyone on this server uses these with your keys, unless you turn it off for someone in People.</p>`
        : html`<${Segments} label="Which AI" value=${data.ai_source} options=${[['server', "Server's AI"], ['own', 'My own keys']]} onChange=${(source) => { change((now) => ({ ...now, ai_source: source })); attempt(async () => took(await api.put('/api/settings/ai-source', { source }))); }} />
          <p class="hint">${data.ai_source === 'own' ? 'You pay your AI yourself, and no daily limit from the admin applies. Your keys stay on this server and only you can change them.' : serverLine}</p>`}
      ${(admin || data.ai_source === 'own') && html`<div class="ais">${providers.map((p, i) => html`<${Provider} key=${p.kind} p=${p} i=${i} last=${i === providers.length - 1} first=${i === firstOn} took=${took} move=${(to) => reorder(i, to)} />`)}</div>`}</section>
    ${admin && html`<section><h3>Videos</h3><${Switch} on=${data.transcribe} onChange=${(transcribe) => listening({ transcribe })} label="Read videos" hint="Listen to what's said, and look at the words on the screen when the description doesn't have the whole recipe." />
      ${data.transcribe && html`<h4>Who listens</h4><${Segments} label="Who listens" value=${data.listener} options=${[['server', 'My server'], ['ai', 'AI']]} onChange=${listener} />
        <p class="hint">${data.listener === 'ai' ? "Google Gemini writes down what's said, for about a third of a US cent a minute (it has a free tier). Your server hardly has to work. If Gemini doesn't answer, the server listens." : `Free and private, and hard work for a small server.${data.listener_ready ? '' : ' For AI, set up Google Gemini above first.'}`}</p>`}
      ${data.transcribe && data.listener !== 'ai' && html`<h4>Accuracy</h4><${Segments} label="Accuracy" value=${data.whisper_model === 'medium' ? 'small' : data.whisper_model} options=${[['tiny', 'Fastest'], ['base', 'Balanced'], ['small', 'Most accurate']]} onChange=${(whisper_model) => listening({ whisper_model })} />`}</section>`}
    <${SignIns} data=${data} admin=${admin} change=${change} />`;
}

function Provider({ p, i, last, first, took, move }) {
  const ollama = p.kind === 'ollama';
  const [typed, setTyped] = useState(ollama ? p.url : '');
  const [changing, setChanging] = useState(false);
  const [problem, setProblem] = useState('');
  const [works, setWorks] = useState(false);
  const [open, setOpen] = useState(false);
  const on = p.enabled && p.ready;
  const run = async (call) => {
    setProblem('');
    setWorks(false);
    try { await took(await call()); return true; } catch (failed) { setProblem(failed.message); return false; }
  };
  const test = async () => {
    const value = typed.trim();
    if (await run(() => api.post(`/api/settings/ai/${p.kind}/test`, ollama ? { url: value } : value ? { key: value } : {}))) { setWorks(true); setChanging(false); if (!ollama) setTyped(''); }
  };
  const remove = async () => { if (await run(() => api.delete(`/api/settings/ai/${p.kind}`))) setTyped(''); };
  const asksKey = ollama || !p.has_key || changing;
  return html`<article class=${`ai ${on ? 'on' : ''}`}><header><button type="button" class="ai-name" aria-expanded=${open ? 'true' : 'false'} onClick=${() => setOpen(!open)}><b>${i + 1}</b><span><strong>${p.name}</strong><small>${on ? (first ? 'On, asked first' : 'On, asked if the ones above fail') : p.ready ? 'Off' : 'Not set up'}</small></span></button>
      <${IconButton} icon="arrow-up" size=${18} label=${`Ask ${p.name} earlier`} disabled=${i === 0} onClick=${() => move(i - 1)} /><${IconButton} icon="arrow-down" size=${18} label=${`Ask ${p.name} later`} disabled=${last} onClick=${() => move(i + 1)} />
      ${p.ready ? html`<${Switch} bare on=${on} label=${`Use ${p.name}`} onChange=${(enabled) => run(() => api.put(`/api/settings/ai/${p.kind}`, { enabled }))} />` : html`<${Button} small onClick=${() => setOpen(!open)}>${open ? 'Close' : 'Set up'}</${Button}>`}</header>
    ${(open || problem) && html`<div class="ai-body"><p class="hint">${p.note}</p>
      ${asksKey ? html`<${Field} label=${ollama ? 'Ollama address' : 'API key'} type=${ollama ? 'url' : 'password'} autocomplete="off" spellcheck="false" value=${typed} onInput=${setTyped} placeholder=${ollama ? 'http://192.168.1.20:11434' : `Paste your ${p.name} key`} onKeyDown=${(event) => event.key === 'Enter' && test()} />`
        : html`<p class="key"><${Icon} name="key-round" size=${18} />Key saved ${p.key_hint}<button type="button" class="link" onClick=${() => setChanging(true)}>Change</button></p>`}
      ${p.ready && p.models.length > 0 && html`<label class="field"><span>Model</span><select value=${p.model} onChange=${(event) => run(() => api.put(`/api/settings/ai/${p.kind}`, { model: event.target.value }))}>${p.models.map((m) => html`<option value=${m}>${m}</option>`)}</select></label>`}
      ${problem && html`<p class="problem" role="alert"><${Icon} name="circle-alert" size=${18} />${problem}</p>`}
      <div class="row-buttons"><${Button} kind=${p.ready && !changing ? 'quiet' : 'main'} onClick=${test}>${p.ready && !changing ? 'Test' : 'Test and turn on'}</${Button}>${works && html`<span class="good"><${Icon} name="check" size=${18} />Works, saved and on</span>`}
        ${(p.has_key || (ollama && p.ready)) && html`<${Button} kind="plain" onClick=${remove}>Remove</${Button}>`}</div></div>`}</article>`;
}

const SITES = [['instagram', 'Instagram', 'instagram.com'], ['tiktok', 'TikTok', 'tiktok.com'], ['facebook', 'Facebook', 'facebook.com']];

function SignIns({ data, admin, change }) {
  const [site, setSite] = useState(null);
  return html`<section><h3>Instagram, TikTok and Facebook</h3><p class="hint">With your own sign-in the server can also save posts only you can see. It's only used for your own imports.</p>
    <div class="people">${SITES.map((s) => html`<div key=${s[0]}><span class="device"><${Icon} name=${data[`${s[0]}_login`] ? 'check' : 'log-in'} /></span><span><strong>${s[1]}</strong><small>${data[`${s[0]}_login`] ? 'Signed in' : 'Not signed in'}</small></span>
      ${data[`${s[0]}_login`] ? html`<${Button} small onClick=${() => attempt(async () => change(await api.delete(`/api/settings/login/${s[0]}`)))}>Sign out</${Button}>` : html`<${Button} small onClick=${() => setSite(s)}>Sign in</${Button}>`}</div>`)}</div>
    ${admin ? html`<${Switch} on=${data.logins_shared} label="Let others use my sign-ins" hint=${data.logins_shared ? 'People without their own sign-in import with yours, and their import says it was yours.' : 'Off: people without their own sign-in can only import public posts.'}
        onChange=${(shared) => attempt(async () => change(await api.put('/api/settings/logins-shared', { shared })))} />`
      : html`<p class="hint">${data.shared_logins.length ? `Without your own sign-in, ${data.shared_logins.join(', ')} posts are read with ${data.shared_by}'s, which the admin shares.` : 'Without your own sign-in, only public posts can be imported.'}</p>`}
    ${site && html`<${SignInFile} site=${site} onClose=${() => setSite(null)} onDone=${change} />`}</section>`;
}

function SignInFile({ site: [id, name, address], onClose, onDone }) {
  const picker = useRef();
  const [problem, setProblem] = useState('');
  const send = async (file) => {
    const form = new FormData();
    form.append('file', file);
    try { onDone(await api.post(`/api/settings/login/${id}/file`, form)); say(`Signed in to ${name}.`); onClose(); } catch (failed) { setProblem(failed.message); }
  };
  return html`<${Dialog} title=${`Sign in to ${name}`} onClose=${onClose}><p>The quick way is the Dishstash app on an Android phone: Settings, Smart import, Sign in. It counts for this page too.</p>
    <p>A web page isn't allowed to see another site's sign-in, so from a computer it takes a file:</p>
    <ol class="how"><li>In your browser, sign in to ${address}.</li><li>Save that site's cookies as a cookies.txt file, with a browser add-on you trust.</li><li>Choose the file here, then delete it: whoever has it is signed in as you.</li></ol>
    ${problem && html`<p class="problem" role="alert"><${Icon} name="circle-alert" size=${18} />${problem}</p>`}
    <${Button} kind="main" icon="upload" onClick=${() => picker.current.click()}>Choose cookies.txt</${Button}><input ref=${picker} type="file" accept=".txt,text/plain" hidden onChange=${(event) => { if (event.target.files[0]) send(event.target.files[0]); event.target.value = ''; }} />
    <p class="hint">Only the lines of ${address} are kept.</p></${Dialog}>`;
}
