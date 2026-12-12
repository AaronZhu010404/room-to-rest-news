const track = document.querySelector('#articles');
const archive = document.querySelector('#archive');
const status = document.querySelector('#status');
const dateFormat = new Intl.DateTimeFormat('en-SG', { dateStyle: 'medium', timeZone: 'UTC' });
const weekFormat = new Intl.DateTimeFormat('en-SG', { month: 'short', day: 'numeric', timeZone: 'UTC' });
const allowedHosts = new Set(['www.straitstimes.com', 'www.channelnewsasia.com']);
const fullDate = /^\d{4}-\d{2}-\d{2}$/;

function element(name, className, text) {
  const node = document.createElement(name);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

function coverFor(article) {
  const age = article.cover === 'age';
  const cover = element('span', age ? 'cover age' : 'cover access');
  cover.setAttribute('aria-hidden', 'true');
  cover.append(element('span', 'phone'), element('span', 'symbol', age ? '✓' : '⋯'));
  if (typeof article.imageUrl === 'string') {
    try {
      const source = new URL(article.imageUrl, location.href);
      if (source.protocol === 'https:' || (source.origin === location.origin && source.protocol === 'http:')) {
        const image = element('img', 'article-image');
        image.alt = '';
        image.loading = 'lazy';
        image.decoding = 'async';
        image.referrerPolicy = 'no-referrer';
        image.addEventListener('load', () => cover.classList.add('has-photo'), { once: true });
        image.addEventListener('error', () => image.remove(), { once: true });
        image.src = source.href;
        cover.append(image);
      }
    } catch {
      // Invalid image URLs leave the topic cover in place.
    }
  }
  return cover;
}

function card(article) {
  const item = element('li');
  const link = element('a', 'article-link');
  link.href = article.url;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';

  const cover = coverFor(article);
  const meta = element('span', 'meta', article.source);
  const date = new Date(article.date);
  const time = element('time', '', dateFormat.format(date));
  time.dateTime = article.date;
  meta.append(article.dateKind === 'indexed' ? ' · Indexed ' :
    article.dateKind === 'reported' ? ' · Page date ' : ' · ', time);

  link.append(cover, meta, element('span', 'headline', article.title));
  if (article.imageCredit && article.imageUrl) {
    const credit = element('span', 'image-credit', article.imageCredit);
    cover.querySelector('img')?.addEventListener('load', () => link.append(credit), { once: true });
  }
  item.append(link);
  return item;
}

function wireControls() {
  const previous = document.querySelector('#previous');
  const next = document.querySelector('#next');

  function updateButtons() {
    previous.disabled = track.scrollLeft < 1;
    next.disabled = track.scrollLeft + track.clientWidth >= track.scrollWidth - 2;
  }
  function turn(direction) {
    if (!track.firstElementChild) return;
    const distance = track.firstElementChild.getBoundingClientRect().width
      + parseFloat(getComputedStyle(track).columnGap);
    const behavior = matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
    track.scrollBy({ left: direction * distance, behavior });
  }

  previous.addEventListener('click', () => turn(-1));
  next.addEventListener('click', () => turn(1));
  track.addEventListener('scroll', updateButtons, { passive: true });
  new ResizeObserver(updateButtons).observe(track);
  return updateButtons;
}

const updateButtons = track ? wireControls() : null;

function highlightLatest(items) {
  const position = track.scrollLeft;
  track.replaceChildren(...items.slice(0, 8).map(card));
  track.scrollLeft = position;
  updateButtons();
}

function showArchive(items) {
  const byWeek = new Map();
  for (const article of items) {
    const monday = new Date(article.date);
    monday.setUTCDate(monday.getUTCDate() - (monday.getUTCDay() + 6) % 7);
    const key = monday.toISOString().slice(0, 10);
    if (!byWeek.has(key)) byWeek.set(key, []);
    byWeek.get(key).push(article);
  }

  const existingWeeks = [...archive.querySelectorAll('.week')];
  const expanded = new Set(existingWeeks.filter(week => week.open).map(week => week.dataset.week));
  const weeks = [...byWeek].map(([key, articles], index) => {
    const monday = new Date(key);
    const sunday = new Date(monday);
    sunday.setUTCDate(sunday.getUTCDate() + 6);
    const range = monday.getUTCFullYear() === sunday.getUTCFullYear()
      ? `${weekFormat.format(monday)} – ${dateFormat.format(sunday)}`
      : `${dateFormat.format(monday)} – ${dateFormat.format(sunday)}`;
    const details = element('details', 'week');
    details.dataset.week = key;
    details.open = existingWeeks.length ? expanded.has(key) : index === 0;
    const summary = element('summary', 'week-summary');
    summary.append(element('span', '', range), element('span', 'week-count',
      `${articles.length} ${articles.length === 1 ? 'story' : 'stories'}`));
    const list = element('ul', 'week-articles');
    list.append(...articles.map(card));
    details.append(summary, list);
    return details;
  });

  archive.replaceChildren(...weeks);
}

function isArticle(article) {
  if (!article || typeof article.title !== 'string' || typeof article.source !== 'string'
      || !fullDate.test(article.date) || Number.isNaN(new Date(article.date).getTime())) return false;
  try {
    const url = new URL(article.url);
    return url.protocol === 'https:' && allowedHosts.has(url.host);
  } catch {
    return false;
  }
}

let lastFeed;
let loading = false;

async function load() {
  if (loading) return;
  loading = true;
  try {
    const response = await fetch('./news.json', { cache: 'no-cache' });
    if (!response.ok) throw new Error('Feed could not be loaded');
    const feed = await response.text();
    const articles = JSON.parse(feed).filter(isArticle)
      .sort((first, second) => second.date.localeCompare(first.date));
    if (feed !== lastFeed) {
      if (track) highlightLatest(articles);
      if (archive) showArchive(articles);
      lastFeed = feed;
    }
    status.textContent = articles.length ? '' : 'No articles to show.';
    status.hidden = Boolean(articles.length);
  } catch {
    status.textContent = lastFeed ? 'Showing the last loaded news. Refresh will retry shortly.' : 'News could not load. Please try again later.';
    status.hidden = false;
  } finally {
    loading = false;
  }
}
void load();
setInterval(() => { if (!document.hidden) void load(); }, 5 * 60 * 1000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) void load(); });
