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
