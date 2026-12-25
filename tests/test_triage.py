"""The request sorter: clean data split, and the browser code matches Python."""
from __future__ import annotations

import json
import subprocess

import pytest

from pipeline.config import ROOT
from triage import generate, model

BUNDLE = ROOT / "triage" / "web" / "model.json"


@pytest.fixture(scope="module")
def bundle() -> dict:
    if not BUNDLE.exists():
        pytest.skip("run `python -m triage.model` first")
    return json.loads(BUNDLE.read_text())


def test_hand_written_sentences_are_never_trained_on():
    training = {text.lower() for text, _ in generate.generate()}
    held_out = {text.lower() for name in ("dev", "test") for text, _ in model.read(name)}
    assert training.isdisjoint(held_out)
    assert {t.lower() for t, _ in model.read("dev")}.isdisjoint(t.lower() for t, _ in model.read("test"))


def test_training_data_is_repeatable_and_balanced():
    first = generate.generate()
    assert first == generate.generate()
    assert {label: sum(y == label for _, y in first) for label in model.CLASSES} == dict.fromkeys(model.CLASSES, 600)


def test_browser_and_python_give_the_same_answers(bundle):
    texts = [t for name in ("dev", "test") for t, _ in model.read(name)]
    texts += ["", "Ünïcode café request", "a b c", "PREDICT!!! sales???"]
    script = ("const b=require(process.argv[1]); const {classify}=require(process.argv[2]);"
              "const texts=JSON.parse(require('fs').readFileSync(0,'utf8'));"
              "console.log(JSON.stringify(texts.map((t)=>classify(b,t))));")
    done = subprocess.run(["node", "-e", script, str(BUNDLE), str(ROOT / "triage" / "src" / "classify.js")],
                          input=json.dumps(texts), capture_output=True, text=True, check=True)
    for text, browser in zip(texts, json.loads(done.stdout)):
        python = model.classify(bundle["model"], bundle["settings"], text)
        assert browser["route"] == python["route"], text
        assert browser["probabilities"] == pytest.approx(python["probabilities"], abs=1e-9), text
        assert browser["flags"] == python["flags"], text
        assert browser["signals"] == python["signals"], text


def test_reported_test_score_matches_a_fresh_scoring(bundle):
    report = model.evaluate(bundle["model"], bundle["settings"], model.read("test"))
    for key, value in bundle["tested"].items():
        assert report[key] == value
