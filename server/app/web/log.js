// What this browser did and what went wrong, for Settings → Logs. Kept in this browser only, the last 600 lines.
import { shared, remember } from './shared.js';

const KEEP = 600;
const SECRETS = /(AIza[0-9A-Za-z_-]{20,}|sk-[A-Za-z0-9_-]{16,}|Bearer\s+[A-Za-z0-9._-]{16,}|([?&](?:t|s|token|code|state)=)[^&\s]+|\/(?:s|join|invite|shared|invites|import|export|restore|backup)\/[\w-]{8,}|\/\/[^/@\s:]+:[^/@\s]+@)/g;
export const hide = (text) => String(text).replace(SECRETS, (all, _, start) => (start ? `${start}[hidden]` : '[hidden]'));

export const lines = shared(remember.get('log', []));
export const facts = shared({});
let saving;

function add(level, source, message, details = '') {
  const time = new Date().toISOString();
  const text = hide(details ? `${message}\n${details}` : message);
  lines.set((was) => {
    // the same thing again within ten minutes is one line with a count
    const at = was.findLastIndex((line, i) => i >= was.length - 20 && line.message === text && line.level === level && Date.now() - new Date(line.time) < 600e3);
    if (at >= 0 && level !== 'info') {
      const line = was[at];
      return [...was.slice(0, at), ...was.slice(at + 1), { ...line, time, first: line.first ?? line.time, count: (line.count ?? 1) + 1 }];
    }
    return [...was, { id: `${time}${Math.random()}`, time, level, source, message: text }].slice(-KEEP);
  });
  clearTimeout(saving);
  saving = setTimeout(save, 500);
}
const save = () => remember.set('log', lines.get());
addEventListener('pagehide', save);

export const log = {
  info: (message, { source = 'page', details } = {}) => add('info', source, message, details),
  warning: (message, { source = 'page', details } = {}) => add('warning', source, message, details),
  error: (message, { source = 'page', details } = {}) => add('error', source, message, details),
  fact(name, value) { if (value) facts.set((was) => ({ ...was, [name]: hide(value) })); },
  clear() { lines.set([]); save(); },
};

const where = (stack) => String(stack ?? '').split('\n').slice(0, 5).join('\n').replaceAll(location.origin, '');
addEventListener('error', (event) => { if (event.message) log.error(event.message, { source: 'crash', details: where(event.error?.stack) || `${event.filename}:${event.lineno}`.replace(location.origin, '') }); });
addEventListener('unhandledrejection', (event) => log.error(String(event.reason?.message ?? event.reason), { source: 'crash', details: where(event.reason?.stack) }));

const agent = navigator.userAgent;
const version = (pattern) => pattern.exec(agent)?.[1] ?? '';
export const browser = /Edg\//.test(agent) ? 'Edge' : /OPR\//.test(agent) ? 'Opera' : /Firefox\/|FxiOS/.test(agent) ? 'Firefox' : /Chrome\/|CriOS/.test(agent) ? 'Chrome' : /Safari\//.test(agent) ? 'Safari' : 'Browser';
const touchMac = /Macintosh/.test(agent) && navigator.maxTouchPoints > 1; // an iPad says it's a Mac
export const system = /iPhone/.test(agent) ? 'iPhone' : /iPad/.test(agent) || touchMac ? 'iPad' : /Android/.test(agent) ? 'Android' : /Mac/.test(agent) ? 'Mac' : /Windows/.test(agent) ? 'Windows' : /Linux/.test(agent) ? 'Linux' : 'web';
export const apple = system === 'iPhone' || system === 'iPad';
export const installed = matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
export const secure = window.isSecureContext && location.protocol === 'https:' || ['localhost', '127.0.0.1'].includes(location.hostname);
const number = version(/(?:Edg|OPR|Firefox|FxiOS|CriOS|Chrome|Version)\/([\d]+(?:\.\d+)?)/);
const os = version(/OS (\d+(?:_\d+)*) like Mac/).replaceAll('_', '.') || version(/Android (\d+(?:\.\d+)*)/);
log.fact('Page', `Dishstash ${new URL('.', import.meta.url).pathname.split('/')[2] ?? ''}`);
log.fact('Browser', `${browser} ${number}${installed ? ', on the home screen or installed' : ''}`);
log.fact('Device', `${system}${os ? ` ${os}` : ''}, screen ${screen.width}×${screen.height}`);
log.fact('Address', `${location.origin}${secure ? '' : ' (no https: no notifications, voice or use without internet)'}`);
