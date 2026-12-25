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
