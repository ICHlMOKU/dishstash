// The cooking times in a step, so a timer is one click away. The same rules as the phone app (step_times.dart).
import { toWestern } from './amounts.js';

const FRACTIONS = { '½': 0.5, '¼': 0.25, '¾': 0.75, '⅓': 1 / 3, '⅔': 2 / 3 };
const WORDS = { half: 0.5, 'half a': 0.5, 'half an': 0.5, a: 1, an: 1, one: 1, two: 2, three: 3, نیم: 0.5, یک: 1, دو: 2, سه: 3 };
const D = '[0-9۰-۹٠-٩]';
const HOUR = 'hours?|hrs?|horas?|heures?|stunden?|std|or[ae]|saat|ساعت|ساعات|ساعة';
const MINUTE = 'minutes?|mins?|minutos?|minuten|minut[oi]|dakika|dk|دقیقه|دقيقة|دقائق|دقایق';
const SECOND = 'seconds?|secs?|segundos?|secondes?|sekunden?|second[oi]|saniye|ثانیه|ثانية|ثوان';
const NUMBER = `(?:${D}+\\s*[½¼¾⅓⅔]|${D}+\\s+1/2|${D}+(?:[.,٫/]${D}+)?|[½¼¾⅓⅔]|half(?:\\s+an?)?|an?(?=\\s+hour)|one|two|three|نیم|یک|دو|سه)`;
const TIME = new RegExp(
  `(?<![\\w½¼¾⅓⅔.,/])(${NUMBER})(?:\\s*(?:-|–|—|to|or|تا|الی|إلى|bis|a|à|ile)\\s*(${NUMBER}))?[\\s-]*(?:(${HOUR})|(${MINUTE})|(${SECOND}))(?![\\wآ-ی])`
  + `(?:[\\s,]*(?:and|و|y|et|und|e|ve)?\\s*(${D}+)\\s*(?:${MINUTE})(?![\\wآ-ی]))?`, 'gi');

const number = (text) => { const n = Number(text); return text !== '' && Number.isFinite(n) ? n : 0; };

function value(raw) {
  let text = toWestern(raw).toLowerCase().trim();
  if (Object.hasOwn(WORDS, text)) return WORDS[text];
  text = text.replace(/\s+1\/2$/, '½');
  for (const [sign, part] of Object.entries(FRACTIONS)) if (text.endsWith(sign)) return number(text.slice(0, -1).trim()) + part;
  return text === '1/2' ? 0.5 : number(text.replace(/[,٫/]/g, '.'));
}

const UNITS = {
  one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12, thirteen: 13, fourteen: 14,
  fifteen: 15, sixteen: 16, seventeen: 17, eighteen: 18, nineteen: 19, یک: 1, دو: 2, سه: 3, چهار: 4, پنج: 5, شش: 6, شیش: 6, هفت: 7, هشت: 8, نه: 9,
  ده: 10, یازده: 11, دوازده: 12, سیزده: 13, چهارده: 14, پانزده: 15, پونزده: 15, شانزده: 16, شونزده: 16, هفده: 17, هجده: 18, نوزده: 19,
};
const TENS = { twenty: 20, thirty: 30, forty: 40, fifty: 50, sixty: 60, ninety: 90, بیست: 20, سی: 30, چهل: 40, پنجاه: 50, شصت: 60, نود: 90 };

export function numbersAsDigits(text) {
  const words = text.replaceAll('\u200c', ' ').replace(/([A-Za-z])-(?=[A-Za-z])/g, '$1 ').split(/\s+/).filter(Boolean);
  const out = [];
  for (let i = 0; i < words.length; i++) {
    const [tail] = /[.,!?؟،]*$/.exec(words[i]);
    const bare = words[i].slice(0, words[i].length - tail.length).toLowerCase();
    let found = Object.hasOwn(TENS, bare) ? TENS[bare] : null;
    if (found != null) {
      const joined = i + 2 < words.length && words[i + 1] === 'و';
      const small = UNITS[(joined ? words[i + 2] : words[i + 1] ?? '').toLowerCase()];
      if (!tail && small < 10) {
        found += small;
        i += joined ? 2 : 1;
      }
    }
    found ??= Object.hasOwn(UNITS, bare) ? UNITS[bare] : null;
    out.push(found == null ? words[i] : `${found}${tail}`);
  }
  return out.join(' ')
    .replace(/\b(an?|\d+) hours? and a half\b/gi, (_, n) => `${parseInt(n, 10) || 1}½ hours`)
    .replace(/(\d+) and a half/g, '$1½')
    .replace(/([0-9۰-۹]+) (ساعت|دقیقه) و نیم/g, '$1½ $2');
}

/** Every time in a step, once each, in seconds. For "10 to 12 minutes" it's the 10: time to look, not to regret. */
export function timesIn(step) {
  const found = [];
  for (const m of numbersAsDigits(step).matchAll(TIME)) {
    const unit = m[3] ? 3600 : m[4] ? 60 : 1;
    let seconds = Math.round(value(m[1]) * unit);
    if (unit === 3600 && m[6]) seconds += Math.round(value(m[6]) * 60);
    if (seconds >= 10 && seconds <= 86400 && !found.includes(seconds)) found.push(seconds);
  }
  return found;
}

// What gets written down for a number said on its own.
const SOUNDS_LIKE = { won: 1, to: 2, too: 2, tree: 3, free: 3, for: 4, fore: 4, ate: 8, tan: 10, then: 10 };

/** How long someone said a timer should run, in seconds: "five minutes", "half an hour", "ten" (minutes). */
export function spokenTime(said) {
  const word = said.trim().toLowerCase();
  if (Object.hasOwn(SOUNDS_LIKE, word)) return SOUNDS_LIKE[word] * 60;
  const [first] = timesIn(said);
  if (first) return first;
  const found = /(?<![\d۰-۹])([\d۰-۹]{1,3})(?![\d۰-۹])/.exec(numbersAsDigits(said))?.[1];
  const minutes = found ? Math.round(value(found)) : 0;
  return minutes < 1 || minutes > 600 ? null : minutes * 60;
}

/** "1 hour 30 minutes", to be read aloud. */
export const timeInWords = (seconds) => [[Math.floor(seconds / 3600), 'hour'], [Math.floor(seconds / 60) % 60, 'minute'], [seconds % 60, 'second']]
  .filter(([n]) => n > 0).map(([n, unit]) => `${n} ${unit}${n === 1 ? '' : 's'}`).join(' ');

/** "20 min", "1 h 30 min", "45 s". */
export const shortTime = (seconds) => [[Math.floor(seconds / 3600), 'h'], [Math.floor(seconds / 60) % 60, 'min'], [seconds % 60, 's']]
  .filter(([n]) => n > 0).map(([n, unit]) => `${n} ${unit}`).join(' ');

/** "19:58", "1:02:03". */
export function clock(seconds) {
  const two = (n) => String(n).padStart(2, '0');
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor(seconds / 60) % 60;
  return hours ? `${hours}:${two(minutes)}:${two(seconds % 60)}` : `${minutes}:${two(seconds % 60)}`;
}
