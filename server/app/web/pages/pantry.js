// What you always have at home: it stays off your grocery lists.
import { html, useState } from '../lib.js';
import { Button, Dialog, Icon, Pill, Problem, Spinner } from '../ui.js';
import { api, attempt, useData } from '../store.js';

const COMMON = ['Salt', 'Pepper', 'Oil', 'Water', 'Sugar', 'Flour', 'Garlic', 'Onion', 'Butter', 'Rice', 'Pasta', 'Vinegar', 'Soy sauce', 'Cumin', 'Paprika', 'Turmeric', 'Cinnamon'];

export function PantryWindow({ onClose }) {
  const { data, problem, load, change } = useData('/api/me/pantry');
  const [text, setText] = useState('');
  const foods = data?.foods ?? [];
  const has = (food) => foods.some((f) => f.toLowerCase() === food.toLowerCase());
  const save = async (next) => {
    change({ foods: next });
    const answer = await attempt(() => api.put('/api/me/pantry', { foods: next }));
    answer ? change(answer) : load();
  };
  const add = (event) => {
    event.preventDefault();
    const food = text.trim();
    if (food && !has(food)) save([...foods, food]);
    setText('');
  };
  const rest = COMMON.filter((food) => !has(food));
  return html`<${Dialog} title="Always at home" onClose=${onClose}>
    <p>These stay off your grocery list when you add a recipe or a whole week, and never count as missing. An ingredient you tick yourself still goes on.</p>
    ${!data ? (problem ? html`<${Problem} problem=${problem} again=${load} />` : html`<${Spinner} />`) : html`
      <form class="add-row" onSubmit=${add}><input value=${text} onInput=${(event) => setText(event.target.value)} placeholder="Rice, soy sauce" aria-label="Something you always have" maxlength="200" /><${Button} kind="main" type="submit" disabled=${!text.trim()}>Add</${Button}></form>
      ${foods.length ? html`<div class="pills pantry">${foods.map((food) => html`<button type="button" class="pill on" key=${food} aria-label=${`Take ${food} off`} onClick=${() => save(foods.filter((f) => f !== food))}><span dir="auto">${food}</span><${Icon} name="x" size=${15} /></button>`)}</div>` : html`<p class="hint">Nothing yet, so every ingredient goes on the list.</p>`}
      ${rest.length > 0 && html`<div class="choices"><h3>Tap what you always have</h3><div>${rest.map((food) => html`<${Pill} key=${food} icon="plus" onClick=${() => save([...foods, food])}>${food}</${Pill}>`)}</div></div>`}`}</${Dialog}>`;
}

/** " Salt and oil stayed off, as you always have them." for the message after adding a recipe. */
export function stayedOff(names) {
  if (!names?.length) return '';
  const some = names.slice(0, 3);
  const listed = names.length > 3 ? `${some.join(', ')} and ${names.length - 3} more` : some.length === 1 ? some[0] : `${some.slice(0, -1).join(', ')} and ${some.at(-1)}`;
  return ` Always at home, so left off: ${listed}.`;
}
