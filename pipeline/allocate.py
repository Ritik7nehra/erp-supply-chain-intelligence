"""Split limited stock of each item across the ten stores, one week at a time.

Weekly demand at a store is negative binomial around the forecast, with spread
estimated from earlier forecast misses. Expected revenue is

    sum over stores of price * E[min(demand, units sent)]

The k-th unit sent to a store earns price * P(demand >= k), which only falls as
k grows. So giving each next unit to the store where it earns most is optimal,
which is the same as picking the ``supply`` largest values of price * P(D >= k).

Scored against what actually sold in the holdout weeks. Those sales are capped
by the stock the real stores had, so true demand may have been higher.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy import stats

from . import m5data
from .config import OUTPUTS
from .m5data import HORIZON, TRAIN_DAYS

FOLDER = OUTPUTS / "allocation"
SCENARIOS = {"tight (80% of forecast)": 0.8, "matched (100%)": 1.0, "ample (120%)": 1.2}


def tail_probabilities(mean: np.ndarray, alpha: np.ndarray, units: int) -> np.ndarray:
    """P(demand >= k) for k = 1..units, one row per store."""
    size = 1.0 / alpha
    prob = size / (size + np.maximum(mean, 1e-9))
    return stats.nbinom.sf(np.arange(units)[None, :], size[:, None], prob[:, None])


def optimal(mean: np.ndarray, alpha: np.ndarray, price: np.ndarray, supply: int) -> np.ndarray:
    """Units per store that maximise expected revenue."""
    if supply <= 0:
        return np.zeros(len(mean), dtype=np.int64)
    # No store can usefully take more than all of the supply, and far-tail units
    # are never chosen, so cap the depth to keep the table small.
    depth = int(min(supply, max(np.ceil(mean.max() * 4 + 20), np.ceil(supply / len(mean)) + 1)))
    value = price[:, None] * tail_probabilities(mean, alpha, depth)
    if supply >= value.size:
        allocation = np.full(len(mean), depth, dtype=np.int64)
        return allocation + proportional(mean, supply - allocation.sum())
    order = np.argsort(value, axis=None, kind="stable")[::-1][:supply]
    return np.bincount(order // depth, minlength=len(mean))


def proportional(weights: np.ndarray, supply: int) -> np.ndarray:
    """Whole units in proportion to ``weights`` (largest remainders)."""
    weights = np.maximum(np.asarray(weights, dtype=np.float64), 0)
    if weights.sum() == 0:
        weights = np.ones_like(weights)
    exact = weights / weights.sum() * supply
    whole = np.floor(exact).astype(np.int64)
    short = int(supply - whole.sum())
    whole[np.argsort(-(exact - whole), kind="stable")[:short]] += 1
    return whole


def run() -> dict:
    data = m5data.load()
    forecast = pd.read_parquet(OUTPUTS / "forecast" / "forecast_holdout.parquet")
    alpha_table = pd.read_csv(OUTPUTS / "forecast" / "dispersion.csv")
    if not forecast[["item_id", "store_id"]].equals(data.series[["item_id", "store_id"]]):
        raise ValueError("Forecast rows are not in the data's series order")
    daily = forecast[[f"d_{TRAIN_DAYS + h}" for h in range(1, HORIZON + 1)]].to_numpy(np.float64)
    mean = daily.reshape(len(daily), 4, 7).sum(axis=2)
    actual = data.units[:, TRAIN_DAYS:].astype(np.float64).reshape(len(daily), 4, 7).sum(axis=2)
    recent = data.units[:, TRAIN_DAYS - 28:TRAIN_DAYS].sum(axis=1)
    price = np.stack([np.nan_to_num(data.price[:, TRAIN_DAYS + 7 * w]) for w in range(4)], axis=1)
    groups = data.series.store_id + "|" + data.series.dept_id
    alpha = groups.map(alpha_table.set_index("group").alpha).to_numpy(np.float64)

    methods = ("equal split", "by last 4 weeks' sales", "by forecast", "optimised")
    totals = {(s, m): np.zeros(4) for s in SCENARIOS for m in (*methods, "perfect foresight")}
    for _, rows in data.series.groupby("item_id", sort=False).indices.items():
        for week in range(4):
            mu, p, demand, a = mean[rows, week], price[rows, week], actual[rows, week], alpha[rows]
            for scenario, share in SCENARIOS.items():
                supply = int(round(share * mu.sum()))
                plans = {
                    "equal split": proportional(p > 0, supply),  # across stores that list the item
                    "by last 4 weeks' sales": proportional(recent[rows], supply),
                    "by forecast": proportional(mu, supply),
                    "optimised": optimal(mu, a, p, supply),
                }
                for method, plan in plans.items():
                    if plan.sum() != supply:
                        raise AssertionError(f"{method} allocated {plan.sum()} of {supply}")
                    sold = np.minimum(plan, demand)
                    totals[(scenario, method)] += (supply, sold.sum(), (sold * p).sum(), (demand - sold).sum())
                # Upper bound: serve the dearest real demand first.
                order = np.argsort(-p, kind="stable")
                left, sold = supply, np.zeros(len(rows))
                for i in order:
                    sold[i] = min(left, demand[i])
                    left -= sold[i]
                totals[(scenario, "perfect foresight")] += (supply, sold.sum(), (sold * p).sum(),
                                                            (demand - sold).sum())

    records = []
    for (scenario, method), (supply, sold, revenue, lost) in totals.items():
        best = totals[(scenario, "perfect foresight")][2]
        records.append({"scenario": scenario, "method": method, "units_supplied": int(supply),
                        "units_sold": int(sold), "revenue": round(revenue, 0), "lost_sales_units": int(lost),
                        "left_over_units": int(supply - sold), "sell_through_pct": round(100 * sold / supply, 2),
                        "revenue_vs_perfect_pct": round(100 * revenue / best, 2)})
    table = pd.DataFrame(records)
    FOLDER.mkdir(parents=True, exist_ok=True)
    table.to_csv(FOLDER / "comparison.csv", index=False)

    pivot = table.pivot(index="scenario", columns="method", values="revenue")
    summary = {
        "optimised_vs_by_forecast_pct": {s: round(float(100 * (pivot.loc[s, "optimised"] / pivot.loc[s, "by forecast"] - 1)), 3)
                                         for s in SCENARIOS},
        "optimised_vs_recent_sales_pct": {s: round(float(100 * (pivot.loc[s, "optimised"] / pivot.loc[s, "by last 4 weeks' sales"] - 1)), 3)
                                          for s in SCENARIOS},
        "optimised_vs_equal_pct": {s: round(float(100 * (pivot.loc[s, "optimised"] / pivot.loc[s, "equal split"] - 1)), 2)
                                   for s in SCENARIOS},
    }
    (FOLDER / "summary.json").write_text(json.dumps(summary, indent=2))

    # A worked example for reading: the best-selling item in the first week.
    top = data.series.assign(units=recent).groupby("item_id").units.sum().idxmax()
    rows = np.flatnonzero(data.series.item_id.to_numpy() == top)
    supply = int(round(0.8 * mean[rows, 0].sum()))
    example = pd.DataFrame({
        "store": data.series.store_id.to_numpy()[rows], "forecast": mean[rows, 0].round(1),
        "price": price[rows, 0].round(2), "by_forecast": proportional(mean[rows, 0], supply),
        "optimised": optimal(mean[rows, 0], alpha[rows], price[rows, 0], supply),
        "actually_sold": actual[rows, 0].astype(int),
    })
    example.to_csv(FOLDER / "example.csv", index=False)
    (FOLDER / "example.json").write_text(json.dumps({"item_id": top, "supply": supply}))
    return summary


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
    print(pd.read_csv(FOLDER / "comparison.csv").to_string(index=False))
