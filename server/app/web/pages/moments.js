// Tap a step, see it in the video: only that bit plays, again and again, until you close it.
import { html, useEffect, useRef, useState } from '../lib.js';
import { Button, Dialog, Words } from '../ui.js';
import { api, attempt, say } from '../store.js';
import { offline } from '../kept.js';
import { Subtitles } from './subtitles.js';

/** Which steps are found in the video, and looking for them when nobody did yet. */
export function useMoments(recipe, change, ai) {
  const [working, setWorking] = useState(false);
  const timer = useRef();
  const id = recipe?.id;
  const open = Boolean(recipe?.video && recipe.steps.length && !recipe.step_moments);
  const follow = async (told) => {
    let state;
    try { state = await api.get(`/api/recipes/${id}/moments`); } catch { timer.current = setTimeout(() => follow(told), 6000); return; }
    if (state.status === 'working') { setWorking(true); timer.current = setTimeout(() => follow(true), 3000); return; }
    setWorking(false);
    if (state.moments) change((now) => ({ ...now, step_moments: state.moments }));
    if (told && state.message) say(state.message);
  };
  useEffect(() => { // a recipe that was just saved is still being looked through
    setWorking(false);
    if (open && ai && !offline.get()) follow(false);
    return () => clearTimeout(timer.current);
  }, [id, open]);
  const start = async () => {
    setWorking(true);
    if (await attempt(() => api.post(`/api/recipes/${id}/moments`))) follow(true); else setWorking(false);
  };
  return { working, start: open && ai ? start : null };
}

export function StepVideo({ recipe, video, moment, number, text, onClose }) {
  const player = useRef();
  const [whole, setWhole] = useState(false);
  const [broken, setBroken] = useState(false);
  const loop = useRef(true);
  loop.current = !whole;
  useEffect(() => {
    const v = player.current;
    if (!v) return undefined;
    const from = () => { v.currentTime = moment.at; };
    const again = () => { if (loop.current && (v.currentTime >= moment.to || v.currentTime < moment.at - 1.5)) from(); };
    const ended = () => { if (loop.current) { from(); v.play().catch(() => {}); } };
    if (v.readyState >= 1) from(); else v.addEventListener('loadedmetadata', from, { once: true });
    v.addEventListener('timeupdate', again);
    v.addEventListener('ended', ended);
    v.play().catch(() => { v.muted = true; v.play().catch(() => {}); });
    return () => { v.removeEventListener('timeupdate', again); v.removeEventListener('ended', ended); };
  }, []);
  return html`<${Dialog} title=${`Step ${number}`} onClose=${onClose} actions=${!whole && !broken && html`<${Button} onClick=${() => { setWhole(true); player.current.controls = true; }}>Play on from here</${Button}>`}>
    ${broken ? html`<p>This browser can't play this video.</p>` : html`<video class="step-video" ref=${player} src=${video} playsinline preload="auto" controls=${whole} onClick=${() => { if (whole) return; const v = player.current; v.paused ? v.play() : v.pause(); }} onError=${() => setBroken(true)} /><${Subtitles} recipe=${recipe} player=${player} />`}
    <${Words} as="p" class="step-video-text">${text}</${Words}></${Dialog}>`;
}

const clock = (seconds) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;
export const SeeIt = ({ moment, onClick, small }) => (moment ? html`<${Button} small=${small} icon="play" class="see-it" onClick=${onClick}>See it ${clock(moment.at + 0.4)}</${Button}>` : null);
