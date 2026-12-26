'use strict';

const D = window.DATA;

// Links to the dashboard's views from before the site had several pages.
if (['explore', 'supply', 'demand', 'migration', 'map', 'governance', 'overview'].includes(location.hash.slice(1))) {
  location.replace(pageHref('dashboard/') + location.hash);
}

const hero = add(view, 'section', { class: 'hero' });
add(hero, 'h1', {}, 'Clean the data, move the ERP, then trust the numbers');
add(hero, 'p', { class: 'lead' }, 'A manufacturer is replacing its ERP and its material, stock and bill of materials '
  + 'data is wrong. Everything below runs on the results of fixing that, in your browser.');
add(hero, 'div', { class: 'row' },
  el('a', { class: 'primary', href: pageHref('dashboard/') }, 'Open the dashboard'),
  el('a', { class: 'ghost', href: pageHref('edi/') }, 'Break an EDI invoice'),
  el('a', { class: 'ghost', href: pageHref('stock/') }, 'Play the stock planner'));

add(view, 'h2', { class: 'section' }, 'Did it meet its goals?');
const goals = tiles(view);
for (const g of D.goals) {
  add(goals, 'div', { class: 'tile' },
    el('div', { class: 'label' }, g.label), el('div', { class: 'value' }, g.value),
    el('div', { class: 'note' }, g.target),
    el('div', { class: g.met ? 'met' : 'missed' }, g.met ? '✓ met' : '✗ missed'));
}

add(view, 'h2', { class: 'section' }, 'Pick something to try');
const doors = add(view, 'div', { class: 'cards' });
for (const [key, title, what] of [
  ['dashboard', 'Dashboard', 'Revenue, stock, demand, migration and a map. Filter and download.'],
  ['quality', 'Data quality lab', 'Step through three trial loads and guess which errors get caught.'],
  ['edi', 'EDI lab', 'Damage a purchase order, ship notice or invoice and watch the checks react.'],
  ['forecast', 'Demand and pricing', 'Forecast against actual sales by store, and a price change simulator.'],
  ['stock', 'Stock planner', 'Split stock across ten stores and see if you beat the computer.'],
  ['sorter', 'Request sorter', 'Type a request: is it analytics, automation or AI?'],
  ['project', 'Project', 'Backlog, field mapping, data inventory and the caveats.'],
]) {
  add(doors, 'a', { class: 'door', href: pageHref(`${key}/`) },
    el('h3', {}, title), el('div', { class: 'muted' }, what), el('div', { class: 'fact' }, D.cards[key]));
}

add(view, 'h2', { class: 'section' }, 'How it works');
const STEPS = [
  ['Plan', 'Requirements, process flows, a field-by-field mapping, quality rules and a backlog.', 'project', 'See the backlog'],
  ['Migrate', 'Errors are added on purpose and logged, rules look for them, and three trial loads move the data.', 'quality', 'Open the data quality lab'],
  ['Model', 'A DuckDB warehouse built with dbt, also run on Snowflake, scheduled by Airflow.', 'dashboard', 'Open the dashboard'],
  ['Integrate', 'Purchase orders, ship notices and invoices as EDI 850, 856 and 810, matched three ways.', 'edi', 'Open the EDI lab'],
  ['Predict', 'Demand forecast, price sensitivity, material planning and stock allocation.', 'forecast', 'Try the forecast'],
  ['Report', 'This site, a self-contained dashboard and a Power BI report.', 'dashboard', 'Open the dashboard'],
  ['Govern', 'A data inventory, a quality scorecard, a policy and a request sorter.', 'sorter', 'Sort a request'],
];
const steps = add(view, 'div', { class: 'steps' });
const detail = add(view, 'div', { class: 'card', 'aria-live': 'polite' });
detail.style.marginTop = '12px';
const buttons = STEPS.map(([name], i) => add(steps, 'button',
  { type: 'button', class: 'ghost', onclick: () => show(i) }, `${i + 1}. ${name}`));
function show(i) {
  const [name, what, key, action] = STEPS[i];
  buttons.forEach((b, at) => b.setAttribute('aria-pressed', String(at === i)));
  detail.replaceChildren(el('h3', {}, name), el('p', {}, what),
    el('p', {}, el('a', { href: pageHref(`${key}/`) }, `${action} →`)));
}
show(0);

add(view, 'h2', { class: 'section' }, 'Before you quote a number');
add(view, 'div', { class: 'callout' },
  'The errors this project catches were planted by the same author who wrote the rules that catch them. ',
  el('a', { href: `${pageHref('project/')}#caveats` }, 'All the caveats'));
