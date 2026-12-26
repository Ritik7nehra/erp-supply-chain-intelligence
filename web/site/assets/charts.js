/* Small chart kit: stat tiles, lines, bars, intervals, a map and tables.
   All text from data goes in with textContent. */
'use strict';

const NS = 'http://www.w3.org/2000/svg';

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === 'class') node.className = value;
    else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function svg(tag, attrs = {}, text) {
  const node = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

const fmt = {
  money: (v) => '$' + fmt.compact(v),
  dollars: (v) => '$' + Math.round(v).toLocaleString('en-US'),
  compact(v) {
    const size = Math.abs(v);
    if (size >= 1e9) return (v / 1e9).toFixed(2) + 'B';
    if (size >= 1e6) return (v / 1e6).toFixed(size >= 1e7 ? 1 : 2) + 'M';
    if (size >= 1e4) return (v / 1e3).toFixed(size >= 1e5 ? 0 : 1) + 'K';
    return Number(v.toFixed(size < 10 ? 2 : 0)).toLocaleString('en-US');
  },
  int: (v) => Math.round(v).toLocaleString('en-US'),
  pct: (v, digits = 1) => v.toFixed(digits) + '%',
  num: (v, digits = 2) => v.toFixed(digits),
};

const tooltip = {
  show(event, title, rows) {
    const box = document.getElementById('tooltip');
    box.replaceChildren(el('div', { class: 'muted' }, title));
    for (const row of rows) {
      const name = el('span', { class: 'muted' });
      if (row.color) {
        const key = el('i');
        key.style.background = row.color;
        name.append(key);
      }
      name.append(row.name || '');
      box.append(el('div', { class: 'row' }, name, el('b', {}, row.value)));
    }
    box.hidden = false;
    const { width, height } = box.getBoundingClientRect();
    const x = event.clientX + 14 + width > window.innerWidth ? event.clientX - width - 14 : event.clientX + 14;
    const y = Math.min(event.clientY + 14, window.innerHeight - height - 8);
    box.style.left = x + 'px';
    box.style.top = y + 'px';
  },
  hide() { document.getElementById('tooltip').hidden = true; },
};

/* Keyboard focus shows the same readout as hovering. */
function hover(node, title, rows) {
  node.setAttribute('tabindex', '0');
  node.setAttribute('aria-label', title + ': ' + rows.map((r) => `${r.name || ''} ${r.value}`).join(', '));
  node.addEventListener('pointermove', (e) => tooltip.show(e, title, rows));
  node.addEventListener('pointerleave', tooltip.hide);
  node.addEventListener('focus', () => {
    const box = node.getBoundingClientRect();
    tooltip.show({ clientX: box.right, clientY: box.top }, title, rows);
  });
  node.addEventListener('blur', tooltip.hide);
}

function ticks(min, max, count = 5) {
  const span = max - min || 1;
  const raw = span / count;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s >= raw);
  const out = [];
  for (let v = Math.floor(min / step) * step; v <= max + step * 0.999; v += step) out.push(Number(v.toFixed(10)));
  return out;
}

function table(headers, rows) {
  const state = { column: null, direction: 1 };
  const body = el('tbody');
  const numeric = headers.map((_, i) => rows.every((r) => typeof r[i] === 'number' || r[i] === null || r[i] === ''));
  const draw = () => {
    const sorted = [...rows];
    if (state.column !== null) {
      sorted.sort((a, b) => {
        const x = a[state.column];
        const y = b[state.column];
        return (x > y ? 1 : x < y ? -1 : 0) * state.direction;
      });
    }
    body.replaceChildren(...sorted.map((r) => el('tr', {}, r.map((v, i) => el(
      'td', numeric[i] ? { class: 'num' } : {},
      v === null ? '' : typeof v === 'number' ? v.toLocaleString('en-US', { maximumFractionDigits: 4 }) : v,
    )))));
  };
  const head = el('tr', {}, headers.map((h, i) => el('th', {
    class: numeric[i] ? 'num' : '',
    onclick: () => {
      state.direction = state.column === i ? -state.direction : 1;
      state.column = i;
      draw();
    },
  }, h)));
  draw();
  return el('div', { class: 'table-wrap' }, el('table', {}, el('thead', {}, head), body));
}

/* Charts are drawn once the whole view is in the page, when card widths are final. */
const pending = [];
const flush = () => pending.splice(0).forEach((draw) => draw());

/* A card with a chart and, behind a button, the same numbers as a table. */
function card(parent, { title, subtitle, wide, legend, chart, data, note }) {
  const host = el('div');
  const node = el('section', { class: wide ? 'card wide' : 'card' });
  const head = el('div', { class: 'card-head' },
    el('div', {}, el('h2', {}, title), subtitle ? el('p', { class: 'muted' }, subtitle) : null));
  node.append(head);
  if (legend) {
    node.append(el('div', { class: 'legend' }, legend.map((item) => {
      const key = el('i', item.dot ? { class: 'dot' } : {});
      key.style.background = item.color;
      return el('span', {}, key, item.name);
    })));
  }
  node.append(host);
  if (note) node.append(el('p', { class: 'note-block' }, note));
  parent.append(node);
  let showTable = !chart;
  const draw = () => {
    host.replaceChildren();
    if (showTable) host.append(table(data.headers, data.rows));
    else chart(host, host.clientWidth || 600);
  };
  if (chart && data) {
    const button = el('button', { type: 'button', class: 'ghost' }, 'Table');
    button.addEventListener('click', () => {
      showTable = !showTable;
      button.textContent = showTable ? 'Chart' : 'Table';
      draw();
    });
    head.append(button);
  }
  pending.push(draw);
  return node;
}

function tile(parent, { label, value, note, good, hero }) {
  parent.append(el('div', { class: hero ? 'tile hero' : 'tile' },
    el('div', { class: 'label' }, label), el('div', { class: 'value' }, value),
    note ? el('div', { class: good ? 'note up' : 'note' }, note) : null));
}

function lineChart(host, width, { x, series, format = fmt.compact, height = 260, zero = true }) {
  const margin = { left: 54, right: 14, top: 8, bottom: 24 };
  const w = width - margin.left - margin.right;
  const h = height - margin.top - margin.bottom;
  const all = series.flatMap((s) => s.values).filter((v) => v !== null);
  const marks = ticks(zero ? 0 : Math.min(...all), Math.max(...all), 4);
  const low = marks[0];
  const high = marks[marks.length - 1];
  const px = (i) => margin.left + (x.length === 1 ? w / 2 : (i * w) / (x.length - 1));
  const py = (v) => margin.top + h - ((v - low) / (high - low)) * h;
  const root = svg('svg', { width, height, viewBox: `0 0 ${width} ${height}`, role: 'img' });
  for (const mark of marks) {
    root.append(svg('line', { class: mark === 0 ? 'axisline' : 'gridline', x1: margin.left, x2: width - margin.right, y1: py(mark), y2: py(mark) }));
    root.append(svg('text', { x: margin.left - 6, y: py(mark) + 4, 'text-anchor': 'end' }, format(mark)));
  }
  const every = Math.max(1, Math.ceil(x.length / Math.max(2, Math.floor(w / 80))));
  x.forEach((label, i) => {
    if (i % every === 0 && px(i) < width - 30) root.append(svg('text', { x: px(i), y: height - 6, 'text-anchor': 'middle' }, label));
  });
  for (const s of series) {
    let path = '';
    s.values.forEach((v, i) => {
      if (v === null) return;
      path += `${path && s.values[i - 1] !== null ? 'L' : 'M'}${px(i).toFixed(1)},${py(v).toFixed(1)}`;
    });
    root.append(svg('path', { d: path, fill: 'none', stroke: s.color, 'stroke-width': 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }));
  }
  const cross = svg('line', { class: 'axisline', y1: margin.top, y2: margin.top + h, visibility: 'hidden' });
  const catcher = svg('rect', { x: margin.left, y: margin.top, width: w, height: h, fill: 'transparent' });
  const readout = (event, i) => {
    cross.setAttribute('x1', px(i));
    cross.setAttribute('x2', px(i));
    cross.setAttribute('visibility', 'visible');
    tooltip.show(event, x[i], series.filter((s) => s.values[i] !== null)
      .map((s) => ({ name: s.name, value: format(s.values[i]), color: s.color })));
  };
  catcher.addEventListener('pointermove', (event) => {
    const box = root.getBoundingClientRect();
    const at = ((event.clientX - box.left) * (width / box.width) - margin.left) / w;
    readout(event, Math.max(0, Math.min(x.length - 1, Math.round(at * (x.length - 1)))));
  });
  catcher.addEventListener('pointerleave', () => { cross.setAttribute('visibility', 'hidden'); tooltip.hide(); });
  root.append(cross, catcher);
  host.append(root);
}

/* A bar with a rounded data end and a square base. */
function barPath(x, y, length, thickness, radius = 4) {
  const r = Math.min(radius, length, thickness / 2);
  return `M${x},${y}H${x + length - r}Q${x + length},${y} ${x + length},${y + r}V${y + thickness - r}`
    + `Q${x + length},${y + thickness} ${x + length - r},${y + thickness}H${x}Z`;
}

function barChart(host, width, { rows, format = fmt.compact, color = 'var(--s1)', max }) {
  const longest = Math.max(...rows.map((r) => r.label.length), 4);
  const left = Math.min(Math.max(70, longest * 6.4 + 8), width * 0.45);
  const right = 70;
  const band = 26;
  const height = rows.length * band + 4;
  const top = max || Math.max(...rows.map((r) => r.value), 1e-9);
  const scale = (v) => (Math.max(v, 0) / top) * (width - left - right);
  const root = svg('svg', { width, height, viewBox: `0 0 ${width} ${height}`, role: 'img' });
  const fits = Math.floor((left - 8) / 6.4);
  rows.forEach((row, i) => {
    const y = i * band + 4;
    const label = row.label.length > fits ? row.label.slice(0, fits - 1) + '…' : row.label;
    root.append(svg('text', { x: left - 8, y: y + 13, 'text-anchor': 'end' }, label));
    const length = scale(row.value);
    if (length > 0) root.append(svg('path', { d: barPath(left, y, length, 18), fill: row.color || color }));
    root.append(svg('text', { class: 'value', x: left + length + 6, y: y + 13 }, format(row.value)));
    const hit = svg('rect', { x: 0, y: y - 4, width, height: band, fill: 'transparent' });
    hover(hit, row.label, row.detail || [{ value: format(row.value) }]);
    root.append(hit);
  });
  root.append(svg('line', { class: 'axisline', x1: left, x2: left, y1: 0, y2: height }));
  host.append(root);
}

/* Point estimates with 95% intervals around a zero line. */
function intervalChart(host, width, { rows, format = fmt.num }) {
  const left = 110;
  const right = 50;
  const band = 30;
  const height = rows.length * band + 26;
  const low = Math.min(0, ...rows.map((r) => r.low));
  const high = Math.max(0, ...rows.map((r) => r.high));
  const marks = ticks(low, high, 5);
  const a = marks[0];
  const b = marks[marks.length - 1];
  const px = (v) => left + ((v - a) / (b - a)) * (width - left - right);
  const root = svg('svg', { width, height, viewBox: `0 0 ${width} ${height}`, role: 'img' });
  for (const mark of marks) {
    root.append(svg('line', { class: mark === 0 ? 'axisline' : 'gridline', x1: px(mark), x2: px(mark), y1: 0, y2: rows.length * band }));
    root.append(svg('text', { x: px(mark), y: height - 8, 'text-anchor': 'middle' }, String(mark)));
  }
  rows.forEach((row, i) => {
    const y = i * band + band / 2;
    root.append(svg('text', { x: left - 10, y: y + 4, 'text-anchor': 'end' }, row.label));
    root.append(svg('line', { x1: px(row.low), x2: px(row.high), y1: y, y2: y, stroke: 'var(--s1)', 'stroke-width': 2, 'stroke-linecap': 'round' }));
    root.append(svg('circle', { cx: px(row.value), cy: y, r: 5, fill: 'var(--s1)', stroke: 'var(--surface)', 'stroke-width': 2 }));
    root.append(svg('text', { class: 'value', x: width - right + 8, y: y + 4 }, format(row.value)));
    const hit = svg('rect', { x: 0, y: y - band / 2, width, height: band, fill: 'transparent' });
    hover(hit, row.label, row.detail);
    root.append(hit);
  });
  host.append(root);
}

/* World map with proportional circles; the pointer picks the nearest circle. */
function mapChart(host, width, { world, layers, view }) {
  const [west, east, south, north] = view;
  const height = Math.round(Math.min(560, Math.max(280, width * 0.52)));
  const scale = Math.min(width / (east - west), height / (north - south));
  const offsetX = (width - (east - west) * scale) / 2;
  const offsetY = (height - (north - south) * scale) / 2;
  const project = (lon, lat) => [offsetX + (lon - west) * scale, offsetY + (north - lat) * scale];
  const root = svg('svg', { width, height, viewBox: `0 0 ${width} ${height}`, role: 'img' });
  for (const country of world) {
    let path = '';
    for (const ring of country.rings) {
      path += 'M' + ring.map(([lon, lat]) => project(lon, lat).map((v) => v.toFixed(1)).join(',')).join('L') + 'Z';
    }
    root.append(svg('path', { d: path, fill: 'var(--land)', stroke: 'var(--surface)', 'stroke-width': 0.8 }));
  }
  const placed = [];
  for (const layer of layers) {
    const top = Math.max(...layer.points.map((p) => p.value), 1);
    for (const point of [...layer.points].sort((p, q) => q.value - p.value)) {
      const [x, y] = project(point.lon, point.lat);
      if (x < 0 || y < 0 || x > width || y > height) continue;
      const radius = 4 + 14 * Math.sqrt(point.value / top);
      root.append(svg('circle', { cx: x.toFixed(1), cy: y.toFixed(1), r: radius.toFixed(1), fill: layer.color, 'fill-opacity': 0.72, stroke: 'var(--surface)', 'stroke-width': 1.5 }));
      placed.push({ x, y, radius, point, layer });
    }
  }
  const marker = svg('circle', { fill: 'none', stroke: 'var(--ink)', 'stroke-width': 1.5, visibility: 'hidden' });
  root.append(marker);
  root.addEventListener('pointermove', (event) => {
    const box = root.getBoundingClientRect();
    const mx = (event.clientX - box.left) * (width / box.width);
    const my = (event.clientY - box.top) * (height / box.height);
    let best = null;
    for (const item of placed) {
      const distance = Math.hypot(item.x - mx, item.y - my);
      if (distance <= Math.max(12, item.radius) && (!best || distance < best.distance)) best = { ...item, distance };
    }
    if (!best) {
      marker.setAttribute('visibility', 'hidden');
      tooltip.hide();
      return;
    }
    marker.setAttribute('cx', best.x);
    marker.setAttribute('cy', best.y);
    marker.setAttribute('r', best.radius + 2);
    marker.setAttribute('visibility', 'visible');
    tooltip.show(event, best.point.title, best.point.detail);
  });
  root.addEventListener('pointerleave', () => { marker.setAttribute('visibility', 'hidden'); tooltip.hide(); });
  host.append(root);
}
