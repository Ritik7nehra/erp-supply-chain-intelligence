'use strict';

const D = window.DATA;
const file = (path, text) => el('a', { href: `${D.repository}/blob/main/${path}` }, text);
const bullets = (parent, items) => add(parent, 'ul', {}, items.map((t) => el('li', {}, t)));

/* ---------- Backlog ---------- */
let priority = '';
function backlog(panel) {
  const bar = add(panel, 'div', {});
  const redraw = live(panel);
  const draw = () => redraw((host) => {
    const epics = D.backlog.filter((i) => i.type === 'Epic');
    const stories = D.backlog.filter((i) => i.type === 'Story' && (!priority || i.priority === priority));
    const points = (list) => list.reduce((a, s) => a + (s.points || 0), 0);
    const row = tiles(host);
    tile(row, { label: 'Epics', value: whole(epics.length) });
    tile(row, { label: 'Stories', value: whole(stories.length) });
    tile(row, { label: 'Story points', value: whole(points(stories)) });
    epics.forEach((epic, at) => {
      const mine = stories.filter((s) => s.parent === epic.id);
      if (!mine.length) return;
      const box = add(host, 'details', { class: 'epic' },
        el('summary', {}, `${epic.summary} · ${mine.length} stories, ${points(mine)} points`),
        mine.map((s) => el('div', { class: 'story' },
          el('div', { class: 'row' }, el('b', {}, s.summary), el('span', { class: 'pill' }, s.priority),
            el('span', { class: 'pill' }, `${s.points} points`)),
          el('div', { class: 'muted' }, s.description))));
      box.open = at === 0 || Boolean(priority);
    });
  });
  choice(bar, 'Priority', [['', 'All'], ...[...new Set(D.backlog.filter((i) => i.type === 'Story').map((i) => i.priority))]
    .map((p) => [p, p])], priority, (v) => { priority = v; draw(); });
  draw();
  add(panel, 'p', { class: 'muted' }, 'The same backlog is loaded in a Jira project. It was added after the work was done. ',
    file('docs/01_plan/jira_backlog.csv', 'CSV file'));
}

/* ---------- Where each field comes from ---------- */
const found = { table: '', text: '' };
function mapping(panel) {
  const bar = add(panel, 'div', { class: 'filters' });
  const redraw = live(panel);
  const draw = () => redraw((host) => {
    const rows = D.mapping.filter((m) => (!found.table || m.target_table === found.table)
      && Object.values(m).join(' ').toLowerCase().includes(found.text.toLowerCase()));
    const box = add(host, 'div', { class: 'card' });
    add(box, 'p', { class: 'muted' }, `${rows.length} of ${D.mapping.length} fields.`);
    box.append(table(['Target table', 'Field', 'Type', 'Length', 'Required', 'Comes from', 'Rule'],
      rows.map((m) => [m.target_table, m.target_field, m.type, m.length, m.mandatory, m.source, m.rule])));
  });
  select(bar, 'Target table', [['', 'All tables'], ...[...new Set(D.mapping.map((m) => m.target_table))].map((t) => [t, t])],
    found.table, (v) => { found.table = v; draw(); });
  const search = el('input', { type: 'search', placeholder: 'field or source' });
  search.value = found.text;
  search.addEventListener('input', () => { found.text = search.value; draw(); });
  add(bar, 'label', {}, 'Search', search);
  draw();
  add(panel, 'p', { class: 'muted' }, 'The target tables are SAP-style; nothing was loaded into SAP. ',
    file('docs/01_plan/source_to_target_mapping.md', 'Full mapping'));
}

/* ---------- What data there is, and who owns it ---------- */
let grade = '';
function inventory(panel) {
  const bar = add(panel, 'div', { class: 'filters' });
  const redraw = live(panel);
  const draw = () => redraw((host) => {
    const rows = D.inventory.filter((a) => !grade || a.classification === grade);
    const box = add(host, 'div', { class: 'card' });
    add(box, 'p', { class: 'muted' }, `${rows.length} of ${D.inventory.length} data sets.`);
    box.append(table(['Data set', 'Layer', 'Area', 'Owner', 'Classification', 'Personal data', 'Rows', 'Refreshed', 'Kept'],
      rows.map((a) => [a.asset, a.layer, a.domain, a.owner, a.classification, a.personal_data, a.rows === '' ? '' : Number(a.rows), a.refresh, a.retention])));
  });
  select(bar, 'Classification', [['', 'All'], ...[...new Set(D.inventory.map((a) => a.classification))].sort().map((c) => [c, c])],
    grade, (v) => { grade = v; draw(); });
  draw();
  add(panel, 'p', { class: 'muted' }, file('docs/07_governance/governance_policy.md', 'Governance policy'));
}

/* ---------- Caveats ---------- */
function caveats(panel) {
  const box = add(panel, 'div', { class: 'card prose' });
  add(box, 'p', { class: 'callout' }, 'The errors this project catches were planted by the same author who wrote the rules that catch them.');
  add(box, 'h3', {}, 'How the test data was made');
  bullets(box, [
    'AdventureWorks is fairly clean, so errors were added on purpose and logged.',
    'The data steward who fixes records is simulated by looking up the undamaged extract.',
    'A cycle count of the largest stock bins was added to the third trial load after the second showed badly inflated stock.',
  ]);
  add(box, 'h3', {}, 'Models');
  bullets(box, [
    'The forecast is scored with a re-implementation of the M5 metric (WRMSSE), checked against the published naive scores.',
    'The forecast ensemble was added after a holdout score had been seen. Selection used earlier windows only.',
    'Price sensitivity is not reliable for single items; only department figures are shown.',
    'The stock optimiser is barely better than splitting in proportion to the forecast.',
    'The request sorter’s test sentences, rules and training templates have one author.',
  ]);
  add(box, 'h3', {}, 'What the sample data cannot show');
  bullets(box, [
    'Delivery performance: every sale and every completed purchase ships by its due date, so no on-time figure is given.',
    'Many addresses have coordinates (0, 0); they are left off the map.',
    'Base unit of measure is derived from bill of materials use.',
  ]);
  add(box, 'h3', {}, 'Not done');
  bullets(box, ['Nothing was loaded into SAP.', 'The ServiceNow scripts have never run in ServiceNow.',
    'The EDI documents were not checked by a trading partner or a commercial validator.']);
  add(box, 'h3', {}, 'Sources');
  add(box, 'p', {}, 'Microsoft AdventureWorks sample; M5 Walmart sales from ',
    el('a', { href: 'https://github.com/Nixtla/m5-forecasts' }, 'Nixtla’s public copy'),
    ' (check the competition’s terms before using it beyond study); Natural Earth map outlines. ',
    file('README.md', 'Project README'));
}

views({ backlog: ['Backlog', backlog], mapping: ['Data mapping', mapping], inventory: ['Data inventory', inventory], caveats: ['Read before quoting', caveats] });
