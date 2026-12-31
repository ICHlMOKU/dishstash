// A recipe in another language: the switch above its ingredients and steps, and which one it was last read in.
import { html, useEffect, useState } from '../lib.js';
import { Icon, Segments } from '../ui.js';
import { api, attempt, remember, session, useData } from '../store.js';

export const ownName = (code, otherwise = code) => { try { const name = new Intl.DisplayNames([code], { type: 'language' }).of(code); return name[0].toUpperCase() + name.slice(1); } catch { return otherwise; } };

const kept = () => ({ last: '', recipes: {}, ...remember.get('reading', {}) });
/** [language] is null for the recipe as it was written. */
function readsIn(recipe, language) {
  const all = kept();
  delete all.recipes[recipe];
  if (language) { all.recipes[recipe] = language; all.last = language; }
  for (const old of Object.keys(all.recipes).slice(0, -1000)) delete all.recipes[old];
  remember.set('reading', all);
}

const words = (recipe) => JSON.stringify([recipe.title, recipe.description, recipe.notes, recipe.ingredients, recipe.steps]);

/** The translation being read, and what there is to choose. A recipe opens the way it was left. */
export function useReading(original) {
  const { data } = useData('/api/languages');
  const id = original?.id;
  const [picked, setPicked] = useState(null); // {recipe, language, told, words}; language null: as it was written
  const [working, setWorking] = useState(null);
  useEffect(() => { setWorking(null); }, [id]);
  if (!original) return {};
  const mine = picked?.recipe === id ? picked : { language: kept().recipes[id] ?? null };
  // one the server doesn't keep (made with your own AI, of somebody else's recipe) stays while the words are the same
  const told = (mine.language && (original.told?.[mine.language] ?? (mine.words === words(original) ? mine.told : null))) || null;
  const language = told ? mine.language : null;
  const show = (next, itsWords) => { setPicked({ recipe: id, language: next, told: itsWords, words: words(original) }); readsIn(id, next); };
  const pick = async (next) => {
    if (!next) { show(null, null); return; }
    let itsWords = original.told?.[next];
    if (!itsWords) {
      setWorking(next);
      itsWords = await attempt(() => api.post(`/api/recipes/${id}/translate`, { language: next }));
      setWorking((now) => (now === next ? null : now));
    }
    if (itsWords) show(next, itsWords);
  };
  const known = data?.languages ?? {};
  const wish = kept().last || navigator.language.split('-')[0];
  const own = known[wish] ? wish : 'en';
  const ready = original.translations ?? [];
  const other = working ?? language ?? (ready.includes(own) || (session.get()?.ai_enabled && original.language && original.language !== own) ? own : ready[0]) ?? null;
  return { told: told && { ...told, language }, language, other, working, pick, show };
}

export function LanguageSwitch({ written, reading, onMore }) {
  const { language, other, working, pick } = reading;
  const ai = session.get()?.ai_enabled;
  if (!other && !ai) return null;
  const options = [['', written ? ownName(written) : 'Original'], other && [other, ownName(other)], ai && ['+', html`<${Icon} name="languages" size=${17} />${other ? 'More' : 'Any language'}`]].filter(Boolean);
  const choose = (next) => { if (working) return; if (next === '+') onMore(); else pick(next || null); };
  return html`<div class="language"><${Segments} label="Language" value=${working ?? language ?? ''} onChange=${choose} options=${options} />
    ${working ? html`<p class="hint"><span class="spin" /> Translating into ${ownName(working)}. You can keep reading.</p>` : language && html`<p class="hint"><${Icon} name="languages" size=${15} /> Translated by AI. The recipe itself stays as it was written.</p>`}</div>`;
}
