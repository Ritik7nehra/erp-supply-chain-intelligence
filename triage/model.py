"""Train the text model, choose how to combine it with the rules, and score it.

    python -m triage.model

Writes ``web/model.json``, the self-contained ``web/index.html`` and
``outputs/triage/metrics.json``. The mix of rules and model, and the point below
which a request goes to a person, are chosen on the dev sentences. The test
sentences are only scored.
"""
from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from pipeline.config import OUTPUTS, SEED

from . import generate

HERE = Path(__file__).resolve().parent
RULES = json.loads((HERE / "rules.json").read_text())
CLASSES = RULES["classes"]
PRIOR = 0.5       # keeps a single weak signal from looking certain
MIN_SURE = 0.9    # accuracy wanted on the requests the tool answers itself


def normalise(text: str) -> str:
    return re.sub(r"[^a-z0-9']+", " ", text.lower()).strip()


def signals(text: str) -> list[dict]:
    lowered = text.lower().strip()
    return [s for s in RULES["signals"] if re.search(s["pattern"], lowered)]


def flags(text: str) -> list[str]:
    lowered = text.lower()
    return [f["name"] for f in RULES["flags"] if re.search(f["pattern"], lowered)]


def rule_probabilities(text: str) -> list[float]:
    scores = [sum(s["weight"] for s in signals(text) if s["class"] == c) for c in CLASSES]
    total = sum(scores) + PRIOR * len(CLASSES)
    return [(score + PRIOR) / total for score in scores]


def fit(rows: list[tuple[str, str]]) -> dict:
    vectoriser = TfidfVectorizer(preprocessor=normalise, token_pattern=r"[a-z0-9']{2,}", ngram_range=(1, 2),
                                 sublinear_tf=True, min_df=3)
    matrix = vectoriser.fit_transform([t for t, _ in rows])
    model = LogisticRegression(alpha=0.5, max_iter=2000, random_state=SEED).fit(matrix, [y for _, y in rows])
    order = [list(model.classes_).index(c) for c in CLASSES]
    return {
        "vocabulary": {term: int(i) for term, i in vectoriser.vocabulary_.items()},
        "idf": [round(float(v), 6) for v in vectoriser.idf_],
        "coefficients": [[round(float(v), 6) for v in model.coef_[i]] for i in order],
        "intercepts": [round(float(model.intercept_[i]), 6) for i in order],
    }


def model_probabilities(model: dict, text: str) -> list[float]:
    """The same arithmetic the browser does, from the exported numbers."""
    tokens = re.findall(r"[a-z0-9']{2,}", normalise(text))
    terms = tokens + [f"{a} {b}" for a, b in zip(tokens, tokens[1:])]
    counts: dict[int, int] = {}
    for term in terms:
        index = model["vocabulary"].get(term)
        if index is not None:
            counts[index] = counts.get(index, 0) + 1
    values = {i: (1 + math.log(n)) * model["idf"][i] for i, n in counts.items()}
    length = math.sqrt(sum(v * v for v in values.values())) or 1.0
    logits = [bias + sum(weights[i] * v / length for i, v in values.items())
              for weights, bias in zip(model["coefficients"], model["intercepts"])]
    top = max(logits)
    exponents = [math.exp(z - top) for z in logits]
    return [e / sum(exponents) for e in exponents]


def classify(model: dict, settings: dict, text: str) -> dict:
    by_model = model_probabilities(model, text)
    by_rules = rule_probabilities(text)
    weight = settings["model_weight"]
    mixed = [weight * m + (1 - weight) * r for m, r in zip(by_model, by_rules)]
    best = max(range(len(CLASSES)), key=lambda i: mixed[i])
    sure = mixed[best] >= settings["threshold"]
    return {"route": CLASSES[best] if sure else "needs review", "best": CLASSES[best],
            "confidence": mixed[best], "probabilities": mixed,
            "signals": [s["name"] for s in signals(text)], "flags": flags(text)}


def read(name: str) -> list[tuple[str, str]]:
    with open(HERE / "data" / f"{name}.csv", newline="") as handle:
        return [(row["text"], row["label"]) for row in csv.DictReader(handle)]


def evaluate(model: dict, settings: dict, rows: list[tuple[str, str]]) -> dict:
    results = [(classify(model, settings, text), label, text) for text, label in rows]
    answered = [(r, label) for r, label, _ in results if r["route"] != "needs review"]
    confusion = {a: {b: 0 for b in CLASSES} for a in CLASSES}
    for r, label, _ in results:
        confusion[label][r["best"]] += 1
    return {
        "requests": len(rows),
        "accuracy_best_guess_pct": round(100 * sum(r["best"] == label for r, label, _ in results) / len(rows), 1),
        "answered_pct": round(100 * len(answered) / len(rows), 1),
        "accuracy_when_answered_pct": round(100 * sum(r["route"] == label for r, label in answered)
                                            / max(len(answered), 1), 1),
        "confusion_true_by_guess": confusion,
        "wrong": [{"text": t, "truth": label, "guess": r["best"], "confidence": round(r["confidence"], 2),
                   "sent_to_review": r["route"] == "needs review"}
                  for r, label, t in results if r["best"] != label],
    }


def choose_settings(model: dict, dev: list[tuple[str, str]]) -> dict:
    def accuracy(weight: float) -> tuple[float, float]:
        outcomes = [classify(model, {"model_weight": weight, "threshold": 0.0}, t) for t, _ in dev]
        right = sum(o["best"] == y for o, (_, y) in zip(outcomes, dev))
        brier = sum(sum((p - (c == y)) ** 2 for p, c in zip(o["probabilities"], CLASSES))
                    for o, (_, y) in zip(outcomes, dev))
        return (right, -brier)  # ties on accuracy go to the better calibrated mix

    weight = max((0.0, 0.25, 0.5, 0.75, 1.0), key=accuracy)
    threshold = 0.40
    for candidate in (0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70):
        report = evaluate(model, {"model_weight": weight, "threshold": candidate}, dev)
        threshold = candidate
        if report["accuracy_when_answered_pct"] >= 100 * MIN_SURE:
            break
    return {"model_weight": weight, "threshold": threshold}


def build_page(bundle: dict) -> None:
    template = (HERE / "src" / "index.html").read_text()
    script = (HERE / "src" / "classify.js").read_text()
    page = template.replace("/*CLASSIFY*/", script).replace(
        "/*BUNDLE*/", json.dumps(bundle, separators=(",", ":")).replace("</", "<\\/"))
    (HERE / "web" / "index.html").write_text(page)


SCRIPT_INCLUDE = """// Generated from triage/rules.json by triage/model.py. Do not edit by hand.
// Rules only (no text model). Written in ES5 for ServiceNow's server scripts.
var ScmTriage = Class.create();
ScmTriage.prototype = {
    initialize: function () {
        this.rules = __RULES__;
        this.prior = __PRIOR__;
        this.threshold = __THRESHOLD__;
    },

    classify: function (text) {
        var lowered = String(text || '').toLowerCase().replace(/^\\s+|\\s+$/g, '');
        var matches = function (item) { return new RegExp(item.pattern).test(lowered); };
        var signals = this.rules.signals.filter(matches);
        var classes = this.rules.classes;
        var prior = this.prior;
        var scores = classes.map(function (name) {
            return signals.reduce(function (total, s) { return s['class'] === name ? total + s.weight : total; }, 0);
        });
        var total = scores.reduce(function (a, b) { return a + b; }, 0) + prior * classes.length;
        var probabilities = scores.map(function (score) { return (score + prior) / total; });
        var best = probabilities.indexOf(Math.max.apply(null, probabilities));
        return {
            route: probabilities[best] >= this.threshold ? classes[best] : 'needs review',
            confidence: probabilities[best],
            signals: signals.map(function (s) { return s.name; }),
            flags: this.rules.flags.filter(matches).map(function (f) { return f.name; })
        };
    },

    type: 'ScmTriage'
};
"""


def build_servicenow(threshold: float) -> None:
    code = (SCRIPT_INCLUDE.replace("__RULES__", json.dumps(RULES, indent=4).replace("\n", "\n        "))
            .replace("__PRIOR__", str(PRIOR)).replace("__THRESHOLD__", str(threshold)))
    (HERE / "servicenow" / "ScmTriage.script_include.js").write_text(code)


def run() -> dict:
    rows = generate.generate()
    with open(HERE / "data" / "train.csv", "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["text", "label"])
        writer.writerows(rows)
    model = fit(rows)
    dev, test = read("dev"), read("test")
    settings = choose_settings(model, dev)
    report = {
        "training_requests": len(rows),
        "settings_chosen_on_dev": settings,
        "test": evaluate(model, settings, test),
        "test_rules_only": evaluate(model, {"model_weight": 0.0, "threshold": settings["threshold"]}, test),
        "test_model_only": evaluate(model, {"model_weight": 1.0, "threshold": settings["threshold"]}, test),
        "dev": evaluate(model, settings, dev),
        "caveat": "One author wrote the test sentences and then, knowing them, the training templates and the "
                  "rules. The scores, the rules-only one most of all, are higher than real requests would get. "
                  "The tie-break between equally accurate mixes was changed from summed confidence to Brier "
                  "score after the first test run.",
    }
    bundle = {"rules": RULES, "model": model, "settings": settings, "prior": PRIOR,
              "tested": {k: report["test"][k] for k in ("requests", "accuracy_best_guess_pct",
                                                        "answered_pct", "accuracy_when_answered_pct")}}
    (HERE / "web").mkdir(exist_ok=True)
    (HERE / "web" / "model.json").write_text(json.dumps(bundle, separators=(",", ":")))
    build_page(bundle)
    build_servicenow(settings["threshold"])
    (OUTPUTS / "triage").mkdir(parents=True, exist_ok=True)
    (OUTPUTS / "triage" / "metrics.json").write_text(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    result = run()
    print(json.dumps({k: v for k, v in result.items() if k != "dev"}, indent=2))
