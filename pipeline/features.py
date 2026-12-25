"""Features for direct multi-horizon forecasting.

A sample is (series, origin, horizon): everything known on the origin day, plus
what is known in advance about the target day ``origin + horizon`` (calendar and
shelf price). One model serves all 28 horizons, so nothing is fed back in.

Days are 0-based column numbers. No feature reads sales after the origin.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .m5data import M5

CATEGORICAL = ["store", "dept", "cat", "wday", "event"]


def _cumulative(matrix: np.ndarray) -> np.ndarray:
    """``out[:, k]`` is the sum of the first ``k`` columns."""
    out = np.zeros((matrix.shape[0], matrix.shape[1] + 1), dtype=np.float64)
    np.cumsum(matrix, axis=1, out=out[:, 1:])
    return out


class FeatureBuilder:
    def __init__(self, data: M5):
        self.data = data
        series, calendar = data.series, data.calendar
        self.units = data.units
        self.sum = _cumulative(data.units)
        self.squares = _cumulative(np.square(data.units, dtype=np.float32))
        self.zeros = _cumulative((data.units == 0).astype(np.float32))
        on_sale = np.isfinite(data.price)
        self.price = data.price
        self.price_sum = _cumulative(np.nan_to_num(data.price))
        self.price_count = _cumulative(on_sale.astype(np.float32))
        sold = data.units > 0
        self.first_sale = np.where(sold.any(axis=1), sold.argmax(axis=1), data.n_days)

        self.codes = {name: pd.factorize(series[column], sort=True)[0].astype(np.int16)
                      for name, column in (("store", "store_id"), ("dept", "dept_id"), ("cat", "cat_id"))}
        # Groups whose recent level informs sparse series: the same item in
        # other stores, and the same department in the same store.
        self.item_group = pd.factorize(series.item_id, sort=True)[0]
        self.dept_group = pd.factorize(series.store_id + "|" + series.dept_id, sort=True)[0]
        self.item_sum, self.item_size = self._group_sum(self.item_group)
        self.dept_sum, self.dept_size = self._group_sum(self.dept_group)

        self.wday = calendar.wday.to_numpy(np.int16)
        self.month = calendar.month.to_numpy(np.int16)
        self.dom = pd.to_datetime(calendar.date).dt.day.to_numpy(np.int16)
        events = calendar.event_type.fillna("None")
        self.event = pd.Categorical(events, categories=["None", *sorted(set(events) - {"None"})]).codes.astype(np.int16)
        snap = calendar[["snap_CA", "snap_TX", "snap_WI"]].to_numpy(np.int8)
        state = pd.Categorical(series.state_id, categories=["CA", "TX", "WI"]).codes
        self.snap = snap.T[state]  # (series, days)

    def _group_sum(self, group: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        totals = np.zeros((group.max() + 1, self.units.shape[1]), dtype=np.float32)
        np.add.at(totals, group, self.units)
        return _cumulative(totals), np.bincount(group)

    def build(self, series: np.ndarray, origin: np.ndarray, horizon: np.ndarray) -> tuple[np.ndarray, list[str]]:
        target = origin + horizon
        end = origin + 1  # cumulative index covering days up to the origin

        def mean(cum, rows, window):
            start = np.maximum(end - window, 0)
            return (cum[rows, end] - cum[rows, start]) / np.maximum(end - start, 1)

        columns: dict[str, np.ndarray] = {"horizon": horizon}
        m7, m28 = mean(self.sum, series, 7), mean(self.sum, series, 28)
        columns["last"] = self.units[series, origin]
        columns["mean_7"], columns["mean_28"] = m7, m28
        columns["mean_91"] = mean(self.sum, series, 91)
        columns["mean_365"] = mean(self.sum, series, 365)
        columns["std_28"] = np.sqrt(np.maximum(mean(self.squares, series, 28) - m28**2, 0))
        columns["zero_share_28"] = mean(self.zeros, series, 28)
        columns["zero_share_91"] = mean(self.zeros, series, 91)

        # Same weekday as the target, going back from the last one observed.
        weeks_back = np.ceil(horizon / 7).astype(np.int64)
        same_day = np.stack([self.units[series, np.maximum(target - 7 * (weeks_back + k), 0)] for k in range(8)], axis=1)
        columns["weekday_last"] = same_day[:, 0]
        columns["weekday_mean_4"] = same_day[:, :4].mean(axis=1)
        columns["weekday_mean_8"] = same_day.mean(axis=1)

        item = self.item_group[series]
        columns["item_mean_28"] = mean(self.item_sum, item, 28) / self.item_size[item]
        dept = self.dept_group[series]
        d7, d28 = mean(self.dept_sum, dept, 7), mean(self.dept_sum, dept, 28)
        columns["dept_mean_28"] = d28 / self.dept_size[dept]
        columns["dept_momentum"] = d7 / np.maximum(d28, 1e-6)

        price_now = self.price[series, target]
        start = np.maximum(end - 364, 0)
        usual = ((self.price_sum[series, end] - self.price_sum[series, start])
                 / np.maximum(self.price_count[series, end] - self.price_count[series, start], 1))
        columns["price"] = price_now
        columns["price_vs_usual"] = price_now / np.where(usual > 0, usual, np.nan)
        columns["price_vs_last_week"] = price_now / self.price[series, np.maximum(target - 7, 0)]

        columns["wday"] = self.wday[target]
        columns["month"] = self.month[target]
        columns["day_of_month"] = self.dom[target]
        columns["event"] = self.event[target]
        columns["event_tomorrow"] = (self.event[np.minimum(target + 1, len(self.event) - 1)] > 0).astype(np.int8)
        columns["snap"] = self.snap[series, target]
        for name, codes in self.codes.items():
            columns[name] = codes[series]

        names = list(columns)
        matrix = np.empty((len(series), len(names)), dtype=np.float32)
        for i, name in enumerate(names):
            matrix[:, i] = columns[name]
        return matrix, names

    def training_sample(self, train_end: int, rows: int, lookback: int, rng: np.random.Generator):
        """Random (series, origin, horizon) triples whose target is before ``train_end``."""
        take = int(rows * 1.35)  # some are dropped below
        series = rng.integers(0, self.data.n_series, take)
        target = rng.integers(train_end - lookback, train_end, take)
        horizon = rng.integers(1, 29, take)
        origin = target - horizon
        keep = np.isfinite(self.price[series, target]) & (self.first_sale[series] <= origin - 28)
        series, origin, horizon = series[keep][:rows], origin[keep][:rows], horizon[keep][:rows]
        return series, origin, horizon, self.units[series, origin + horizon]
