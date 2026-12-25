'use strict';
const test = require('node:test');
const assert = require('node:assert');
const path = require('node:path');
const bundle = require(path.join(__dirname, '..', 'web', 'model.json'));
const { classify } = require(path.join(__dirname, '..', 'src', 'classify.js'));

test('clear requests go to the expected route', () => {
  assert.equal(classify(bundle, 'Show revenue by store for last quarter').route, 'analytics');
  assert.equal(classify(bundle, 'Every morning send the planner the low stock list').route, 'automation');
  assert.equal(classify(bundle, 'Predict which orders will arrive late next week').route, 'ai');
});

test('text with nothing to go on goes to a person', () => {
  for (const text of ['', 'zzz qqq', 'hello']) assert.equal(classify(bundle, text).route, 'needs review', text);
});

test('probabilities always sum to one', () => {
  for (const text of ['', 'show sales', 'x'.repeat(5000)]) {
    const total = classify(bundle, text).probabilities.reduce((a, b) => a + b, 0);
    assert.ok(Math.abs(total - 1) < 1e-9);
  }
});

test('words that are also object members do not break the vocabulary lookup', () => {
  const r = classify(bundle, 'constructor __proto__ toString hasOwnProperty valueOf');
  assert.ok(r.probabilities.every((p) => Number.isFinite(p)));
});

test('risky requests are flagged for governance review', () => {
  assert.deepEqual(classify(bundle, 'Predict which employee salary to cut').flags, ['personal data']);
  assert.ok(classify(bundle, 'Release the payment automatically').flags.includes('moves money or stock'));
  assert.deepEqual(classify(bundle, 'Chart scrap by work centre').flags, []);
});
