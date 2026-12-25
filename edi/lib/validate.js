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
