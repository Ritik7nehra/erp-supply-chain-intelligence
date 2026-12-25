"""Price sensitivity per item from weekly M5 sales and shelf prices.

For each item, Poisson regression (pseudo maximum likelihood) across its stores:

    E[units] = exp(store effect + e * log(price) + events + SNAP days + season + trend)

``e`` is the price elasticity. Poisson handles zero-sales weeks without the
``log(units + 1)`` shortcut. Standard errors are clustered by week, because
stores share the same week's shocks. Estimates are then shrunk toward their
department's average in proportion to how noisy they are.

Single-item estimates turned out to move a lot between the first and second half
of the history, so there is also a pooled estimate per department, with an effect
for every item in every store and for every store in every week. The weekly
effects absorb footfall, season and events shared by all items on the shelf.

These are associations in observed data, not the effect of a price experiment:
a retailer cuts prices when demand is already expected to move.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .config import OUTPUTS, WAREHOUSE_DB, connect

FOLDER = OUTPUTS / "elasticity"
MIN_WEEKS = 104          # store-weeks needed
MIN_MEAN_UNITS = 2.0     # per store-week
MIN_PRICE_SPREAD = 0.02  # standard deviation of log price within stores


def poisson_fit(X: np.ndarray, y: np.ndarray, clusters: np.ndarray, iterations: int = 50):
    """Return (coefficients, cluster-robust covariance, converged)."""
    beta = np.zeros(X.shape[1])
    beta[0] = np.log(max(y.mean(), 1e-6))
    converged = False
    ridge = 1e-8 * np.eye(X.shape[1])
    for _ in range(iterations):
        eta = np.clip(X @ beta, -30, 30)
        mu = np.exp(eta)
        hessian = (X * mu[:, None]).T @ X + ridge
        step = np.linalg.solve(hessian, X.T @ (y - mu))
        # Damped Newton keeps early iterations from overshooting.
        size = np.max(np.abs(step))
        beta += step if size < 2 else step * (2 / size)
        if size < 1e-8:
            converged = True
            break
    mu = np.exp(np.clip(X @ beta, -30, 30))
    bread = np.linalg.inv((X * mu[:, None]).T @ X + ridge)
    scores = X * (y - mu)[:, None]
    _, index = np.unique(clusters, return_inverse=True)
    by_cluster = np.zeros((index.max() + 1, X.shape[1]))
    np.add.at(by_cluster, index, scores)
    groups = len(by_cluster)
    meat = by_cluster.T @ by_cluster * (groups / max(groups - 1, 1))
    return beta, bread @ meat @ bread, converged


def design(frame: pd.DataFrame) -> np.ndarray:
    """Store effects, log price (column ``n_stores``), then controls."""
    stores = pd.get_dummies(frame.store_id).to_numpy(np.float64)
    week = frame.week_index.to_numpy(np.float64)
    trend = (week - week.mean()) / 52.0
    angle = 2 * np.pi * frame.week_of_year.to_numpy(np.float64) / 52.18
    controls = np.column_stack([
        np.log(frame.sell_price.to_numpy(np.float64)),
        frame.has_event.to_numpy(np.float64),
        frame.snap_days.to_numpy(np.float64) / 7.0,
        np.sin(angle), np.cos(angle), np.sin(2 * angle), np.cos(2 * angle),
        trend, trend**2,
    ])
    return np.column_stack([stores, controls])


def estimate(frame: pd.DataFrame) -> tuple[float, float] | None:
    """Elasticity and its standard error for one item, or None if unsupported."""
    if len(frame) < MIN_WEEKS or frame.units.mean() < MIN_MEAN_UNITS:
        return None
    log_price = np.log(frame.sell_price.to_numpy())
    within = log_price - pd.Series(log_price).groupby(frame.store_id.to_numpy()).transform("mean").to_numpy()
    if within.std() < MIN_PRICE_SPREAD:
        return None
    X = design(frame)
    beta, cov, converged = poisson_fit(X, frame.units.to_numpy(np.float64), frame.week_index.to_numpy())
    if not converged:
        return None
    column = frame.store_id.nunique()
    variance = cov[column, column]
    if not np.isfinite(variance) or variance <= 0:
        return None
    return float(beta[column]), float(np.sqrt(variance))


def shrink(table: pd.DataFrame) -> pd.DataFrame:
    """Empirical Bayes: noisy estimates move further toward the department mean."""
    out = []
    for _, group in table.groupby("dept_id"):
        precision = 1 / group.se**2
        mean = np.average(group.elasticity, weights=np.minimum(precision, np.quantile(precision, 0.9)))
        spread = max(float(np.var(group.elasticity) - np.median(group.se**2)), 0.05)
        weight = spread / (spread + group.se**2)
        out.append(group.assign(
            elasticity_shrunk=mean + weight * (group.elasticity - mean),
            se_shrunk=np.sqrt(spread * group.se**2 / (spread + group.se**2)),
        ))
    result = pd.concat(out)
    result["ci_low"] = result.elasticity_shrunk - 1.96 * result.se_shrunk
    result["ci_high"] = result.elasticity_shrunk + 1.96 * result.se_shrunk
    result["reading"] = np.select(
        [result.ci_high < -1, result.ci_low > 0, (result.ci_low > -1) & (result.ci_high < 0)],
        ["elastic", "positive: likely confounded", "inelastic"], default="unclear")
    return result


def _codes(*columns: pd.Series) -> np.ndarray:
    key = columns[0].astype(str)
    for column in columns[1:]:
        key = key + "|" + column.astype(str)
    return pd.factorize(key)[0]


def pooled_estimate(frame: pd.DataFrame, max_steps: int = 30) -> tuple[float, float]:
    """One elasticity for many items: PPML with item-store and store-week effects.

    Returns (elasticity, standard error clustered by item). The two sets of
    effects are solved by alternating between them rather than as dummy columns.
    """
    y = frame.units.to_numpy(np.float64)
    x = np.log(frame.sell_price.to_numpy(np.float64))
    a = _codes(frame.item_id, frame.store_id)
    b = _codes(frame.store_id, frame.wm_yr_wk)
    cluster = pd.factorize(frame.item_id)[0]
    n_a, n_b = a.max() + 1, b.max() + 1
    total_a = np.maximum(np.bincount(a, y, n_a), 1e-9)
    total_b = np.maximum(np.bincount(b, y, n_b), 1e-9)
    effect_b, elasticity, centred = np.zeros(n_b), 0.0, x.copy()
    for _ in range(max_steps):
        for _ in range(15):  # effects given the elasticity
            effect_a = np.log(total_a / np.bincount(a, np.exp(effect_b[b] + elasticity * x), n_a))
            effect_b = np.log(total_b / np.bincount(b, np.exp(effect_a[a] + elasticity * x), n_b))
        mu = np.exp(effect_a[a] + effect_b[b] + elasticity * x)
        weight_a = np.maximum(np.bincount(a, mu, n_a), 1e-12)
        weight_b = np.maximum(np.bincount(b, mu, n_b), 1e-12)
        for _ in range(200):  # take both sets of effects out of log price
            centred -= (np.bincount(a, mu * centred, n_a) / weight_a)[a]
            shift = np.bincount(b, mu * centred, n_b) / weight_b
            centred -= shift[b]
            if np.abs(shift).max() < 1e-7:
                break
        curvature = np.sum(mu * centred**2)
        step = np.sum(centred * (y - mu)) / curvature
        elasticity += step
        if abs(step) < 1e-4:
            break
    score = np.bincount(cluster, centred * (y - mu))
    return float(elasticity), float(np.sqrt(np.sum(score**2)) / curvature)


def drop_empty_shelf_runs(frame: pd.DataFrame, run_length: int = 3) -> pd.DataFrame:
    """Remove stretches of ``run_length`` or more zero-sales weeks (likely not stocked)."""
    zero = (frame.units == 0).astype(int)
    stretch = frame.item_id.astype(str) + "|" + frame.store_id + "|" + (zero != zero.shift()).cumsum().astype(str)
    return frame[~((zero == 1) & (zero.groupby(stretch).transform("size") >= run_length))]


def pooled_by_department(weekly: pd.DataFrame) -> pd.DataFrame:
    rows = []
    samples = {"all listed weeks": weekly, "without long zero-sales runs": drop_empty_shelf_runs(weekly)}
    for sample, data in samples.items():
        for dept, frame in data.groupby("dept_id", sort=True):
            middle = frame.week_index.median()
            periods = {"all": frame, "first half": frame[frame.week_index <= middle],
                       "second half": frame[frame.week_index > middle]}
            for period, part in periods.items():
                value, error = pooled_estimate(part)
                rows.append({"sample": sample, "dept_id": dept, "period": period, "elasticity": value,
                             "se": error, "ci_low": value - 1.96 * error, "ci_high": value + 1.96 * error,
                             "items": int(part.item_id.nunique()), "rows": len(part)})
    return pd.DataFrame(rows)


def load_weekly(path=WAREHOUSE_DB) -> pd.DataFrame:
    con = connect(path, read_only=True)
    frame = con.execute("""
        SELECT f.item_id, i.dept_id, f.store_id, f.wm_yr_wk, f.units, f.sell_price, f.has_event, f.snap_days,
               dense_rank() OVER (ORDER BY f.wm_yr_wk) AS week_index,
               week(f.week_start) AS week_of_year
        FROM retail_marts.fct_weekly_sales_price f JOIN retail_marts.dim_item i USING (item_id)
        ORDER BY f.item_id, f.store_id, f.wm_yr_wk
    """).df()
    con.close()
    return frame


def run() -> dict:
    weekly = load_weekly()
    rows = []
    for item, frame in weekly.groupby("item_id", sort=True):
        full = estimate(frame)
        if full is None:
            continue
        middle = frame.week_index.median()
        halves = [estimate(frame[frame.week_index <= middle]), estimate(frame[frame.week_index > middle])]
        rows.append({
            "item_id": item, "dept_id": frame.dept_id.iloc[0], "store_weeks": len(frame),
            "price_points": int(frame.sell_price.nunique()),
            "weekly_revenue": float((frame.units * frame.sell_price).sum() / frame.week_index.nunique()),
            "elasticity": full[0], "se": full[1],
            "first_half": halves[0][0] if halves[0] else np.nan,
            "second_half": halves[1][0] if halves[1] else np.nan,
        })
    table = shrink(pd.DataFrame(rows)).sort_values("item_id")
    FOLDER.mkdir(parents=True, exist_ok=True)
    table.to_csv(FOLDER / "elasticity.csv", index=False)

    pooled = pooled_by_department(weekly)
    pooled.to_csv(FOLDER / "department_pooled.csv", index=False)
    headline = pooled[(pooled["sample"] == "all listed weeks") & (pooled.period == "all")]
    halves = pooled[pooled.period != "all"]

    both = table.dropna(subset=["first_half", "second_half"])
    summary = {
        "department_elasticity": {r.dept_id: round(float(r.elasticity), 2) for r in headline.itertuples()},
        "department_halves_negative_pct": round(float(100 * (halves.elasticity < 0).mean()), 1),
        "department_estimates_checked": int(len(halves)),
        "items_total": int(weekly.item_id.nunique()),
        "items_estimated": int(len(table)),
        "median_elasticity": round(float(table.elasticity_shrunk.median()), 3),
        "share_negative_pct": round(float(100 * (table.elasticity_shrunk < 0).mean()), 1),
        "reading_counts": table.reading.value_counts().to_dict(),
        "median_by_department": {k: round(float(v), 3)
                                 for k, v in table.groupby("dept_id").elasticity_shrunk.median().items()},
        "stability_items": int(len(both)),
        "stability_rank_correlation": round(float(both.first_half.corr(both.second_half, method="spearman")), 3),
        "stability_same_sign_pct": round(float(100 * (np.sign(both.first_half) == np.sign(both.second_half)).mean()), 1),
    }
    (FOLDER / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
