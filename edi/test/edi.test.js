'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { build850, build856, build810 } = require('../lib/documents');
const { validate, isDate } = require('../lib/validate');
const { threeWayMatch } = require('../lib/match');
const { lineCents, toUnits } = require('../lib/money');
const { parse, segment } = require('../lib/x12');
const { edit, drop } = require('../lib/inject');

const buyer = { id: '1000', name: 'Adventure Works Cycles' };
const order = () => ({
  poNumber: '42',
  orderDate: '2025-06-02',
  shipDate: '2025-06-12',
  isOpen: false,
  isReceived: true,
  vendor: { id: '7', name: 'Test~Vendor*Co', street: '1 Main St', city: 'Bothell', region: 'WA', postalCode: '98011', country: 'US' },
  lines: [
    { line: 1, item: 'AR-5381', description: 'Adjustable Race', uom: 'EA', quantity: 10, unitPrice: '50.2600', dueDate: '2025-06-16', receivedQuantity: 10, rejectedQuantity: 0 },
    { line: 2, item: 'BA-8327', description: 'Bearing Ball', uom: 'EA', quantity: 4, unitPrice: '0.3333', dueDate: '2025-06-16', receivedQuantity: 4, rejectedQuantity: 0 },
  ],
});
const documents = (o = order()) => ({
  po: validate(build850(o, buyer, 1)),
  asn: validate(build856(o, buyer, 2)),
  invoice: validate(build810(o, buyer, 3)),
});
const codes = (result) => result.errors.map((e) => e.code);

test('money is exact to the cent', () => {
  assert.equal(toUnits('50.2600'), 502600);
  assert.equal(toUnits('abc'), null);
  assert.equal(lineCents(10, '50.2600'), 50260);
  assert.equal(lineCents(4, '0.3333'), 133); // 1.3332 rounds to 1.33
  assert.equal(lineCents(3, '0.1'), 30);
});

test('dates are checked against the calendar', () => {
  assert.ok(isDate('20240229'));
  assert.ok(!isDate('20250229'));
  assert.ok(!isDate('2025-02-01'));
});

test('delimiter characters in data cannot break a segment', () => {
  assert.equal(segment('N1', 'SE', 'A*B~C>D'), 'N1*SE*A B C D');
});

test('ISA is exactly 106 characters including its terminator', () => {
  const text = build850(order(), buyer, 1);
  assert.equal(text.indexOf('~'), 105);
  assert.equal(parse(text).segments[0].length, 17);
});

test('all three documents pass validation and match cleanly', () => {
  const d = documents();
  for (const result of Object.values(d)) assert.deepEqual(result.errors, []);
  assert.deepEqual(threeWayMatch(d.po, d.asn, d.invoice), []);
});

test('a short shipment is reported', () => {
  const o = order();
  o.lines[0].receivedQuantity = 7;
  const d = documents(o);
  const found = threeWayMatch(d.po, d.asn, d.invoice);
  assert.deepEqual(found.map((f) => [f.code, f.line]), [['SHIP-SHORT', '1']]);
});

test('billing for rejected goods is reported', () => {
  const d = documents();
  const found = threeWayMatch(d.po, d.asn, d.invoice, new Map([['1', 8], ['2', 4]]));
  assert.deepEqual(found.map((f) => f.code), ['BILL-REJECTED']);
});

test('a changed price is reported', () => {
  const o = order();
  const text = edit(build810(o, buyer, 3), 'IT1', 4, () => '55.0000');
  const found = threeWayMatch(validate(build850(o, buyer, 1)), null, validate(text));
  assert.deepEqual(found.map((f) => f.code), ['BILL-PRICE']);
});

test('envelope and content damage is reported', () => {
  const invoice = build810(order(), buyer, 3);
  assert.ok(codes(validate(edit(invoice, 'SE', 1, () => '99'))).includes('ENV-SE-COUNT'));
  assert.ok(codes(validate(edit(invoice, 'TDS', 1, () => '1'))).includes('SET-TDS'));
  assert.ok(codes(validate(drop(invoice, 'IEA'))).includes('ENV-MISSING'));
  assert.ok(codes(validate(drop(invoice, 'BIG'))).includes('SET-REQUIRED'));
  assert.ok(codes(validate('hello')).includes('ENV-ISA'));
});

test('a broken shipment hierarchy is reported', () => {
  const asn = build856(order(), buyer, 2).replace('HL*3*2*I~', 'HL*3*9*I~');
  assert.ok(codes(validate(asn)).includes('SET-HL'));
});

test('an open order with nothing received produces no shipment lines', () => {
  const o = order();
  o.lines.forEach((l) => { l.receivedQuantity = 0; });
  const found = threeWayMatch(validate(build850(o, buyer, 1)), validate(build856(o, buyer, 2)), null);
  assert.deepEqual(found.map((f) => f.code), ['SHIP-NONE', 'SHIP-NONE']);
});
