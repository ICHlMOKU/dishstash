// Cooking: one step at a time, in letters you can read from across the kitchen.
import { html, useEffect, useRef, useState } from '../lib.js';
import { Button, Dialog, Field, Icon, IconButton, picture, Problem, Spinner, Words } from '../ui.js';
import { api, attempt, back, remember, say, units, useData } from '../store.js';
import { showIngredient, showStep, splitAmount } from '../logic/amounts.js';
import { shortTime, timesIn } from '../logic/times.js';
import { grouped, ingredientIcon, neat } from '../logic/text.js';
import { amountFor } from './recipe.js';
import { startTimer } from './timers.js';

/** Reads a step aloud: an AI's voice when the server has one, else the browser's own. */
function useVoice(id, language) {
  const [reading, setReading] = useState(false);
  const player = useRef();
  const kept = useRef(new Map());
  const turn = useRef(0);
  const stop = () => {
    turn.current += 1;
    player.current?.pause();
    window.speechSynthesis?.cancel();
    setReading(false);
  };
  const own = (text, mine) => {
    if (!window.speechSynthesis) { setReading(false); say("This browser can't read aloud."); return; }
    const words = new SpeechSynthesisUtterance(text);
    words.lang = language;
    words.rate = 0.95;
    words.onend = () => { if (turn.current === mine) setReading(false); };
    speechSynthesis.speak(words);
  };
  const read = async (text) => {
    stop();
    const mine = turn.current;
    setReading(true);
    let sound = kept.current.get(text);
    if (sound === undefined) {
      try {
        const answer = await fetch(`/api/recipes/${id}/speech`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text, language }) });
        sound = answer.ok ? URL.createObjectURL(await answer.blob()) : null;
      } catch { sound = null; }
      kept.current.set(text, sound);
    }
    if (turn.current !== mine) return;
    if (!sound) { own(text, mine); return; }
    player.current ??= new Audio();
    player.current.src = sound;
    player.current.onended = () => { if (turn.current === mine) setReading(false); };
    player.current.play().catch(() => own(text, mine));
  };
  useEffect(() => () => { stop(); for (const sound of kept.current.values()) if (sound) URL.revokeObjectURL(sound); }, []);
  return { reading, read, stop };
}

/** Keeps the screen on while you cook, where the browser allows it. */
function useAwake() {
  useEffect(() => {
    let lock;
    const ask = () => { if (!document.hidden) navigator.wakeLock?.request('screen').then((got) => { lock = got; }, () => {}); };
    ask();
    document.addEventListener('visibilitychange', ask);
    return () => { document.removeEventListener('visibilitychange', ask); lock?.release(); };
  }, []);
}

const languageOf = (recipe) => {
  const text = `${recipe.title} ${recipe.steps.map((s) => s.text).join(' ')}`;
  return /[پچژگ]/.test(text) ? 'fa' : /[\u0600-\u06FF]/.test(text) ? 'ar' : 'en';
};

export function Cook({ id, language }) {
  const { data, problem, load } = useData(`/api/recipes/${id}`);
  const [told, setTold] = useState(null);
  useEffect(() => { if (language) attempt(async () => setTold(await api.post(`/api/recipes/${id}/translate`, { language }))); }, [language]);
  if (!data || (language && !told)) return problem ? html`<${Problem} problem=${problem} again=${load} />` : html`<${Spinner} />`;
  return html`<${Steps} recipe=${told ? { ...data, title: told.title, ingredients: told.ingredients, steps: told.steps } : data} original=${data} language=${language || languageOf(data)} />`;
}

function Steps({ recipe, original, language }) {
  const [at, setAt] = useState(0);
  const [aloud, setAloud] = useState(remember.get('aloud', false));
  const [showing, setShowing] = useState(null);
  const measure = units.use();
  const factor = amountFor(recipe.id);
  const voice = useVoice(recipe.id, language);
  const steps = recipe.steps;
  const last = steps.length;
  const text = at < last ? showStep(steps[at].text, { factor, units: measure }) : '';
  useAwake();
  useEffect(() => { document.title = `Cooking ${recipe.title}`; }, []);
  useEffect(() => { aloud && text ? voice.read(text) : voice.stop(); }, [at, aloud]);
  const move = (by) => setAt((now) => Math.max(0, Math.min(last, now + by)));
  useEffect(() => {
    const key = (event) => {
      if (document.querySelector('dialog[open]') || /INPUT|TEXTAREA/.test(event.target.tagName)) return;
      if (event.key === 'ArrowRight' || (event.key === ' ' && event.target.tagName !== 'BUTTON')) { event.preventDefault(); move(1); }
      if (event.key === 'ArrowLeft') move(-1);
      if (event.key === 'Escape') back(`/recipes/${recipe.id}`);
    };
    document.addEventListener('keydown', key);
    return () => document.removeEventListener('keydown', key);
  }, []);
  const swipe = useRef();
  const done = async () => {
    await attempt(() => api.post(`/api/recipes/${recipe.id}/cooked`));
    say('Enjoy your meal.');
    back(`/recipes/${recipe.id}`);
  };
  const lines = (list) => list.map(([line, i]) => {
    const [much, what] = splitAmount(showIngredient(line.text, { factor, units: measure, grams: original.nutrition_estimate?.items?.find((item) => item.text === original.ingredients[i]?.text)?.grams }));
    return html`<li><img src=${picture('ingredients', ingredientIcon(original.ingredients[i]?.text ?? line.text))} alt="" /><${Words} class="what">${what}</${Words}><b dir="auto">${neat(much)}</b></li>`;
  });
  const ingredients = html`<div class="cook-ingredients">${grouped(recipe.ingredients).map(([group, list]) => html`${group && html`<${Words} as="h3">${group}</${Words}>`}<ul>${lines(list)}</ul>`)}</div>`;
  const times = at < last ? timesIn(steps[at].text) : [];
  return html`<div class="cook" onPointerDown=${(event) => { swipe.current = event.pointerType === 'touch' ? [event.clientX, event.clientY] : null; }}
      onPointerUp=${(event) => { const from = swipe.current; if (from && Math.abs(event.clientX - from[0]) > 70 && Math.abs(event.clientY - from[1]) < 60) move(event.clientX < from[0] ? 1 : -1); }}>
    <header><${IconButton} icon="x" size=${24} label="Stop cooking" onClick=${() => back(`/recipes/${recipe.id}`)} />
      <div class="cook-where"><${Words}>${recipe.title}</${Words}><progress max=${Math.max(1, last)} value=${at + (at < last ? 1 : 0)} aria-label="How far you are" /></div>
      <${IconButton} icon=${aloud ? 'volume-2' : 'volume-x'} size=${23} class=${aloud ? 'on' : ''} label=${aloud ? 'Stop reading aloud' : 'Read the steps aloud'} aria-pressed=${aloud ? 'true' : 'false'} onClick=${() => { remember.set('aloud', !aloud); setAloud(!aloud); }} />
      <${IconButton} icon="list" size=${23} class="narrow-only" label="Ingredients" onClick=${() => setShowing('ingredients')} /></header>
    <div class="cook-main"><aside><h2>Ingredients</h2>${ingredients}</aside>
      <main>${at < last ? html`<div class="step" key=${at}><p class="step-number"><b>${at + 1}</b><span>of ${last}</span></p>${steps[at].group && html`<${Words} as="h3">${steps[at].group}</${Words}>`}<${Words} as="p" class="step-text">${text}</${Words}>
          <div class="step-tools">${times.map((seconds) => html`<${Button} kind="main" icon="timer" onClick=${() => startTimer(seconds, `Step ${at + 1}, ${recipe.title}`)}>Start ${shortTime(seconds)}</${Button}>`)}
            <${Button} icon="timer" onClick=${() => setShowing('timer')}>${times.length ? 'Other time' : 'Set a timer'}</${Button}>${aloud && html`<${Button} icon="volume-2" busy=${voice.reading} onClick=${() => { voice.read(text); }}>Read again</${Button}>`}</div></div>`
        : html`<div class="step finished"><span class="empty-icon"><${Icon} name="cooking-pot" size=${34} /></span><h2>${last ? "That's the last step" : 'This recipe has no steps written down'}</h2><p>${last ? 'Enjoy it.' : 'The ingredients are here, and the video shows how when there is one.'}</p><${Button} kind="main" onClick=${done}>I cooked it</${Button}></div>`}</main></div>
    <footer><${Button} icon="chevron-left" disabled=${at === 0} onClick=${() => move(-1)}>Back</${Button}><${Button} kind="main" disabled=${at >= last} onClick=${() => move(1)}>${at === last - 1 ? 'Finish' : 'Next step'}</${Button}></footer>
    ${showing === 'ingredients' && html`<${Dialog} title="Ingredients" onClose=${() => setShowing(null)}>${ingredients}</${Dialog}>`}
    ${showing === 'timer' && html`<${SetTimer} onClose=${() => setShowing(null)} onStart=${(seconds) => { startTimer(seconds, at < last ? `Step ${at + 1}, ${recipe.title}` : recipe.title); setShowing(null); }} />`}
  </div>`;
}

function SetTimer({ onClose, onStart }) {
  const [minutes, setMinutes] = useState('10');
  const start = () => { const n = Number(minutes.replace(',', '.')); if (n > 0 && n <= 1440) onStart(Math.round(n * 60)); };
  return html`<${Dialog} title="Set a timer" onClose=${onClose} actions=${html`<${Button} kind="main" icon="timer" onClick=${start}>Start</${Button}>`}>
    <div class="pills">${[1, 3, 5, 10, 15, 20, 30, 45, 60].map((n) => html`<button type="button" class="pill" onClick=${() => onStart(n * 60)}><span>${n} min</span></button>`)}</div>
    <${Field} label="Minutes" inputmode="decimal" value=${minutes} onInput=${setMinutes} onKeyDown=${(event) => event.key === 'Enter' && start()} /></${Dialog}>`;
}
