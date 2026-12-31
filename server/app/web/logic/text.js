// Small helpers for words, pictures, days and lists.
import { INGREDIENT_ICONS, CATEGORIES, DIETS } from './data.js';

const same = (text) => text.toLowerCase().replaceAll('ي', 'ی').replaceAll('ك', 'ک').replaceAll('\u200c', ' ');
const patterns = new Map();

function matches(line, tokens, word) {
  if (word.startsWith('=')) return tokens.includes(word.slice(1));
  const plain = same(word);
  if (/[\u0600-\u06FF]/.test(plain)) return line.includes(plain);
  if (!patterns.has(plain)) patterns.set(plain, new RegExp(`\\b${plain.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:s|es)?\\b`));
  return patterns.get(plain).test(line);
}

/** The name of the picture for an ingredient line: "onion", "chicken", or "bowl". */
export function ingredientIcon(text, ...others) {
  if (others.length) return [text, ...others].map((words) => ingredientIcon(words ?? '')).find((name) => name !== 'bowl') ?? 'bowl';
  const line = same(text);
  const tokens = line.split(/[\s,.;:()\-–/]+/).filter(Boolean);
  return INGREDIENT_ICONS.find(([, words]) => words.some((word) => matches(line, tokens, word)))?.[0] ?? 'bowl';
}

export function minutesText(minutes) {
  if (!(minutes > 0)) return '';
  const hours = Math.floor(minutes / 60);
  return [hours && `${hours} hr`, minutes % 60 && `${minutes % 60} min`].filter(Boolean).join(' ');
}

export const SOURCES = {
  instagram: 'Instagram', tiktok: 'TikTok', youtube: 'YouTube', facebook: 'Facebook', pinterest: 'Pinterest', web: 'Website',
  photo: 'Scanned', text: 'Pasted', manual: 'Written by you',
};

/** "rtl" for text that starts in letters written from right to left, so it lines up on the right. */
export function direction(text) {
  const letter = /[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFFA-Za-z\u00C0-\u024F]/.exec(text ?? '');
  return letter && /[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]/.test(letter[0]) ? 'rtl' : 'ltr';
}

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
export const addDays = (day, count) => new Date(day.getFullYear(), day.getMonth(), day.getDate() + count);
export const dayKey = (day) => `${String(day.getFullYear()).padStart(4, '0')}-${String(day.getMonth() + 1).padStart(2, '0')}-${String(day.getDate()).padStart(2, '0')}`;
export const startOfWeek = (day) => addDays(day, -((day.getDay() + 6) % 7));
export const weekday = (day) => DAYS[(day.getDay() + 6) % 7];
export const dayLabel = (day) => `${weekday(day)} ${day.getDate()} ${MONTHS[day.getMonth()]}`;
export function weekLabel(start) {
  const end = addDays(start, 6);
  return start.getMonth() === end.getMonth() ? `${start.getDate()}–${end.getDate()} ${MONTHS[end.getMonth()]}`
    : `${start.getDate()} ${MONTHS[start.getMonth()]} – ${end.getDate()} ${MONTHS[end.getMonth()]}`;
}

export const count = (n, one, many = `${one}s`) => `${n.toLocaleString('en')} ${n === 1 ? one : many}`;

/** The categories these recipes are in with how many each has, the fullest first and "Other" last. */
export function categoriesOf(recipes) {
  const counts = {};
  for (const { category } of recipes) if (category) counts[Object.hasOwn(CATEGORIES, category) ? category : 'other'] = (counts[Object.hasOwn(CATEGORIES, category) ? category : 'other'] ?? 0) + 1;
  const order = Object.keys(CATEGORIES);
  return Object.entries(counts).sort(([a, x], [b, y]) => (a === 'other') - (b === 'other') || y - x || order.indexOf(a) - order.indexOf(b));
}

export const dietsOf = (recipes) => Object.keys(DIETS).map((diet) => [diet, recipes.filter((r) => r.diets?.includes(diet)).length]);

/** Lines with groups ⇄ the text people edit: a group starts with a line like "Sauce:". */
export function linesToText(lines) {
  const out = [];
  let group = null;
  for (const line of lines) {
    if ((line.group || null) !== group) {
      group = line.group || null;
      if (group) out.push(...(out.length ? [''] : []), `${group}:`);
    }
    out.push(line.text);
  }
  return out.join('\n');
}

export function textToLines(text) {
  const out = [];
  let group = null;
  for (const raw of text.split('\n')) {
    const line = raw.trim();
    if (!line) continue;
    if (line.endsWith(':') && line.length <= 41 && !/^\d/.test(line)) group = line.slice(0, -1).trim();
    else out.push({ text: line.replace(/^(?:[-•*]|\d{1,2}[.)])\s+/, ''), group });
  }
  return out;
}

/** An amount as a cook writes it on paper: 1½ rather than 1 1/2, which reads like eleven halves. */
export function neat(amount) {
  const halves = { '1/2': '½', '1/3': '⅓', '2/3': '⅔', '1/4': '¼', '3/4': '¾', '1/8': '⅛', '3/8': '⅜', '5/8': '⅝', '7/8': '⅞' };
  return amount.replace(/(?<![\d/])(?:(\d+)\s+)?(\d\/\d)(?![\d/])/g, (all, whole, part) => (halves[part] ? `${whole ?? ''}${halves[part]}` : all));
}

/** Lines one after another under the same group, for headings: [[group, [[line, index], …]], …]. */
export function grouped(lines) {
  const out = [];
  lines.forEach((line, index) => {
    const group = line.group || '';
    if (!out.length || out.at(-1)[0] !== group) out.push([group, []]);
    out.at(-1)[1].push([line, index]);
  });
  return out;
}
