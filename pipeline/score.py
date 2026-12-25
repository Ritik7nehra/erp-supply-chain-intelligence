"""Measure how many injected errors the data quality rules catch.

An error counts as caught only when a rule that examines the damaged field (or
the whole record) flags the damaged record. A rule that happens to flag the same
record for an unrelated reason does not count.

The same person wrote the rules and the injector, so this measures how well the
rules cover the error types that were designed in. It is not an estimate of how
many errors they would catch in a real company's data.
"""
from __future__ import annotations

import argparse

import duckdb
import pandas as pd

from . import dq
from .config import LEGACY_DB, OUTPUTS, SEED, THREADS
from .dq_rules import RULES
from .inject import inject

_RULE_FIELDS = {r.id: set(r.fields) for r in RULES}


def score(ledger: pd.DataFrame, findings: pd.DataFrame, baseline: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Return (ledger with a ``caught_by`` column, summary numbers)."""
    hits: dict[tuple[str, str], list[str]] = {}
    for f in findings.itertuples():
        hits.setdefault((f.table_name, f.record_key), []).append(f.rule_id)
    known = set(zip(baseline.rule_id, baseline.record_key))

    caught = []
    for e in ledger.itertuples():
        rules = [r for r in hits.get((e.table_name, e.record_key), [])
                 if (e.field in _RULE_FIELDS[r] or "record" in _RULE_FIELDS[r])
                 and (r, e.record_key) not in known]
        caught.append(",".join(sorted(rules)))
    scored = ledger.assign(caught_by=caught, caught=[bool(c) for c in caught])

    damaged = set(zip(ledger.table_name, ledger.record_key))
    new = findings[[(r, k) not in known for r, k in zip(findings.rule_id, findings.record_key)]]
    on_target = sum((t, k) in damaged for t, k in zip(new.table_name, new.record_key))

    knock_on = _knock_on(new, ledger, damaged)

    summary = {
        "injected": int(len(scored)),
        "caught": int(scored.caught.sum()),
        "detection_pct": round(100 * scored.caught.mean(), 1),
        "detectable_injected": int((scored.expected == "detectable").sum()),
        "detectable_caught_pct": round(100 * scored[scored.expected == "detectable"].caught.mean(), 1),
        "new_findings": int(len(new)),
        "precision_pct": round(100 * on_target / len(new), 1) if len(new) else 100.0,
        "knock_on_findings": knock_on,
        "false_alarms": int(len(new) - on_target - knock_on),
        "baseline_findings": int(len(baseline)),
    }
    return scored, summary


def _knock_on(new: pd.DataFrame, ledger: pd.DataFrame, damaged: set) -> int:
    """Flags off the damaged record that are still caused by an injected error.

    Two rules do this by design: the cycle rule flags every line in a loop, and
    the unit-mismatch rule flags BOM lines whose component unit was damaged.
    """
    has_cycle = (ledger.error_type == "bom_cycle").any()
    unit_damaged = set(ledger[(ledger.table_name == "item_master") & (ledger.field == "base_uom")].record_key)
    count = 0
    for f in new.itertuples():
        if (f.table_name, f.record_key) in damaged:
            continue
        if f.rule_id == "DQ-013" and has_cycle:
            count += 1
        elif f.rule_id == "DQ-017" and unit_damaged:
            count += 1
    return count


def by_type(scored: pd.DataFrame) -> pd.DataFrame:
    out = (scored.groupby(["error_type", "expected"], sort=True)
           .agg(injected=("caught", "size"), caught=("caught", "sum")).reset_index())
    out["detection_pct"] = (100 * out.caught / out.injected).round(1)
    return out.sort_values(["detection_pct", "error_type"], ascending=[False, True]).reset_index(drop=True)


def run_once(seed: int) -> tuple[pd.DataFrame, dict]:
    """Inject into a throwaway in-memory copy and score it."""
    con = duckdb.connect()
    con.execute(f"SET threads={THREADS}")
    con.execute(f"ATTACH '{LEGACY_DB}' AS source (READ_ONLY)")
    ledger = inject(con, src="source.erp", dst="dirty", seed=seed)
    result = score(ledger, dq.run(con, "dirty"), dq.run(con, "source.erp"))
    con.close()
    return result


def main(seeds: int = 1) -> dict:
    scored, summary = run_once(SEED)
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    scored.to_csv(OUTPUTS / "detection_detail.csv", index=False)
    by_type(scored).to_csv(OUTPUTS / "detection_by_type.csv", index=False)

    runs = [summary] + [run_once(SEED + i)[1] for i in range(1, seeds)]
    frame = pd.DataFrame(runs)
    frame.insert(0, "seed", [SEED + i for i in range(seeds)])
    frame.to_csv(OUTPUTS / "detection_by_seed.csv", index=False)
    summary = dict(summary, seeds=seeds,
                   detection_min=float(frame.detection_pct.min()),
                   detection_max=float(frame.detection_pct.max()),
                   detection_mean=round(float(frame.detection_pct.mean()), 1),
                   false_alarms_max=int(frame.false_alarms.max()))
    pd.DataFrame([summary]).to_json(OUTPUTS / "detection_summary.json", orient="records", indent=2)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=20)
    args = parser.parse_args()
    for key, value in main(args.seeds).items():
        print(f"{key:24s}{value}")
    print()
    print(pd.read_csv(OUTPUTS / "detection_by_type.csv").to_string(index=False))
