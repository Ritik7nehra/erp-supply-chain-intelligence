"""28-day item-store demand forecast for the M5 data.

Protocol: four model settings and their average are compared on four earlier
28-day windows only. Whichever does best there is refitted on d_1..d_1941 and
scored on d_1942..d_1969, which plays no part in the choice.
"""
from __future__ import annotations

import argparse
import json
import time
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

from . import m5data
from .config import OUTPUTS, SEED, THREADS
from .features import CATEGORICAL, FeatureBuilder
from .m5data import HORIZON, TRAIN_DAYS
from .wrmsse import Evaluator, aggregation

FOLDER = OUTPUTS / "forecast"
VALIDATION_ENDS = tuple(TRAIN_DAYS - k * HORIZON for k in (4, 3, 2, 1))
ENSEMBLE = "ensemble"


@dataclass(frozen=True)
class Config:
    name: str
    rows: int = 3_000_000
    lookback: int = 730
    iterations: int = 300
    learning_rate: float = 0.08
    leaves: int = 127
    min_leaf: int = 200
    weighted: bool = False  # weight rows by the series' recent dollar sales


CANDIDATES = (
    Config("poisson"),
    Config("poisson_1y", lookback=365),
    Config("poisson_weighted", weighted=True),
    Config("poisson_small", leaves=63, iterations=250),
)


def baselines(units: np.ndarray, train_end: int) -> dict[str, np.ndarray]:
    history = units[:, :train_end]
    weekday = np.stack([history[:, -56:][:, k::7].mean(axis=1) for k in range(7)], axis=1)
    return {
        "naive (last day)": np.repeat(history[:, -1:], HORIZON, axis=1),
        "seasonal naive (last week)": np.tile(history[:, -7:], (1, 4)),
        "28-day average": np.repeat(history[:, -28:].mean(axis=1, keepdims=True), HORIZON, axis=1),
        "weekday average, 8 weeks": np.tile(weekday, (1, 4)),
    }


def fit(builder: FeatureBuilder, train_end: int, config: Config, seed: int = SEED):
    rng = np.random.default_rng(seed)
    series, origin, horizon, y = builder.training_sample(train_end, config.rows, config.lookback, rng)
    X, names = builder.build(series, origin, horizon)
    weight = None
    if config.weighted:
        data = builder.data
        dollars = np.nansum(data.units[:, train_end - HORIZON:train_end]
                            * data.price[:, train_end - HORIZON:train_end], axis=1)
        weight = np.sqrt(dollars + 1.0)[series]
        weight /= weight.mean()
    model = HistGradientBoostingRegressor(
        loss="poisson", max_iter=config.iterations, learning_rate=config.learning_rate,
        max_leaf_nodes=config.leaves, min_samples_leaf=config.min_leaf, l2_regularization=1.0,
        categorical_features=[n in CATEGORICAL for n in names], early_stopping=False, random_state=seed,
    )
    with threadpool_limits(THREADS):
        model.fit(X, y, sample_weight=weight)
    return model, names


def predict(builder: FeatureBuilder, model, train_end: int) -> np.ndarray:
    n = builder.data.n_series
    out = np.zeros((n, HORIZON), dtype=np.float32)
    series = np.arange(n)
    for h in range(1, HORIZON + 1):
        X, _ = builder.build(series, np.full(n, train_end - 1), np.full(n, h))
        with threadpool_limits(THREADS):
            out[:, h - 1] = model.predict(X)
        out[~np.isfinite(builder.price[:, train_end - 1 + h]), h - 1] = 0.0  # not on sale
    return out


def point_metrics(actual: np.ndarray, forecast: np.ndarray) -> dict[str, float]:
    error = forecast - actual
    return {
        "mae": float(np.abs(error).mean()),
        "rmse": float(np.sqrt((error**2).mean())),
        "bias_pct": float(100 * error.sum() / actual.sum()),
    }


def permutation_importance(builder, model, names, train_end: int, sample: int = 60_000) -> pd.DataFrame:
    """Rise in Poisson deviance when one feature is shuffled, on a validation window."""
    rng = np.random.default_rng(SEED)
    series = rng.integers(0, builder.data.n_series, sample)
    horizon = rng.integers(1, HORIZON + 1, sample)
    origin = np.full(sample, train_end - 1)
    X, _ = builder.build(series, origin, horizon)
    y = builder.units[series, origin + horizon]

    def deviance(matrix):
        with threadpool_limits(THREADS):
            mu = np.maximum(model.predict(matrix), 1e-9)
        return float(2 * np.mean(np.where(y > 0, y * np.log(np.maximum(y, 1e-9) / mu), 0) - (y - mu)))

    base = deviance(X)
    rows = []
    for i, name in enumerate(names):
        shuffled = X.copy()
        shuffled[:, i] = rng.permutation(shuffled[:, i])
        rows.append((name, deviance(shuffled) - base))
    return pd.DataFrame(rows, columns=["feature", "deviance_increase"]).sort_values(
        "deviance_increase", ascending=False).reset_index(drop=True)


def dispersion(actual: np.ndarray, forecast: np.ndarray, groups: np.ndarray) -> pd.DataFrame:
    """Negative binomial over-dispersion of weekly demand by group.

    Var = mu + alpha * mu^2, so alpha is estimated by moments from forecast misses.
    """
    weekly_actual = actual.reshape(len(actual), 4, 7).sum(axis=2)
    weekly_forecast = forecast.reshape(len(forecast), 4, 7).sum(axis=2)
    top = ((weekly_actual - weekly_forecast) ** 2 - weekly_forecast).sum(axis=1)
    bottom = (weekly_forecast**2).sum(axis=1)
    frame = pd.DataFrame({"group": groups, "top": top, "bottom": bottom}).groupby("group").sum()
    frame["alpha"] = np.maximum(frame["top"] / np.maximum(frame["bottom"], 1e-9), 0.01)
    return frame[["alpha"]].reset_index()


def run(quick: bool = False) -> dict:
    FOLDER.mkdir(parents=True, exist_ok=True)
    started = time.time()
    data = m5data.load()
    builder = FeatureBuilder(data)
    matrix, labels = aggregation(data.series)
    candidates = CANDIDATES
    if quick:
        candidates = (Config("quick", rows=300_000, iterations=60),)

    rows, fitted, evaluators = [], {}, {}
    for end in VALIDATION_ENDS:
        evaluator = evaluators[end] = Evaluator(data, end, matrix, labels)
        window = f"d_{end + 1}..d_{end + HORIZON}"
        actual = data.units[:, end:end + HORIZON]
        for name, forecast in baselines(data.units, end).items():
            rows.append({"model": name, "window": window, "role": "validation",
                         "wrmsse": evaluator.score(forecast), **point_metrics(actual, forecast)})
        for config in candidates:
            t = time.time()
            model, names = fit(builder, end, config)
            forecast = predict(builder, model, end)
            fitted[(config.name, end)] = (model, names, forecast)
            rows.append({"model": config.name, "window": window, "role": "validation",
                         "wrmsse": evaluator.score(forecast), **point_metrics(actual, forecast),
                         "fit_seconds": round(time.time() - t, 1)})
            print(f"  {window} {config.name:18s} WRMSSE {rows[-1]['wrmsse']:.4f} "
                  f"({rows[-1]['fit_seconds']}s)", flush=True)
        if len(candidates) > 1:
            forecast = np.mean([fitted[(c.name, end)][2] for c in candidates], axis=0)
            fitted[(ENSEMBLE, end)] = (None, None, forecast)
            rows.append({"model": ENSEMBLE, "window": window, "role": "validation",
                         "wrmsse": evaluator.score(forecast), **point_metrics(actual, forecast)})
            print(f"  {window} {ENSEMBLE:18s} WRMSSE {rows[-1]['wrmsse']:.4f}", flush=True)

    table = pd.DataFrame(rows)
    singles = [c.name for c in candidates]
    validation = table[table.model.isin([*singles, ENSEMBLE])].groupby("model").wrmsse.mean()
    chosen = validation.idxmin()
    best_single = next(c for c in candidates if c.name == validation[singles].idxmin())
    members = candidates if chosen == ENSEMBLE else (best_single,)
    print("chosen on validation:", chosen)

    # Forecast error spread, taken from validation windows, for stock allocation.
    groups = (data.series.store_id + "|" + data.series.dept_id).to_numpy()
    stacked_actual = np.concatenate([data.units[:, e:e + HORIZON] for e in VALIDATION_ENDS])
    stacked_forecast = np.concatenate([fitted[(chosen, e)][2] for e in VALIDATION_ENDS])
    dispersion(stacked_actual, stacked_forecast, np.tile(groups, len(VALIDATION_ENDS))).to_csv(
        FOLDER / "dispersion.csv", index=False)
    model_v, names_v, _ = fitted[(best_single.name, VALIDATION_ENDS[-1])]
    permutation_importance(builder, model_v, names_v, VALIDATION_ENDS[-1]).to_csv(
        FOLDER / "feature_importance.csv", index=False)

    # Holdout: nothing below feeds back into the choice above.
    evaluator = Evaluator(data, TRAIN_DAYS, matrix, labels)
    window = f"d_{TRAIN_DAYS + 1}..d_{TRAIN_DAYS + HORIZON}"
    actual = data.units[:, TRAIN_DAYS:TRAIN_DAYS + HORIZON]
    member_forecasts = {c.name: predict(builder, fit(builder, TRAIN_DAYS, c)[0], TRAIN_DAYS) for c in members}
    final = np.mean(list(member_forecasts.values()), axis=0)
    scored = {**baselines(data.units, TRAIN_DAYS), chosen: final}
    if chosen == ENSEMBLE:  # for comparison: what picking one model would have given
        scored[best_single.name] = member_forecasts[best_single.name]
    by_level = {}
    for name, forecast in scored.items():
        rows.append({"model": name, "window": window, "role": "holdout",
                     "wrmsse": evaluator.score(forecast), **point_metrics(actual, forecast)})
        by_level[name] = evaluator.by_level(forecast)
    table = pd.DataFrame(rows)
    table.to_csv(FOLDER / "metrics.csv", index=False)
    levels = pd.DataFrame(by_level)
    levels.index.name = "level"
    # Per-level WRMSSE (each level's weights sum to one).
    levels.to_csv(FOLDER / "wrmsse_by_level.csv")

    wide = pd.DataFrame(final, columns=[f"d_{TRAIN_DAYS + h}" for h in range(1, HORIZON + 1)])
    pd.concat([data.series[["item_id", "store_id"]], wide], axis=1).to_parquet(FOLDER / "forecast_holdout.parquet")

    daily = pd.DataFrame({
        "day_index": np.arange(TRAIN_DAYS - 111, TRAIN_DAYS + HORIZON + 1),
        "actual": data.units[:, TRAIN_DAYS - 112:TRAIN_DAYS + HORIZON].sum(axis=0),
    })
    daily["forecast"] = np.concatenate([np.full(112, np.nan), final.sum(axis=0)])
    daily["date"] = data.calendar.date.to_numpy()[daily.day_index - 1]
    daily.to_csv(FOLDER / "daily_total.csv", index=False)

    holdout = table[table.role == "holdout"].set_index("model")
    summary = {
        "chosen": chosen,
        "members": [asdict(c) for c in members],
        "best_single": best_single.name,
        "best_single_holdout_wrmsse": round(float(holdout.loc[best_single.name, "wrmsse"]), 4),
        "validation_windows": len(VALIDATION_ENDS),
        "holdout_window": window,
        "holdout_wrmsse": round(float(holdout.loc[chosen, "wrmsse"]), 4),
        "best_baseline": holdout.loc[list(baselines(data.units, TRAIN_DAYS))].wrmsse.idxmin(),
        "best_baseline_wrmsse": round(float(holdout.loc[list(baselines(data.units, TRAIN_DAYS))].wrmsse.min()), 4),
        "seasonal_naive_wrmsse": round(float(holdout.loc["seasonal naive (last week)", "wrmsse"]), 4),
        "holdout_bias_pct": round(float(holdout.loc[chosen, "bias_pct"]), 2),
        "validation_wrmsse": {k: round(float(v), 4) for k, v in validation.items()},
        "minutes": round((time.time() - started) / 60, 1),
    }
    (FOLDER / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true", help="one small model, to check the code path")
    print(json.dumps(run(parser.parse_args().quick), indent=2))
