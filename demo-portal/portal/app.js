// Acme Procurement: state, router, views, floor plan, error switch.

// --------------------------------------------------------------- storage

const store = {
  get(key) {
    try {
      const value = JSON.parse(sessionStorage.getItem(key));
      return value === null ? undefined : value;
    } catch (e) {
      return undefined;
    }
  },
  set(key, value) { sessionStorage.setItem(key, JSON.stringify(value)); },
  del(key) { sessionStorage.removeItem(key); },
};

const itemOf = (id) => CATALOG.find((item) => item.id === id);
const pointOf = (id) => POINTS.find((point) => point.id === id);
const validQty = (qty) => Number.isInteger(qty) && qty >= 1 && qty <= 99;
const validLines = (lines) => Array.isArray(lines)
  && lines.every((line) => line && itemOf(line.id) && validQty(line.qty));

function session() {
  const s = store.get('acme.session');
  if (s && typeof s.user === 'string' && typeof s.name === 'string') return s;
  store.del('acme.session');
  return undefined;
}
function basket() {
  const lines = store.get('acme.basket');
  return validLines(lines) ? lines : [];
}
function requisition() {
  const r = store.get('acme.requisition');
  return r && typeof r.reference === 'string' && validLines(r.lines) && typeof r.total === 'number'
    && typeof r.costCentre === 'string' && pointOf(r.point) && typeof r.submittedAt === 'number' ? r : undefined;
}
const totalOf = (lines) => lines.reduce((sum, line) => sum + lineTotal(line), 0);
const lineTotal = (line) => Math.round(itemOf(line.id).price * 100) * line.qty / 100;

// -------------------------------------------------------------- language

const lang = () => (store.get('acme.lang') === 'en' ? 'en' : 'de');
const locale = () => (lang() === 'en' ? 'en-IE' : 'de-DE');
const t = (key) => I18N[lang()][key];
const money = (n) => new Intl.NumberFormat(locale(), { style: 'currency', currency: 'EUR' }).format(n);
const day = (ms) => new Intl.DateTimeFormat(locale(), { dateStyle: 'long' }).format(ms);

const $ = (id) => document.getElementById(id);
const byTestId = (id) => document.querySelector(`[data-testid="${id}"]`);

// Every language-dependent element names its content in data attributes, so a
// language switch changes texts in place and never rebuilds a form or the plan.
function translate(root) {
  const each = (attr, fn) => {
    root.querySelectorAll(`[${attr}]`).forEach((el) => fn(el));
  };
  each('data-t', (el) => {
    const item = el.dataset.item ? ` ${itemOf(el.dataset.item).name[lang()]}` : '';
    el.textContent = t(el.dataset.t).replace('{n}', el.dataset.n) + item;
  });
  each('data-t-label', (el) => {
    const item = el.dataset.labelItem ? `: ${itemOf(el.dataset.labelItem).name[lang()]}` : '';
    el.setAttribute('aria-label', t(el.dataset.tLabel) + item);
  });
  each('data-name', (el) => { el.textContent = itemOf(el.dataset.name).name[lang()]; });
  each('data-desc', (el) => { el.textContent = itemOf(el.dataset.desc).desc[lang()]; });
  each('data-point', (el) => { el.textContent = pointOf(el.dataset.point).name[lang()]; });
  each('data-money', (el) => { el.textContent = money(Number(el.dataset.money)); });
  each('data-day', (el) => { el.textContent = day(Number(el.dataset.day)); });
}

function setLanguage(code) {
  store.set('acme.lang', code);
  applyLanguage();
}

function applyLanguage() {
  document.documentElement.lang = lang();
  document.querySelectorAll('[data-lang]').forEach((button) => {
    button.setAttribute('aria-pressed', String(button.dataset.lang === lang()));
  });
  filterCatalog();
  translate(document);
}

function message(el, key, item) {
  el.dataset.t = key;
  if (item) el.dataset.item = item; else delete el.dataset.item;
  el.hidden = false;
  translate(el.parentNode);
}

// ------------------------------------------------------------- DOM helper

// h('td', {class: 'num', 'data-money': 5}, child, …); text only via textContent
function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  Object.entries(attrs || {}).forEach(([name, value]) => el.setAttribute(name, value));
  el.append(...children);
  return el;
}
function show(el, attr, value) {
  el.setAttribute(attr, value);
  translate(el.parentNode);
}

// ------------------------------------------------------------ error probe

// An error file exists when it loads as a script: works by file:// and HTTP.
function probe(name) {
  return new Promise((resolve) => {
    const script = document.createElement('script');
    const done = (found) => { script.remove(); resolve(found); };
    script.onload = () => done(true);
    script.onerror = () => done(false);
    script.src = `${name}?t=${Date.now()}`;
    document.head.append(script);
  });
}

// Hosted copy (GitHub Pages): an error is on while an open issue has its name
// as title or as a line of its description. Anywhere else: NAME.error.
const ISSUES = 'https://api.github.com/repos/lausser/check_cep/issues?state=open&per_page=100';

async function errorOn(name) {
  if (location.hostname !== 'lausser.github.io') return probe(`${name}.error`);
  try {
    const answer = await fetch(ISSUES, { cache: 'no-store', signal: AbortSignal.timeout(3000) });
    if (!answer.ok) return false;
    const issues = await answer.json();
    if (!Array.isArray(issues)) return false;
    const names = (issue) => [issue.title, ...(typeof issue.body === 'string' ? issue.body.split(/\r?\n/) : [])];
    return issues.some((issue) => issue && !issue.pull_request
      && names(issue).some((line) => typeof line === 'string' && line.trim() === name));
  } catch {
    return false;
  }
}

// 1 in N openings of the order form; undefined address part = never
function rareErrorHit() {
  const value = new URLSearchParams(location.search).get('rare404');
  if (value === null) return false;
  if (value !== '' && !/^[1-9]\d*$/.test(value)) return false;
  return Math.random() < 1 / (value === '' ? 100 : Number(value));
}

// ----------------------------------------------------------------- router

const VIEWS = ['login', 'catalog', 'basket', 'order', 'confirmation'];
let visit = 0; // changes with every navigation; late results of an older visit are dropped
let statusTimer;

function showView(name) {
  document.querySelectorAll('main > section').forEach((section) => {
    section.hidden = section.id !== `view-${name}`;
  });
  const user = session();
  $('nav').hidden = !user;
  $('user-box').hidden = !user;
  $('user-name').textContent = user ? user.name : '';
  $('back-link').setAttribute('href', user ? '#/catalog' : '#/login');
  document.querySelectorAll('#nav a').forEach((a) => {
    a.classList.toggle('active', a.getAttribute('href') === `#/${name}`);
  });
  updateCount();
}

const goTo = (route) => location.replace(`#/${route}`); // keeps the query string

async function route() {
  const mine = ++visit;
  clearTimeout(statusTimer);
  const name = /^#?\/?$/.test(location.hash) ? 'login' : location.hash.replace(/^#\//, '');
  if (!VIEWS.includes(name)) return showView('not-found');
  if (!session()) {
    if (name !== 'login') return goTo('login');
    return openLogin();
  }
  if (name === 'login') return goTo('catalog');
  if (name === 'catalog') return openCatalog();
  if (name === 'basket') return openBasket();
  if (name === 'confirmation') return requisition() ? openConfirmation() : goTo('catalog');

  showView('none'); // nothing is visible until the error is ruled out
  const broken = await errorOn('checkout_page_404');
  if (mine !== visit) return undefined;
  if (broken || rareErrorHit()) return showView('not-found');
  return openOrder();
}

// ------------------------------------------------------ login and sign-out

const ACCOUNT = { user: 'mmuster', name: 'Max Mustermann', password: 'demo' };
let signingIn = false;

function openLogin() {
  $('login-form').reset();
  $('login-message').hidden = true;
  $('locked-message').hidden = true;
  showView('login');
}

$('login-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  if (signingIn) return;
  signingIn = true;
  const mine = visit;
  const valid = $('user').value === ACCOUNT.user && $('password').value === ACCOUNT.password;
  const locked = await errorOn('account_locked');
  signingIn = false;
  if (mine !== visit) return;
  $('login-message').hidden = true;
  $('locked-message').hidden = true;
  if (!valid) {
    message($('login-message'), 'loginFailed');
  } else if (locked) {
    $('locked-message').hidden = false;
  } else {
    store.set('acme.session', { user: ACCOUNT.user, name: ACCOUNT.name });
    location.hash = '#/catalog';
  }
});

$('sign-out').addEventListener('click', () => {
  visit++;
  ['acme.session', 'acme.basket', 'acme.requisition'].forEach((key) => store.del(key));
  location.hash = '#/login';
});

// ---------------------------------------------------------------- catalog

function buildCatalog() {
  $('catalog-rows').append(...CATALOG.map((item) => {
    const add = h('button', { type: 'button', 'data-t': 'add', 'data-t-label': 'add', 'data-label-item': item.id });
    add.disabled = item.stock === 'out';
    add.addEventListener('click', () => addToBasket(item.id));
    return h('tr', { 'data-row': item.id },
      h('td', {}, h('span', { 'data-name': item.id }), h('small', { 'data-desc': item.id })),
      h('td', {}, h('span', { class: `badge ${item.stock}`, 'data-t': `stock_${item.stock}` })),
      h('td', { class: 'num', 'data-money': item.price }),
      h('td', { class: 'num' }, add));
  }));
}

function openCatalog() {
  $('search').value = '';
  $('catalog-message').hidden = true;
  filterCatalog();
  showView('catalog');
}

function filterCatalog() {
  const term = $('search').value.trim().toLowerCase();
  let count = 0;
  CATALOG.forEach((item) => {
    const hit = `${item.name[lang()]} ${item.desc[lang()]}`.toLowerCase().includes(term);
    document.querySelector(`[data-row="${item.id}"]`).hidden = !hit;
    if (hit) count++;
  });
  $('result-count').dataset.n = count;
  message($('result-count'), 'resultCount');
}
$('search').addEventListener('input', filterCatalog);

function addToBasket(id) {
  const lines = basket();
  const line = lines.find((l) => l.id === id);
  if (line && line.qty >= 99) return message($('catalog-message'), 'limit', id);
  if (line) line.qty++; else lines.push({ id, qty: 1 });
  saveBasket(lines);
  return message($('catalog-message'), 'added', id);
}

function saveBasket(lines) {
  store.set('acme.basket', lines);
  updateCount();
}
function updateCount() {
  byTestId('basket-count').textContent = basket().reduce((sum, line) => sum + line.qty, 0);
}

// ----------------------------------------------------------------- basket

function openBasket() {
  $('basket-message').hidden = true;
  $('basket-rows').replaceChildren(...basket().map(basketRow));
  translate($('basket-rows'));
  basketTotals();
  showView('basket');
}

function basketRow(line) {
  const item = itemOf(line.id);
  const qty = h('input', { type: 'text', inputmode: 'numeric', 'data-t-label': 'quantity', 'data-label-item': line.id });
  qty.value = line.qty;
  const sum = h('td', { class: 'num', 'data-money': lineTotal(line) });
  const remove = h('button', { type: 'button', class: 'quiet', 'data-t': 'remove', 'data-t-label': 'remove', 'data-label-item': line.id });
  const row = h('tr', {},
    h('td', {}, h('span', { 'data-name': line.id })),
    h('td', { class: 'num', 'data-money': item.price }),
    h('td', {}, qty), sum, h('td', { class: 'num' }, remove));

  qty.addEventListener('change', () => {
    const lines = basket();
    const current = lines.find((l) => l.id === line.id);
    const wanted = /^\d+$/.test(qty.value.trim()) ? Number(qty.value) : NaN;
    if (!current) return;
    if (validQty(wanted)) {
      current.qty = wanted;
      saveBasket(lines);
      $('basket-message').hidden = true;
    } else {
      message($('basket-message'), 'qtyInvalid');
    }
    qty.value = current.qty;
    show(sum, 'data-money', lineTotal(current));
    basketTotals();
  });
  remove.addEventListener('click', () => {
    saveBasket(basket().filter((l) => l.id !== line.id));
    $('basket-message').hidden = true;
    row.remove();
    basketTotals();
  });
  return row;
}

function basketTotals() {
  const lines = basket();
  $('basket-empty').hidden = lines.length > 0;
  $('basket-table').hidden = lines.length === 0;
  show($('basket-total'), 'data-money', totalOf(lines));
}

// Read-only lines of the order review and the confirmation.
function fillLines(tbody, totalCell, lines) {
  tbody.replaceChildren(...lines.map((line) => h('tr', {},
    h('td', {}, h('span', { 'data-name': line.id })),
    h('td', { class: 'num' }, String(line.qty)),
    h('td', { class: 'num', 'data-money': lineTotal(line) }))));
  translate(tbody);
  show(totalCell, 'data-money', totalOf(lines));
}

// ------------------------------------------------------------- floor plan

const SLOTS = [150, 450, 750].flatMap((x) => [130, 350].map((y) => ({ x, y })));
const TILE = 150;
let placed = []; // [{id, x, y}] of this opening
let chosen = null;

function shufflePlan() {
  const slots = SLOTS.slice();
  for (let i = slots.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [slots[i], slots[j]] = [slots[j], slots[i]];
  }
  placed = POINTS.map((point, i) => ({ id: point.id, ...slots[i] }));
}

function drawSymbol(ctx, { shape, colour }, x, y) {
  const r = 50;
  ctx.fillStyle = colour;
  ctx.beginPath();
  if (shape === 'circle') {
    ctx.arc(x, y, r, 0, 2 * Math.PI);
  } else if (shape === 'square') {
    ctx.rect(x - 44, y - 44, 88, 88);
  } else if (shape === 'triangle') {
    ctx.moveTo(x, y - r);
    ctx.lineTo(x + r, y + r - 8);
    ctx.lineTo(x - r, y + r - 8);
  } else {
    for (let i = 0; i < 10; i++) {
      const radius = i % 2 ? 21 : r;
      const angle = -Math.PI / 2 + i * Math.PI / 5;
      ctx.lineTo(x + radius * Math.cos(angle), y + radius * Math.sin(angle));
    }
  }
  ctx.closePath();
  ctx.fill();
}

function drawPlan() {
  const ctx = $('plan').getContext('2d');
  ctx.fillStyle = '#e3e8ee';
  ctx.fillRect(0, 0, 900, 480);
  ctx.strokeStyle = '#8292a4';
  ctx.lineWidth = 4;
  ctx.strokeRect(10, 10, 880, 460);
  ctx.beginPath(); // walls with door gaps
  [300, 600].forEach((x) => {
    ctx.moveTo(x, 10); ctx.lineTo(x, 190);
    ctx.moveTo(x, 290); ctx.lineTo(x, 470);
  });
  ctx.moveTo(10, 240); ctx.lineTo(250, 240);
  ctx.moveTo(350, 240); ctx.lineTo(550, 240);
  ctx.moveTo(650, 240); ctx.lineTo(890, 240);
  ctx.stroke();
  placed.forEach(({ id, x, y }) => {
    ctx.fillStyle = '#fff';
    ctx.fillRect(x - TILE / 2, y - TILE / 2, TILE, TILE);
    drawSymbol(ctx, pointOf(id).symbol, x, y);
    if (id === chosen) { // in the tile margin, outside the 110 px reference image
      ctx.strokeStyle = '#16324f';
      ctx.lineWidth = 6;
      ctx.strokeRect(x - 67, y - 67, 134, 134);
    }
  });
}

function showPoint() {
  const el = byTestId('delivery-point');
  delete el.dataset.t;
  delete el.dataset.point;
  if (chosen) el.dataset.point = chosen; else el.dataset.t = 'pointHint';
  translate(el.parentNode);
}

$('plan').addEventListener('click', (event) => {
  const box = $('plan').getBoundingClientRect();
  const x = (event.clientX - box.left) * 900 / box.width;
  const y = (event.clientY - box.top) * 480 / box.height;
  const hit = placed.find((p) => Math.abs(x - p.x) <= TILE / 2 && Math.abs(y - p.y) <= TILE / 2);
  if (!hit) return;
  chosen = hit.id;
  $('point-message').hidden = true;
  drawPlan();
  showPoint();
});

// ------------------------------------------------------------------ order

let submitted = false; // one requisition per opening (double click)

function openOrder() {
  submitted = false;
  chosen = null;
  $('order-form').reset();
  ['cost-message', 'point-message', 'order-message'].forEach((id) => { $(id).hidden = true; });
  const lines = basket();
  $('order-empty').hidden = lines.length > 0;
  $('order-table').hidden = lines.length === 0;
  fillLines($('order-rows'), $('order-total'), lines);
  shufflePlan();
  drawPlan();
  showPoint();
  showView('order');
}

function newReference() {
  const time = Date.now().toString(36).slice(-4);
  const random = Math.floor(Math.random() * 36 ** 4).toString(36).padStart(4, '0');
  return `REQ-${time}${random}`.toUpperCase();
}

$('order-form').addEventListener('submit', (event) => {
  event.preventDefault();
  if (submitted) return;
  const lines = basket();
  const cost = $('cost-centre').value.trim();
  const problems = {
    'order-message': lines.length === 0 && 'emptyOrder',
    'cost-message': cost === '' ? 'costMissing' : !/^\d{4}$/.test(cost) && 'costMalformed',
    'point-message': !chosen && 'pointMissing',
  };
  Object.entries(problems).forEach(([id, key]) => {
    if (key) message($(id), key); else $(id).hidden = true;
  });
  if (Object.values(problems).some(Boolean)) return;
  submitted = true;
  store.set('acme.requisition', {
    reference: newReference(), lines, total: totalOf(lines), costCentre: cost, point: chosen, submittedAt: Date.now(),
  });
  store.del('acme.basket');
  location.hash = '#/confirmation';
});

// ----------------------------------------------------------- confirmation

function openConfirmation() {
  const r = requisition();
  byTestId('reference').textContent = r.reference;
  $('confirm-cost').textContent = r.costCentre;
  fillLines($('confirm-rows'), $('confirm-total'), r.lines);
  show($('confirm-date'), 'data-day', r.submittedAt);
  show($('confirm-point'), 'data-point', r.point);
  showStatus(r);
  showView('confirmation');
}

function showStatus(r) {
  const rest = r.submittedAt + 2000 - Date.now();
  const status = rest > 0 ? 'pending' : 'approved';
  const el = byTestId('status');
  el.className = `badge ${status}`;
  show(el, 'data-t', status);
  if (rest > 0) statusTimer = setTimeout(() => showStatus(r), rest);
}

// ------------------------------------------------------------------ start

document.querySelectorAll('[data-lang]').forEach((button) => {
  button.addEventListener('click', () => setLanguage(button.dataset.lang));
});
window.addEventListener('hashchange', route);
buildCatalog();
applyLanguage();
route();
