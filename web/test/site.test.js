// The built site must give the same answers as the pipeline it was built from.
'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const ROOT = path.join(__dirname, '..', '..');
const ASSETS = path.join(ROOT, 'web', 'site', 'assets');

/** Run built browser files as a page would, and return their window. */
function load(...names) {
  const window = {};
  const context = vm.createContext({ window });
  for (const name of names) vm.runInContext(fs.readFileSync(path.join(ASSETS, name), 'utf8'), context, { filename: name });
  return window;
}

// Objects made inside the page's context have their own prototypes; compare their contents.
const plain = (value) => JSON.parse(JSON.stringify(value));

test('the browser writes exactly the EDI documents the pipeline wrote', () => {
  const { EDI, DATA } = load('edi-lib.js', 'data-edi.js');
  const sets = EDI.generate(DATA.input);
  // A fresh clone holds three example orders; after `make warehouse` every document is there.
  const folder = (type) => path.join(ROOT, 'outputs', 'edi', type);
  let generated = 0;
  let compared = 0;
  for (const set of sets) {
    for (const [type, text] of Object.entries(set.documents)) {
      generated += 1;
      const file = path.join(folder(type), `PO${set.po}.edi`);
      if (!fs.existsSync(file)) continue;
      assert.equal(text, fs.readFileSync(file, 'utf8'));
      compared += 1;
    }
  }
  assert.equal(generated, Object.values(plain(DATA.summary.documents)).reduce((a, b) => a + b, 0));
  const onDisk = ['850', '856', '810'].reduce((n, type) => n + fs.readdirSync(folder(type)).length, 0);
  assert.equal(compared, onDisk, 'a file on disk is not one the browser writes');
  assert.ok(compared >= 9, 'the three example orders are missing');
});

test('the browser finds the same three-way match exceptions', () => {
  const { EDI, DATA } = load('edi-lib.js', 'data-edi.js');
  const found = EDI.generate(DATA.input).map((set) => ({ set, findings: EDI.check(set.documents, set.accepted) }));
  assert.equal(found.reduce((n, o) => n + o.findings.length, 0), DATA.summary.matchExceptions);
  assert.equal(found.filter((o) => o.set.documents['810'] && !o.findings.length).length, DATA.summary.ordersMatchedClean);
});

test('the browser splits stock as the pipeline did', () => {
  const { ALLOC, DATA } = load('alloc.js', 'data-stock.js');
  const stores = plain(DATA.example.stores);
  const supply = Math.round(0.8 * stores.reduce((a, s) => a + s.mean, 0));
  const means = stores.map((s) => s.mean);
  assert.deepEqual(plain(ALLOC.proportional(means, supply)), stores.map((s) => s.planned.forecast));
  assert.deepEqual(plain(ALLOC.optimal(means, stores.map((s) => s.alpha), stores.map((s) => s.price), supply)),
    stores.map((s) => s.planned.optimised));
});

test('a split never sends more or fewer units than there are', () => {
  const { ALLOC } = load('alloc.js');
  for (const supply of [0, 1, 7, 500, 5000]) {
    const sum = (plan) => plain(plan).reduce((a, b) => a + b, 0);
    assert.equal(sum(ALLOC.proportional([3, 1, 0], supply)), supply);
    assert.equal(sum(ALLOC.optimal([30, 10, 2], [0.1, 0.2, 0.3], [1, 2, 3], supply)), supply);
  }
});
