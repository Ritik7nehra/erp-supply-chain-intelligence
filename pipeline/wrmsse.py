"""WRMSSE, the accuracy measure of the M5 competition, over its 12 levels.

For every aggregated series: the root mean squared forecast error, scaled by the
mean squared day-to-day change in that series' own history, weighted by its share
of dollar sales in the last 28 training days. Levels count equally.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import sparse

from .m5data import HORIZON, M5

# Official M5 benchmark scores on d_1942..d_1969, levels 1 to 12, from the appendix
# of Makridakis, Spiliotis and Assimakopoulos, "M5 accuracy competition: results,
# findings and conclusions". Matching them shows this scorer is the M5 metric.
PUBLISHED = {
    "naive (last day)": (1.967, 1.904, 1.880, 1.947, 1.914, 1.881, 1.878, 1.798, 1.764, 1.479, 1.360, 1.253),
    "seasonal naive (last week)": (0.560, 0.673, 0.718, 0.623, 0.708, 0.760, 0.829, 0.801, 0.888, 1.223, 1.205, 1.176),
}

LEVELS: list[tuple[str, tuple[str, ...]]] = [
    ("Level1", ()), ("Level2", ("state_id",)), ("Level3", ("store_id",)), ("Level4", ("cat_id",)),
    ("Level5", ("dept_id",)), ("Level6", ("state_id", "cat_id")), ("Level7", ("state_id", "dept_id")),
    ("Level8", ("store_id", "cat_id")), ("Level9", ("store_id", "dept_id")), ("Level10", ("item_id",)),
    ("Level11", ("state_id", "item_id")), ("Level12", ("item_id", "store_id")),
]


def aggregation(series: pd.DataFrame) -> tuple[sparse.csr_matrix, pd.DataFrame]:
    """Matrix that sums the 30,490 bottom series into all 42,840 series."""
    blocks, labels = [], []
    n = len(series)
    for level, columns in LEVELS:
        if columns:
            keys = series[list(columns)].astype(str)
            codes, uniques = pd.factorize(pd.MultiIndex.from_frame(keys), sort=True)
            names = [u + ("X",) * (2 - len(u)) for u in uniques.to_list()]
        else:
            codes, names = np.zeros(n, dtype=np.int64), [("Total", "X")]
        blocks.append(sparse.csr_matrix((np.ones(n), (codes, np.arange(n))), shape=(len(names), n)))
        labels += [(level, a, b) for a, b in names]
    return sparse.vstack(blocks).tocsr(), pd.DataFrame(labels, columns=["level", "key1", "key2"])


class Evaluator:
    """Scores forecasts for the 28 days that follow ``train_end`` (a day count)."""

    def __init__(self, data: M5, train_end: int, matrix=None, labels=None):
        if matrix is None:
            matrix, labels = aggregation(data.series)
        self.matrix, self.labels = matrix, labels
        history = np.asarray(matrix @ data.units[:, :train_end].astype(np.float64))
        self.actual = np.asarray(matrix @ data.units[:, train_end:train_end + HORIZON].astype(np.float64))

        # Scale: mean squared one-day change, counted from the first sale.
        first = np.argmax(history != 0, axis=1)
        change = np.diff(history, axis=1) ** 2
        counted = np.arange(change.shape[1])[None, :] >= first[:, None]
        self.scale = (change * counted).sum(axis=1) / np.maximum(counted.sum(axis=1), 1)

        dollars = data.units[:, train_end - HORIZON:train_end] * np.nan_to_num(data.price[:, train_end - HORIZON:train_end])
        dollar_sales = np.asarray(matrix @ dollars.astype(np.float64)).sum(axis=1)
        level = self.labels.level.to_numpy()
        totals = pd.Series(dollar_sales).groupby(level).transform("sum").to_numpy()
        self.weight = dollar_sales / totals
        self.dollar_sales = dollar_sales

    def errors(self, forecast: np.ndarray) -> np.ndarray:
        """RMSSE of every aggregated series for a bottom-level forecast."""
        aggregated = np.asarray(self.matrix @ forecast.astype(np.float64))
        mse = ((self.actual - aggregated) ** 2).mean(axis=1)
        return np.sqrt(mse / np.where(self.scale > 0, self.scale, np.inf))

    def score(self, forecast: np.ndarray) -> float:
        return float((self.weight * self.errors(forecast)).sum() / len(LEVELS))

    def by_level(self, forecast: np.ndarray) -> pd.Series:
        contribution = pd.Series(self.weight * self.errors(forecast))
        grouped = contribution.groupby(self.labels.level.to_numpy()).sum()
        return grouped.reindex([name for name, _ in LEVELS])
