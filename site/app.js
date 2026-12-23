{
const { view, cat, root } = document.body.dataset, main = document.getElementById('main'), PAGE = 20;
// Feed text is untrusted: everything goes in through textContent, never as HTML.
const el = (tag, cls, ...kids) => { const n = document.createElement(tag); if (cls) n.className = cls; n.append(...kids.filter(k => k != null)); return n; };
const link = (url, ...kids) => { const a = el('a', '', ...kids); if (/^https?:\/\//i.test(url)) a.href = url; a.target = '_blank'; a.rel = 'noopener'; return a; };
const door = (path, cls, ...kids) => { const a = el('a', cls, ...kids); a.href = root + path; return a; };
let data, cuts = null, brief = null, last = 0;

const ago = t => { const m = Math.max(1, Math.round((Date.now() / 1000 - t) / 60)); return m < 60 ? m + ' min ago' : m < 1440 ? Math.round(m / 60) + ' h ago' : Math.round(m / 1440) + ' d ago'; };
const localDay = s => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d); };
const dayName = d => {
  const now = new Date(), start = x => new Date(x.getFullYear(), x.getMonth(), x.getDate());
  const diff = Math.round((start(now) - start(d)) / 864e5);
  return diff <= 0 ? 'Today' : diff === 1 ? 'Yesterday' : d.toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' });
};
const nice = n => n.toLocaleString('en-IN');
const company = s => (data.companies || []).includes(s.source);
const rooms = s => [s, ...s.also].filter(a => !company(a)).length;
// Layoffs unrelated to AI appear only on the Layoffs page.
const only = s => s.cats[0] === 'layoffs';
const within = c => data.stories.filter(s => c === 'all' ? !only(s) : s.cats.includes(c));
const tag = c => el('span', 'tag', data.categories[c] || c);
const others = s => el('ul', '', ...s.also.map(a => el('li', '', link(a.url, a.title), ' ', el('b', '', a.source + (company(a) ? ' (company post)' : '')))));

function row(s, { say = true, tags = true, more = true } = {}) {
  const shown = tags ? s.cats.filter(c => c !== cat) : [];
  return el('article', 'row', el('h3', '', link(s.url, s.title)), say && s.snippet ? el('p', 'say', s.snippet) : null,
    el('div', 'meta', ...shown.slice(0, 1).map(tag), company(s) ? el('span', 'tag co', 'Company post') : null, `${s.source}, ${ago(s.time)}`),
    more && s.also.length ? el('details', '', el('summary', '', `${s.also.length} more ${s.also.length === 1 ? 'report' : 'reports'}`), others(s)) : null);
}

function list(stories, days = true, options) {
  const box = el('div'), out = el('div'), button = el('button', 'go', 'Show more'), wrap = el('p', 'center', button);
  let shown = PAGE;
  const draw = () => {
    const kids = []; let day = '';
    for (const s of stories.slice(0, shown)) {
      const d = days && dayName(new Date(s.time * 1000));
      if (d && d !== day) kids.push(el('h2', 'day', day = d));
      kids.push(row(s, options));
    }
    out.replaceChildren(...kids);
    wrap.hidden = stories.length <= shown;
  };
  button.addEventListener('click', () => { shown += PAGE; draw(); });
  draw(); box.append(out, wrap);
  return box;
}

// A section: its name on a dark bar that opens the full page, then its newest headlines.
const box = (path, name, total, stories, top) => el('section', 'box', door(path, 'name', el('h2', '', name), el('span', '', total > stories.length ? `See all ${total}` : 'Open')), top, ...stories.map(s => row(s, { say: false, more: false, tags: false })));
const reader = () => { try { const id = localStorage.getItem('reader'); return (data.readers || {})[id]?.label ? id : null; } catch { return null; } };

function badge(n) {
  const NS = 'http://www.w3.org/2000/svg', mk = (t, at, ...kids) => { const e = document.createElementNS(NS, t); for (const k in at) e.setAttribute(k, at[k]); e.append(...kids); return e; };
  let pts = '';
  for (let i = 0; i < 48; i++) { const r = i % 2 ? 90 : 99, a = i * Math.PI / 24; pts += `${(100 + r * Math.cos(a)).toFixed(1)},${(100 + r * Math.sin(a)).toFixed(1)} `; }
  return mk('svg', { class: 'badge', viewBox: '0 0 200 200', 'aria-hidden': 'true' },
    mk('g', { class: 'ring' }, mk('polygon', { points: pts, fill: '#e8352b' }), mk('path', { id: 'arc', d: 'M100 100m-66 0a66 66 0 1 1 132 0a66 66 0 1 1 -132 0', fill: 'none' }),
      mk('text', { 'font-size': 19, 'font-weight': 700 }, mk('textPath', { href: '#arc', textLength: 408 }, 'Story of the day \u2022 Story of the day \u2022 '))),
    mk('text', { x: 100, y: 114, 'text-anchor': 'middle', 'font-size': 62, 'font-weight': 900 }, String(n)),
    mk('text', { x: 100, y: 134, 'text-anchor': 'middle', 'font-size': 16, 'font-weight': 600 }, 'news sites'));
}

function hero(p, full) {
  const day = localDay(p.day).toLocaleDateString('en-IN', { day: 'numeric', month: 'long' });
  return el('section', 'hero', el('div', 'grid', el('div', '', el('div', 'first', el('span', 'tag', (full ? '' : 'Story of the day, ') + day)),
    el(full ? 'h2' : 'h1', '', link(p.url, p.title)), full && p.snippet ? el('p', '', p.snippet) : null, el('p', 'meta', `${p.source}, ${ago(p.time)}`),
    full ? null : door('story-of-the-day/', 'go', `See all ${1 + p.also.length} reports`)), badge(p.newsrooms)));
}

const topicsOf = () => Object.entries(data.categories).filter(([c]) => c !== 'layoffs' && c !== 'india' && within(c).length);

const VIEWS = {
  today() {
    if (!brief) return [el('p', 'empty', 'Nothing here yet. Check back later.')];
    const total = brief.cards.length, deck = el('div', 'deck'), bars = el('div', 'steps', ...brief.cards.map(() => el('i')));
    const day = localDay(brief.day).toLocaleDateString('en-IN', { day: 'numeric', month: 'long' });
    bars.setAttribute('aria-hidden', 'true'); deck.tabIndex = 0; deck.setAttribute('aria-label', 'Swipe or use the arrow keys');
    const go = i => deck.children[i]?.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' });
    const cards = brief.cards.map((c, i) => {
      const next = el('button', 'next', i + 1 < total ? 'Next' : 'Finish'); next.type = 'button'; next.addEventListener('click', () => go(i + 1));
      const read = link(c.url, 'Read at ' + c.source); read.className = 'read';
      return el('article', 'card', el('div', 'body', el('p', 'kick', `${c.topic}, ${day}`), el('h2', '', c.title), el('p', 'text', c.text), el('p', 'so', el('b', '', 'Why it matters'), c.why)), el('div', 'foot', read, next));
    });
    const end = el('article', 'card end', el('div', 'body', el('h2', '', "That's it. You're up to date."), el('p', 'text', 'These summaries are written by AI from the linked reports. Open the original before you rely on one.')),
      el('div', 'foot', door('for-you/', 'read', 'See news for you'), door('latest/', 'read', 'See all the latest')));
    deck.append(...cards, end);
    let at = -1;
    const mark = () => { const i = Math.round(deck.scrollTop / deck.clientHeight); if (i !== at) { at = i; [...bars.children].forEach((b, n) => b.classList.toggle('on', n <= i)); } };
    deck.addEventListener('scroll', mark, { passive: true });
    addEventListener('keydown', e => { const d = { ArrowDown: 1, ArrowRight: 1, PageDown: 1, ArrowUp: -1, ArrowLeft: -1, PageUp: -1 }[e.key]; if (d) { e.preventDefault(); go(Math.min(total, Math.max(0, at + d))); } });
    setTimeout(mark);
    return [bars, deck];
  },
  home() {
    const today = (data.daily || [])[0], used = new Set(today ? [today.url, ...today.also.map(a => a.url)] : []), picks = [], count = {}, newest = data.stories[0]?.time || 0;
    const pool = within('all').filter(s => !company(s) && s.source !== 'arXiv' && s.cats[0] !== 'other' && !used.has(s.url) && newest - s.time < 36 * 3600);
    for (const s of pool.sort((a, b) => rooms(b) - rooms(a) || b.time - a.time)) if (picks.length < 5 && (count[s.cats[0]] || 0) < 2) { picks.push(s); count[s.cats[0]] = (count[s.cats[0]] || 0) + 1; }
    for (const s of picks) used.add(s.url);
    const newestOf = (c, n) => within(c).filter(s => !used.has(s.url) && !company(s)).slice(0, n), id = reader();
    // The daily five disappear from the front page once they are more than a day old.
    const fresh = brief && Date.now() - localDay(brief.day) < 2 * 864e5;
    return [today ? hero(today) : null, el('div', 'own', el('p', '', id ? `You said: ${data.readers[id].label}` : 'What do you do?'), door('for-you/', '', id ? 'See my picks' : 'Make it mine')), fresh ? door('today/', 'five', el('b', '', 'Today in 5'), el('span', '', 'Five stories in plain English. Swipe through in two minutes.')) : null, el('div', 'boxes', el('section', 'box', door('latest/', 'name', el('h2', '', 'Top stories'), el('span', '', `See all ${within('all').length}`)), ...picks.map(s => row(s, { say: false, more: false }))),
        el('div', 'boxes', box('india/', 'India', within('india').length, newestOf('india', 3)),
          box('layoffs/', 'Layoffs', within('layoffs').length, newestOf('layoffs', 1), cuts ? el('p', 'count', el('b', '', nice(cuts.main.value)), cuts.main.label) : null)),
        el('section', 'box wide', door('topics/', 'name', el('h2', '', 'Topics'), el('span', '', 'Open')), el('div', 'links', ...topicsOf().map(([c, name]) => door(`topics/${c}/`, '', name)))))];
  },
  list() {
    const all = within(cat), names = [...new Set(all.flatMap(s => [s.source, ...s.also.map(a => a.source)]))].sort();
    if (!all.length) return [el('p', 'empty', 'No stories here right now. Check back later.')];
    if (cat !== 'all') return [list(all)];
    const pick = el('select'), out = el('div');
    pick.setAttribute('aria-label', 'Source'); pick.append(new Option('All sources', ''), ...names.map(n => new Option(n, n)));
    const draw = () => out.replaceChildren(list(all.filter(s => !pick.value || s.source === pick.value || s.also.some(a => a.source === pick.value))));
    pick.addEventListener('change', draw); draw();
    return [el('div', 'filters solo', pick), out];
  },
  search() {
    const box = el('input'), out = el('div');
    box.type = 'search'; box.placeholder = 'Try ChatGPT, Google or Nvidia'; box.setAttribute('aria-label', 'Search'); box.id = 'q';
    const draw = () => {
      const words = box.value.toLowerCase().split(/\s+/).filter(Boolean);
      if (!words.length) return out.replaceChildren();
      const found = data.stories.filter(s => { const hay = [s, ...s.also].map(a => a.title + ' ' + a.snippet + ' ' + a.source).join(' ').toLowerCase(); return words.every(w => hay.includes(w)); });
      out.replaceChildren(found.length ? el('p', 'fine', found.length === 1 ? '1 story' : `${found.length} stories`) : el('p', 'empty', 'No stories match. Try a shorter or different word.'), found.length ? list(found, false) : '');
    };
    box.addEventListener('input', draw);
    setTimeout(() => box.focus());
    return [el('div', 'filters', box), out];
  },
  topics() {
    return [el('div', 'boxes', ...topicsOf().map(([c, name]) => box(`topics/${c}/`, name, within(c).length, within(c).slice(0, 2))), box('layoffs/', 'Layoffs', within('layoffs').length, within('layoffs').slice(0, 2)))];
  },
  foryou() {
    const all = data.readers || {}, ids = Object.keys(all).filter(id => all[id].picks.length), area = el('div');
    if (!ids.length) return [el('p', 'empty', 'No picks right now. Check back later.')];
    let who = null;
    try { who = localStorage.getItem('reader'); } catch {}
    const choose = id => { try { localStorage.setItem('reader', id); } catch {} show(id); };
    const show = id => {
      const make = (i, on) => { const b = el('button', '', all[i].label); b.type = 'button'; if (on != null) b.setAttribute('aria-pressed', String(on)); b.addEventListener('click', () => choose(i)); return b; };
      if (!ids.includes(id)) return area.replaceChildren(el('h2', 'sec', 'Which one are you?'), el('div', 'ask', ...ids.map(i => make(i))));
      area.replaceChildren(el('div', 'who', ...ids.map(i => make(i, i === id))), el('ol', '', ...all[id].picks.map(p => el('li', 'pick',
        el('div', '', el('p', 'meta', `${p.topic}. ${p.source}, ${ago(p.time)}`), el('h3', '', link(p.url, p.title)), el('p', 'why', p.why)), el('p', 'do', el('b', '', 'Do this'), p.do)))),
        el('p', 'fine', 'Stories are picked automatically. Tips are general advice for the topic, not from the publisher.'));
    };
    show(who);
    return [area];
  },
  layoffs() {
    const out = [];
    if (cuts) {
      const when = x => localDay(x.as_of).toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' });
      const from = x => el('p', 'small', x.detail + ' As of ' + when(x) + '. Source: ', link(x.url, x.source), '.');
      const num = el('p', 'num', nice(cuts.main.value));
      out.push(num, el('p', 'under', cuts.main.label), from(cuts.main), el('ul', 'nums', ...cuts.more.map(x => el('li', '', el('b', '', (x.prefix || '') + nice(x.value)), el('span', '', x.label), from(x)))),
        el('p', 'fine', 'These trackers count different things, so the numbers cannot be added together.'));
      if (!last && !matchMedia('(prefers-reduced-motion:reduce)').matches) {
        const t0 = performance.now(), end = cuts.main.value, step = t => { const k = Math.min(1, Math.max(0, (t - t0) / 1400)); num.textContent = nice(Math.round(end * (1 - (1 - k) ** 4))); if (k < 1) requestAnimationFrame(step); };
        requestAnimationFrame(step);
      }
    }
    return [...out, el('h2', 'sec', 'Latest layoff news'), list(within('layoffs'), false, { tags: false })];
  },
  story() {
    const [now, ...old] = data.daily || [];
    if (!now) return [el('p', 'empty', 'No story of the day yet. Check back later.')];
    const line = (p, note) => el('article', 'row', el('h3', '', link(p.url, p.title)), el('p', 'meta', note));
    return [hero(now, true), now.also.length ? el('h2', 'sec', 'How others are telling it') : null, el('div', '', ...now.also.map(a => line(a, a.source + (company(a) ? ' (company post)' : '')))),
      old.length ? el('h2', 'sec', 'Earlier picks') : null, el('div', '', ...old.map(p => line(p, `${dayName(localDay(p.day))}, ${p.newsrooms} news sites`)))];
  },
};

// Addresses from the old one-page site still work.
const moved = { '#foryou': 'for-you/', '#india': 'india/', '#layoffs': 'layoffs/', '#all': 'latest/' }[location.hash] || (/^#(models|research|business|policy|tools|chips|robotics|other)$/.test(location.hash) ? `topics/${location.hash.slice(1)}/` : '');
if (view === 'home' && moved) location.replace(root + moved);

// Counts taps that open a story, by page. Does nothing when the visit counter is off or blocked.
document.addEventListener('click', e => {
  const a = e.target.closest('main a[target="_blank"]');
  if (a) try { window.goatcounter?.count({ path: 'story-opened-from-' + (cat && cat !== 'all' ? cat : view), title: 'Story opened', event: true }); } catch {}
});

const get = async name => { const res = await fetch(root + 'data/' + name, { cache: 'no-cache' }); if (!res.ok) throw new Error(res.status); return res.json(); };
async function load() {
  let fresh;
  try { fresh = await get('news.json'); }
  catch { if (!last) main.replaceChildren(el('p', 'empty', 'The news could not be loaded. Check your connection and reload.')); return; }
  const late = document.getElementById('late');
  late.hidden = Date.now() / 1000 - fresh.updated < 4 * 3600;
  late.textContent = `Updates are running late. The newest stories here were collected ${ago(fresh.updated)}.`;
  document.getElementById('updated').textContent = `${fresh.stories.length} stories from ${fresh.sources.filter(s => s.ok).length} sources, updated ${ago(fresh.updated)}.`;
  // Never redraw under someone who is searching or has scrolled down.
  if (fresh.updated === last || last && (view === 'search' || view === 'today' || scrollY > 200)) return;
  data = fresh;
  if (!cuts) try { cuts = await get('layoffs.json'); } catch {}
  if (view === 'home' || view === 'today') try { brief = await get('today.json'); } catch {}
  main.replaceChildren(...VIEWS[view]().filter(Boolean));
  last = fresh.updated;
}
load();
setInterval(() => { if (!document.hidden) load(); }, 15 * 60e3);
}
