// Cooking: one step at a time, in letters you can read from across the kitchen.
import { html, useEffect, useRef, useState } from '../lib.js';
import { Button, Dialog, Empty, Field, Icon, IconButton, picture, Problem, Spinner, Words } from '../ui.js';
import { api, attempt, back, go, recipesChanged, remember, say, session, units, useData } from '../store.js';
import { offline } from '../kept.js';
import { apple, installed, log, secure } from '../log.js';
import { Ear, followUp, isEcho, noVoice, questionIn, timerIn } from '../logic/voice.js';
import { showIngredient, showStep, splitAmount } from '../logic/amounts.js';
import { shortTime, spokenTime, timeInWords, timesIn } from '../logic/times.js';
import { grouped, ingredientIcon, neat } from '../logic/text.js';
import { amountFor } from './recipe.js';
import { CookWindow } from './cooked.js';
import { startTimer, stopTimer, timers } from './timers.js';
import { SeeIt, StepVideo } from './moments.js';
import { AskWindow, useQuestions } from './ask.js';

/** Reads a step aloud: an AI's voice when the server has one, else the browser's own. */
function useVoice(id, language) {
  const [reading, setReading] = useState(false);
  const player = useRef();
  const kept = useRef(new Map());
  const again = useRef(0); // after the AI's voice failed, the browser's own reads at once until then
  const none = useRef(false); // no AI here has a voice: not asked for again while cooking this
  const turn = useRef(0);
  const words = useRef({ text: '', until: 0 }); // what is being read, or was until a moment ago
  const done = useRef();
  const waiting = useRef();
  const woken = useRef(false);
  const over = (mine) => {
    if (turn.current !== mine) return;
    clearTimeout(waiting.current);
    words.current.until = Date.now() + 2500;
    setReading(false);
    done.current?.();
  };
  const stop = () => {
    turn.current += 1;
    clearTimeout(waiting.current);
    player.current?.pause();
    window.speechSynthesis?.cancel();
    words.current.until = Math.min(words.current.until, Date.now() + 2500);
    setReading(false);
  };
  // Browsers only let a page speak after a tap, and an iPhone wants that very player and voice to have been started by one:
  // a moment of silence at the first tap opens both, and then steps can be read whenever they come.
  const wake = () => {
    if (woken.current) return;
    woken.current = true;
    if (player.current && !player.current.paused) return; // it speaks already
    player.current ??= new Audio();
    player.current.src = URL.createObjectURL(silence());
    player.current.play().catch(() => {});
    if (window.speechSynthesis && !speechSynthesis.speaking) {
      const nothing = new SpeechSynthesisUtterance(' ');
      nothing.volume = 0;
      speechSynthesis.speak(nothing);
    }
  };
  // Safari can refuse to speak without saying so; hands-free would then wait for the end of it for ever
  const watch = (mine, seconds) => { clearTimeout(waiting.current); waiting.current = setTimeout(() => { if (turn.current === mine) { log.warning("The browser didn't say it finished reading", { source: 'voice' }); over(mine); } }, seconds * 1000); };
  const own = (text, mine) => {
    if (!window.speechSynthesis) { say("This browser can't read aloud."); over(mine); return; }
    const spoken = new SpeechSynthesisUtterance(text);
    spoken.lang = language;
    spoken.rate = 0.95;
    spoken.onend = () => over(mine);
    spoken.onerror = () => over(mine);
    let began = false;
    spoken.onstart = () => { began = true; };
    speechSynthesis.speak(spoken);
    watch(mine, 10 + text.length / 6);
    setTimeout(() => { if (!began && turn.current === mine && !speechSynthesis.speaking) over(mine); }, 5000);
  };
  const read = async (text, after) => {
    stop();
    const mine = turn.current;
    done.current = after;
    words.current = { text, until: Infinity };
    setReading(true);
    let sound = kept.current.get(text) ?? (Date.now() < again.current ? null : undefined);
    if (sound === undefined) {
      sound = null;
      if (session.get()?.ai_enabled && !offline.get() && !none.current) {
        try {
          const answer = await fetch(`/api/recipes/${id}/speech`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text, language }), signal: AbortSignal.timeout(15000) });
          if (answer.ok) sound = URL.createObjectURL(await answer.blob());
          else {
            const why = String((await answer.json().catch(() => null))?.detail ?? '');
            none.current = noVoice(answer.status, why);
            log.info("No AI voice, using the browser's own", { source: 'voice', details: `${answer.status} ${why}` });
          }
        } catch (problem) { log.warning("The AI voice didn't come, using the browser's own", { source: 'voice', details: problem.message }); }
      }
      // else it's asked for again a little later: a slow answer is kept by the server, a busy AI comes back
      if (sound) kept.current.set(text, sound); else again.current = Date.now() + 30000;
    }
    if (turn.current !== mine) return;
    if (!sound) { own(text, mine); return; }
    player.current ??= new Audio();
    const instead = () => { if (turn.current === mine) { turn.current += 1; own(text, turn.current); } }; // once, whichever way it failed
    player.current.src = sound;
    player.current.onended = () => over(mine);
    player.current.onerror = instead;
    player.current.play().catch(instead);
  };
  const heardNow = () => (Date.now() < words.current.until ? words.current.text : '');
  useEffect(() => () => { stop(); for (const sound of kept.current.values()) if (sound) URL.revokeObjectURL(sound); }, []);
  return { reading, read, stop, heardNow, wake };
}

/** A tenth of a second of nothing, as a sound file. */
function silence() {
  const size = 800;
  const data = new DataView(new ArrayBuffer(44 + size));
  const word = (at, text) => [...text].forEach((c, i) => data.setUint8(at + i, c.charCodeAt(0)));
  word(0, 'RIFF'); data.setUint32(4, 36 + size, true); word(8, 'WAVEfmt '); data.setUint32(16, 16, true); data.setUint16(20, 1, true); data.setUint16(22, 1, true);
  data.setUint32(24, 8000, true); data.setUint32(28, 8000, true); data.setUint16(32, 1, true); data.setUint16(34, 8, true); word(36, 'data'); data.setUint32(40, size, true);
  for (let i = 0; i < size; i++) data.setUint8(44 + i, 128);
  return new Blob([data], { type: 'audio/wav' });
}

const Listener = window.SpeechRecognition ?? window.webkitSpeechRecognition;
export const canListen = () => Boolean(Listener) && secure;

/** Listens until it's told to stop: browsers stop by themselves every so often, so it starts again each time.
 * An iPhone can't hear and speak at once, so there it pauses while a step is read. */
function useEar({ language, onHeard, onStopped }) {
  const [on, setOn] = useState(false);
  const latest = useRef({});
  latest.current = { onHeard, onStopped };
  const own = useRef({ wanted: false, session: 0, tries: 0 }).current;
  const begin = () => {
    if (!own.wanted || own.paused || own.now) return;
    const listener = new Listener();
    own.now = listener;
    const first = own.session + 1;
    listener.lang = language === 'en' ? (/^en-/.test(navigator.language) ? navigator.language : 'en-US') : language;
    listener.continuous = !apple;
    listener.interimResults = true;
    listener.maxAlternatives = 5;
    listener.onresult = (event) => {
      own.tries = 0;
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i];
        own.session = Math.max(own.session, first + i);
        latest.current.onHeard({ session: first + i, texts: [...result].map((r) => r.transcript.trim()), finished: result.isFinal });
      }
    };
    listener.onerror = (event) => {
      if (event.error === 'no-speech' || event.error === 'aborted') return;
      log.warning(`Listening stopped: ${event.error}`, { source: 'voice', details: event.message });
      if (event.error === 'network' && (own.tries += 1) < 4) return;
      own.wanted = false;
      latest.current.onStopped(event.error);
      setOn(false);
    };
    listener.onend = () => {
      if (own.now !== listener) return;
      own.now = null;
      own.session += 1;
      if (own.wanted && !own.paused) setTimeout(begin, 250);
    };
    try { listener.start(); } catch (problem) { own.now = null; log.warning("Listening didn't start", { source: 'voice', details: problem.message }); }
  };
  const end = () => { const was = own.now; own.now = null; own.session += 1; was?.abort(); };
  useEffect(() => () => { own.wanted = false; end(); }, []);
  return {
    on,
    start() { own.wanted = true; own.paused = false; own.tries = 0; setOn(true); begin(); },
    stop() { own.wanted = false; end(); setOn(false); },
    live: () => own.wanted,
    pause() { if (apple) { own.paused = true; end(); } },
    resume() { if (own.paused) { own.paused = false; begin(); } },
  };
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
  if (recipe.language) return recipe.language;
  const text = `${recipe.title} ${recipe.steps.map((s) => s.text).join(' ')}`;
  return /[پچژگ]/.test(text) ? 'fa' : /[\u0600-\u06FF]/.test(text) ? 'ar' : 'en';
};

export function Cook({ id, language }) {
  const { data, problem, load } = useData(`/api/recipes/${id}`);
  const [told, setTold] = useState(null);
  const [untold, setUntold] = useState(null); // why there is no translation
  const translate = async () => {
    setUntold(null);
    if (data?.told?.[language]) { setTold(data.told[language]); return; }
    try { setTold(await api.post(`/api/recipes/${id}/translate`, { language })); } catch (failed) { setUntold(failed.message); }
  };
  useEffect(() => { setTold(null); if (language) translate(); }, [id, language]);
  if (!data) return problem ? html`<${Problem} problem=${problem} again=${load} />` : html`<${Spinner} />`;
  if (language && !told) {
    return untold ? html`<${Empty} icon="languages" title="It couldn't be translated" action=${html`<${Button} kind="main" onClick=${translate}>Try again</${Button}><${Button} onClick=${() => go(`/recipes/${id}/cook`)}>Cook it as written</${Button}>`}>${untold}</${Empty}>`
      : html`<${Spinner} />`;
  }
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
  const [told, setTold] = useState(''); // what was heard last, shown for a moment
  const [thinking, setThinking] = useState(false);
  const asking = useRef(0); // until when a time said on its own is for a timer
  const understand = useRef(new Ear()).current;
  const now = useRef({});
  now.current = { at, text };
  useAwake();
  useEffect(() => {
    document.title = `Cooking ${recipe.title}`;
    log.info(`Started cooking "${recipe.title}"`, { source: 'cooking', details: `${last} steps, amounts ×${factor.toFixed(2)}, language ${language}` });
  }, []);
  const label = () => (now.current.at < last ? `Step ${now.current.at + 1}, ${recipe.title}` : recipe.title);
  const move = (by) => setAt((was) => Math.max(0, Math.min(last, was + by)));
  const ear = useEar({ language, onHeard, onStopped(why) {
    voice.stop();
    say(apple && installed && why === 'service-not-allowed' ? 'This iPhone only lets Safari listen. Open Dishstash in Safari to cook hands-free.'
      : why === 'not-allowed' || why === 'service-not-allowed' ? "Dishstash can't use the microphone here. Allow it for this page in the browser's settings."
      : why === 'language-not-supported' ? "This browser can't listen in this recipe's language. Translate the recipe and try again." : 'The browser stopped listening. Tap the microphone to try again.');
  } });
  const speak = (words) => { ear.pause(); voice.read(words, ear.resume); };
  const timer = (seconds) => { startTimer(seconds, label(), { quiet: true }); speak(`Timer set for ${timeInWords(seconds)}.`); };
  const smart = session.get()?.ai_enabled;
  const questions = useQuestions(recipe.id, () => ({ step: now.current.at < last ? now.current.at : null, servings: original.servings ? `${Math.round(original.servings * factor)} servings` : '',
    steps: steps.map((step) => showStep(step.text, { factor, units: measure })), ingredients: recipe.ingredients.map((line, i) => showIngredient(line.text, { factor, units: measure, grams: weight(i) })) }));
  const wondering = useRef(0); // until when what is said is a question
  const question = async (words) => {
    if (!smart) { speak('Turn on an AI in the settings first, then I can answer questions.'); return; }
    if (offline.get()) { speak("I can't answer without a connection."); return; }
    setThinking(true);
    const { answer } = await questions.ask(words);
    setThinking(false);
    if (ear.live()) speak(answer);
  };
  const page = () => (now.current.text ? speak(now.current.text) : speak("That was the last step. Enjoy your meal."));

  function onHeard(heard) {
    if (understand.isAnswered(heard)) return;
    const reading = voice.heardNow();
    const act = (words, as) => {
      understand.answered(heard);
      asking.current = 0;
      wondering.current = 0;
      voice.stop();
      setTold(`“${words}”`);
      log.info(`Heard "${words}": ${as}`, { source: 'voice', details: `step ${now.current.at + 1} of ${last}` });
    };
    if (heard.finished) {
      const asked = questionIn(heard.texts[0] ?? '', { reading }) ?? (wondering.current > Date.now() ? followUp(heard.texts[0] ?? '', { reading }) : null);
      if (asked) { act(asked, 'a question'); question(asked); return; }
      for (const words of heard.texts) {
        const seconds = timerIn(words, { reading }) ?? (asking.current > Date.now() && !isEcho(words, reading) ? spokenTime(words) : null);
        if (seconds) { act(words, `timer for ${shortTime(seconds)}`); timer(seconds); return; }
      }
    }
    const taken = understand.take(heard, { reading });
    if (!taken) {
      if (heard.finished && !isEcho(heard.texts[0] ?? '', reading)) log.info(`Heard "${heard.texts[0]}": not a command`, { source: 'voice', details: heard.texts.slice(1).join(' | ') });
      return;
    }
    const [command, words] = taken;
    act(words, command);
    if (command === 'stop') ear.stop();
    if (command === 'next') { if (now.current.at < last) move(1); else page(); }
    if (command === 'back') { if (now.current.at > 0) move(-1); else page(); }
    if (command === 'repeat') page();
    if (command === 'ask') { wondering.current = Date.now() + 20000; speak('What do you want to know?'); }
    if (command === 'ingredients') speak(`You need: ${recipe.ingredients.map((line, i) => showIngredient(line.text, { factor, units: measure, grams: weight(i) })).join('. ')}.`);
    if (command === 'timer') {
      const [seconds] = timesIn(now.current.text);
      if (seconds) timer(seconds);
      else { asking.current = Date.now() + 15000; speak('For how long?'); }
    }
    if (command === 'stopTimer') {
      const [first] = timers.get();
      if (first) stopTimer(first.id);
      speak(first ? "It's off." : 'No timer is running.');
    }
  }
  const weight = (i) => original.nutrition_estimate?.items?.find((item) => item.text === original.ingredients[i]?.text)?.grams;
  const hands = () => {
    if (ear.on) { ear.stop(); voice.stop(); log.info('Hands-free off', { source: 'voice' }); return; }
    if (!canListen()) { say(secure ? "This browser can't listen. Chrome, Edge and Safari can." : "Listening needs your server's https address."); return; }
    if (!remember.get('hands-told', false)) { setShowing('hands'); return; }
    log.info('Hands-free on', { source: 'voice', details: `language ${language}` });
    ear.start();
    page();
  };
  useEffect(() => { // a new step
    if (ear.on || aloud) page(); else voice.stop();
  }, [at, aloud]);
  useEffect(() => { if (!told) return undefined; const soon = setTimeout(() => setTold(''), 4000); return () => clearTimeout(soon); }, [told]);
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
  const [cooked, setCooked] = useState(null);
  const done = async () => {
    const marks = await attempt(() => api.post(`/api/recipes/${recipe.id}/cooked`));
    if (!marks) return;
    recipesChanged.set((n) => n + 1);
    setCooked(marks.cooks[0]);
  };
  const lines = (list) => list.map(([line, i]) => {
    const [much, what] = splitAmount(showIngredient(line.text, { factor, units: measure, grams: weight(i) }));
    return html`<li><img src=${picture('ingredients', ingredientIcon(original.ingredients[i]?.text ?? line.text, line.text, original.told?.en?.ingredients[i]?.text))} alt="" /><${Words} class="what">${what}</${Words}><b dir="auto">${neat(much)}</b></li>`;
  });
  const ingredients = html`<div class="cook-ingredients">${grouped(recipe.ingredients).map(([group, list]) => html`${group && html`<${Words} as="h3">${group}</${Words}>`}<ul>${lines(list)}</ul>`)}</div>`;
  const times = at < last ? timesIn(steps[at].text) : [];
  return html`<div class="cook" onClickCapture=${voice.wake} onPointerDown=${(event) => { swipe.current = event.pointerType === 'touch' ? [event.clientX, event.clientY] : null; }}
      onPointerUp=${(event) => { const from = swipe.current; if (from && Math.abs(event.clientX - from[0]) > 70 && Math.abs(event.clientY - from[1]) < 60) move(event.clientX < from[0] ? 1 : -1); }}>
    <header><${IconButton} icon="x" size=${24} label="Stop cooking" onClick=${() => back(`/recipes/${recipe.id}`)} />
      <div class="cook-where"><${Words}>${recipe.title}</${Words}><progress max=${Math.max(1, last)} value=${at + (at < last ? 1 : 0)} aria-label="How far you are" /></div>
      <${IconButton} icon=${aloud ? 'volume-2' : 'volume-x'} size=${23} class=${aloud ? 'on' : ''} label=${aloud ? 'Stop reading aloud' : 'Read the steps aloud'} aria-pressed=${aloud ? 'true' : 'false'} onClick=${() => { remember.set('aloud', !aloud); setAloud(!aloud); }} />
      <${IconButton} icon=${ear.on ? 'mic' : 'mic-off'} size=${23} class=${ear.on ? 'on' : ''} label=${ear.on ? 'Stop hands-free' : 'Hands-free: read aloud and listen'} aria-pressed=${ear.on ? 'true' : 'false'} onClick=${hands} />
      <${IconButton} icon="list" size=${23} class="narrow-only" label="Ingredients" onClick=${() => setShowing('ingredients')} /></header>
    <div class="cook-main"><aside><h2>Ingredients</h2>${ingredients}</aside>
      <main>${at < last ? html`<div class="step" key=${at}><p class="step-number"><b>${at + 1}</b><span>of ${last}</span></p>${steps[at].group && html`<${Words} as="h3">${steps[at].group}</${Words}>`}<${Words} as="p" class="step-text">${text}</${Words}>
          <div class="step-tools"><${SeeIt} moment=${original.step_moments?.[at]} onClick=${() => { voice.stop(); setShowing('video'); }} />${times.map((seconds) => html`<${Button} kind="main" icon="timer" onClick=${() => startTimer(seconds, `Step ${at + 1}, ${recipe.title}`)}>Start ${shortTime(seconds)}</${Button}>`)}
            <${Button} icon="timer" onClick=${() => setShowing('timer')}>${times.length ? 'Other time' : 'Set a timer'}</${Button}>${smart && html`<${Button} icon="message-circle-question-mark" onClick=${() => { voice.stop(); setShowing('ask'); }}>Ask</${Button}>`}${aloud && html`<${Button} icon="volume-2" busy=${voice.reading} onClick=${() => { voice.read(text); }}>Read again</${Button}>`}</div></div>`
        : html`<div class="step finished"><span class="empty-icon"><${Icon} name="cooking-pot" size=${34} /></span><h2>${last ? "That's the last step" : 'This recipe has no steps written down'}</h2><p>${last ? 'Enjoy it.' : 'The ingredients are here, and the video shows how when there is one.'}</p><${Button} kind="main" onClick=${done}>I cooked it</${Button}></div>`}</main>
    ${cooked && html`<${CookWindow} recipe=${original} cook=${cooked} fresh onChange=${() => recipesChanged.set((n) => n + 1)} onClose=${() => back(`/recipes/${recipe.id}`)} />`}</div>
    ${ear.on && html`<p class="hearing" role="status"><span class="hearing-dot" />${thinking ? 'Looking for the answer…' : told || (apple && voice.reading ? 'Reading. I listen when the step is read.' : `Say next, back, repeat, ingredients, “timer ten minutes”${smart ? ', “ask” and a question' : ''} or stop`)}</p>`}
    <footer><${Button} icon="chevron-left" disabled=${at === 0} onClick=${() => move(-1)}>Back</${Button}><${Button} kind="main" disabled=${at >= last} onClick=${() => move(1)}>${at === last - 1 ? 'Finish' : 'Next step'}</${Button}></footer>
    ${showing === 'video' && html`<${StepVideo} recipe=${original.id} video=${original.video} moment=${original.step_moments[at]} number=${at + 1} text=${text} onClose=${() => setShowing(null)} />`}
    ${showing === 'ask' && html`<${AskWindow} questions=${questions} onClose=${() => setShowing(null)} />`}
    ${showing === 'ingredients' && html`<${Dialog} title="Ingredients" onClose=${() => setShowing(null)}>${ingredients}</${Dialog}>`}
    ${showing === 'hands' && html`<${Dialog} title="Cook hands-free" onClose=${() => setShowing(null)} actions=${html`<${Button} kind="main" icon="mic" onClick=${() => { remember.set('hands-told', true); setShowing(null); hands(); }}>Start listening</${Button}>`}>
      <p>Each step is read aloud. ${apple ? 'Once it has been read, say what you want' : 'Say what you want at any moment'}:</p>
      <ul class="says">${[['Next', 'the next step'], ['Back', 'the step before'], ['Repeat', 'read it again'], ['Ingredients', 'what you need'], ['Timer ten minutes', 'or just “timer”, for the time in the step'], ...(smart ? [['Ask, can I use yogurt?', 'any question, answered aloud']] : []), ['Stop', 'stop listening']].map(([word, what]) => html`<li><b>${word}</b><span>${what}</span></li>`)}</ul>
      <p class="hint">Your browser turns speech into words, and may send it to its maker (Google, Apple or Microsoft) for that. Dishstash itself keeps no sound.</p></${Dialog}>`}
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
