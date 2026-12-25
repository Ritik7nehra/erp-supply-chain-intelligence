"""Step 5 checks on small synthetic data: no look-ahead, scoring, allocation, price."""
from __future__ import annotations

from itertools import product

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from pipeline import allocate, elasticity, wrmsse
from pipeline.config import OUTPUTS
from pipeline.features import FeatureBuilder
from pipeline.m5data import HORIZON, M5
from pipeline.wrmsse import Evaluator, aggregation

DAYS, TRAIN = 500, 472


@pytest.fixture(scope="module")
def data() -> M5:
    rng = np.random.default_rng(1)
    series = pd.DataFrame([(f"FOODS_1_00{i}", "FOODS_1", "FOODS", store, store[:2])
                           for store in ("CA_1", "TX_1", "WI_1") for i in (1, 2)],
                          columns=["item_id", "dept_id", "cat_id", "store_id", "state_id"])
    units = rng.poisson(3.0, size=(len(series), DAYS)).astype(np.float32)
    price = np.where(rng.random((len(series), DAYS)) < 0.1, 1.5, 2.0).astype(np.float32)
    dates = pd.date_range("2015-01-03", periods=DAYS)
    calendar = pd.DataFrame({
        "date": dates, "wday": (np.arange(DAYS) % 7) + 1, "month": dates.month,
        "event_type": np.where(np.arange(DAYS) % 45 == 0, "Cultural", None),
        "snap_CA": dates.day <= 10, "snap_TX": dates.day <= 10, "snap_WI": dates.day <= 10,
    })
    return M5(series, units, price, calendar)


def future_scrambled(data: M5) -> M5:
    units = data.units.copy()
    units[:, TRAIN:] = np.random.default_rng(2).poisson(500.0, size=units[:, TRAIN:].shape)
    return M5(data.series, units, data.price, data.calendar)


def test_features_do_not_read_sales_after_the_origin(data):
    n = data.n_series
    series = np.tile(np.arange(n), HORIZON)
    horizon = np.repeat(np.arange(1, HORIZON + 1), n)
    origin = np.full(len(series), TRAIN - 1)
    before, names = FeatureBuilder(data).build(series, origin, horizon)
    after, _ = FeatureBuilder(future_scrambled(data)).build(series, origin, horizon)
    changed = [name for i, name in enumerate(names)
               if not np.array_equal(before[:, i], after[:, i], equal_nan=True)]
    assert changed == []


def test_training_targets_stay_inside_the_training_period(data):
    builder = FeatureBuilder(data)
    series, origin, horizon, y = builder.training_sample(TRAIN, 2000, 365, np.random.default_rng(3))
    target = origin + horizon
    assert len(series) > 0
    assert target.max() < TRAIN
    assert horizon.min() >= 1 and horizon.max() <= HORIZON
    np.testing.assert_array_equal(y, data.units[series, target])


def test_wrmsse_of_a_perfect_forecast_is_zero(data):
    evaluator = Evaluator(data, TRAIN)
    assert evaluator.score(data.units[:, TRAIN:TRAIN + HORIZON]) == pytest.approx(0.0, abs=1e-12)


def test_wrmsse_total_level_matches_a_hand_calculation(data):
    matrix, labels = aggregation(data.series)
    forecast = np.full((data.n_series, HORIZON), 3.0)
    total = data.units.sum(axis=0).astype(np.float64)
    error = total[TRAIN:TRAIN + HORIZON] - 3.0 * data.n_series
    expected = np.sqrt((error**2).mean() / (np.diff(total[:TRAIN]) ** 2).mean())
    levels = Evaluator(data, TRAIN, matrix, labels).by_level(forecast)
    assert levels["Level1"] == pytest.approx(expected, rel=1e-6)


def expected_revenue(units, mean, alpha, price):
    total = 0.0
    for sent, mu, a, p in zip(units, mean, alpha, price):
        demand = stats.nbinom(1 / a, (1 / a) / (1 / a + mu))
        total += p * sum(demand.sf(k) for k in range(int(sent)))
    return total


@pytest.mark.parametrize("seed", range(8))
def test_allocation_matches_brute_force(seed):
    rng = np.random.default_rng(seed)
    mean, alpha, price = rng.uniform(0.2, 6, 3), rng.uniform(0.05, 1.5, 3), rng.uniform(1, 9, 3)
    supply = int(rng.integers(1, 13))
    plan = allocate.optimal(mean, alpha, price, supply)
    assert plan.sum() == supply and plan.min() >= 0
    best = max(expected_revenue((i, j, supply - i - j), mean, alpha, price)
               for i, j in product(range(supply + 1), repeat=2) if i + j <= supply)
    assert expected_revenue(plan, mean, alpha, price) == pytest.approx(best, rel=1e-9)


def test_proportional_split_uses_every_unit():
    for supply in (0, 1, 7, 100):
        assert allocate.proportional(np.array([0.0, 2.5, 1.0, 1.0]), supply).sum() == supply
    assert allocate.proportional(np.zeros(3), 5).sum() == 5


def priced_sales(true_elasticity: float, items: int, shocks: float, seed: int = 4) -> pd.DataFrame:
    """Weekly sales where a store-week demand shock also moves the price (a confounder)."""
    rng = np.random.default_rng(seed)
    weeks, stores = 150, ("CA_1", "CA_2", "TX_1")
    season = {s: rng.normal(0, shocks, weeks) for s in stores}
    frames = []
    for item in range(items):
        for store in stores:
            price = 3.0 * np.exp(rng.choice([-0.2, -0.1, 0.0, 0.1], size=weeks) + 0.3 * season[store])
            mean = np.exp(2.0 + rng.normal(0, 0.3) + season[store] + true_elasticity * np.log(price / 3.0))
            frames.append(pd.DataFrame({
                "item_id": f"I{item}", "store_id": store, "dept_id": "D",
                "wm_yr_wk": np.arange(weeks), "week_index": np.arange(weeks) + 1,
                "week_of_year": np.arange(weeks) % 52 + 1, "has_event": 0, "snap_days": 0,
                "sell_price": price, "units": rng.poisson(mean),
            }))
    return pd.concat(frames, ignore_index=True)


def test_item_estimate_recovers_a_known_elasticity():
    frame = priced_sales(-1.5, items=1, shocks=0.0)
    value, error = elasticity.estimate(frame)
    assert value == pytest.approx(-1.5, abs=4 * error)
    assert error < 0.2


def test_pooled_estimate_removes_shocks_common_to_a_store_week():
    frame = priced_sales(-1.5, items=40, shocks=0.4)
    value, error = elasticity.pooled_estimate(frame)
    assert value == pytest.approx(-1.5, abs=max(4 * error, 0.05))
    # Without weekly effects the same shocks bias the answer upwards.
    naive, _ = elasticity.estimate(frame[frame.item_id == "I0"])
    assert naive > -1.0


def test_empty_shelf_runs_are_dropped_but_single_zero_weeks_stay():
    frame = pd.DataFrame({"item_id": "I", "store_id": "S", "units": [1, 0, 2, 0, 0, 0, 3, 0, 0, 4]})
    assert list(elasticity.drop_empty_shelf_runs(frame).units) == [1, 0, 2, 3, 0, 0, 4]


BY_LEVEL = OUTPUTS / "forecast" / "wrmsse_by_level.csv"


@pytest.mark.skipif(not BY_LEVEL.exists(), reason="run `python -m pipeline.forecast` first")
def test_scorer_reproduces_the_published_m5_benchmarks():
    ours = pd.read_csv(BY_LEVEL)
    for name, published in wrmsse.PUBLISHED.items():
        assert np.abs(ours[name].to_numpy() - np.array(published)).max() < 0.0006, name
