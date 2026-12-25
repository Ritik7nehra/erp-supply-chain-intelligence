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
