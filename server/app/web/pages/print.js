// Prints a recipe, or a folder as a cookbook. The browser's own print window can also save it as a PDF.
import { attempt, say } from '../store.js';

/** `ask` gets the page for paper from the server: {title, html}. */
export async function printIt(ask) {
  const paper = await attempt(ask);
  if (!paper) return;
  document.querySelector('iframe.paper')?.remove();
  const frame = document.createElement('iframe');
  frame.className = 'paper';
  frame.title = 'For printing';
  frame.onload = async () => {
    const page = frame.contentDocument;
    await Promise.race([Promise.all([...page.images].map((image) => image.decode().catch(() => {})).concat(page.fonts?.ready)), new Promise((done) => setTimeout(done, 15000))]);
    const title = document.title;
    document.title = paper.title; // the name a PDF gets
    frame.contentWindow.focus();
    try { frame.contentWindow.print(); } catch { say("This browser can't print here."); }
    setTimeout(() => { document.title = title; }, 1000);
  };
  frame.srcdoc = paper.html;
  document.body.append(frame);
}
