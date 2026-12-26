/* Runs the project's own EDI writer, checks and three-way match on the real purchase orders. */
'use strict';

const D = window.DATA;
const { generate, check, ERRORS } = window.EDI;
const NAMES = { 850: 'Purchase order (850)', 856: 'Ship notice (856)', 810: 'Invoice (810)' };
const SEGMENTS = {
  ISA: 'Opens the whole envelope: sender, receiver, date and control number.', GS: 'Opens a group of documents of one kind.',
  ST: 'Opens one document and says which kind it is.', BEG: 'Purchase order header: order number and date.',
  CUR: 'Currency.', REF: 'Reference number.', DTM: 'A date, such as the delivery date.', N1: 'A party: buyer, seller, ship from or to.',
  N3: 'Street address.', N4: 'City, region, postal code and country.', PO1: 'Order line: line, quantity, unit, price, item.',
  PID: 'Description of the item.', BSN: 'Ship notice header.', HL: 'Level: shipment, then order, then item.',
  PRF: 'The purchase order being shipped.', LIN: 'Which item.', SN1: 'How many were shipped.',
  BIG: 'Invoice header: dates, invoice number and order number.', IT1: 'Billed line: line, quantity, unit, price, item.',
  TDS: 'Invoice total in cents.', CTT: 'Count of lines, used as a check.', SE: 'Closes the document with a segment count.',
  GE: 'Closes the group.', IEA: 'Closes the envelope.',
};

const sets = generate(D.input);
const orders = D.input.orders.map((order, i) => ({ order, set: sets[i], findings: check(sets[i].documents, sets[i].accepted) }));
const key = (f) => `${f.code}|${f.document}|${f.line}|${f.message}`;
const state = { at: orders.findIndex((o) => o.set.documents['810'] && !o.findings.length), type: '810', documents: null,
  filter: 'all', search: '' };
const reset = () => { state.documents = { ...orders[state.at].set.documents }; };
reset();

/* ---------- choosing an order ---------- */
const summary = D.summary;
const figures = tiles(view);
tile(figures, { label: 'Orders matched three ways', value: whole(summary.ordersMatched), note: 'order, ship notice and invoice' });
tile(figures, { label: 'Matched with no exception', value: whole(summary.ordersMatchedClean), note: `${summary.matchExceptions} exceptions in the rest` });
tile(figures, { label: 'Damaged documents caught', value: `${summary.caught} of ${summary.injected}`, note: 'in the project’s test of the checks' });

const bar = add(view, 'div', { class: 'filters' });
const picker = add(bar, 'select', {});
function fillPicker() {
  const text = state.search.toLowerCase();
  const matches = orders.map((o, i) => [o, i]).filter(([o]) => (
    (state.filter === 'all' || (state.filter === 'clean' ? o.set.documents['810'] && !o.findings.length
      : state.filter === 'exceptions' ? o.findings.length : !o.set.documents['810']))
    && `po${o.order.poNumber} ${o.order.vendor.name}`.toLowerCase().includes(text)));
  picker.replaceChildren(...matches.map(([o, i]) => el('option', { value: i },
    `PO ${o.order.poNumber} · ${o.order.vendor.name}${o.findings.length ? ` · ${o.findings.length} exception${o.findings.length > 1 ? 's' : ''}` : ''}`)));
  if (matches.length && !matches.some(([, i]) => i === state.at)) openOrder(matches[0][1]);
  picker.value = String(state.at);
  picker.disabled = !matches.length;
}
picker.addEventListener('change', () => openOrder(Number(picker.value)));
const filter = el('select', {}, [['all', 'All orders'], ['clean', 'Matched cleanly'], ['exceptions', 'With exceptions'],
  ['open', 'Not yet shipped']].map(([v, t]) => el('option', { value: v }, t)));
filter.addEventListener('change', () => { state.filter = filter.value; fillPicker(); });
const search = el('input', { type: 'search', placeholder: 'PO number or vendor' });
search.addEventListener('input', () => { state.search = search.value; fillPicker(); });
bar.replaceChildren(el('label', {}, 'Show', filter), el('label', {}, 'Search', search), el('label', {}, 'Order', picker));

const orderCard = add(view, 'div', { class: 'card' });

/* ---------- the documents ---------- */
const split = add(view, 'div', { class: 'split' });
split.style.marginTop = '16px';
const left = add(split, 'div', { class: 'card' });
const right = add(split, 'div', { class: 'card' });

const tabs = add(left, 'div', { class: 'row', role: 'group', 'aria-label': 'Document' });
const breaker = add(left, 'div', { class: 'row' });
breaker.style.marginTop = '10px';
const editor = add(left, 'textarea', { class: 'document', spellcheck: 'false', 'aria-label': 'Document text, editable' });
editor.style.marginTop = '10px';
const guide = add(left, 'p', { class: 'note-block', role: 'status' });
const results = add(right, 'div', { 'aria-live': 'polite' });

const damage = el('select', { 'aria-label': 'Kind of damage' });
const message = el('span', { class: 'muted', role: 'status' });
breaker.append(damage,
  el('button', { type: 'button', class: 'primary', onclick: () => {
    const [name, type, , apply] = ERRORS[Number(damage.value)];
    state.type = type;
    const changed = apply(state.documents[type]);
    message.textContent = changed === null || changed === state.documents[type]
      ? 'This document has nothing of that kind to damage.' : `Done: ${name}.`;
    if (changed !== null) state.documents[type] = changed;
    drawDocument();
  } }, 'Break it'),
  el('button', { type: 'button', class: 'ghost', onclick: () => { reset(); message.textContent = ''; drawDocument(); } }, 'Reset'),
  message);

function explain() {
  const line = editor.value.slice(0, editor.selectionStart).split('\n').length - 1;
  const id = (editor.value.split('\n')[line] || '').split('*')[0];
  guide.textContent = SEGMENTS[id] ? `${id}: ${SEGMENTS[id]}` : 'Click a line to see what it means. You can edit any of it.';
}
editor.addEventListener('click', explain);
editor.addEventListener('keyup', explain);
let timer;
editor.addEventListener('input', () => {
  state.documents[state.type] = editor.value;
  clearTimeout(timer);
  timer = setTimeout(drawResults, 200);
});

function drawDocument() {
  if (!state.documents[state.type]) state.type = '850';
  tabs.replaceChildren(...['850', '856', '810'].map((type) => {   // the order they happen in
    const button = el('button', { type: 'button', class: 'ghost', 'aria-pressed': String(type === state.type),
      onclick: () => { state.type = type; drawDocument(); } }, NAMES[type]);
    button.disabled = !state.documents[type];
    return button;
  }));
  const usable = ERRORS.map((e, i) => [e, i]).filter(([e]) => state.documents[e[1]]);
  const chosen = damage.value;
  damage.replaceChildren(...usable.map(([[name, type], i]) => el('option', { value: i }, `${type}: ${name}`)));
  damage.disabled = !usable.length;
  if (usable.some(([, i]) => String(i) === chosen)) damage.value = chosen;
  breaker.querySelector('.primary').disabled = !usable.length;
  editor.value = state.documents[state.type];
  explain();
  drawResults();
}

function drawResults() {
  const { set, findings } = orders[state.at];
  const now = check(state.documents, set.accepted);
  const original = new Set(findings.map(key));
  const added = now.filter((f) => !original.has(key(f)));
  const gone = findings.filter((f) => !now.some((n) => key(n) === key(f)));
  const changed = Object.keys(state.documents).some((type) => state.documents[type] !== set.documents[type]);
  const item = (f, cls) => el('div', { class: cls }, el('code', {}, f.code),
    ` ${f.document === 'match' ? 'three-way match' : f.document}${f.line ? `, line ${f.line}` : ''}`,
    el('div', {}, f.message));
  results.replaceChildren(el('h2', {}, 'What the checks say'));
  if (!set.documents['810']) results.append(el('p', { class: 'muted' }, 'Not shipped yet, so there is only the purchase order to check.'));
  if (added.length) {
    results.append(el('p', {}, `Your change raised ${added.length} new finding${added.length > 1 ? 's' : ''}.`),
      ...added.map((f) => item(f, 'finding')));
  } else if (changed) {
    results.append(el('p', { class: 'callout' }, 'The document changed and the checks noticed nothing new.'));
  }
  const kept = now.filter((f) => original.has(key(f)));
  if (kept.length) results.append(el('p', {}, 'Already wrong in the real data:'), ...kept.map((f) => item(f, 'finding old')));
  if (gone.length) results.append(el('p', { class: 'muted' }, `${gone.length} earlier finding(s) no longer appear.`));
  if (!now.length && !changed) results.append(el('p', { class: 'clean' }, '✓ No syntax errors and the three documents agree.'));
}

function openOrder(at) {
  state.at = at;
  reset();
  message.textContent = '';
  const { order } = orders[at];
  orderCard.replaceChildren(
    el('h2', {}, `PO ${order.poNumber} to ${order.vendor.name}`),
    el('p', { class: 'muted' }, `Ordered ${order.orderDate} · ${order.vendor.city}, ${order.vendor.region || order.vendor.country}`
      + (order.isReceived ? ` · shipped ${order.shipDate}` : ' · not yet received')),
    table(['Line', 'Item', 'Description', 'Ordered', 'Unit price', 'Received', 'Failed inspection'],
      order.lines.map((l) => [l.line, l.item, l.description, l.quantity, Number(l.unitPrice),
        order.isReceived ? l.receivedQuantity : '', order.isReceived ? l.rejectedQuantity : ''])));
  drawDocument();
}

fillPicker();
openOrder(state.at);
