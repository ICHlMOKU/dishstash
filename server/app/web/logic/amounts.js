// Amounts in ingredient lines and steps: multiplied by the servings, and shown as written, in metric or in US measures.
// The same rules as the phone app (app/lib/util: ingredients, eastern_amounts, units, step_amounts); the tests in
// server/tests/web hold both to the same examples.
import { UNIT_WORDS, PLURAL, FOODS, EASTERN_UNITS } from './data.js';

const GLYPHS = {
  '½': 1 / 2, '⅓': 1 / 3, '⅔': 2 / 3, '¼': 1 / 4, '¾': 3 / 4, '⅕': 1 / 5, '⅖': 2 / 5, '⅗': 3 / 5, '⅘': 4 / 5, '⅙': 1 / 6,
  '⅚': 5 / 6, '⅛': 1 / 8, '⅜': 3 / 8, '⅝': 5 / 8, '⅞': 7 / 8,
};
const FRACTIONS = '½⅓⅔¼¾⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞';
const METRIC = new Set(['g', 'kg', 'mg', 'ml', 'l', 'cm']);
const SINGULAR = Object.fromEntries(Object.entries(PLURAL).map(([one, many]) => [many, one]));
const MEASURES = new Set(['tsp', 'tbsp', 'cup', 'g', 'kg', 'mg', 'ml', 'l', 'oz', 'lb', 'pint', 'quart', 'gallon', 'stick']);
const longestFirst = (words) => [...words].sort((a, b) => b.length - a.length);
const escape = (text) => text.replace(/[.*+?^${}()|[\]\\/]/g, '\\$&');

const NUMBER = `(?:\\d+\\s+\\d+/\\d+|\\d+/\\d+|\\d+(?:[.,]\\d+)?\\s*[${FRACTIONS}]|\\d+(?:[.,]\\d+)?|[${FRACTIONS}])`;
const QTY = new RegExp(`^\\s*(${NUMBER})(?:\\s*(?:-|–|—|to|or)\\s*(${NUMBER}))?`, 'i');
const UNIT = /^\s*([A-Za-zÀ-ÖØ-öø-ÿ]+)\.?(?=\s|$|\)|,)/;
const CONNECTOR = /^(?:of|de la|de los|de las|del|de|du|des|di|da|do)\s+|^d['’]/i;
const FL_OZ = /^\s*(fl\.?\s*oz)\.?(?=\s|$|\)|,)/i;

const own = (map, key) => (Object.hasOwn(map, key) ? map[key] : undefined);

/** Dart's double.tryParse for the numbers cooks write; null for anything else. */
const parse = (text) => (/^\d*\.?\d+$|^\d+\.$/.test(text) ? Number(text) : null);

function unitAt(text) {
  const fl = FL_OZ.exec(text);
  if (fl) return { unit: 'floz', word: fl[1], end: fl[0].length };
  const match = UNIT.exec(text);
  const known = match && (own(UNIT_WORDS, match[1]) ?? own(UNIT_WORDS, match[1].toLowerCase()));
  return known ? { unit: known, word: match[1], end: match[0].length } : null;
}

export function parseNumber(raw) {
  let text = raw.trim();
  if (!text) return null;
  let total = 0;
  let found = false;
  for (const [glyph, part] of Object.entries(GLYPHS)) {
    if (text.includes(glyph)) {
      total += part;
      text = text.replaceAll(glyph, ' ');
      found = true;
    }
  }
  for (const part of text.split(/\s+/).filter(Boolean)) {
    const cleaned = part.replaceAll(',', '.');
    if (cleaned.includes('/')) {
      const [top, bottom] = cleaned.split('/').map(parse);
      if (top == null || !bottom) return null;
      total += top / bottom;
    } else {
      const value = parse(cleaned);
      if (value == null) return null;
      total += value;
    }
    found = true;
  }
  return found ? total : null;
}

function trim(value, places) {
  const text = value.toFixed(places);
  return text.includes('.') ? text.replace(/0+$/, '').replace(/\.$/, '') : text;
}

const NICE = [0, 1 / 8, 1 / 4, 1 / 3, 3 / 8, 1 / 2, 5 / 8, 2 / 3, 3 / 4, 7 / 8, 1];
const NICE_GLYPHS = ['', '⅛', '¼', '⅓', '⅜', '½', '⅝', '⅔', '¾', '⅞', ''];

const nearest = (steps, rest) => {
  let best = 0;
  steps.forEach((step, i) => { if (Math.abs(step - rest) < Math.abs(steps[best] - rest)) best = i; });
  return best;
};

export function formatAmount(value, unit) {
  if (value <= 0) return '0';
  if (METRIC.has(unit)) {
    if (unit === 'g' || unit === 'ml' || unit === 'mg') return value >= 10 ? String(Math.round(value)) : trim(value, 1);
    return trim(value, 2);
  }
  let whole = Math.floor(value);
  const rest = value - whole;
  let best = nearest(NICE, rest);
  if (Math.abs(NICE[best] - rest) > 1 / 16 && whole < 10) return trim(value, 2);
  if (best === NICE.length - 1) {
    whole += 1;
    best = 0;
  }
  if (whole >= 10 && best !== 0 && best !== 5) return String(Math.round(value));
  if (best === 0) return String(whole);
  return whole === 0 ? NICE_GLYPHS[best] : `${whole}${NICE_GLYPHS[best]}`;
}

const sameCase = (word, like) => (like[0] !== like[0].toLowerCase() ? word[0].toUpperCase() + word.slice(1) : word);
const same = (factor) => Math.abs(factor - 1) < 0.0001;
const leadingSpace = (text) => text.slice(0, text.length - text.trimStart().length);

/** The line with the amount at its start multiplied: "1 1/2 cups flour" × 2 is "3 cups flour". */
export function scaleIngredient(text, factor) {
  if (same(factor)) return text;
  const eastern = readEastern(text);
  if (eastern) return scaleEastern(eastern, factor);
  const match = QTY.exec(text);
  const low = match && parseNumber(match[1]);
  if (low == null) return text;
  const high = match[2] ? parseNumber(match[2]) : null;
  let rest = text.slice(match[0].length);
  const found = unitAt(rest);
  let amount = formatAmount(low * factor, found?.unit);
  if (high != null) amount += `–${formatAmount(high * factor, found?.unit)}`;
  if (found) {
    const lower = found.word.toLowerCase();
    const word = own((high ?? low) * factor > 1 ? PLURAL : SINGULAR, lower);
    if (word) rest = rest.replace(found.word, () => sameCase(word, found.word));
  }
  return `${leadingSpace(text)}${amount}${rest}`;
}

// What food is bought in. After a weight it still belongs to the amount: "340 g bag frozen spinach", "1 (8 oz) block feta".
const PACKS = 'bags?|blocks?|bottles?|boxes|box|cans?|cartons?|containers?|jars?|packages?|packets?|packs?|pouches|pouch|tins?|tubs?';
const PACK = new RegExp(`^\\s*(?:${PACKS})(?=\\s+[^\\s,(])`, 'i');
const SIZED_PACK = new RegExp(`^\\s*\\(?\\s*\\d+(?:[.,]\\d+)?\\s*-?\\s*(?:g|kg|ml|l|oz|ounces?|lb|pounds?)\\.?\\s*\\)?\\s+(?:${PACKS})(?=\\s+[^\\s,(])`, 'i');
const WEIGHTS = new Set(['g', 'kg', 'ml', 'l', 'oz', 'floz', 'lb']);

/** "800g chicken breast, cubed" → ["800g", "chicken breast, cubed"]; without an amount: ["", the line]. */
export function splitAmount(text) {
  const match = QTY.exec(text);
  if (!match) return ['', text.trim()];
  let end = match[0].length;
  const unit = unitAt(text.slice(end));
  if (unit) end += unit.end;
  const pack = !unit ? SIZED_PACK.exec(text.slice(end)) : WEIGHTS.has(unit.unit) ? PACK.exec(text.slice(end)) : null;
  if (pack) end += pack[0].length;
  const name = text.slice(end).trim().replace(CONNECTOR, '').trim();
  return name ? [text.slice(0, end).trim(), name] : ['', text.trim()];
}

// Lines written from right to left: their own digits and unit words, the amount first or last -------------------------

const EAST_DIGITS = '۰۱۲۳۴۵۶۷۸۹';
const ARAB_DIGITS = '٠١٢٣٤٥٦٧٨٩';
const EAST_WORDS = { g: 'گرم', kg: 'کیلوگرم', ml: 'میلی‌لیتر', l: 'لیتر', oz: 'اونس', lb: 'پوند', cup: 'پیمانه', tbsp: 'قاشق غذاخوری', tsp: 'قاشق چای‌خوری' };
const ARAB_WORDS = { g: 'غرام', kg: 'كيلوغرام', ml: 'مل', l: 'لتر', oz: 'أونصة', lb: 'رطل', cup: 'كوب', tbsp: 'ملعقة كبيرة', tsp: 'ملعقة صغيرة' };
const NUM = '[0-9۰-۹٠-٩]+(?:[.,٫/][0-9۰-۹٠-٩]+)?';
const RANGE = '\\s*(?:-|–|تا|الی|إلى)\\s*';
const EAST_UNIT = longestFirst(Object.keys(EASTERN_UNITS)).map(escape).join('|');
const EAST_MEASURE = longestFirst(Object.keys(EASTERN_UNITS).filter((word) => ['tbsp', 'tsp', 'cup', 'kg', 'g', 'ml', 'l'].includes(EASTERN_UNITS[word]))).map(escape).join('|');
const AMOUNT_FIRST = new RegExp(`^(\\s*)(${NUM})(?:(${RANGE})(${NUM}))?(\\s*)(${EAST_UNIT})?((?=[\\s،,.:;)+]|$).*)$`);
const AMOUNT_LAST = new RegExp(`^(.*?[^\\s0-9۰-۹٠-٩.,٫/])(\\s*)(${NUM})(?:(${RANGE})(${NUM}))?(\\s*)(${EAST_UNIT})?(\\s*)$`);

export const toWestern = (text) => text.replace(/[۰-۹]/g, (c) => EAST_DIGITS.indexOf(c)).replace(/[٠-٩]/g, (c) => ARAB_DIGITS.indexOf(c)).replaceAll('٫', '.');
const digitsOf = (number) => (/[۰-۹]/.test(number) ? EAST_DIGITS : /[٠-٩]/.test(number) ? ARAB_DIGITS : null);
const writeDigits = (western, digits) => (digits ? western.replace(/\d/g, (d) => digits[d]) : western);

function readEastern(text) {
  if (!/[\u0600-\u06FF]/.test(text)) return null;
  const words = /[پچژگکی]/.test(text) ? EAST_WORDS : ARAB_WORDS;
  const first = AMOUNT_FIRST.exec(text);
  const last = first ? null : AMOUNT_LAST.exec(text);
  if (!first && (!last || /[0-9۰-۹٠-٩]/.test(last[1]))) return null;
  const [before, lowText, rangeSep, highText, gap, unitText, after] = first
    ? [first[1], first[2], first[3], first[4], first[5], first[6], first[7]]
    : [last[1] + last[2], last[3], last[4], last[5], last[6], last[7], last[8]];
  const low = parseNumber(toWestern(lowText));
  if (low == null) return null;
  return {
    original: text, before, low, high: highText ? parseNumber(toWestern(highText)) : null, rangeSep: rangeSep ?? '', gap: gap ?? '',
    unit: own(EASTERN_UNITS, unitText ?? '') ?? null, unitText: unitText ?? '', after, digits: digitsOf(lowText), words,
    name: (first ? after : before).trim().replace(/[:：]$/, '').trim(),
  };
}

const rebuild = (a, low, high, units) =>
  `${a.before}${writeDigits(low, a.digits)}${high == null ? '' : a.rangeSep + writeDigits(high, a.digits)}${units ? `${a.gap || ' '}${units}` : ''}${a.after}`;
const easternNumber = (value, unit) => ((unit === 'g' || unit === 'ml') && value >= 10 ? String(Math.round(value)) : trim(value, value < 10 ? 2 : 1));
const scaleEastern = (a, factor) => (same(factor) ? a.original
  : rebuild(a, easternNumber(a.low * factor, a.unit), a.high == null ? null : easternNumber(a.high * factor, a.unit), a.unitText));

// Units ----------------------------------------------------------------------------------------------------------------

const GRAMS = { g: 1, kg: 1000, mg: 0.001, oz: 28.3495, lb: 453.592 };
const ML = { ml: 1, l: 1000, tsp: 4.92892, tbsp: 14.7868, cup: 236.588, floz: 29.5735, pint: 473.176, quart: 946.353, gallon: 3785.41 };
const STICK = 113.4;
const FOOD_PATTERNS = FOODS.map(([name, weight, liquid]) => ({
  name, weight, liquid,
  pattern: /^[\x00-\x7f]*$/.test(name) ? new RegExp(`\\b${escape(name)}(?:s|es)?\\b`) : new RegExp(`(?:^|\\s)${escape(name)}(?=\\s|$)`),
}));

function foodIn(rest) {
  let words = rest.toLowerCase().replaceAll('\u200c', ' ');
  const cut = words.search(/[,(،]/);
  if (cut >= 0) words = words.slice(0, cut);
  return FOOD_PATTERNS.find((food) => food.pattern.test(words));
}

const times = (value, by) => (value == null ? null : value * by);

function metricNumber(value, volume) {
  if (value < 1) {
    const text = trim(value, 1);
    return text === '0' ? '0.1' : text;
  }
  if (value < 10) return trim(Math.round(value * 2) / 2, 1);
  if (value < 25 || (!volume && value < 100)) return String(Math.round(value));
  if (value < 100) return String(Math.round(value / 5) * 5);
  return String(volume ? Math.round(value / 10) * 10 : Math.round(value / 5) * 5);
}

const big = (value) => trim(Math.round(value / 1000 * 20) / 20, 2);
const range = (low, high, one, unit) => `${high == null ? one(low) : `${one(low)}–${one(high)}`} ${unit}`;

function metricAmount(low, high, volume) {
  const large = (high ?? low) >= 1000;
  return range(low, high, (v) => (large ? big(v) : metricNumber(v, volume)), large ? (volume ? 'L' : 'kg') : (volume ? 'ml' : 'g'));
}

const QUARTERS = [[0, 1 / 4, 1 / 2, 3 / 4, 1], ['', '¼', '½', '¾', '']];
const HALVES = [[0, 1 / 2, 1], ['', '½', '']];

function fraction(value, [steps, glyphs]) {
  let whole = Math.floor(value);
  let best = nearest(steps, value - whole);
  if (best === steps.length - 1) {
    whole += 1;
    best = 0;
  }
  if (whole === 0 && best === 0) return glyphs[1];
  if (best === 0) return String(whole);
  return whole === 0 ? glyphs[best] : `${whole}${glyphs[best]}`;
}

function ounces(value) {
  if (value < 1) {
    const text = trim(value, 1);
    return text === '0' ? '0.1' : text;
  }
  return fraction(value, value < 4 ? QUARTERS : HALVES);
}

const usFluid = (low, high) => range(low, high, (ml) => ounces(ml / ML.floz), 'fl oz');

function usWeight(low, high) {
  const pounds = (high ?? low) >= GRAMS.lb;
  return range(low, high, (g) => (pounds ? fraction(g / GRAMS.lb, QUARTERS) : ounces(g / GRAMS.oz)), pounds ? 'lb' : 'oz');
}

function toMetric(unit, low, high, food, grams) {
  if (['g', 'kg', 'mg', 'ml', 'l'].includes(unit)) return null;
  if (unit === 'stick') return food?.name === 'butter' ? metricAmount(low * STICK, times(high, STICK), false) : null;
  if (unit === 'oz' && food?.liquid) return metricAmount(low * ML.floz, times(high, ML.floz), true);
  const g = own(GRAMS, unit);
  if (g) return metricAmount(low * g, times(high, g), false);
  const ml = own(ML, unit);
  if (!ml) return null;
  if (food) return food.liquid ? metricAmount(low * ml, times(high, ml), true) : metricAmount(low * ml * food.weight, times(high, ml * food.weight), false);
  if (grams > 0 && high == null) return metricAmount(grams, null, false);
  if (unit === 'tsp' || unit === 'tbsp') return null;
  return metricAmount(low * ml, times(high, ml), true);
}

function toUs(unit, low, high, food, grams) {
  if (['oz', 'lb', 'floz', 'mg'].includes(unit)) return null;
  if (unit === 'stick') return food?.name === 'butter' ? usWeight(low * STICK, times(high, STICK)) : null;
  const g = own(GRAMS, unit);
  if (g) return food?.liquid ? usFluid(low * g / food.weight, times(high, g / food.weight)) : usWeight(low * g, times(high, g));
  const ml = own(ML, unit);
  if (!ml) return null;
  if (food) return food.liquid ? usFluid(low * ml, times(high, ml)) : usWeight(low * ml * food.weight, times(high, ml * food.weight));
  if (grams > 0 && high == null) return usWeight(grams, null);
  return unit === 'ml' || unit === 'l' ? usFluid(low * ml, times(high, ml)) : null;
}

/** The line as it should be shown. units: "asWritten", "metric" or "us"; grams: what the line weighs, when known. */
export function showIngredient(text, { factor = 1, units = 'asWritten', grams = null } = {}) {
  const convert = units === 'metric' ? toMetric : toUs;
  const eastern = readEastern(text);
  if (eastern) {
    if (units === 'asWritten' || !eastern.unit) return scaleEastern(eastern, factor);
    const converted = convert(eastern.unit, eastern.low * factor, times(eastern.high, factor), foodIn(eastern.name), times(grams, factor));
    if (!converted) return scaleEastern(eastern, factor);
    const fluid = converted.endsWith(' fl oz');
    const cut = fluid ? converted.length - ' fl oz'.length : converted.lastIndexOf(' ');
    const numbers = converted.slice(0, cut).split('–').map((n) => trim(parseNumber(n), 2));
    const label = fluid ? 'oz' : converted.slice(cut + 1).replace('L', 'l');
    return rebuild(eastern, numbers[0], numbers[1] ?? null, eastern.words[label] ?? label);
  }
  if (units === 'asWritten') return scaleIngredient(text, factor);
  const match = QTY.exec(text);
  const low = match && parseNumber(match[1]);
  const after = match ? text.slice(match[0].length) : '';
  const unit = match && unitAt(after);
  if (low == null || !unit) return scaleIngredient(text, factor);
  const rest = after.slice(unit.end);
  const high = match[2] ? parseNumber(match[2]) : null;
  const converted = convert(unit.unit, low * factor, times(high, factor), foodIn(rest), times(grams, factor));
  return converted ? `${leadingSpace(text)}${converted}${rest}` : scaleIngredient(text, factor);
}

// Steps ----------------------------------------------------------------------------------------------------------------

const DEGREES = /(\d{2,3})\s*(?:°|º|˚|degrees?\s+)\s*(c|f|celsius|fahrenheit|centigrade)\b/gi;
const BARE_DEGREES = /\b(\d{3})\s?([CF])\b/g;
const EAST_F = /([0-9۰-۹٠-٩]{2,3})\s*درجه\s*فارنهایت/g;
const EAST_C = /([0-9۰-۹٠-٩]{2,3})\s*درجه(?:\s*(?:سانتی‌گراد|سانتیگراد|سانتی گراد|سلسیوس))?(?!\s*فارنهایت)/g;
const celsius = (f) => { const c = (f - 32) * 5 / 9; return c >= 100 ? Math.round(c / 5) * 5 : Math.round(c); };
const fahrenheit = (c) => { const f = c * 9 / 5 + 32; return f >= 250 ? Math.round(f / 25) * 25 : Math.round(f); };

export function showTemperatures(text, units) {
  if (units === 'asWritten') return text;
  const convert = (whole, value, scale) => {
    const isF = scale.toLowerCase().startsWith('f');
    if (units === 'metric' && isF) return `${celsius(+value)}°C`;
    if (units === 'us' && !isF) return `${fahrenheit(+value)}°F`;
    return whole;
  };
  const western = text.replace(DEGREES, convert).replace(BARE_DEGREES, convert);
  const own = (value, to) => writeDigits(String(to(+toWestern(value))), digitsOf(value));
  return units === 'us'
    ? western.replace(EAST_C, (_, value) => `${own(value, fahrenheit)} درجه فارنهایت`)
    : western.replace(EAST_F, (_, value) => `${own(value, celsius)} درجه سانتی‌گراد`);
}

const MEASURE_WORDS = longestFirst(Object.keys(UNIT_WORDS).filter((word) => MEASURES.has(UNIT_WORDS[word]))).map(escape).join('|');
const STEP_NUMBER = `(?:\\d{1,3}(?:,\\d{3})+(?!\\d)|\\d+\\s+\\d+/\\d+|\\d+/\\d+|\\d+(?:[.,]\\d+)?\\s*[${FRACTIONS}]|\\d+(?:[.,]\\d+)?|[${FRACTIONS}])`;
const STOP = 'and|then|until|with|into|in|to|for|or|plus|over|on|at|so|while|before|after|from|onto|each';
const STEP_AMOUNT = new RegExp(
  `(?<![\\w.,/${FRACTIONS}])(${STEP_NUMBER})(?:(\\s*(?:-|–|—|to)\\s*)(${STEP_NUMBER}))?(\\s*-\\s*|\\s*)`
  + `(fl\\.?\\s*oz|${MEASURE_WORDS})(\\.?)(?![A-Za-z])((?:[ \\t]+(?!(?:${STOP})\\b)[^\\s\\d,.;:!?()\\[\\]،؛]+){0,4})`, 'gi');
const EAST_STEP = new RegExp(
  `(?<![0-9۰-۹٠-٩.,٫/])(${NUM})(?:(\\s*(?:-|–|تا|الی|إلى)\\s*)(${NUM}))?(\\s*)(${EAST_MEASURE})(?=[\\s،,.:;)!?؟]|$)((?:\\s+[^\\s0-9۰-۹٠-٩،,.:;!?؟()]+){0,3})`, 'g');
const THOUSANDS = /,(?=\d{3}(?!\d))/g;

/** "a 5-pound roast": a scaled amount stays joined to the thing, one in other measures is written the usual way. */
function joined(whole, low, sep, high, gap, unitText, dot, words, factor, units) {
  const plain = `${low}${sep}${high} ${unitText}`;
  const converted = showIngredient(plain, { factor, units });
  if (converted !== scaleIngredient(plain, factor)) return `${converted}${words}`;
  if (same(factor)) return whole;
  const unit = unitAt(` ${unitText}`)?.unit;
  const number = formatAmount(parseNumber(low) * factor, unit) + (high ? sep + formatAmount(parseNumber(high) * factor, unit) : '');
  return `${number}${gap}${unitText}${dot}${words}`;
}

/** A step with its weights, volumes and oven temperatures changed; "cut into 4 pieces" stays as written. */
export function showStep(text, { factor = 1, units = 'asWritten' } = {}) {
  if (same(factor) && units === 'asWritten') return text;
  const western = text.replace(STEP_AMOUNT, (whole, lowText, sep = '', highText = '', gap, unitText, dot, words) => {
    const low = lowText.replace(THOUSANDS, '');
    const high = highText.replace(THOUSANDS, '');
    if (gap.includes('-')) return joined(whole, low, sep, high, gap, unitText, dot, words, factor, units);
    const snippet = `${low}${sep}${high}${gap}${unitText}${dot}${words}`;
    const shown = showIngredient(snippet, { factor, units });
    return shown === snippet ? whole : shown;
  });
  return showTemperatures(western.replace(EAST_STEP, (whole) => showIngredient(whole, { factor, units })), units);
}
