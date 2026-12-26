'use strict';

const D = window.DATA;
const rule = Object.fromEntries(D.rules.map((r) => [r.id, r]));
const CHANGES = ['Load the legacy extract as it is', 'Add automated cleansing', 'Add steward corrections and a cycle count'];

/* ---------- Three trial loads ---------- */
let mock = 0;
let playing;
function loads(panel) {
  clearInterval(playing);
  const top = add(panel, 'div', { class: 'row' });
  const picker = choice(top, 'Trial load', D.mocks.map((m, i) => [i, `Mock ${m.mock}`]), mock,
    (i) => { clearInterval(playing); mock = i; draw(); });
  add(top, 'button', { type: 'button', class: 'primary', onclick: () => {
    clearInterval(playing);
    mock = 0;
    const step = () => { picker.press(mock); draw(); };
    step();
    playing = setInterval(() => {
      if (mock >= D.mocks.length - 1 || !top.isConnected) { clearInterval(playing); return; }
      mock += 1;
      step();
    }, 1800);
  } }, '▶ Play all three');

  const redraw = live(panel);
  const draw = () => redraw((host) => {
    const m = D.mocks[mock];
    const before = D.mocks[mock - 1];
    add(host, 'p', { class: 'muted' }, `Mock ${m.mock}: ${CHANGES[mock]}.`);
    const row = tiles(host);
    for (const [label, key, format, better] of [
      ['Rows loaded', 'loaded_rows', whole, 1], ['Rows rejected', 'rejected_rows', whole, -1],
      ['Open findings', 'open_findings', whole, -1], ['Wrong fields', 'wrong_fields', whole, -1],
      ['Field accuracy', 'field_accuracy_pct', (v) => `${v}%`, 1],
    ]) {
      const change = before ? m[key] - before[key] : 0;
      const shown = Number.isInteger(change) ? whole(change) : change.toFixed(4);
      tile(row, { label, value: format(m[key]), good: change * better > 0,
        note: before ? `${change > 0 ? '+' : ''}${shown} on mock ${before.mock}` : 'first load' });
    }
    const cards = grid(host);
    const failing = D.rules.filter((r) => r.failed[mock] > 0).sort((a, b) => b.failed[mock] - a.failed[mock]);
    card(cards, {
      title: 'Records failing each rule', subtitle: `${failing.length} of ${D.rules.length} rules find something`,
      chart: (node, width) => barChart(node, width, {
        max: Math.max(...D.rules.flatMap((r) => r.failed)),
        rows: failing.slice(0, 12).map((r) => ({ label: `${r.id} ${r.name}`, value: r.failed[mock],
          detail: [{ name: r.name, value: whole(r.failed[mock]) }] })),
      }),
      data: { headers: ['Rule', 'Name', 'Records failing'], rows: failing.map((r) => [r.id, r.name, r.failed[mock]]) },
      note: failing.length > 12 ? 'The twelve largest; press Table for all.' : null,
    });
    const rejected = D.rejects[m.mock] || [];
    if (rejected.length) {
      const name = (reason) => (rule[reason] ? `${reason} ${rule[reason].name}` : titled(reason));
      card(cards, {
        title: 'Why rows were rejected', subtitle: 'A row can have more than one reason',
        chart: (node, width) => barChart(node, width, {
          color: 'var(--s2)', rows: rejected.slice(0, 12).map(([reason, n]) => ({ label: name(reason), value: n })),
        }),
        data: { headers: ['Reason', 'Rows'], rows: rejected.map(([reason, n]) => [name(reason), n]) },
      });
    } else {
      add(cards, 'div', { class: 'card' }, el('h2', {}, 'Why rows were rejected'),
        el('p', { class: 'verdict' }, 'No rows were rejected.'));
    }
    card(cards, {
      title: 'Control totals', subtitle: 'What the old system said, what was loaded and the true figure', wide: true,
      data: { headers: ['Total', 'Old system', 'Loaded', 'True'],
        rows: D.control.filter((c) => c.mock === m.mock).map((c) =>
          [c.control_total, Math.round(c.legacy_value), Math.round(c.loaded_value), Math.round(c.true_value)]) },
      note: 'The data steward who fixes records is simulated.',
    });
  });
  draw();
}

/* ---------- Guessing game ---------- */
const quiz = { score: 0, asked: 0, current: null, answer: undefined };
const shuffle = (list) => list.map((v) => [Math.random(), v]).sort((a, b) => a[0] - b[0]).map((p) => p[1]);
// Half the questions come from the errors that were missed, or "caught" would nearly always be right.
let decks = { caught: [], missed: [] };
function nextQuestion() {
  const side = Math.random() < 0.5 ? 'caught' : 'missed';
  if (!decks[side].length) decks[side] = shuffle(D.errors.filter((e) => e.caught === (side === 'caught')));
  quiz.current = decks[side].pop();
  quiz.answer = undefined;
}

function game(panel) {
  const redraw = live(panel);
  if (!quiz.current) nextQuestion();
  const draw = () => redraw((host) => {
    const { current: e, answer } = quiz;
    const box = add(host, 'div', { class: 'card' });
    add(box, 'div', { class: 'row' }, el('span', { class: 'pill' }, `Score ${quiz.score} of ${quiz.asked}`),
      el('span', { class: 'muted' }, 'Would the rules catch this planted error?'));
    add(box, 'h3', {}, `${titled(e.type)} in ${titled(e.table)}`);
    add(box, 'p', { class: 'muted' }, `Field "${e.field}" of record ${e.record}`);
    const copied = e.field === 'record';
    add(box, 'div', { class: 'quiz-change' },
      el('div', {}, el('div', { class: 'muted' }, copied ? 'Copied from record' : 'Was'), e.before || '(empty)'),
      el('span', { 'aria-hidden': 'true' }, '→'),
      el('div', {}, el('div', { class: 'muted' }, copied ? 'Added as record' : 'Became'), e.after || '(empty)'));
    if (answer === undefined) {
      const reply = (caught) => {
        quiz.asked += 1;
        if (caught === e.caught) quiz.score += 1;
        quiz.answer = caught;
        draw();
      };
      add(box, 'div', { class: 'row' },
        el('button', { type: 'button', class: 'primary', onclick: () => reply(true) }, 'Caught'),
        el('button', { type: 'button', class: 'ghost', onclick: () => reply(false) }, 'Slips through'));
      return;
    }
    add(box, 'p', { class: 'verdict', role: 'status' }, `${answer === e.caught ? '✓ Right' : '✗ Wrong'}: `
      + (e.caught ? 'the rules catch it.' : 'it slips through.'));
    add(box, 'p', {}, e.caught ? e.rules.map((id) => `${id}: ${rule[id] ? rule[id].name : ''}`).join(' · ')
      : e.expected === 'detectable' ? 'A rule should have seen it.'
        : 'No rule can be sure about this one from the data alone; it was planted to show the limit.');
    add(box, 'button', { type: 'button', class: 'primary', onclick: () => { nextQuestion(); draw(); } }, 'Next one');
  });
  draw();
  const total = D.errors.length;
  const missed = D.errors.filter((e) => !e.caught).length;
  add(panel, 'p', { class: 'muted' }, `Half the questions are drawn from the ${missed} errors that were missed. `
    + `In the whole set of ${total}, ${total - missed} were caught.`);
}

/* ---------- Every planted error ---------- */
const found = { table: '', result: '', text: '' };
function errors(panel) {
  const bar = add(panel, 'div', { class: 'filters' });
  const redraw = live(panel);
  const draw = () => redraw((host) => {
    const text = found.text.toLowerCase();
    const rows = D.errors.filter((e) => (!found.table || e.table === found.table)
      && (!found.result || String(e.caught) === found.result)
      && (!text || `${e.id} ${e.type} ${e.field} ${e.before} ${e.after} ${e.rules.join(' ')}`.toLowerCase().includes(text)));
    const box = add(host, 'div', { class: 'card' });
    add(box, 'p', { class: 'muted' }, `${rows.length} of ${D.errors.length} errors, `
      + `${rows.filter((e) => e.caught).length} caught. Click a heading to sort, or a rule to read it.`);
    const about = add(box, 'p', { class: 'callout', role: 'status' });
    about.hidden = true;
    const chips = (e) => el('span', {}, e.rules.map((id) => el('button', { type: 'button', class: 'pill', onclick: () => {
      about.hidden = false;
      about.textContent = `${id} (${rule[id].severity}): ${rule[id].name}`;
    } }, id)));
    box.append(table(['Error', 'Type', 'Table', 'Field', 'Was', 'Became', 'Result', 'Rules'],
      rows.map((e) => [e.id, titled(e.type), titled(e.table), e.field, e.before, e.after,
        el('span', { class: e.caught ? 'pill good' : 'pill bad' }, e.caught ? 'caught' : 'missed'), chips(e)])));
  });
  select(bar, 'Table', [['', 'All tables'], ...[...new Set(D.errors.map((e) => e.table))].sort().map((t) => [t, titled(t)])],
    found.table, (v) => { found.table = v; draw(); });
  select(bar, 'Result', [['', 'Caught and missed'], ['true', 'Caught'], ['false', 'Missed']],
    found.result, (v) => { found.result = v; draw(); });
  const search = el('input', { type: 'search', placeholder: 'value, type or rule' });
  search.value = found.text;
  search.addEventListener('input', () => { found.text = search.value; draw(); });
  add(bar, 'label', {}, 'Search', search);
  draw();
}

/* ---------- The rules ---------- */
function rules(panel) {
  const bar = add(panel, 'div', { class: 'filters' });
  const redraw = live(panel);
  let text = '';
  const draw = () => redraw((host) => {
    const rows = D.rules.filter((r) => `${r.id} ${r.table} ${r.name} ${r.dimension} ${r.severity}`
      .toLowerCase().includes(text.toLowerCase()));
    add(host, 'div', { class: 'card' }, table(
      ['Rule', 'Table', 'What it checks', 'Dimension', 'Severity', ...D.mocks.map((m) => `Failing, mock ${m.mock}`)],
      rows.map((r) => [r.id, titled(r.table), r.name, r.dimension, r.severity, ...r.failed])));
    add(host, 'p', { class: 'muted' }, 'reject: the record cannot load. warn: it loads and a person reviews it.');
  });
  const search = el('input', { type: 'search', placeholder: 'stock, unique, reject…' });
  search.addEventListener('input', () => { text = search.value; draw(); });
  add(bar, 'label', {}, `Search ${D.rules.length} rules`, search);
  draw();
}

views({ loads: ['Trial loads', loads], quiz: ['Find the errors', game], errors: ['Every planted error', errors], rules: ['Rules', rules] });
