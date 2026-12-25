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
