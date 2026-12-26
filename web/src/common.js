/* Helpers for the site's own pages. charts.js (the dashboard's chart kit) is loaded first. */
'use strict';

const view = document.getElementById('view');
const root = document.body.dataset.root || '';
const pageHref = (path) => (root + path || './') + (location.protocol === 'file:' ? 'index.html' : '');
const add = (parent, tag, attrs, ...children) => parent.appendChild(el(tag, attrs, ...children));
const tiles = (parent) => add(parent, 'div', { class: 'tiles' });
const grid = (parent) => add(parent, 'div', { class: 'grid' });
const whole = (v) => Math.round(v).toLocaleString('en-US');
const signed = (v, digits = 1) => `${v > 0 ? '+' : ''}${v.toFixed(digits)}%`;
const titled = (text) => text.charAt(0).toUpperCase() + text.slice(1).replaceAll('_', ' ');

function select(parent, label, options, value, onChange) {
  const input = el('select', {}, options.map(([v, text]) => el('option', { value: v }, text)));
  input.value = value;
  input.addEventListener('change', () => onChange(input.value));
  parent.append(el('label', {}, label, input));
  return input;
}

/* A row of buttons of which one is pressed. */
function choice(parent, label, options, value, onChange) {
  const row = add(parent, 'div', { class: 'row', role: 'group', 'aria-label': label });
  const buttons = options.map(([v, text]) => add(row, 'button',
    { type: 'button', class: 'ghost', onclick: () => { press(v); onChange(v); } }, text));
  const press = (v) => buttons.forEach((b, i) => b.setAttribute('aria-pressed', String(options[i][0] === v)));
  press(value);
  return { press, buttons };
}

/* Views of one page, kept in the address so they can be linked to. */
function views(entries) {
  const bar = add(view, 'nav', { role: 'tablist', 'aria-label': 'Views' });
  const panel = add(view, 'div', { class: 'stack' });
  const keys = Object.keys(entries);
  let current = keys.includes(location.hash.slice(1)) ? location.hash.slice(1) : keys[0];
  const render = () => {
    tooltip.hide();
    pending.length = 0;
    panel.replaceChildren();
    buttons.forEach((b, i) => b.setAttribute('aria-selected', String(keys[i] === current)));
    entries[current][1](panel);
    flush();
  };
  const buttons = keys.map((key) => add(bar, 'button', {
    type: 'button', role: 'tab',
    onclick: () => { current = key; history.replaceState(null, '', `#${key}`); render(); },
  }, entries[key][0]));
  addEventListener('hashchange', () => {
    const key = location.hash.slice(1);
    if (keys.includes(key) && key !== current) { current = key; render(); }
  });
  let width = innerWidth;
  let timer;
  addEventListener('resize', () => {
    if (innerWidth === width) return;
    width = innerWidth;
    clearTimeout(timer);
    timer = setTimeout(render, 150);
  });
  render();
}

/* A part of a view that is drawn again when a control changes. */
function live(parent) {
  const host = add(parent, 'div', { class: 'stack' });
  return (draw) => {
    host.replaceChildren();
    const waiting = pending.length;
    draw(host);
    // Only this part's charts: the rest of the page may still be taking shape.
    if (host.isConnected) pending.splice(waiting).forEach((chart) => chart());
  };
}
