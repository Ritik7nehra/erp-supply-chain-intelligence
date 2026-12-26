'use strict';

const D = window.DATA;
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const day = (iso) => `${MONTHS[Number(iso.slice(5, 7)) - 1]} ${Number(iso.slice(8, 10))}`;
const stores = [...new Set(D.series.map((s) => s.store))].sort();
const depts = [...new Set(D.series.map((s) => s.dept))].sort();
const HORIZON = D.dates.length - D.history;
const total = (list) => list.reduce((a, b) => a + b, 0);
const addUp = (rows, key) => rows[0][key].map((_, i) => total(rows.map((r) => r[key][i])));

/* ---------- Forecast against what sold ---------- */
const picked = { store: '', dept: '', span: 'history' };
function explorer(panel) {
  const bar = add(panel, 'div', { class: 'filters' });
  const redraw = live(panel);
  const draw = () => redraw((host) => {
    const rows = D.series.filter((s) => (!picked.store || s.store === picked.store) && (!picked.dept || s.dept === picked.dept));
    const actual = addUp(rows, 'actual');
    const forecast = addUp(rows, 'forecast');
    const unseen = actual.slice(D.history);
    const sold = total(unseen);
    const said = total(forecast);
    const miss = total(unseen.map((v, i) => Math.abs(v - forecast[i])));
    const row = tiles(host);
    tile(row, { label: `Units sold, ${HORIZON} unseen days`, value: whole(sold) });
    tile(row, { label: 'Units forecast', value: whole(said) });
    tile(row, { label: 'Over or under', value: signed(100 * (said / sold - 1)), note: 'forecast against sold, whole period' });
    tile(row, { label: 'Average miss per day', value: `${(100 * miss / sold).toFixed(1)}%`, note: 'of units sold' });
    const from = picked.span === 'history' ? 0 : D.history;
    const x = D.dates.slice(from).map(day);
    const series = [
      { name: 'Sold', color: 'var(--s1)', values: actual.slice(from) },
      { name: 'Forecast', color: 'var(--s2)', values: D.dates.slice(from).map((_, i) => (from + i < D.history ? null : forecast[from + i - D.history])) },
    ];
    card(grid(host), {
      title: 'Units per day', wide: true,
      subtitle: `${picked.store || 'All ten stores'} · ${picked.dept || 'all departments'}. The model never saw the last ${HORIZON} days.`,
      legend: series,
      chart: (node, width) => lineChart(node, width, { x, series, height: 300 }),
      data: { headers: ['Day', 'Sold', 'Forecast'], rows: x.map((label, i) =>
        [label, series[0].values[i], series[1].values[i] === null ? '' : Math.round(series[1].values[i])]) },
    });
  });
  select(bar, 'Store', [['', 'All stores'], ...stores.map((s) => [s, s])], picked.store, (v) => { picked.store = v; draw(); });
  select(bar, 'Department', [['', 'All departments'], ...depts.map((d) => [d, d])], picked.dept, (v) => { picked.dept = v; draw(); });
  select(bar, 'Show', [['history', `With ${D.history} days before`], ['ahead', `Only the ${HORIZON} unseen days`]],
    picked.span, (v) => { picked.span = v; draw(); });
  draw();
}

/* ---------- What if the price changes? ---------- */
const trial = { dept: D.prices[0].dept, change: -10 };
function prices(panel) {
  const box = add(panel, 'div', { class: 'card' });
  const bar = add(box, 'div', { class: 'filters' });
  select(bar, 'Department', D.prices.map((p) => [p.dept, p.dept]), trial.dept, (v) => { trial.dept = v; draw(); });
  const slide = add(box, 'label', { class: 'slider' });
  const input = el('input', { type: 'range', min: -30, max: 30, step: 1 });
  input.value = trial.change;
  const shown = el('b', {});
  slide.append('Change the price by', input, shown);
  input.addEventListener('input', () => { trial.change = Number(input.value); draw(); });
  const redraw = live(panel);
  const draw = () => redraw((host) => {
    shown.textContent = signed(trial.change, 0);
    const p = D.prices.find((d) => d.dept === trial.dept);
    // Constant elasticity: units move as price^e, so revenue moves as price^(1+e).
    const units = (change, e) => 100 * ((1 + change / 100) ** e - 1);
    const revenue = (change, e) => 100 * ((1 + change / 100) ** (1 + e) - 1);
    const range = (f) => [f(trial.change, p.low), f(trial.change, p.high)].sort((a, b) => a - b);
    const du = units(trial.change, p.elasticity);
    const dr = revenue(trial.change, p.elasticity);
    const [u1, u2] = range(units);
    const [r1, r2] = range(revenue);
    const row = tiles(host);
    tile(row, { label: 'Average price', value: `$${(p.price * (1 + trial.change / 100)).toFixed(2)}`, note: `today $${p.price.toFixed(2)}` });
    tile(row, { label: 'Units a week', value: whole(p.units * (1 + du / 100)), note: `${signed(du)} (${signed(u1)} to ${signed(u2)})` });
    tile(row, { label: 'Revenue a week', value: fmt.money(p.units * p.price * (1 + dr / 100)), note: `${signed(dr)} (${signed(r1)} to ${signed(r2)})` });
    tile(row, { label: 'Elasticity', value: p.elasticity.toFixed(2), note: `95% interval ${p.low.toFixed(2)} to ${p.high.toFixed(2)}` });
    const steps = Array.from({ length: 13 }, (_, i) => -30 + 5 * i);
    const series = [
      { name: 'Best estimate', color: 'var(--s1)', values: steps.map((c) => revenue(c, p.elasticity)) },
      { name: 'If shoppers react more (95% limit)', color: 'var(--s2)', values: steps.map((c) => revenue(c, p.low)) },
      { name: 'If they react less (95% limit)', color: 'var(--s3)', values: steps.map((c) => revenue(c, p.high)) },
    ];
    card(grid(host), {
      title: 'Change in revenue at each price change', wide: true, legend: series,
      chart: (node, width) => lineChart(node, width, { x: steps.map((c) => signed(c, 0)), series, zero: false, format: (v) => signed(v, 0) }),
      data: { headers: ['Price change %', ...series.map((s) => s.name)],
        rows: steps.map((c, i) => [c, ...series.map((s) => Number(s.values[i].toFixed(1)))]) },
      note: 'Worked out from prices that happened, not from price experiments, so treat it as a guide. The further from today’s price, the less the past can say.',
    });
  });
  draw();
}

views({ explorer: ['Forecast explorer', explorer], price: ['Price what-if', prices] });
