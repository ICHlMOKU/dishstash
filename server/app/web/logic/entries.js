// What Settings → Logs shows as one thing: a single line, or everything the server wrote while it saved one recipe, translated it,
// made its subtitles or worked out its nutrition.
// The phone app groups them the same way (app/lib/util/log_entries.dart).
const PROBLEMS = ['warning', 'error', 'critical'];
export const isProblem = (line) => PROBLEMS.includes(line.level);

/** Saving a recipe, rather than something else the server takes several steps for. */
export const isSaving = (one) => (one.head.task ?? '').startsWith('save-');

function entry(lines) {
  const head = lines.findLast((line) => line.result) ?? lines[0]; // how it ended or, still going, how it began
  const result = !head.task ? '' : head.result ?? 'working';
  // a problem on the way that was overcome doesn't make it one: the recipe was saved
  return { head, lines, steps: lines.filter((line) => line !== head), result, problem: head.task ? ['check', 'failed'].includes(result) : isProblem(head) };
}

/** Newest first, by when a thing ended (or, still going, when it began). */
export function logEntries(lines) {
  const tasks = new Map();
  const all = [];
  for (const line of lines) {
    if (!line.task) { all.push([line]); continue; }
    if (!tasks.has(line.task)) { tasks.set(line.task, []); all.push(tasks.get(line.task)); }
    tasks.get(line.task).push(line);
  }
  const place = new Map(lines.map((line, at) => [line, at]));
  return all.map(entry).sort((a, b) => place.get(b.head) - place.get(a.head));
}

/** "+3.2 s": how long after the start this step was written. */
export function after(one, step) {
  const tenths = Math.max(0, Math.round((new Date(step.time) - new Date(one.lines[0].time)) / 100));
  return tenths < 1000 ? `+${Math.floor(tenths / 10)}.${tenths % 10} s` : `+${Math.floor(tenths / 600)} min ${Math.floor(tenths / 10) % 60} s`;
}

/** Every word asked for is somewhere in it. */
export function has(one, asked) {
  const text = one.lines.map((line) => `${line.source} ${line.message}`).join('\n').toLowerCase();
  return asked.toLowerCase().split(/\s+/).every((word) => text.includes(word));
}
