/* Request sorting: fixed rules plus a small text model. Mirrors triage/model.py;
   tests/test_triage.py checks that the two agree. */
'use strict';

function normalise(text) {
  return text.toLowerCase().replace(/[^a-z0-9']+/g, ' ').trim();
}

function matchedSignals(bundle, text) {
  const lowered = text.toLowerCase().trim();
  return bundle.rules.signals.filter((s) => new RegExp(s.pattern).test(lowered));
}

function matchedFlags(bundle, text) {
  const lowered = text.toLowerCase();
  return bundle.rules.flags.filter((f) => new RegExp(f.pattern).test(lowered)).map((f) => f.name);
}

function ruleProbabilities(bundle, signals) {
  const scores = bundle.rules.classes.map((c) => signals.filter((s) => s.class === c).reduce((t, s) => t + s.weight, 0));
  const total = scores.reduce((t, v) => t + v, 0) + bundle.prior * scores.length;
  return scores.map((v) => (v + bundle.prior) / total);
}

function modelProbabilities(bundle, text) {
  const { vocabulary, idf, coefficients, intercepts } = bundle.model;
  const tokens = normalise(text).match(/[a-z0-9']{2,}/g) || [];
  const terms = tokens.concat(tokens.slice(1).map((t, i) => `${tokens[i]} ${t}`));
  const counts = new Map();
  for (const term of terms) {
    if (Object.prototype.hasOwnProperty.call(vocabulary, term)) {
      counts.set(vocabulary[term], (counts.get(vocabulary[term]) || 0) + 1);
    }
  }
  const values = [...counts].map(([i, n]) => [i, (1 + Math.log(n)) * idf[i]]);
  const length = Math.sqrt(values.reduce((t, [, v]) => t + v * v, 0)) || 1;
  const logits = coefficients.map((weights, c) => values.reduce((t, [i, v]) => t + (weights[i] * v) / length, intercepts[c]));
  const top = Math.max(...logits);
  const exponents = logits.map((z) => Math.exp(z - top));
  const sum = exponents.reduce((t, v) => t + v, 0);
  return exponents.map((v) => v / sum);
}

function classify(bundle, text) {
  const signals = matchedSignals(bundle, text);
  const byModel = modelProbabilities(bundle, text);
  const byRules = ruleProbabilities(bundle, signals);
  const weight = bundle.settings.model_weight;
  const mixed = byModel.map((m, i) => weight * m + (1 - weight) * byRules[i]);
  const best = mixed.indexOf(Math.max(...mixed));
  const sure = mixed[best] >= bundle.settings.threshold;
  return {
    route: sure ? bundle.rules.classes[best] : 'needs review',
    best: bundle.rules.classes[best],
    confidence: mixed[best],
    probabilities: mixed,
    signals: signals.map((s) => s.name),
    flags: matchedFlags(bundle, text),
  };
}

if (typeof module !== 'undefined') module.exports = { classify, normalise };
