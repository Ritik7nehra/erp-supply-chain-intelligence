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
