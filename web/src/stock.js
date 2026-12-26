'use strict';

const D = window.DATA;
const { proportional, optimal, revenue, perfect } = window.ALLOC;
const stores = D.example.stores;
const forecastTotal = stores.reduce((a, s) => a + s.mean, 0);
const total = (list) => list.reduce((a, b) => a + b, 0);
const supplyFor = (share) => Math.round((share / 100) * forecastTotal);
const AUTOMATIC = {
  equal: ['Equal split', (supply) => proportional(stores.map(() => 1), supply)],
  forecast: ['Follow the forecast', (supply) => proportional(stores.map((s) => s.mean), supply)],
  optimised: ['Optimiser', (supply) => optimal(stores.map((s) => s.mean), stores.map((s) => s.alpha), stores.map((s) => s.price), supply)],
};

/* ---------- You split the stock ---------- */
const game = { share: 80, plan: null, revealed: false };
function split(panel) {
  if (!game.plan) game.plan = AUTOMATIC.equal[1](supplyFor(game.share));
  const intro = add(panel, 'div', { class: 'card' });
  add(intro, 'h2', {}, `One week of item ${D.example.item}, ten stores`);
  add(intro, 'p', { class: 'muted' }, 'Decide how many units each store gets, then see what shoppers actually bought. '
    + 'A unit earns money only if it reaches a store where someone wants it.');
  const slide = add(intro, 'label', { class: 'slider' });
  const share = el('input', { type: 'range', min: 50, max: 150, step: 5 });
  share.value = game.share;
  const amount = el('b', {});
  slide.append('Stock available, against the forecast', share, amount);
  const quick = add(intro, 'div', { class: 'row' });
  quick.style.marginTop = '10px';
  for (const [name, plan] of Object.values(AUTOMATIC)) {
    add(quick, 'button', { type: 'button', class: 'ghost', onclick: () => fill(plan(supplyFor(game.share))) }, name);
  }
  add(quick, 'button', { type: 'button', class: 'ghost', onclick: () => fill(stores.map(() => 0)) }, 'Clear');

  const sheet = add(panel, 'div', { class: 'card stores' });
  const status = add(sheet, 'p', { role: 'status' });
  const inputs = [];
  const sold = [];
  const rows = stores.map((s, i) => {
    const number = el('input', { type: 'number', min: 0, step: 10, 'aria-label': `Units for ${s.store}` });
    const range = el('input', { type: 'range', min: 0, step: 1, max: Math.round(s.mean * 2.5),
      'aria-label': `Units for ${s.store}, slider` });
    const set = (v) => {
      game.plan[i] = Math.max(0, Math.round(Number(v) || 0));
      game.revealed = false;
      update(number);
    };
    number.addEventListener('input', () => set(number.value));
    range.addEventListener('input', () => set(range.value));
    inputs.push([number, range]);
    const cell = el('td', { class: 'num' });
    sold.push(cell);
    return el('tr', {}, el('td', {}, s.store), el('td', { class: 'num' }, whole(s.mean)),
      el('td', { class: 'num' }, `$${s.price.toFixed(2)}`), el('td', {}, number), el('td', {}, range), cell);
  });
  add(sheet, 'div', { class: 'table-wrap' }, el('table', {},
    el('thead', {}, el('tr', {}, ['Store', 'Forecast', 'Price', 'You send', '', 'Shoppers bought']
      .map((h, i) => el('th', { class: [1, 2, 5].includes(i) ? 'num' : '' }, h)))),
    el('tbody', {}, rows)));
  const reveal = add(sheet, 'button', { type: 'button', class: 'primary', onclick: () => { game.revealed = true; update(); } },
    'Reveal what sold');
  reveal.style.marginTop = '10px';
  const redraw = live(panel);

  function update(typing) {
    const supply = supplyFor(game.share);
    const left = supply - total(game.plan);
    amount.textContent = `${game.share}%`;
    status.textContent = left >= 0 ? `${whole(supply)} units to share · ${whole(left)} still in the warehouse`
      : `${whole(supply)} units to share · you have sent ${whole(-left)} too many`;
    inputs.forEach(([number, range], i) => {
      if (number !== typing) number.value = game.plan[i];
      range.value = game.plan[i];
    });
    reveal.disabled = left < 0;
    if (left < 0) game.revealed = false;
    sold.forEach((cell, i) => { cell.textContent = game.revealed ? whole(stores[i].sold) : '?'; });
    redraw((host) => {
      if (!game.revealed) return;
      const results = [['Your plan', game.plan], ...Object.values(AUTOMATIC).map(([name, plan]) => [name, plan(supply)]),
        ['Perfect foresight', perfect(stores, supply)]]
        .map(([name, plan]) => ({ name, value: revenue(plan, stores), units: total(plan.map((v, i) => Math.min(v, stores[i].sold))) }));
      const best = results[results.length - 1].value;
      const mine = results[0].value;
      const beaten = results.slice(1, -1).filter((r) => mine >= r.value).map((r) => r.name.toLowerCase());
      add(host, 'div', { class: 'callout', role: 'status' }, `You took $${whole(mine)}, ${(100 * mine / best).toFixed(1)}% `
        + `of the most anyone could. ${beaten.length ? `You matched or beat: ${beaten.join(', ')}.` : 'All three automatic plans did better.'}`);
      card(grid(host), {
        title: 'Revenue by plan', wide: true,
        chart: (node, width) => barChart(node, width, { max: best, format: (v) => `$${whole(v)}`,
          rows: results.map((r, i) => ({ label: r.name, value: r.value, color: i ? 'var(--neutral)' : 'var(--s1)' })) }),
        data: { headers: ['Plan', 'Revenue', 'Units sold'], rows: results.map((r) => [r.name, Math.round(r.value), r.units]) },
        note: 'Sales were limited by the stock the real stores had, so shoppers may have wanted more.',
      });
    });
  }
  function fill(plan) {
    game.plan = [...plan];
    game.revealed = false;
    update();
  }
  share.addEventListener('input', () => {
    game.share = Number(share.value);
    fill(AUTOMATIC.equal[1](supplyFor(game.share)));
  });
  update();
}

/* ---------- All items, all four weeks ---------- */
let scenario = D.scenarios[0].scenario;
function scenarios(panel) {
  const bar = add(panel, 'div', {});
  const redraw = live(panel);
  const draw = () => redraw((host) => {
    const rows = D.scenarios.filter((s) => s.scenario === scenario);
    card(grid(host), {
      title: 'Share of the best possible revenue', subtitle: 'Every item, four unseen weeks', wide: true,
      chart: (node, width) => barChart(node, width, { max: 100, format: (v) => `${v.toFixed(1)}%`,
        rows: rows.map((r) => ({ label: titled(r.method), value: r.revenue_vs_perfect_pct })) }),
      data: { headers: ['Method', 'Units supplied', 'Units sold', 'Revenue', 'Sales lost', 'Left over', '% of best'],
        rows: rows.map((r) => [titled(r.method), r.units_supplied, r.units_sold, r.revenue, r.lost_sales_units,
          r.left_over_units, r.revenue_vs_perfect_pct]) },
      note: 'The forecast is what helps. The optimiser adds almost nothing on top of splitting in proportion to it.',
    });
  });
  choice(bar, 'Supply', [...new Set(D.scenarios.map((s) => s.scenario))].map((s) => [s, titled(s)]), scenario,
    (v) => { scenario = v; draw(); });
  draw();
}

/* ---------- What bad master data does to purchasing ---------- */
let which = 'legacy';
let find = '';
function cost(panel) {
  const bar = add(panel, 'div', {});
  const redraw = live(panel);
  const draw = () => redraw((host) => {
    const m = D.mrp[which];
    const row = tiles(host);
    tile(row, { label: 'Items planned wrongly', value: whole(m.items_planned_wrong), note: `${m.items_wrong_with_no_cost} of them have no cost` });
    tile(row, { label: 'Over-ordered', value: `$${whole(m.over_order_value)}` });
    tile(row, { label: 'Under-ordered', value: `$${whole(m.under_order_value)}` });
    tile(row, { label: 'Should have been planned', value: fmt.money(D.mrp.planned_value_true), note: `${D.mrp.months_of_demand} months of demand` });
    const gap = (r) => r[`value_gap_${which}`] || 0;
    const worst = D.plan.filter((r) => Math.abs(gap(r)) >= 1).sort((a, b) => Math.abs(gap(b)) - Math.abs(gap(a)));
    card(grid(host), {
      title: 'The largest planning errors', wide: true,
      subtitle: which === 'legacy' ? 'Planned from the old ERP data' : 'Planned from the migrated data',
      legend: [{ name: 'Too much ordered', color: 'var(--s2)' }, { name: 'Too little ordered', color: 'var(--s1)' }],
      chart: (node, width) => barChart(node, width, { max: Math.max(...D.plan.map((r) => Math.abs(r.value_gap_legacy || 0))),
        format: (v) => fmt.money(v),
        rows: worst.slice(0, 12).map((r) => ({ label: r.material, value: Math.abs(gap(r)), color: gap(r) > 0 ? 'var(--s2)' : 'var(--s1)',
          detail: [{ name: gap(r) > 0 ? 'Too much' : 'Too little', value: `$${whole(Math.abs(gap(r)))}` }] })) }),
      note: 'Items with no usable cost cannot be valued, so the money figures understate the error.',
    });
    const box = add(host, 'div', { class: 'card' });
    const rows = D.plan.filter((r) => r.material.toLowerCase().includes(find.toLowerCase()));
    add(box, 'p', { class: 'muted' }, `${rows.length} bought items. Units over six months.`);
    box.append(table(['Item', 'Material', 'Unit cost', 'Truly needed', which === 'legacy' ? 'Planned from old data' : 'Planned after migration', 'Money gap'],
      rows.map((r) => [r.item_id, r.material, r.unit_cost, r.planned_true, r[`planned_${which}`], Math.round(gap(r))])));
  });
  choice(bar, 'Data used', [['legacy', 'Old ERP data'], ['migrated', 'After migration']], which, (v) => { which = v; draw(); });
  const search = el('input', { type: 'search', placeholder: 'Find a material', 'aria-label': 'Find a material' });
  search.value = find;
  search.addEventListener('input', () => { find = search.value; draw(); });
  add(bar, 'p', {}, search);
  draw();
}

views({ split: ['Split the stock', split], scenarios: ['Every item', scenarios], cost: ['Bad data cost', cost] });
