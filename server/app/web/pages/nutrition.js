// Calories, protein, carbs and fat, for the servings being cooked.
import { html, useEffect, useRef, useState } from '../lib.js';
import { Button } from '../ui.js';
import { api, attempt, recipesChanged, say } from '../store.js';

/** Starts the estimate and follows it until it's there. */
export function useNutrition(recipe, change) {
  const [working, setWorking] = useState(false);
  const timer = useRef();
  const id = recipe?.id;
  const follow = async () => {
    let state;
    try { state = await api.get(`/api/recipes/${id}/nutrition`); } catch { timer.current = setTimeout(follow, 4000); return; }
    if (state.status === 'working') { timer.current = setTimeout(follow, 1500); return; }
    setWorking(false);
    if (state.status === 'failed' || state.status === 'error') { say(state.message || "Nutrition couldn't be worked out."); return; }
    if (state.estimate) { change((now) => ({ ...now, nutrition_estimate: state.estimate })); recipesChanged.set((n) => n + 1); }
  };
  useEffect(() => { setWorking(false); return () => clearTimeout(timer.current); }, [id]);
  const start = async () => {
    if (working) return;
    setWorking(true);
    if (await attempt(() => api.post(`/api/recipes/${id}/nutrition`))) follow(); else setWorking(false);
  };
  return { working, start };
}

/** The foods that are missing from the numbers although they are a big part of the recipe: then the numbers are too low. */
export function leftOut(estimate) {
  const items = estimate?.items ?? [];
  const whole = items.reduce((sum, item) => sum + (item.grams || 0), 0);
  return items.filter((item) => !item.food && (item.grams || 0) >= Math.max(1, whole * 0.15));
}

const grams = (value) => (value >= 10 ? `${Math.round(value)} g` : `${value.toFixed(1)} g`);

const Ring = ({ percent, children, class: className }) => html`<span class=${`ring ${className ?? ''}`} style=${`--part:${Math.min(100, percent)}`}><b>${children}</b></span>`;

export function NutritionCard({ estimate, written, factor, servings, working, onStart }) {
  if (!estimate) {
    const lines = Object.entries(written ?? {});
    if (!lines.length && !working && !onStart) return null;
    return html`<div class="nutrition"><h2>Nutrition</h2>${lines.length > 0 && html`<dl class="written">${lines.map(([name, value]) => html`<div><dt>${name}</dt><dd>${value}</dd></div>`)}</dl>`}
      ${onStart && html`<p class="hint">${working ? 'Weighing the ingredients. This takes up to a minute.' : 'Calories, protein, carbs and fat, worked out from the ingredients.'}</p><${Button} icon="chart-pie" busy=${working} onClick=${onStart}>Work it out</${Button}>`}</div>`;
  }
  const per = estimate.per_serving ?? {};
  // the same rule as the phone: more servings of more food is the same per serving. A recipe that doesn't say how many it serves is for as many as the AI made of it
  const share = Math.max(1, Math.round((servings || estimate.servings || 1) * factor));
  const by = factor * Math.max(1, estimate.servings ?? 1) / share;
  const { kcal = 0, protein = 0, fat = 0, carbs = 0, fiber = 0, sugar = 0, sodium = 0 } = Object.fromEntries(Object.entries(per).map(([name, value]) => [name, Number(value) * by]));
  const sum = carbs * 4 + protein * 4 + fat * 9 || 1;
  const day = Math.round(kcal * 100 / 2000);
  const missing = leftOut(estimate).map((item) => item.text);
  const macro = (name, value, calories, tone) => html`<div class="macro"><${Ring} class=${tone} percent=${Math.round(calories * 100 / sum)}>${Math.round(calories * 100 / sum)}%</${Ring}><strong>${grams(value)}</strong><span>${name}</span></div>`;
  return html`<div class="nutrition"><h2>Nutrition</h2><div class="calories"><div><strong>${Math.round(kcal).toLocaleString('en')} kcal</strong>
      <span>${share > 1 ? `Per serving. ${Math.round(kcal * share).toLocaleString('en')} kcal for all ${share}.` : 'For the whole recipe.'}</span><span>${day}% of a 2,000 kcal day</span></div><${Ring} class="protein" percent=${day}>${day}%</${Ring}></div>
    ${missing.length > 0 && html`<p class="too-low">Too low: ${missing.join(', ')} isn't counted, because it wasn't found in the food table.</p>`}
    <div class="macros">${macro('Carbs', carbs, carbs * 4, 'carbs')}${macro('Protein', protein, protein * 4, 'protein')}${macro('Fat', fat, fat * 9, 'fat')}</div>
    <p class="extras">${[fiber > 0 && `Fiber ${grams(fiber)}`, sugar > 0 && `Sugar ${grams(sugar)}`, sodium > 0 && `Sodium ${Math.round(sodium)} mg`].filter(Boolean).map((text) => html`<span>${text}</span>`)}</p>
    <p class="hint">From ${estimate.source || 'USDA FoodData Central'}. ${estimate.matched} of ${estimate.total} ingredients matched; amounts are estimates.${working ? ' Working it out again.' : ''}</p></div>`;
}
