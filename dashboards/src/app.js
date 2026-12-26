/* The six views. Every figure is read from the embedded data. */
'use strict';

const D = JSON.parse(document.getElementById('data').textContent);
const M = D.manufacturing;
const R = D.retail;
const [C1, C2, C3] = ['var(--s1)', 'var(--s2)', 'var(--s3)'];
const view = document.getElementById('view');

const rowsOf = (columns) => {
  const keys = Object.keys(columns);
  return columns[keys[0]].map((_, i) => Object.fromEntries(keys.map((k) => [k, columns[k][i]])));
};
const sales = rowsOf(M.sales);
const storeMonth = rowsOf(R.store_month);
const sum = (rows, key) => rows.reduce((total, r) => total + (r[key] || 0), 0);
const group = (rows, key) => {
  const out = new Map();
  for (const row of rows) {
    const k = typeof key === 'function' ? key(row) : row[key];
    if (!out.has(k)) out.set(k, []);
    out.get(k).push(row);
  }
  return out;
};
const unique = (rows, key) => [...new Set(rows.map((r) => r[key]))].sort();
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const monthName = (ym) => `${MONTHS[Number(ym.slice(5, 7)) - 1]} ’${ym.slice(2, 4)}`;

const grid = (parent) => parent.appendChild(el('div', { class: 'grid' }));
const tiles = (parent) => parent.appendChild(el('div', { class: 'tiles' }));

function select(parent, label, options, value, onChange) {
  const input = el('select', {}, options.map(([v, text]) => el('option', { value: v }, text)));
  input.value = value;
  input.addEventListener('change', () => onChange(input.value));
  parent.append(el('label', {}, label, input));
  return input;
}

function monthly(rows, months, seriesKey, names, valueKey = 'revenue') {
  return names.map((name, i) => {
    const byMonth = group(rows.filter((r) => r[seriesKey] === name), 'month');
    return { name, color: [C1, C2, C3][i], values: months.map((m) => (byMonth.has(m) ? sum(byMonth.get(m), valueKey) : null)) };
  });
}

const seriesTable = (xName, x, series) => ({
  headers: [xName, ...series.map((s) => s.name)],
  rows: x.map((label, i) => [label, ...series.map((s) => (s.values[i] === null ? null : Math.round(s.values[i])))]),
});

/* ---------- Overview ---------- */
function overview() {
  const h = M.headline;
  const forecast = D.forecast.summary;
  const last = D.migration.mocks[D.migration.mocks.length - 1];
  const period = `${monthName(M.window.start)} to ${monthName(M.window.end)}`;
  const top = tiles(view);
  const change = 100 * (h.revenue / h.revenue_previous - 1);
  tile(top, { hero: true, label: `Manufacturer revenue, ${period}`, value: fmt.money(h.revenue),
    note: `${change >= 0 ? '+' : ''}${fmt.pct(change)} on the twelve months before`, good: change >= 0 });
  tile(top, { label: 'Gross margin', value: fmt.pct(100 * h.margin_rate), note: 'at standard cost on the order date' });
  tile(top, { label: 'Sales orders', value: fmt.int(h.orders), note: period });
  tile(top, { label: 'Items out of stock', value: fmt.int((M.inventory.find((r) => r.status === 'Out of stock') || { items: 0 }).items),
    note: 'with demand, after migration' });
  tile(top, { label: 'Stock value', value: fmt.money(h.stock_value), note: `after migration, as of ${D.cutover}` });
  tile(top, { label: 'Forecast error (WRMSSE)', value: fmt.num(forecast.holdout_wrmsse, 3),
    note: `best simple method: ${fmt.num(forecast.best_baseline_wrmsse, 3)}; lower is better` });
  tile(top, { label: 'Migrated field accuracy', value: fmt.pct(last.field_accuracy_pct, 2), note: `mock load ${last.mock}` });

  const g = grid(view);
  const months = unique(sales, 'month');
  const channels = monthly(sales, months, 'channel', ['Online', 'Reseller']);
  card(g, {
    title: 'Manufacturer revenue by month', subtitle: 'AdventureWorks sample data',
    legend: channels,
    chart: (host, width) => lineChart(host, width, { x: months.map(monthName), series: channels, format: fmt.money }),
    data: seriesTable('Month', months.map(monthName), channels),
    note: `The sample has no reseller orders after ${monthName(M.window.end)}, so later months are partial.`,
  });
  const retailMonths = unique(storeMonth, 'month')
    .filter((m) => m >= R.first_complete_month && m <= R.last_complete_month);
  const states = monthly(storeMonth, retailMonths, 'state', ['CA', 'TX', 'WI']);
  card(g, {
    title: 'Retail revenue by month and state', subtitle: 'M5 Walmart data, complete months',
    legend: states,
    chart: (host, width) => lineChart(host, width, { x: retailMonths.map(monthName), series: states, format: fmt.money }),
    data: seriesTable('Month', retailMonths.map(monthName), states),
  });
  const inWindow = sales.filter((r) => r.month >= M.window.start && r.month <= M.window.end);
  const categories = [...group(inWindow, 'category')]
    .map(([label, rows]) => ({ label, value: sum(rows, 'revenue') })).sort((a, b) => b.value - a.value);
  card(g, {
    title: 'Revenue by product category', subtitle: period,
    chart: (host, width) => barChart(host, width, { rows: categories, format: fmt.money }),
    data: { headers: ['Category', 'Revenue'], rows: categories.map((c) => [c.label, Math.round(c.value)]) },
  });
  stockStatusCard(g);
}

const STATUS = [
  ['Out of stock', 'var(--critical)'], ['Below reorder point', 'var(--serious)'], ['Excess', 'var(--warning)'],
  ['No demand', 'var(--neutral)'], ['Healthy', 'var(--good)'],
];

function stockStatusCard(parent) {
  const found = new Map(M.inventory.map((r) => [r.status, r]));
  const rows = STATUS.map(([name, color]) => {
    const r = found.get(name) || { items: 0, value: 0 };
    return { label: name, value: r.items, color,
      detail: [{ name: 'items', value: fmt.int(r.items) }, { name: 'stock value', value: fmt.money(r.value) }] };
  });
  card(parent, {
    title: 'Stock position of manufactured and bought items', subtitle: 'Number of items in each state',
    chart: (host, width) => barChart(host, width, { rows, format: fmt.int }),
    data: { headers: ['Status', 'Items', 'Stock value'], rows: STATUS.map(([name]) => {
      const r = found.get(name) || { items: 0, value: 0 };
      return [name, r.items, r.value];
    }) },
  });
}

/* ---------- Self-service explorer ---------- */
const SETS = {
  manufacturing: {
    label: 'Manufacturer sales', rows: sales,
    measures: { revenue: 'Revenue', units: 'Units', margin: 'Gross margin', margin_pct: 'Gross margin %' },
    dims: { month: 'Month', year: 'Year', category: 'Category', territory: 'Territory', channel: 'Channel' },
    filters: ['year', 'category', 'territory', 'channel'],
  },
  retail: {
    label: 'Retail sales', rows: storeMonth,
    measures: { revenue: 'Revenue', units: 'Units', price: 'Average price' },
    dims: { month: 'Month', year: 'Year', state: 'State', store: 'Store', category: 'Category', department: 'Department' },
    filters: ['year', 'state', 'store', 'category', 'department'],
  },
};
for (const set of Object.values(SETS)) for (const r of set.rows) r.year = r.month.slice(0, 4);

const MEASURE = {
  revenue: [(rows) => sum(rows, 'revenue'), fmt.money],
  units: [(rows) => sum(rows, 'units'), fmt.compact],
  margin: [(rows) => sum(rows, 'margin'), fmt.money],
  margin_pct: [(rows) => (sum(rows, 'revenue') ? (100 * sum(rows, 'margin')) / sum(rows, 'revenue') : 0), fmt.pct],
  price: [(rows) => (sum(rows, 'units') ? sum(rows, 'revenue') / sum(rows, 'units') : 0), (v) => '$' + v.toFixed(2)],
};

const explorerState = { set: 'manufacturing', measure: 'revenue', dim: 'category', filters: {} };

function explorer() {
  const state = explorerState;
  const set = SETS[state.set];
  const bar = view.appendChild(el('div', { class: 'filters' }));
  const redraw = () => render();
  select(bar, 'Data', Object.entries(SETS).map(([k, s]) => [k, s.label]), state.set, (v) => {
    Object.assign(state, { set: v, measure: 'revenue', dim: 'category', filters: {} });
    redraw();
  });
  select(bar, 'Measure', Object.entries(set.measures), state.measure, (v) => { state.measure = v; redraw(); });
  select(bar, 'Group by', Object.entries(set.dims), state.dim, (v) => { state.dim = v; redraw(); });
  for (const key of set.filters) {
    const options = [['', 'All'], ...unique(set.rows, key).map((v) => [v, v])];
    select(bar, set.dims[key], options, state.filters[key] || '', (v) => { state.filters[key] = v; redraw(); });
  }
  const rows = set.rows.filter((r) => set.filters.every((k) => !state.filters[k] || String(r[k]) === state.filters[k]));
  const [measure, format] = MEASURE[state.measure];
  const isTime = state.dim === 'month' || state.dim === 'year';
  let result = [...group(rows, state.dim)].map(([label, part]) => ({ label: String(label), value: measure(part) }));
  result.sort(isTime ? (a, b) => a.label.localeCompare(b.label) : (a, b) => b.value - a.value);
  const title = `${set.measures[state.measure]} by ${set.dims[state.dim].toLowerCase()}`;
  const g = grid(view);
  const node = card(g, {
    title, wide: true,
    subtitle: rows.length ? `${fmt.int(result.length)} groups; ${set.label.toLowerCase()}` : 'Nothing matches these filters',
    chart: rows.length === 0 ? null : (host, width) => {
      if (isTime && result.length > 1) {
        lineChart(host, width, { x: result.map((r) => (state.dim === 'month' ? monthName(r.label) : r.label)),
          series: [{ name: set.measures[state.measure], color: C1, values: result.map((r) => r.value) }], format, height: 320 });
      } else barChart(host, width, { rows: result, format });
    },
    data: { headers: [set.dims[state.dim], set.measures[state.measure]], rows: result.map((r) => [r.label, Number(r.value.toFixed(2))]) },
    note: state.set === 'manufacturing' ? 'Gross margin uses the standard cost in force when each order was placed.' : null,
  });
  const download = el('button', { type: 'button', class: 'ghost' }, 'Download CSV');
  download.addEventListener('click', () => {
    // Text starting with =, +, - or @ would run as a formula in a spreadsheet.
    const quote = (v) => {
      const s = typeof v === 'string' ? v.replace(/^([=+\-@])/, "'$1") : String(v);
      return /[",\n]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s;
    };
    const lines = [[set.dims[state.dim], set.measures[state.measure]], ...result.map((r) => [r.label, r.value])];
    const blob = new Blob([lines.map((l) => l.map(quote).join(',')).join('\n')], { type: 'text/csv' });
    const link = el('a', { href: URL.createObjectURL(blob), download: `${title.replaceAll(' ', '_').toLowerCase()}.csv` });
    link.click();
    URL.revokeObjectURL(link.href);
  });
  node.append(download);
}

/* ---------- Supply and inventory ---------- */
function supply() {
  const found = new Map(M.inventory.map((r) => [r.status, r.items]));
  const top = tiles(view);
  tile(top, { label: 'Stock value', value: fmt.money(M.headline.stock_value), note: 'all storage locations' });
  tile(top, { label: 'Out of stock', value: fmt.int(found.get('Out of stock') || 0), note: 'items with demand' });
  tile(top, { label: 'Below reorder point', value: fmt.int(found.get('Below reorder point') || 0), note: 'items with demand' });
  tile(top, { label: 'No demand in a year', value: fmt.int(found.get('No demand') || 0), note: 'items holding stock' });

  const g = grid(view);
  stockStatusCard(g);
  const short = M.shortages;
  card(g, {
    title: 'Items to replenish', subtitle: 'Sorted by daily demand, including use inside other products',
    data: { headers: ['Material', 'Description', 'Status', 'On hand', 'Reorder point', 'Daily demand'],
      rows: short.map((r) => [r.material.replace(/^0+/, ''), r.description, r.status, r.on_hand, r.reorder_point, r.daily_demand]) },
  });

  const mrp = D.mrp;
  const planning = [
    { label: 'Over-planned, old data', value: mrp.legacy.over_order_value, color: C2 },
    { label: 'Over-planned, after migration', value: mrp.migrated.over_order_value, color: C1 },
    { label: 'Under-planned, old data', value: mrp.legacy.under_order_value, color: C2 },
    { label: 'Under-planned, after migration', value: mrp.migrated.under_order_value, color: C1 },
  ];
  card(g, {
    title: 'What bad master data does to material planning',
    subtitle: `Purchase value planned wrongly, against ${fmt.money(mrp.planned_value_true)} planned from the true data`,
    legend: [{ name: 'Old ERP data', color: C2 }, { name: 'Migrated data', color: C1 }],
    chart: (host, width) => barChart(host, width, { rows: planning, format: fmt.money }),
    data: { headers: ['Case', 'Value'], rows: planning.map((r) => [r.label, r.value]) },
    note: `${mrp.months_of_demand} months of demand exploded through the bills of materials. Items with no usable cost are counted separately (${mrp.legacy.items_wrong_with_no_cost} old, ${mrp.migrated.items_wrong_with_no_cost} migrated).`,
  });

  const codes = Object.entries(D.edi.exceptionsByCode).map(([label, value]) => ({ label, value }));
  card(g, {
    title: 'Three-way match exceptions (EDI 850, 856, 810)',
    subtitle: `${fmt.int(D.edi.ordersMatched)} orders matched; ${fmt.int(D.edi.ordersMatchedClean)} with no exception`,
    chart: (host, width) => barChart(host, width, { rows: codes, format: fmt.int }),
    data: { headers: ['Exception', 'Lines'], rows: codes.map((c) => [c.label, c.value]) },
    note: 'SHIP-SHORT: less was shipped than ordered. BILL-REJECTED: goods that failed inspection were billed.',
  });

  const spend = M.vendors.slice(0, 10).map((v) => ({ label: v.vendor, value: v.spend,
    detail: [{ name: 'spend', value: fmt.money(v.spend) }, { name: 'days to ship', value: fmt.num(v.days_to_ship, 1) },
      { name: 'units rejected', value: fmt.pct(v.rejected_pct, 2) }] }));
  card(g, {
    title: 'Ten largest vendors by spend', subtitle: 'Full history',
    chart: (host, width) => barChart(host, width, { rows: spend, format: fmt.money }),
    data: { headers: ['Vendor', 'Spend'], rows: spend.map((s) => [s.label, s.value]) },
  });
  card(g, {
    title: 'Vendor scorecard', subtitle: 'Select a column to sort',
    data: { headers: ['Vendor', 'Orders', 'Spend', 'Rejected %', 'Days to ship'],
      rows: M.vendors.map((v) => [v.vendor, v.orders, v.spend, v.rejected_pct, v.days_to_ship]) },
    note: 'On-time delivery is left out: every shipment in this sample meets its due date, so it says nothing.',
  });
}

/* ---------- Demand and pricing ---------- */
function demand() {
  const f = D.forecast;
  const s = f.summary;
  const top = tiles(view);
  tile(top, { label: 'Forecast error (WRMSSE)', value: fmt.num(s.holdout_wrmsse, 3), note: '28 unseen days, 42,840 series' });
  tile(top, { label: 'Against the best simple method', value: fmt.pct(100 * (1 - s.holdout_wrmsse / s.best_baseline_wrmsse)),
    note: `lower error than ${s.best_baseline} (${fmt.num(s.best_baseline_wrmsse, 3)})`, good: true });
  tile(top, { label: 'Total forecast bias', value: `${s.holdout_bias_pct >= 0 ? '+' : ''}${fmt.pct(s.holdout_bias_pct)}`,
    note: 'units forecast against units sold' });
  tile(top, { label: 'Model', value: s.chosen === 'ensemble' ? `${s.members.length} models` : '1 model',
    note: `chosen on ${s.validation_windows} earlier windows` });

  const g = grid(view);
  const daily = rowsOf(f.daily);
  const series = [
    { name: 'Actual', color: C1, values: daily.map((d) => d.actual) },
    { name: 'Forecast', color: C2, values: daily.map((d) => d.forecast) },
  ];
  card(g, {
    title: 'Units sold per day across all stores', subtitle: 'The last 28 days were kept back from training', wide: true,
    legend: series,
    chart: (host, width) => lineChart(host, width, { x: daily.map((d) => `${MONTHS[Number(d.date.slice(5, 7)) - 1]} ${Number(d.date.slice(8, 10))}`), series, height: 300 }),
    data: seriesTable('Date', daily.map((d) => d.date.slice(0, 10)), series),
  });

  const holdout = f.metrics.filter((m) => m.role === 'holdout').sort((a, b) => a.wrmsse - b.wrmsse);
  const models = holdout.map((m) => ({ label: m.model, value: m.wrmsse, color: m.model === s.chosen ? C1 : 'var(--neutral)' }));
  card(g, {
    title: 'Forecast error by method', subtitle: 'WRMSSE on the unseen days; shorter is better',
    chart: (host, width) => barChart(host, width, { rows: models, format: (v) => v.toFixed(3) }),
    data: { headers: ['Method', 'WRMSSE', 'Mean absolute error', 'Bias %'],
      rows: holdout.map((m) => [m.model, Number(m.wrmsse.toFixed(4)), Number(m.mae.toFixed(4)), Number(m.bias_pct.toFixed(2))]) },
  });
  const levelKeys = Object.keys(f.levels[0]).filter((k) => k !== 'level');
  card(g, {
    title: 'Error at each level of aggregation', subtitle: 'Level 1 is the total; level 12 is one item in one store',
    data: { headers: ['Level', ...levelKeys], rows: f.levels.map((l) => [l.level, ...levelKeys.map((k) => Number(l[k].toFixed(3)))]) },
  });

  const e = D.elasticity;
  const byDept = group(e.departments, 'dept_id');
  const intervals = [...byDept].map(([label, rows]) => {
    const get = (period) => rows.find((r) => r.period === period);
    const all = get('all');
    return { label, value: all.elasticity, low: all.ci_low, high: all.ci_high, detail: [
      { name: 'all weeks', value: fmt.num(all.elasticity) },
      { name: 'first half', value: fmt.num(get('first half').elasticity) },
      { name: 'second half', value: fmt.num(get('second half').elasticity) }] };
  });
  card(g, {
    title: 'Price sensitivity by department', subtitle: '% change in units for a 1% price change, with 95% interval',
    chart: (host, width) => intervalChart(host, width, { rows: intervals }),
    data: { headers: ['Department', 'Period', 'Elasticity', 'Low', 'High'],
      rows: e.departments.map((r) => [r.dept_id, r.period, Number(r.elasticity.toFixed(3)), Number(r.ci_low.toFixed(3)), Number(r.ci_high.toFixed(3))]) },
    note: `Observed data, not a price experiment. Estimates for single items are not reliable: between the two halves of the history their rank correlation is ${fmt.num(e.summary.stability_rank_correlation)}.`,
  });

  const methods = ['equal split', 'by last 4 weeks\' sales', 'by forecast', 'optimised', 'perfect foresight'];
  const alloc = group(D.allocation.table, 'scenario');
  for (const [scenario, rows] of alloc) {
    const by = new Map(rows.map((r) => [r.method, r]));
    const bars = methods.map((name) => ({ label: name, value: by.get(name).revenue_vs_perfect_pct,
      color: name === 'optimised' ? C1 : 'var(--neutral)',
      detail: [{ name: 'revenue', value: fmt.money(by.get(name).revenue) }, { name: 'sell-through', value: fmt.pct(by.get(name).sell_through_pct) },
        { name: 'lost sales (units)', value: fmt.int(by.get(name).lost_sales_units) }] }));
    card(g, {
      title: `Stock allocation, ${scenario}`, subtitle: 'Revenue as a share of what perfect foresight would earn',
      chart: (host, width) => barChart(host, width, { rows: bars, format: (v) => fmt.pct(v), max: 100 }),
      data: { headers: ['Method', 'Revenue', 'Share of perfect %', 'Sell-through %', 'Lost sales units'],
        rows: methods.map((name) => [name, by.get(name).revenue, by.get(name).revenue_vs_perfect_pct, by.get(name).sell_through_pct, by.get(name).lost_sales_units]) },
    });
  }
}

/* ---------- Data migration ---------- */
function migration() {
  const { mocks, control, detection, by_type: byType } = D.migration;
  const last = mocks[mocks.length - 1];
  const top = tiles(view);
  tile(top, { label: 'Injected errors caught', value: fmt.pct(detection.detection_pct),
    note: `${detection.caught} of ${detection.injected}; ${fmt.pct(detection.detection_min)} to ${fmt.pct(detection.detection_max)} over ${detection.seeds} runs` });
  tile(top, { label: 'Caught, of those a rule targets', value: fmt.pct(detection.detectable_caught_pct),
    note: `${detection.detectable_injected} errors of a detectable kind` });
  tile(top, { label: 'False alarms', value: fmt.int(detection.false_alarms), note: `at most ${detection.false_alarms_max} in any run` });
  tile(top, { label: 'Rows unexplained, final mock', value: fmt.int(last.unexplained_rows), note: 'source = loaded + rejected + merged' });
  tile(top, { label: 'Field accuracy, final mock', value: fmt.pct(last.field_accuracy_pct, 2), note: `${last.wrong_fields} fields still wrong` });

  const g = grid(view);
  const progress = [['rejected_rows', 'Rows rejected'], ['open_findings', 'Open data quality findings'],
    ['missing_records', 'Records missing'], ['wrong_fields', 'Fields still wrong']];
  for (const [key, title] of progress) {
    const rows = mocks.map((m) => ({ label: `Mock ${m.mock}`, value: m[key] }));
    card(g, { title, subtitle: 'Across the three mock loads',
      chart: (host, width) => barChart(host, width, { rows, format: fmt.int }),
      data: { headers: ['Mock', title], rows: rows.map((r) => [r.label, r.value]) } });
  }
  card(g, {
    title: 'Control totals', wide: true, subtitle: 'Loaded value against the true value, by mock load',
    data: { headers: ['Mock', 'Control total', 'Old system', 'Rejected', 'Loaded', 'Load difference', 'True value'],
      rows: control.map((c) => [c.mock, c.control_total, Math.round(c.legacy_value), Math.round(c.rejected_change),
        Math.round(c.loaded_value), Number(c.load_difference.toFixed(2)), Math.round(c.true_value)]) },
  });
  const caught = [...byType].sort((a, b) => b.detection_pct - a.detection_pct || a.error_type.localeCompare(b.error_type))
    .map((t) => ({ label: t.error_type.replaceAll('_', ' '), value: t.detection_pct,
      detail: [{ name: 'caught', value: `${t.caught} of ${t.injected}` }, { name: 'kind', value: t.expected }] }));
  card(g, {
    title: 'Share of each injected error type caught', wide: true,
    subtitle: 'Errors were added on purpose to clean sample data, and each one logged',
    chart: (host, width) => barChart(host, width, { rows: caught, format: (v) => fmt.pct(v, 0), max: 100 }),
    data: { headers: ['Error type', 'Kind', 'Injected', 'Caught', 'Caught %'],
      rows: byType.map((t) => [t.error_type, t.expected, t.injected, t.caught, t.detection_pct]) },
    note: 'The same author wrote the rules and the error injector, so read the rate as a check of coverage, not as a benchmark.',
  });
}

/* ---------- Governance ---------- */
function governance() {
  const { scorecard, checks, assets, triage } = D.governance;
  const restricted = assets.filter((a) => a.classification === 'Restricted');
  const top = tiles(view);
  tile(top, { label: 'Data assets listed', value: fmt.int(assets.length), note: 'tables and files, each with an owner' });
  tile(top, { label: 'Restricted assets', value: fmt.int(restricted.length), note: 'identify individuals; none in the warehouse' });
  tile(top, { label: 'Quality checks run', value: fmt.int(checks.length), note: 'before and after cleansing' });
  tile(top, { label: 'Request sorter, test accuracy', value: fmt.pct(triage.test.accuracy_when_answered_pct),
    note: `on the ${fmt.pct(triage.test.answered_pct)} of ${triage.test.requests} requests it answered; same author wrote test and rules` });

  const g = grid(view);
  const domains = unique(scorecard, 'domain');
  const at = (domain, stage) => scorecard.find((r) => r.domain === domain && r.stage === stage);
  const rows = domains.map((domain) => {
    const before = at(domain, 'as extracted') || at(domain, 'current');
    const after = at(domain, 'after cleansing and stewardship') || at(domain, 'current');
    return [domain, before.score_pct, after.score_pct, after.weakest_pct, after.weakest_check];
  });
  card(g, {
    title: 'Data quality scorecard', wide: true, subtitle: 'Average pass rate of each area\u2019s checks, in per cent',
    data: { headers: ['Area', 'As extracted', 'After cleansing', 'Weakest check now', 'Which check'], rows },
  });
  const byClass = [...group(assets, 'classification')].map(([label, list]) => ({ label, value: list.length }))
    .sort((a, b) => b.value - a.value);
  card(g, {
    title: 'Assets by classification',
    chart: (host, width) => barChart(host, width, { rows: byClass, format: fmt.int }),
    data: { headers: ['Classification', 'Assets'], rows: byClass.map((c) => [c.label, c.value]) },
  });
  const routes = [['test', 'Rules and model'], ['test_rules_only', 'Rules only'], ['test_model_only', 'Model only']]
    .map(([key, label]) => ({ label, value: triage[key].accuracy_best_guess_pct }));
  card(g, {
    title: 'Request sorter: analytics, automation or AI', subtitle: 'Best guess correct on hand-written test requests',
    chart: (host, width) => barChart(host, width, { rows: routes, format: (v) => fmt.pct(v), max: 100 }),
    data: { headers: ['Method', 'Correct %'], rows: routes.map((r) => [r.label, r.value]) },
    note: 'The rules were written knowing the test requests, so the rules-only figure is the least trustworthy.',
  });
  card(g, {
    title: 'Data inventory', wide: true, subtitle: 'Select a column to sort',
    data: { headers: ['Asset', 'Area', 'Owner', 'Classification', 'Rows'],
      rows: assets.map((a) => [a.asset, a.domain, a.owner, a.classification, a.rows]) },
  });
}

/* ---------- Map ---------- */
const VIEWS = {
  world: ['World', [-170, 180, -55, 78]], northamerica: ['North America', [-132, -60, 22, 60]],
  europe: ['Europe', [-12, 24, 42, 60]], australia: ['Australia', [110, 158, -45, -10]],
};
const mapState = { view: 'world', customers: true, vendors: true, size: 'revenue' };

function geography() {
  const state = mapState;
  const bar = view.appendChild(el('div', { class: 'filters' }));
  select(bar, 'Area', Object.entries(VIEWS).map(([k, v]) => [k, v[0]]), state.view, (v) => { state.view = v; render(); });
  select(bar, 'Customer circle size', [['revenue', 'Revenue'], ['customers', 'Number of customers']], state.size,
    (v) => { state.size = v; render(); });
  for (const [key, label] of [['customers', 'Customers'], ['vendors', 'Vendors']]) {
    const box = el('input', { type: 'checkbox' });
    box.checked = state[key];
    box.addEventListener('change', () => { state[key] = box.checked; render(); });
    bar.append(el('label', { class: 'check' }, box, label));
  }
  const cities = rowsOf(M.customer_points);
  const layers = [];
  if (state.customers) {
    layers.push({ color: C1, points: cities.map((c) => ({ lat: c.lat, lon: c.lon, value: c[state.size],
      title: `${c.city}, ${c.region || c.country}`, detail: [
        { name: 'customers', value: fmt.int(c.customers) }, { name: 'of which stores', value: fmt.int(c.stores) },
        { name: 'revenue', value: fmt.money(c.revenue) }] })) });
  }
  if (state.vendors) {
    layers.push({ color: C2, points: M.vendor_points.map((v) => ({ lat: v.lat, lon: v.lon, value: v.spend,
      title: `${v.vendor} (vendor)`, detail: [
        { name: 'city', value: `${v.city}, ${v.region || v.country}` }, { name: 'spend', value: fmt.money(v.spend) }] })) });
  }
  const g = grid(view);
  card(g, {
    title: 'Where customers and vendors are', wide: true,
    subtitle: 'Customers are totalled by city; no person is shown. Circle area follows value within each layer.',
    legend: [{ name: `Customer cities (${state.size})`, color: C1, dot: true }, { name: 'Vendors (spend)', color: C2, dot: true }],
    chart: (host, width) => mapChart(host, width, { world: D.world, layers, view: VIEWS[state.view][1] }),
    data: { headers: ['City', 'Region', 'Country', 'Customers', 'Stores', 'Revenue'],
      rows: cities.map((c) => [c.city, c.region, c.country, c.customers, c.stores, c.revenue]) },
    note: `${fmt.int(M.unmapped_customers)} customers are not on the map: the sample holds no usable location for them. Country outlines: Natural Earth, public domain.`,
  });
  const countries = [...group(cities, 'country')].map(([label, rows]) => ({ label, value: sum(rows, 'revenue') }))
    .sort((a, b) => b.value - a.value);
  card(g, {
    title: 'Revenue by customer country', subtitle: 'Full history',
    chart: (host, width) => barChart(host, width, { rows: countries, format: fmt.money }),
    data: { headers: ['Country', 'Revenue'], rows: countries.map((c) => [c.label, c.value]) },
  });
}

/* ---------- Shell ---------- */
const TABS = {
  overview: ['Overview', overview], explore: ['Sales explorer', explorer], supply: ['Supply and inventory', supply],
  demand: ['Demand and pricing', demand], migration: ['Data migration', migration], map: ['Map', geography],
  governance: ['Governance', governance],
};
let current = TABS[location.hash.slice(1)] ? location.hash.slice(1) : 'overview';

function render() {
  const y = window.scrollY;
  tooltip.hide();
  view.replaceChildren();
  for (const button of document.querySelectorAll('#tabs button')) {
    button.setAttribute('aria-selected', String(button.dataset.tab === current));
  }
  TABS[current][1]();
  flush();
  window.scrollTo(0, y);
}

document.getElementById('tabs').append(...Object.entries(TABS).map(([key, [label]]) => {
  const button = el('button', { type: 'button', role: 'tab', 'data-tab': key }, label);
  button.addEventListener('click', () => { current = key; history.replaceState(null, '', '#' + key); render(); window.scrollTo(0, 0); });
  return button;
}));
document.getElementById('subtitle').textContent =
  `Manufacturer (AdventureWorks sample) and retailer (M5 Walmart data) · figures as of the ${D.cutover} cutover`;
document.getElementById('theme').addEventListener('click', () => {
  const root = document.documentElement;
  const dark = root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  root.dataset.theme = dark ? 'light' : 'dark';
});
window.addEventListener('hashchange', () => {
  const key = location.hash.slice(1);
  if (TABS[key] && key !== current) {
    current = key;
    render();
    window.scrollTo(0, 0);
  }
});
let timer;
let lastWidth = window.innerWidth;
window.addEventListener('resize', () => {
  if (window.innerWidth === lastWidth) return;
  lastWidth = window.innerWidth;
  clearTimeout(timer);
  timer = setTimeout(render, 150);
});
render();
