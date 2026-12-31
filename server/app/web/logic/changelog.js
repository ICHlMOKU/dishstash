// The changelog, read into versions. The phone app reads it the same way (app/lib/util/changelog.dart).

/** Every version, newest first: {version, date, lead, parts: [{title, points}]}. */
export function versions(text) {
  const out = [];
  for (const raw of text.split('\n')) {
    const head = /^## \[([^\]]+)\](?: - (.+))?/.exec(raw);
    if (head) out.push({ version: head[1], date: head[2] ?? '', parts: [] });
    else if (!out.length) continue;
    else if (raw.startsWith('### ')) out.at(-1).parts.push({ title: raw.slice(4), points: [] });
    else if (/^\s*- /.test(raw)) {
      if (!out.at(-1).parts.length) out.at(-1).parts.push({ title: '', points: [] });
      out.at(-1).parts.at(-1).points.push(raw.replace(/^\s*- /, ''));
    } else if (raw.trim()) {
      const points = out.at(-1).parts.at(-1)?.points;
      if (points?.length) points[points.length - 1] += ` ${raw.trim()}`;
      else if (!out.at(-1).parts.length) out.at(-1).lead = `${out.at(-1).lead ?? ''} ${raw.trim()}`;
    }
  }
  return out;
}

const MOST = 5; // someone who was away for a year doesn't get a year of it at once
/** What changed for someone who last saw version [seen], up to [now]: the versions after it. Someone who used Dishstash before it
 * kept this ([seen] is null) sees the newest one. */
export function since(all, seen, now) {
  const at = all.findIndex((one) => one.version === now);
  if (at < 0) return [];
  const last = all.findIndex((one) => one.version === seen);
  if (last >= 0 && last <= at) return []; // the same, or gone back to an older one
  return all.slice(at, last < 0 ? at + 1 : Math.min(last, at + MOST));
}
