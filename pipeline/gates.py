"""Fail loudly when the migration does not reconcile."""
from __future__ import annotations

import sys

import pandas as pd

from .config import OUTPUTS


def failures() -> list[str]:
    folder = OUTPUTS / "migration"
    summary = pd.read_csv(folder / "mock_summary.csv")
    balance = pd.read_csv(folder / "balance.csv")
    control = pd.read_csv(folder / "control.csv")
    problems = []
    bad = balance[balance.unexplained != 0]
    for r in bad.itertuples():
        problems.append(f"mock {r.mock} {r.object}: {r.unexplained} rows unaccounted for")
    off = control[control.load_difference.abs() > 0.01]
    for r in off.itertuples():
        problems.append(f"mock {r.mock} {r.control_total}: loaded differs from staged by {r.load_difference}")
    final = summary[summary["mock"] == summary["mock"].max()].iloc[0]
    if final.open_reject_findings:
        problems.append(f"{int(final.open_reject_findings)} reject-level findings still open in the final mock")
    return problems


if __name__ == "__main__":
    found = failures()
    for line in found:
        print("FAIL:", line)
    print("Reconciliation gate:", "FAILED" if found else "passed")
    sys.exit(1 if found else 0)
