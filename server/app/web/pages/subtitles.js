// Words under a video, in time with what is said: as spoken, or in another language.
import { html, useEffect, useRef, useState } from '../lib.js';
import { api, attempt, remember, say, session, useData } from '../store.js';
import { Icon } from '../ui.js';

const nameOf = (code, fallback) => { try { return new Intl.DisplayNames([code], { type: 'language' }).of(code); } catch { return fallback; } };
const safe = (text) => text.replaceAll('&', '&amp;').replaceAll('<', '&lt;'); // the player reads < as the start of a style

/** The lines in the player's own subtitles, so they are there in full screen too. */
function put(video, lines, language) {
  if (!video) return;
  video.words ??= video.addTextTrack('subtitles', 'Dishstash', language === 'spoken' ? '' : language);
  const track = video.words;
  track.mode = 'hidden'; // its lines can only be reached when it isn't off
  while (track.cues?.length) track.removeCue(track.cues[0]);
  for (const line of lines ?? []) track.addCue(new VTTCue(line.from, line.to, safe(line.text)));
  track.mode = lines ? 'showing' : 'disabled';
}

/** Picks the subtitles of the video in [player], a ref. Nothing until the server says it can make them. */
export function Subtitles({ recipe, player }) {
  const path = `/api/recipes/${recipe}/subtitles`;
  const languages = useData('/api/languages').data?.languages;
  const [state, setState] = useState(null);
  const [on, setOn] = useState('');
  const here = useRef(true);
  const timer = useRef();
  const wanted = useRef('');
  const take = (next) => {
    if (!here.current || next.language !== wanted.current) return;
    setState(next);
    if (next.status === 'working') { timer.current = setTimeout(follow, 2000); return; }
    if (next.lines) { put(player.current, next.lines, next.language); return; }
    put(player.current, null);
    setOn('');
    say(next.message || "The subtitles weren't finished. Pick the language again."); // no message: the server was restarted
  };
  const follow = () => { const language = wanted.current; api.get(`${path}?language=${language}`).then(take, () => { if (here.current && wanted.current === language) timer.current = setTimeout(follow, 4000); }); };
  useEffect(() => { // the language picked last time comes by itself when this video has it already; making it is only done when asked
    here.current = true;
    const last = remember.get('subtitles', '');
    api.get(`${path}?language=${last || 'spoken'}`).then((next) => {
      if (!here.current || wanted.current) return;
      setState(next);
      if (last && next.lines) { wanted.current = last; setOn(last); put(player.current, next.lines, last); }
    }, () => {});
    return () => { here.current = false; clearTimeout(timer.current); };
  }, []);
  if (!state || !languages) return null;
  const pick = async (language) => {
    clearTimeout(timer.current);
    wanted.current = language;
    remember.set('subtitles', language);
    setOn(language);
    put(player.current, null);
    if (!language) { setState((now) => ({ ...now, status: 'idle' })); return; }
    const next = await attempt(() => api.post(path, { language }));
    if (next) take(next); else if (here.current && wanted.current === language) { wanted.current = ''; setOn(''); setState((now) => ({ ...now, status: 'idle' })); }
  };
  const spoken = state.spoken_in && nameOf(state.spoken_in, languages[state.spoken_in]);
  const codes = Object.keys(languages).filter((code) => code !== state.spoken_in && (session.get()?.ai_enabled || state.ready.includes(code)));
  return html`<div class="subtitles"><label><${Icon} name="languages" size=${18} /><span>Subtitles</span>
      <select value=${on} onChange=${(event) => pick(event.target.value)}><option value="">Off</option><option value="spoken">As spoken${spoken ? ` (${spoken})` : ''}</option>
        ${codes.map((code) => html`<option value=${code}>${nameOf(code, languages[code])}${state.ready.includes(code) ? ' ✓' : ''}</option>`)}</select></label>
    ${on && state.status === 'working' && html`<p role="status"><span class="spin" />${state.spoken_in ? 'Translating what is said…' : 'Listening to the video. The first time takes a minute or so.'}</p>`}</div>`;
}
