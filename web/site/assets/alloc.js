/* The stock split from pipeline/allocate.py, so the page can work it out for any amount of stock.
   web/test checks it against the pipeline's own worked example. */
'use strict';

// In a function, so these names stay out of the page's own.
(() => {

/* Whole units in proportion to the weights (largest remainders). */
function proportional(weights, supply) {
  let w = weights.map((v) => Math.max(v, 0));
  if (!w.some((v) => v > 0)) w = w.map(() => 1);
  const sum = w.reduce((a, b) => a + b, 0);
  const exact = w.map((v) => (v / sum) * supply);
  const out = exact.map(Math.floor);
  const short = supply - out.reduce((a, b) => a + b, 0);
  exact.map((v, i) => [v - out[i], i]).sort((a, b) => b[0] - a[0]).slice(0, short).forEach(([, i]) => { out[i] += 1; });
  return out;
}

/* P(demand >= k) for k = 1..units, negative binomial with the given mean and spread. */
function tail(mean, alpha, units) {
  const size = 1 / alpha;
  const prob = size / (size + Math.max(mean, 1e-9));
  const out = [];
  let chance = prob ** size;   // P(demand = 0)
  let below = chance;          // P(demand < k)
  for (let k = 1; k <= units; k += 1) {
    out.push(Math.max(0, 1 - below));
    chance *= ((k - 1 + size) / k) * (1 - prob);
    below += chance;
  }
  return out;
}

/* Give each next unit to the store where it is expected to earn most. */
function optimal(means, alphas, prices, supply) {
  if (supply <= 0) return means.map(() => 0);
  const top = Math.max(...means);
  const depth = Math.floor(Math.min(supply, Math.max(Math.ceil(top * 4 + 20), Math.ceil(supply / means.length) + 1)));
  const worth = [];
  means.forEach((mean, s) => tail(mean, alphas[s], depth).forEach((p) => worth.push([prices[s] * p, s])));
  const out = means.map(() => 0);
  if (supply >= worth.length) {
    const rest = proportional(means, supply - depth * means.length);
    return rest.map((v) => v + depth);
  }
  worth.sort((a, b) => a[0] - b[0]).reverse();   // ties go the same way as in the pipeline
  for (let i = 0; i < supply; i += 1) out[worth[i][1]] += 1;
  return out;
}

/* Revenue of a plan against what actually sold. */
const revenue = (plan, stores) => stores.reduce((sum, s, i) => sum + Math.min(plan[i], s.sold) * s.price, 0);

/* The most any plan could have taken: serve the dearest real demand first. */
function perfect(stores, supply) {
  let left = supply;
  const out = stores.map(() => 0);
  stores.map((s, i) => [s.price, i]).sort((a, b) => b[0] - a[0]).forEach(([, i]) => {
    out[i] = Math.min(left, stores[i].sold);
    left -= out[i];
  });
  return out;
}

const ALLOC = { proportional, optimal, revenue, perfect };
if (typeof module !== 'undefined') module.exports = ALLOC;
else window.ALLOC = ALLOC;
})();
