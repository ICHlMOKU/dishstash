// A question while you cook: an AI answers with the recipe and the step you're at in front of it.
import { html, useEffect, useRef, useState } from '../lib.js';
import { Button, Dialog, Icon, Pill, Words } from '../ui.js';
import { api, Refused } from '../store.js';

const IDEAS = ['How do I know it\'s done?', 'What can I use instead?', 'Can I make this ahead?', 'What does this step mean?'];

/** Asks and keeps what was said, for as long as you cook. shown(): the recipe as it is on the screen now. */
export function useQuestions(id, shown) {
  const [said, setSaid] = useState([]);
  const kept = useRef([]);
  const put = (next) => { kept.current = next; setSaid(next); };
  const ask = async (question) => {
    const before = kept.current.filter((one) => one.answer && !one.failed).slice(-4).map(({ question: q, answer }) => ({ question: q, answer }));
    const mine = { question, answer: '' };
    put([...kept.current, mine]);
    let answer, failed = false;
    try { answer = (await api.post(`/api/recipes/${id}/ask`, { question, before, ...shown() })).answer; } catch (problem) {
      failed = true;
      answer = problem instanceof Refused ? problem.message : "That didn't work. Try again.";
    }
    put(kept.current.map((one) => (one === mine ? { question, answer, failed } : one)));
    return { answer, failed };
  };
  return { said, ask };
}

export function AskWindow({ questions, onClose }) {
  const [text, setText] = useState('');
  const box = useRef();
  const end = useRef();
  const { said, ask } = questions;
  const waiting = said.some((one) => !one.answer);
  const send = (question) => {
    if (!question.trim() || waiting) return;
    setText('');
    ask(question.trim());
    box.current?.focus();
  };
  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }); }, [said]);
  return html`<${Dialog} title="Ask while you cook" onClose=${onClose}>
    ${said.length ? html`<div class="asked" aria-live="polite">${said.map((one, i) => html`<${Words} key=${`q${i}`} as="p" class="mine">${one.question}</${Words}>${one.answer ? html`<${Words} key=${`a${i}`} as="p" class=${one.failed ? 'failed' : ''}>${one.answer}</${Words}>` : html`<p key=${`a${i}`} class="thinking" role="status" aria-label="Thinking"><span class="spin" /></p>`}`)}<span ref=${end} /></div>`
      : html`<p>Your AI has the recipe, your amounts and this step in front of it.</p><div class="pills asks">${IDEAS.map((idea) => html`<${Pill} key=${idea} onClick=${() => send(idea)}>${idea}</${Pill}>`)}</div>`}
    <form class="add-row" onSubmit=${(event) => { event.preventDefault(); send(text); }}><input ref=${box} value=${text} onInput=${(event) => setText(event.target.value)} placeholder="Can I use yogurt instead?" aria-label="Your question" maxlength="400" enterkeyhint="send" autofocus /><${Button} kind="main" type="submit" disabled=${!text.trim() || waiting} aria-label="Ask">Ask</${Button}></form>
    <p class="hint">An AI can be wrong. When in doubt about whether food is safe, go by its temperature.</p></${Dialog}>`;
}
