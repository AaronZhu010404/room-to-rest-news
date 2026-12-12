const track = document.querySelector('#articles');
const previous = document.querySelector('#previous');
const next = document.querySelector('#next');
const status = document.querySelector('#status');
const allowedHosts = new Set(['www.straitstimes.com', 'www.channelnewsasia.com']);
const dateFormat = new Intl.DateTimeFormat('en-SG', { dateStyle: 'medium', timeZone: 'UTC' });

function element(name, className, text) {
  const node = document.createElement(name);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

function card(article) {
  const url = new URL(article.url);
  if (url.protocol !== 'https:' || !allowedHosts.has(url.host)) return null;
  const item = element('li');
  const link = element('a');
  link.href = url.href;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';

  const age = article.cover === 'age';
  const cover = element('span', age ? 'cover age' : 'cover access');
  cover.setAttribute('aria-hidden', 'true');
  cover.append(element('span', 'phone'), element('span', 'symbol', age ? '✓' : '⋯'));
  const meta = element('span', 'meta', article.source);
  const date = new Date(article.date);
  if (!Number.isNaN(date.getTime())) {
    const time = element('time', '', dateFormat.format(date));
    time.dateTime = article.date;
    meta.append(article.dateKind === 'published' ? ' · ' : ' · Page date ', time);
  }
  link.append(cover, meta, element('span', 'headline', article.title));
  item.append(link);
  return item;
}

function updateButtons() {
  previous.disabled = track.scrollLeft < 1;
  next.disabled = track.scrollLeft + track.clientWidth >= track.scrollWidth - 2;
}

function turn(direction) {
  const first = track.firstElementChild;
  if (!first) return;
  const distance = first.getBoundingClientRect().width + parseFloat(getComputedStyle(track).columnGap);
  const behavior = matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
  track.scrollBy({ left: direction * distance, behavior });
}

previous.addEventListener('click', () => turn(-1));
next.addEventListener('click', () => turn(1));
track.addEventListener('scroll', updateButtons, { passive: true });
new ResizeObserver(updateButtons).observe(track);

async function load() {
  try {
    const response = await fetch('./news.json', { cache: 'no-cache' });
    if (!response.ok) throw new Error('Feed could not be loaded');
    const articles = await response.json();
    const cards = articles.slice(0, 8).map(card).filter(Boolean);
    track.replaceChildren(...cards);
    status.textContent = cards.length ? '' : 'No articles to show.';
    status.hidden = Boolean(cards.length);
    updateButtons();
  } catch {
    status.textContent = 'News could not load. Please try again later.';
  }
}
void load();
