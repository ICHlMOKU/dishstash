// What someone cooking can say, and what the browser may write down for it. The same words and rules as the phone app
// (voice_commands.dart); a test runs the app's own examples on both.
import { numbersAsDigits, spokenTime } from './times.js';

// Longer things to say come before the shorter ones they contain.
const WORDS = {
  stopTimer: [
    'stop the timer', 'stop timer', 'cancel the timer', 'cancel timer', 'turn off the timer', 'تایمر را خاموش کن', 'تایمر رو خاموش کن',
    'تایمر خاموش', 'قطع تایمر',
  ],
  stop: ['stop listening', 'stop', 'quit', 'exit', 'تمام', 'بس', 'توقف', 'استاپ', 'parar', 'stopp'],
  timer: ['start the timer', 'start timer', 'set a timer', 'set timer', 'timer', 'تایمر', 'زمان بگیر'],
  ingredients: ['ingredients', 'ingredient', 'مواد لازم', 'مواد', 'ingredientes', 'zutaten'],
  ask: ['i have a question', 'ask a question', 'question', 'ask', 'یک سوال دارم', 'سوال دارم', 'سوال', 'سؤال', 'بپرس', 'pregunta', 'frage'],
  repeat: ['say again', 'repeat', 'again', 'دوباره', 'تکرار', 'ریپیت', 'repite', 'répète', 'wiederholen'],
  back: ['go back', 'previous', 'back', 'قبلی', 'قبل', 'برگرد', 'بک', 'atrás', 'anterior', 'zurück'],
  next: ['next step', 'next', 'continue', 'go on', 'بعدی', 'بعد', 'ادامه', 'نکست', 'siguiente', 'suivant', 'weiter', 'avanti', 'التالي'],
};

// What gets written down when a command said on its own is misheard. Only taken when it's all that was heard.
const SOUNDS_LIKE = {
  'necks': 'next', 'neck': 'next', 'nex': 'next', 'nest': 'next', 'text': 'next',
  'nights': 'next', 'max': 'next', 'mixed': 'next', 'nexus': 'next', 'connect': 'next',
  'like next': 'next', 'bag': 'back', 'pack': 'back', 'bak': 'back', 'beck': 'back',
  'bach': 'back', 'black': 'back', 'buck': 'back', 'timers': 'timer', 'time': 'timer',
  'time her': 'timer', 'tamer': 'timer', 'repeats': 'repeat', 'repeated': 'repeat',
  'stopped': 'stop', 'تایمز': 'timer', 'بعدی بعدی': 'next',
};

// Words around a command that change nothing: "ok, next step please".
const AROUND = new Set([
  'ok', 'okay', 'please', 'the', 'a', 'to', 'go', 'one', 'step', 'now', 'and', 'then', 'yes', 'hey', 'dishstash', 'that', 'it', 'show',
  'read', 'me', 'again', 'start', 'set', 'um', 'uh', 'so', 'say', 'لطفا', 'لطفاً', 'برو', 'مرحله', 'مرحلهٔ', 'خب', 'حالا', 'را', 'رو', 'بگو',
  'بخون', 'کن', 'به',
]);

const plain = (text) => text.toLowerCase().replace(/[^\p{L}\p{N}\s]/gu, ' ').replace(/\s+/g, ' ').trim();

/** The command in what was heard, or null. Only when nothing else was said, so talking to someone in the kitchen
 * ("put the next tray in the oven") doesn't turn the page. */
export function commandIn(heard, { guess = true } = {}) {
  const text = plain(heard);
  if (!text) return null;
  for (const [command, words] of Object.entries(WORDS)) {
    for (const word of words) {
      const padded = ` ${text} `;
      if (!padded.includes(` ${word} `)) continue;
      const rest = padded.replaceAll(` ${word} `, ' ').trim().split(' ').filter((w) => w && w !== word);
      if (rest.every((w) => AROUND.has(w))) return command;
    }
  }
  return guess && Object.hasOwn(SOUNDS_LIKE, text) ? SOUNDS_LIKE[text] : null;
}

/** The command at the end of what was heard while [reading] is being read aloud: the microphone hears that voice too,
 * so a word the step itself has doesn't count. */
export function commandOver(heard, reading) {
  const text = ` ${plain(heard)}`;
  const own = new Set(plain(reading).split(' '));
  for (const [command, words] of Object.entries(WORDS)) {
    for (const word of words) if (text.endsWith(` ${word}`) && !word.split(' ').some((w) => own.has(w))) return command;
  }
  return null;
}

/** Whether all of what was heard is in [reading]: the page hearing itself. */
export function isEcho(heard, reading) {
  if (!reading) return false;
  const own = new Set(plain(reading).split(' '));
  return plain(heard).split(' ').every((w) => own.has(w));
}

const TIME_WORDS = new Set([
  'for', 'of', 'in', 'an', 'half', 'minute', 'minutes', 'min', 'mins', 'hour', 'hours', 'second', 'seconds', 'new', 'another', 'with',
  'برای', 'روی', 'از', 'و', 'نیم', 'دقیقه', 'ساعت', 'ثانیه', 'بذار', 'بگذار', 'بگیر', 'ای',
]);
const TIMER = /^(?:timers?|تایمر)$/;

/** The time in "timer ten minutes", said in one go, in seconds; null when it isn't that. */
export function timerIn(heard, { reading = '' } = {}) {
  if (plain(reading).split(' ').some((w) => TIMER.test(w))) return null; // the step talks about a timer itself
  let words = plain(numbersAsDigits(heard)).split(' ');
  const at = words.findLastIndex((w) => TIMER.test(w));
  if (at < 0) return null;
  if (reading) words = words.slice(at); // what comes before may be the step being read
  if (!words.every((w) => TIMER.test(w) || TIME_WORDS.has(w) || AROUND.has(w) || /^\d+$/.test(w))) return null;
  return spokenTime(words.filter((w) => !TIMER.test(w)).join(' '));
}

const ASKS = /^(?:(?:ok|okay|hey|dishstash|please|i have a|یک|یه) )*(?:ask|question|سوال|سؤال|بپرس) (.+)$/;

/** The question in "ask, can I use yogurt instead?", said in one go; null when it isn't that. */
export function questionIn(heard, { reading = '' } = {}) {
  if (plain(reading).split(' ').some((w) => w === 'ask' || w === 'question')) return null;
  const text = plain(heard);
  const asked = ASKS.exec(text)?.[1] ?? (reading ? / (?:ask|question|سوال|سؤال|بپرس) (.+)$/.exec(text)?.[1] : null); // after the end of the step being read
  return asked && asked.split(' ').length > 1 && !commandIn(text, { guess: false }) ? asked : null;
}

/** Whether an answer about the AI's voice means there simply is none here: a server from before it, or no AI that has one.
 * Anything else can be better a little later. */
export const noVoice = (status, why = '') => status === 404 || status === 405 || (status === 503 && why.includes('switched on'));

/** After "ask" was said on its own: what is heard next is the question, unless it's a command or a timer. */
export function followUp(heard, { reading = '' } = {}) {
  const text = heard.trim();
  if (!text.includes(' ') || isEcho(text, reading) || commandIn(text) || timerIn(text)) return null;
  return text;
}

/** Turns what is heard into commands, each once. heard: {session, texts, finished}. */
export class Ear {
  #answered = 0;

  isAnswered(heard) { return heard.session <= this.#answered; }

  answered(heard) { this.#answered = heard.session; }

  /** [command, the words it was in], or null. Page turns are taken at the first word; "timer", "stop" and "ask"
   * wait until the person is done, as "timer ten minutes" or "stop the timer" may still be coming. */
  take(heard, { reading = '' } = {}) {
    if (this.isAnswered(heard)) return null;
    for (const text of heard.finished ? heard.texts : heard.texts.slice(0, 1)) {
      const alone = isEcho(text, reading) ? null : commandIn(text, { guess: heard.finished && !reading });
      const command = alone ?? (reading ? commandOver(text, reading) : null);
      if (!command) continue;
      if ((command === 'timer' || command === 'stop' || command === 'ask') && !heard.finished) return null;
      this.answered(heard);
      return [command, text];
    }
    return null;
  }
}
