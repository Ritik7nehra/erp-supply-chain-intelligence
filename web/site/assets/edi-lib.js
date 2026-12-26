/* Generated from edi/ by pipeline/live_site.py. Do not edit. */
window.EDI = (() => {
const modules = {};
const loaded = {};
// Only run.js asks for Node's files and paths, and only its command line part uses them.
const stubs = { 'node:fs': {}, 'node:path': { join: () => '' } };
function require(name) {
  if (stubs[name]) return stubs[name];
  const key = name.split('/').pop();
  if (!loaded[key]) {
    const module = { exports: {} };
    loaded[key] = module;
    modules[key](module, module.exports, require, '');
  }
  return loaded[key].exports;
}
modules['money'] = function (module, exports, require, __dirname) {
// Money as integers. Unit prices carry four decimals; totals are in cents.
'use strict';

/** "50.2600" -> 502600 (ten-thousandths). Returns null if not a plain decimal. */
function toUnits(price) {
  const match = /^(-?)(\d+)(?:\.(\d{1,4}))?$/.exec(String(price));
  if (!match) return null;
  const [, sign, whole, fraction = ''] = match;
  const units = Number(whole) * 10000 + Number(fraction.padEnd(4, '0'));
  return sign ? -units : units;
}

/** Extended amount of one line, rounded half up to cents. */
function lineCents(quantity, price) {
  return Math.round((quantity * toUnits(price)) / 100);
}

module.exports = { toUnits, lineCents };
};
modules['x12'] = function (module, exports, require, __dirname) {
// Minimal ANSI X12 004010 envelope writer and parser.
'use strict';

const ELEMENT = '*';
const COMPONENT = '>';
const SEGMENT = '~';

// Data must never contain a delimiter, or the document breaks apart.
function clean(value) {
  return String(value ?? '')
    .replace(/[*~>\r\n\t]/g, ' ')
    .replace(/[^\x20-\x7e]/g, '?')
    .trim();
}

function segment(id, ...elements) {
  const parts = elements.map(clean);
  while (parts.length && parts[parts.length - 1] === '') parts.pop();
  return [id, ...parts].join(ELEMENT);
}

const pad = (value, width) => clean(value).slice(0, width).padEnd(width, ' ');
const zeros = (value, width) => String(value).padStart(width, '0');

const yyyymmdd = (iso) => iso.replaceAll('-', '');

/**
 * Wrap one transaction set in ST/SE, GS/GE and ISA/IEA.
 * `body` is the list of segments between ST and SE.
 */
function interchange({ type, functionalId, control, sender, receiver, date, time = '0600', body }) {
  const setControl = zeros(control, 4);
  const transaction = [segment('ST', type, setControl), ...body];
  transaction.push(segment('SE', transaction.length + 1, setControl));

  // ISA is fixed width, so it is assembled without trimming its blank fields.
  const isa = [
    'ISA', '00', ' '.repeat(10), '00', ' '.repeat(10),
    'ZZ', pad(sender, 15), 'ZZ', pad(receiver, 15),
    yyyymmdd(date).slice(2), time, 'U', '00401', zeros(control, 9), '0', 'T', COMPONENT,
  ].join(ELEMENT);

  const segments = [
    isa,
    segment('GS', functionalId, sender, receiver, yyyymmdd(date), time, control, 'X', '004010'),
    ...transaction,
    segment('GE', 1, control),
    segment('IEA', 1, zeros(control, 9)),
  ];
  return segments.join(`${SEGMENT}\n`) + `${SEGMENT}\n`;
}

/** Split text into segments of elements, reading the delimiters from ISA. */
function parse(text) {
  if (!text.startsWith('ISA') || text.length < 106) {
    throw new Error('Not an X12 interchange: ISA header missing or short');
  }
  const element = text[3];
  const component = text[104];
  const terminator = text[105];
  const segments = text
    .split(terminator)
    .map((s) => s.replace(/^[\r\n]+/, ''))
    .filter((s) => s.length > 0)
    .map((s) => s.split(element));
  return { element, component, terminator, segments };
}

module.exports = { clean, segment, interchange, parse, yyyymmdd, zeros, ELEMENT, COMPONENT, SEGMENT };
};
modules['validate'] = function (module, exports, require, __dirname) {
// Syntax and content checks for one interchange holding one transaction set.
'use strict';

const { parse } = require('./x12');
const { toUnits, lineCents } = require('./money');

const REQUIRED = {
  850: ['BEG', 'N1', 'PO1', 'CTT'],
  856: ['BSN', 'HL', 'PRF', 'LIN', 'SN1', 'CTT'],
  810: ['BIG', 'N1', 'IT1', 'TDS', 'CTT'],
};
const FUNCTIONAL_ID = { 850: 'PO', 856: 'SH', 810: 'IN' };

// Element positions that must hold a real date or a whole number.
const DATES = { BEG: [5], DTM: [2], BSN: [3], BIG: [1, 3], PRF: [4], GS: [4] };
const QUANTITIES = { PO1: [2], SN1: [2], IT1: [2] };
const PRICES = { PO1: [4], IT1: [4] };

function isDate(value) {
  const match = /^(\d{4})(\d{2})(\d{2})$/.exec(value);
  if (!match) return false;
  const [y, m, d] = [Number(match[1]), Number(match[2]), Number(match[3])];
  const date = new Date(Date.UTC(y, m - 1, d));
  return date.getUTCFullYear() === y && date.getUTCMonth() === m - 1 && date.getUTCDate() === d;
}

/** Returns { type, errors: [{ code, message }], segments }. */
function validate(text) {
  const errors = [];
  const fail = (code, message) => errors.push({ code, message });
  let segments;
  try {
    ({ segments } = parse(text));
  } catch (error) {
    return { type: null, errors: [{ code: 'ENV-ISA', message: error.message }], segments: [] };
  }

  const ids = segments.map((s) => s[0]);
  const find = (id) => segments[ids.indexOf(id)];
  const isa = segments[0];
  if (isa.length !== 17) fail('ENV-ISA', `ISA has ${isa.length - 1} elements, expected 16`);

  const [gs, st, se, ge, iea] = ['GS', 'ST', 'SE', 'GE', 'IEA'].map(find);
  for (const [name, value] of Object.entries({ GS: gs, ST: st, SE: se, GE: ge, IEA: iea })) {
    if (!value) fail('ENV-MISSING', `${name} segment is missing`);
  }
  if (!st || !se || !gs || !ge || !iea) return { type: st ? st[1] : null, errors, segments };

  const type = st[1];
  const between = ids.indexOf('SE') - ids.indexOf('ST') + 1;
  if (Number(se[1]) !== between) fail('ENV-SE-COUNT', `SE01 says ${se[1]} segments, there are ${between}`);
  if (se[2] !== st[2]) fail('ENV-ST-CONTROL', `SE02 ${se[2]} does not match ST02 ${st[2]}`);
  if (Number(ge[1]) !== ids.filter((id) => id === 'ST').length) fail('ENV-GE-COUNT', 'GE01 does not match set count');
  if (ge[2] !== gs[6]) fail('ENV-GS-CONTROL', `GE02 ${ge[2]} does not match GS06 ${gs[6]}`);
  if (Number(iea[1]) !== ids.filter((id) => id === 'GS').length) fail('ENV-IEA-COUNT', 'IEA01 does not match group count');
  if (iea[2] !== isa[13]) fail('ENV-ISA-CONTROL', `IEA02 ${iea[2]} does not match ISA13 ${isa[13]}`);

  if (!REQUIRED[type]) {
    fail('SET-TYPE', `Unsupported transaction set ${type}`);
    return { type, errors, segments };
  }
  if (gs[1] !== FUNCTIONAL_ID[type]) fail('SET-GROUP', `GS01 ${gs[1]} is wrong for ${type}`);
  for (const id of REQUIRED[type]) {
    if (!ids.includes(id)) fail('SET-REQUIRED', `${type} needs a ${id} segment`);
  }

  for (const s of segments) {
    for (const i of DATES[s[0]] ?? []) {
      if (!isDate(s[i] ?? '')) fail('ELEM-DATE', `${s[0]}0${i} is not a date: ${s[i]}`);
    }
    for (const i of QUANTITIES[s[0]] ?? []) {
      if (!/^\d+$/.test(s[i] ?? '') || Number(s[i]) <= 0) fail('ELEM-QTY', `${s[0]}0${i} is not a quantity: ${s[i]}`);
    }
    for (const i of PRICES[s[0]] ?? []) {
      const units = toUnits(s[i]);
      if (units === null || units < 0) fail('ELEM-PRICE', `${s[0]}0${i} is not a price: ${s[i]}`);
    }
  }

  const ctt = find('CTT');
  const lineId = { 850: 'PO1', 856: 'HL', 810: 'IT1' }[type];
  const count = ids.filter((id) => id === lineId).length;
  if (ctt && Number(ctt[1]) !== count) fail('SET-CTT', `CTT01 says ${ctt[1]}, found ${count} ${lineId} segments`);
  if (type === '850' && ctt && ctt[2]) {
    const hash = segments.filter((s) => s[0] === 'PO1').reduce((sum, s) => sum + Number(s[2]), 0);
    if (Number(ctt[2]) !== hash) fail('SET-HASH', `CTT02 says ${ctt[2]}, quantities add to ${hash}`);
  }

  if (type === '810') {
    const tds = find('TDS');
    const lines = segments.filter((s) => s[0] === 'IT1' && toUnits(s[4]) !== null);
    const sum = lines.reduce((total, s) => total + lineCents(Number(s[2]), s[4]), 0);
    if (tds && Number(tds[1]) !== sum) fail('SET-TDS', `TDS01 says ${tds[1]} cents, lines add to ${sum}`);
  }

  if (type === '856') {
    const seen = new Set();
    const parents = { S: null, O: 'S', I: 'O' };
    const level = {};
    for (const s of segments.filter((x) => x[0] === 'HL')) {
      const [, id, parent, code] = s;
      if (seen.has(id)) fail('SET-HL', `HL id ${id} repeats`);
      if (parent && !seen.has(parent)) fail('SET-HL', `HL ${id} points to missing parent ${parent}`);
      if (!(code in parents) || (parent ? level[parent] : null) !== parents[code]) {
        fail('SET-HL', `HL ${id} level ${code} is in the wrong place`);
      }
      seen.add(id);
      level[id] = code;
    }
  }
  return { type, errors, segments };
}

module.exports = { validate, isDate };
};
modules['documents'] = function (module, exports, require, __dirname) {
// Build the three documents of the purchase cycle.
'use strict';

const { segment, interchange, yyyymmdd } = require('./x12');
const { lineCents } = require('./money');

const partyId = (vendor) => `V${vendor.id}`;

/** 850 Purchase Order: buyer to vendor. */
function build850(order, buyer, control) {
  const { vendor, lines } = order;
  const body = [
    segment('BEG', '00', 'SA', order.poNumber, '', yyyymmdd(order.orderDate)),
    segment('CUR', 'BY', 'USD'),
    segment('REF', 'VR', vendor.id),
    segment('DTM', '002', yyyymmdd(lines.map((l) => l.dueDate).sort()[0])),
    segment('N1', 'BY', buyer.name, '92', buyer.id),
    segment('N1', 'SE', vendor.name, '92', vendor.id),
    segment('N3', vendor.street),
    segment('N4', vendor.city, vendor.region, vendor.postalCode, vendor.country),
  ];
  for (const l of lines) {
    body.push(segment('PO1', l.line, l.quantity, l.uom, l.unitPrice, 'PE', 'BP', l.item));
    body.push(segment('PID', 'F', '', '', '', l.description));
  }
  body.push(segment('CTT', lines.length, lines.reduce((sum, l) => sum + l.quantity, 0)));
  return interchange({
    type: '850', functionalId: 'PO', control, sender: 'ADVWORKS', receiver: partyId(vendor),
    date: order.orderDate, body,
  });
}

/** 856 Advance Ship Notice: vendor to buyer, shipment > order > item. */
function build856(order, buyer, control) {
  const { vendor } = order;
  const shipped = order.lines.filter((l) => l.receivedQuantity > 0);
  const body = [
    segment('BSN', '00', `SH${order.poNumber}`, yyyymmdd(order.shipDate), '0600', '0001'),
    segment('HL', '1', '', 'S'),
    segment('DTM', '011', yyyymmdd(order.shipDate)),
    segment('N1', 'SF', vendor.name, '92', vendor.id),
    segment('N1', 'ST', buyer.name, '92', buyer.id),
    segment('HL', '2', '1', 'O'),
    segment('PRF', order.poNumber, '', '', yyyymmdd(order.orderDate)),
  ];
  shipped.forEach((l, index) => {
    body.push(segment('HL', index + 3, '2', 'I'));
    body.push(segment('LIN', l.line, 'BP', l.item));
    body.push(segment('SN1', l.line, l.receivedQuantity, l.uom));
  });
  body.push(segment('CTT', shipped.length + 2));
  return interchange({
    type: '856', functionalId: 'SH', control, sender: partyId(vendor), receiver: 'ADVWORKS',
    date: order.shipDate, body,
  });
}

/** 810 Invoice: vendor bills what it shipped, at the ordered price. */
function build810(order, buyer, control) {
  const { vendor } = order;
  const billed = order.lines.filter((l) => l.receivedQuantity > 0);
  const body = [
    segment('BIG', yyyymmdd(order.shipDate), `IN${order.poNumber}`, yyyymmdd(order.orderDate), order.poNumber),
    segment('N1', 'RE', vendor.name, '92', vendor.id),
    segment('N1', 'BT', buyer.name, '92', buyer.id),
  ];
  let total = 0;
  for (const l of billed) {
    body.push(segment('IT1', l.line, l.receivedQuantity, l.uom, l.unitPrice, 'PE', 'BP', l.item));
    total += lineCents(l.receivedQuantity, l.unitPrice);
  }
  body.push(segment('TDS', total)); // two implied decimals
  body.push(segment('CTT', billed.length));
  return interchange({
    type: '810', functionalId: 'IN', control, sender: partyId(vendor), receiver: 'ADVWORKS',
    date: order.shipDate, body,
  });
}

module.exports = { build850, build856, build810 };
};
modules['match'] = function (module, exports, require, __dirname) {
// Three-way match: what was ordered, what was shipped, what was billed.
'use strict';

const { toUnits } = require('./money');

const bySegment = (document, id) => document.segments.filter((s) => s[0] === id);

function readOrder(document) {
  const po = bySegment(document, 'BEG')[0]?.[3];
  const lines = new Map();
  for (const s of bySegment(document, 'PO1')) {
    lines.set(s[1], { quantity: Number(s[2]), price: toUnits(s[4]), item: s[7] });
  }
  return { po, lines };
}

function readShipment(document) {
  const po = bySegment(document, 'PRF')[0]?.[1];
  const items = bySegment(document, 'LIN');
  const quantities = bySegment(document, 'SN1');
  const lines = new Map();
  items.forEach((s, i) => lines.set(s[1], { item: s[3], quantity: Number(quantities[i]?.[2]) }));
  return { po, lines };
}

function readInvoice(document) {
  const po = bySegment(document, 'BIG')[0]?.[4];
  const lines = new Map();
  for (const s of bySegment(document, 'IT1')) {
    lines.set(s[1], { quantity: Number(s[2]), price: toUnits(s[4]), item: s[7] });
  }
  return { po, lines };
}

/**
 * Compare validated documents. `shipment` and `invoice` may be null. `accepted`
 * maps PO line to the quantity that passed receiving inspection, from the ERP.
 */
function threeWayMatch(order, shipment, invoice, accepted = null) {
  const exceptions = [];
  const add = (code, po, line, message) => exceptions.push({ code, po, line, message });
  const o = readOrder(order);

  const s = shipment ? readShipment(shipment) : null;
  if (s && s.po !== o.po) add('MATCH-PO', o.po, '', `856 refers to PO ${s.po}`);
  const i = invoice ? readInvoice(invoice) : null;
  if (i && i.po !== o.po) add('MATCH-PO', o.po, '', `810 refers to PO ${i.po}`);

  if (s) {
    for (const [line, ordered] of o.lines) {
      const sent = s.lines.get(line);
      if (!sent) add('SHIP-NONE', o.po, line, `Nothing shipped of ${ordered.quantity}`);
      else if (sent.quantity < ordered.quantity) {
        add('SHIP-SHORT', o.po, line, `Shipped ${sent.quantity} of ${ordered.quantity}`);
      } else if (sent.quantity > ordered.quantity) {
        add('SHIP-OVER', o.po, line, `Shipped ${sent.quantity} of ${ordered.quantity}`);
      }
      if (sent && sent.item !== ordered.item) add('SHIP-ITEM', o.po, line, `Shipped ${sent.item}, ordered ${ordered.item}`);
    }
    for (const line of s.lines.keys()) {
      if (!o.lines.has(line)) add('SHIP-LINE', o.po, line, 'Shipped a line that was not ordered');
    }
  }

  if (i) {
    for (const [line, billed] of i.lines) {
      const ordered = o.lines.get(line);
      if (!ordered) {
        add('BILL-LINE', o.po, line, 'Billed a line that was not ordered');
        continue;
      }
      if (billed.item !== ordered.item) add('BILL-ITEM', o.po, line, `Billed ${billed.item}, ordered ${ordered.item}`);
      if (billed.price !== ordered.price) {
        add('BILL-PRICE', o.po, line, `Billed at ${billed.price / 10000}, ordered at ${ordered.price / 10000}`);
      }
      const shipped = s ? (s.lines.get(line)?.quantity ?? 0) : null;
      if (shipped !== null && billed.quantity > shipped) {
        add('BILL-OVER-SHIPPED', o.po, line, `Billed ${billed.quantity}, shipped ${shipped}`);
      }
      if (billed.quantity > ordered.quantity) {
        add('BILL-OVER-ORDERED', o.po, line, `Billed ${billed.quantity}, ordered ${ordered.quantity}`);
      }
      if (accepted?.has(line) && billed.quantity > accepted.get(line)) {
        add('BILL-REJECTED', o.po, line, `Billed ${billed.quantity}, ${accepted.get(line)} passed inspection`);
      }
    }
  }
  return exceptions;
}

module.exports = { threeWayMatch };
};
modules['inject'] = function (module, exports, require, __dirname) {
// Damage inbound documents in known ways to measure what the checks catch.
'use strict';

/** Small seeded generator, so a run can be repeated exactly. */
function random(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Replace element `index` of the first segment `id` using `change`. */
function edit(text, id, index, change) {
  const lines = text.split('\n');
  const at = lines.findIndex((l) => l.startsWith(`${id}*`));
  if (at < 0) return null;
  const parts = lines[at].slice(0, -1).split('*');
  if (parts[index] === undefined) return null;
  parts[index] = change(parts[index]);
  lines[at] = `${parts.join('*')}~`;
  return lines.join('\n');
}

const drop = (text, id) => text.split('\n').filter((l) => !l.startsWith(`${id}*`)).join('\n');

// name, document it applies to, expected to be caught, how to apply it
const ERRORS = [
  ['segment count wrong', '810', true, (t) => edit(t, 'SE', 1, (v) => String(Number(v) + 1))],
  ['set control number mismatch', '856', true, (t) => edit(t, 'SE', 2, () => '9999')],
  ['interchange control mismatch', '810', true, (t) => edit(t, 'IEA', 2, () => '000000000')],
  ['trailer missing', '856', true, (t) => drop(t, 'IEA')],
  ['line count wrong', '856', true, (t) => edit(t, 'CTT', 1, (v) => String(Number(v) + 2))],
  ['invoice total wrong', '810', true, (t) => edit(t, 'TDS', 1, (v) => String(Number(v) + 10000))],
  ['header segment missing', '810', true, (t) => drop(t, 'BIG')],
  ['impossible date', '856', true, (t) => edit(t, 'DTM', 2, () => '20250230')],
  ['quantity not a number', '856', true, (t) => edit(t, 'SN1', 2, () => 'TEN')],
  ['price raised', '810', true, (t) => edit(t, 'IT1', 4, (v) => (Number(v) * 1.1).toFixed(4))],
  ['billed more than shipped', '810', true, (t) => edit(t, 'IT1', 2, (v) => String(Number(v) + 5))],
  ['unknown item billed', '810', true, (t) => edit(t, 'IT1', 7, () => 'ZZ-0000')],
  ['wrong purchase order', '810', true, (t) => edit(t, 'BIG', 4, (v) => `${v}9`)],
  ['fewer units shipped than sent', '856', true, (t) => edit(t, 'SN1', 2, (v) => String(Math.max(1, Number(v) - 1)))],
  ['vendor name misspelt', '810', false, (t) => edit(t, 'N1', 2, (v) => `${v}x`)],
];

module.exports = { ERRORS, random, edit, drop };
};
modules['run'] = function (module, exports, require, __dirname) {
// Generate the documents, check them, match them, and test the checks.
'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { build850, build856, build810 } = require('./lib/documents');
const { validate } = require('./lib/validate');
const { threeWayMatch } = require('./lib/match');
const { ERRORS, random } = require('./lib/inject');

const OUT = path.join(__dirname, '..', 'outputs', 'edi');
const PER_ERROR = 5;
const SEED = 20261225;

function generate({ buyer, orders }) {
  let control = 0;
  return orders.map((order) => {
    const documents = {};
    documents['850'] = build850(order, buyer, ++control);
    const shipped = order.isReceived && order.lines.some((l) => l.receivedQuantity > 0);
    if (shipped) {
      documents['856'] = build856(order, buyer, ++control);
      documents['810'] = build810(order, buyer, ++control);
    }
    // Goods receipt is the buyer's own record, not an EDI document.
    const accepted = shipped
      ? new Map(order.lines.map((l) => [String(l.line), l.receivedQuantity - l.rejectedQuantity]))
      : null;
    return { po: order.poNumber, documents, accepted };
  });
}

/** All findings for one order: syntax errors per document, then the match. */
function check(documents, accepted = null) {
  const parsed = {};
  const findings = [];
  for (const [type, text] of Object.entries(documents)) {
    parsed[type] = validate(text);
    for (const e of parsed[type].errors) findings.push({ code: e.code, document: type, line: '', message: e.message });
  }
  if (parsed['850'] && (parsed['856'] || parsed['810'])) {
    for (const e of threeWayMatch(parsed['850'], parsed['856'] ?? null, parsed['810'] ?? null, accepted)) {
      findings.push({ code: e.code, document: 'match', line: e.line, message: e.message });
    }
  }
  return findings;
}

const signature = (f) => `${f.code}|${f.document}|${f.line}|${f.message}`;

/** Damage a sample of inbound documents and count what gets noticed. */
function measureDetection(sets) {
  const next = random(SEED);
  const candidates = sets.filter((s) => s.documents['810'] && s.documents['856']);
  const results = [];
  let cursor = 0;
  const order = candidates.map((c) => [next(), c]).sort((a, b) => a[0] - b[0]).map(([, c]) => c);
  for (const [name, type, expected, apply] of ERRORS) {
    let applied = 0;
    let caught = 0;
    while (applied < PER_ERROR && cursor < order.length) {
      const set = order[cursor++];
      const damaged = apply(set.documents[type]);
      if (damaged === null || damaged === set.documents[type]) continue;
      const before = new Set(check(set.documents, set.accepted).map(signature));
      const after = check({ ...set.documents, [type]: damaged }, set.accepted);
      applied += 1;
      if (after.some((f) => !before.has(signature(f)))) caught += 1;
    }
    results.push({ error: name, document: type, expectedToCatch: expected, injected: applied, caught });
  }
  return results;
}

const csv = (rows, columns) =>
  [columns.join(','), ...rows.map((r) => columns.map((c) => `"${String(r[c] ?? '').replaceAll('"', '""')}"`).join(','))]
    .join('\n') + '\n';

function main() {
  const input = JSON.parse(fs.readFileSync(path.join(OUT, 'purchase_orders.json'), 'utf8'));
  const sets = generate(input);

  for (const type of ['850', '856', '810']) {
    const folder = path.join(OUT, type);
    fs.rmSync(folder, { recursive: true, force: true });
    fs.mkdirSync(folder, { recursive: true });
  }
  const counts = { '850': 0, '856': 0, '810': 0 };
  const findings = [];
  for (const set of sets) {
    for (const [type, text] of Object.entries(set.documents)) {
      fs.writeFileSync(path.join(OUT, type, `PO${set.po}.edi`), text);
      counts[type] += 1;
    }
    for (const f of check(set.documents, set.accepted)) findings.push({ po: set.po, ...f });
  }

  const byCode = {};
  for (const f of findings) byCode[f.code] = (byCode[f.code] ?? 0) + 1;
  const detection = measureDetection(sets);
  const summary = {
    documents: counts,
    syntaxErrorsInGeneratedDocuments: findings.filter((f) => f.document !== 'match').length,
    matchExceptions: findings.filter((f) => f.document === 'match').length,
    exceptionsByCode: byCode,
    ordersMatched: sets.filter((s) => s.documents['810']).length,
    ordersMatchedClean: sets.filter((s) => s.documents['810'] && !findings.some((f) => f.po === s.po)).length,
    injected: detection.reduce((n, r) => n + r.injected, 0),
    caught: detection.reduce((n, r) => n + r.caught, 0),
    detection,
  };
  fs.writeFileSync(path.join(OUT, 'summary.json'), JSON.stringify(summary, null, 2));
  fs.writeFileSync(path.join(OUT, 'exceptions.csv'), csv(findings, ['po', 'line', 'code', 'document', 'message']));
  console.log(JSON.stringify({ ...summary, detection: undefined }, null, 2));
  for (const r of detection) {
    console.log(`  ${r.error.padEnd(32)} ${r.document}  ${r.caught}/${r.injected}${r.expectedToCatch ? '' : '  (not expected)'}`);
  }
  if (summary.syntaxErrorsInGeneratedDocuments > 0) process.exitCode = 1;
}

if (require.main === module) main();

module.exports = { generate, check, measureDetection };
};
return { ...require('run'), ...require('validate'), ...require('inject'), ...require('match') };
})();
