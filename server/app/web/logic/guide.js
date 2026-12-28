// The guide (wiki/*.md in the repository) read into pieces to draw, and the search through it. The phone app reads the
// same files with the same rules (app/lib/util/guide.dart); both are tested with app/test/guide_sample.md.

/** The address of a heading in its page, the way GitHub makes it: "Google Drive, Dropbox" is "google-drive-dropbox". */
export const headingId = (text) => plain(text).toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu, '').trim().replace(/\s/g, '-');

const INLINE = /`([^`]+)`|\[((?:[^[\]])+)\]\(([^)\s]+)\)|\*\*(.+?)\*\*(?!\*)|\*([^*\s][^*]*)\*/;

/** A line's text as runs: {text, bold, italic, code, link}. */
export function runs(text, look = {}) {
  const out = [];
  let rest = text;
  while (rest) {
    const found = INLINE.exec(rest);
    if (!found) break;
    if (found.index) out.push({ text: rest.slice(0, found.index), ...look });
    if (found[1] != null) out.push({ text: found[1], ...look, code: true });
    else if (found[2] != null) out.push(...runs(found[2], { ...look, link: found[3] }));
    else if (found[4] != null) out.push(...runs(found[4], { ...look, bold: true }));
    else out.push(...runs(found[5], { ...look, italic: true }));
    rest = rest.slice(found.index + found[0].length);
  }
  if (rest) out.push({ text: rest, ...look });
  return out;
}

/** A line without its marks. */
export const plain = (text) => runs(text).map((run) => run.text).join('');

const cells = (line) => line.replace(/^\|/, '').replace(/\|$/, '').split(/(?<!\\)\|/).map((cell) => cell.trim().replaceAll('\\|', '|'));

/** A page as pieces: heading, paragraph, quote, list, code, table and pictures. */
export function blocks(text) {
  const out = [];
  let now = null; // the piece the next line may belong to
  let fence = null; // the spaces in front of the code that's being read
  const start = (piece) => { out.push(piece); now = piece; };
  for (const raw of text.split('\n')) {
    const line = raw.trimEnd();
    const words = line.trim();
    if (fence !== null) {
      if (words === '```') { fence = null; now = null; } else now.lines.push(line.startsWith(fence) ? line.slice(fence.length) : line);
      continue;
    }
    if (words.startsWith('```')) { fence = /^\s*/.exec(line)[0]; start({ kind: 'code', lines: [] }); continue; }
    if (!words || words === '<p>' || words === '</p>') { now = null; continue; }
    const heading = /^(#{1,6})\s+(.+)$/.exec(line);
    if (heading) { out.push({ kind: 'heading', level: heading[1].length, text: heading[2], id: headingId(heading[2]) }); now = null; continue; }
    if (words.startsWith('<img ')) {
      if (now?.kind !== 'pictures') start({ kind: 'pictures', pictures: [] });
      for (const [tag] of words.matchAll(/<img [^>]*>/g)) {
        const part = (name) => new RegExp(`${name}="([^"]*)"`).exec(tag)?.[1] ?? '';
        now.pictures.push({ src: part('src'), alt: part('alt'), width: part('width') });
      }
      continue;
    }
    if (words.startsWith('|')) {
      if (now?.kind !== 'table') start({ kind: 'table', head: cells(words), rows: [] });
      else if (!/^\|[\s:|-]+\|$/.test(words)) now.rows.push(cells(words));
      continue;
    }
    if (words.startsWith('>')) {
      const said = words.replace(/^>\s?/, '');
      if (now?.kind === 'quote') now.text += `\n${said}`; else start({ kind: 'quote', text: said });
      continue;
    }
    const item = /^(\s*)(?:[-*]|(\d+)\.)\s+(.*)$/.exec(line);
    if (item) {
      if (now?.kind !== 'list') start({ kind: 'list', items: [] });
      now.items.push({ number: item[2] ?? '', depth: item[1].length >= 2 && now.items.length ? 1 : 0, text: item[3] });
      continue;
    }
    if (now?.kind === 'list') now.items.at(-1).text += `\n${words}`;
    else if (now?.kind === 'paragraph') now.text += `\n${words}`;
    else start({ kind: 'paragraph', text: words });
  }
  return out.map(({ lines, ...piece }) => (lines ? { ...piece, text: lines.join('\n') } : piece));
}

/** The guide's pages in their order, from the numbered list on its first page: {page, title, about}. */
export const contents = (home) => blocks(home).filter((piece) => piece.kind === 'list').flatMap((list) => list.items).filter((item) => item.number)
  .map((item) => /^\[([^\]]+)\]\(([\w-]+)\):\s*(.*)$/s.exec(item.text)).filter(Boolean)
  .map(([, title, page, about]) => ({ page, title, about: plain(about).replace(/^./, (first) => first.toUpperCase()) }));

/** Where a link leads: {page, at} inside the guide, {url} outside it. */
export function leads(link, page) {
  if (/^[a-z][a-z+.-]*:/i.test(link)) return { url: link };
  const [to, at = ''] = link.split('#');
  return { page: to || page, at };
}

const said = (piece) => (piece.kind === 'list' ? piece.items.map((item) => plain(item.text)).join(' ')
  : piece.kind === 'table' ? piece.rows.map((row) => row.map(plain).join(' ')).join(' ')
    : piece.kind === 'pictures' ? '' : piece.kind === 'code' ? piece.text : plain(piece.text));

/** A page as the parts the search goes through, one for each heading. */
export function sections({ page, title, text }) {
  const out = [{ page, title, heading: '', at: '', text: '' }];
  for (const piece of blocks(text)) {
    if (piece.kind === 'heading') out.push({ page, title, heading: plain(piece.text), at: piece.id, text: '' });
    else out.at(-1).text = `${out.at(-1).text} ${said(piece)}`.replace(/\s+/g, ' ').trim();
  }
  return out.filter((part) => part.heading || part.text);
}

/** The words around the first one that was looked for. */
function around(text, words) {
  const low = text.toLowerCase();
  const places = words.map((word) => low.indexOf(word)).filter((at) => at >= 0);
  const first = places.length ? Math.min(...places) : 0;
  let from = Math.max(0, first - 40);
  if (from) from = text.indexOf(' ', from) + 1 || from;
  if (from > first) from = first;
  let to = Math.min(text.length, from + 130);
  if (to < text.length) to = Math.max(text.lastIndexOf(' ', to), first + 1);
  return `${from ? '…' : ''}${text.slice(from, to)}${to < text.length ? '…' : ''}`;
}

/** The parts that have every word: a page named after it first, then headings that are. */
export function search(parts, asked) {
  const words = asked.toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(Boolean).map((word) => (word.length > 3 ? word.replace(/s$/, '') : word));
  if (!words.length) return [];
  const has = (text) => words.every((word) => text.toLowerCase().includes(word));
  const rank = (part) => (has(part.title) && !part.heading ? 0 : has(part.heading) ? 1 : has(`${part.title} ${part.heading}`) ? 2 : 3);
  return parts.filter((part) => has(`${part.title} ${part.heading} ${part.text}`)).map((part, place) => ({ part, place, rank: rank(part) }))
    .sort((a, b) => a.rank - b.rank || a.place - b.place).slice(0, 30).map(({ part }) => ({ ...part, text: around(part.text, words) }));
}

const WIDE = { 'how-it-works.png': 1600 / 2450, 'in-the-browser.webp': 2000 / 1420, 'on-an-iphone.webp': 2000 / 1040 };
/** How wide a picture is for its height, known before it's there so nothing jumps. A phone's screen, or one of the drawings. */
export const shape = (src) => (src.includes('/framed/') ? 633 / 1200 : WIDE[src.split('/').at(-1)] ?? 1.6);
