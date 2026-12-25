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
