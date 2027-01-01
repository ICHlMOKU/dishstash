// The numbers of the AI usage page. The app has the same in app/lib/util/usage.dart.
const at = (day) => new Date(`${day}T12:00:00`);
const tick = (day) => at(day).toLocaleDateString('en-AU', { day: 'numeric', month: 'short' });
const name = (day) => at(day).toLocaleDateString('en-AU', { weekday: 'long', day: 'numeric', month: 'long' });

/** One bar a day; a longer time gets one a week, the last of them ending today. */
export function bars(days) {
  if (days.length <= 31) return days.map((d, i) => ({ ...d, tick: tick(d.day), name: i === days.length - 1 ? 'today' : `on ${name(d.day)}` }));
  const weeks = [];
  for (let end = days.length; end > 0; end -= 7) {
    const week = days.slice(Math.max(0, end - 7), end);
    weeks.unshift({ day: week[0].day, uses: week.reduce((n, d) => n + d.uses, 0), tick: tick(week[0].day),
      name: week.length === 1 ? `on ${tick(week[0].day)}` : `from ${tick(week[0].day)} to ${tick(week[week.length - 1].day)}` });
  }
  return weeks;
}

/** "12 more than the 30 days before." */
export function changed({ total, before }, days) {
  if (before == null) return 'Nothing to compare it with yet.';
  const more = total - before;
  return more === 0 ? `As many as the ${days} days before.` : `${Math.abs(more).toLocaleString('en')} ${more > 0 ? 'more' : 'fewer'} than the ${days} days before.`;
}

/** 1234567 is "1.2M". */
export function short(n) {
  if (n < 1000) return String(n);
  const [by, unit] = n < 999500 ? [1000, 'k'] : [1e6, 'M'];
  const value = n / by;
  return `${value < 10 ? value.toFixed(1).replace(/\.0$/, '') : Math.round(value)}${unit}`;
}
