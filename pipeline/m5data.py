"""The M5 data as dense arrays: one row per item-store series, one column per day."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import WAREHOUSE_DB, connect

TRAIN_DAYS = 1941      # d_1 .. d_1941 may be used for fitting
HORIZON = 28           # d_1942 .. d_1969 are the holdout


@dataclass
class M5:
    series: pd.DataFrame      # item_id, dept_id, cat_id, store_id, state_id
    units: np.ndarray         # (series, days) float32, holdout included
    price: np.ndarray         # (series, days) float32, NaN when not on sale
    calendar: pd.DataFrame    # one row per day

    @property
    def n_series(self) -> int:
        return len(self.series)

    @property
    def n_days(self) -> int:
        return self.units.shape[1]


def load(path=WAREHOUSE_DB) -> M5:
    con = connect(path, read_only=True)
    wide = con.execute("SELECT * FROM raw_retail.sales_wide ORDER BY store_id, item_id").df()
    hold = con.execute("SELECT * FROM raw_retail.sales_holdout_wide ORDER BY store_id, item_id").df()
    keys = ["item_id", "dept_id", "cat_id", "store_id", "state_id"]
    if not wide[["item_id", "store_id"]].equals(hold[["item_id", "store_id"]]):
        raise ValueError("Holdout series are not in the same order as the history")
    units = np.concatenate([
        wide[[c for c in wide.columns if c.startswith("d_")]].to_numpy(np.float32),
        hold[[c for c in hold.columns if c.startswith("d_")]].to_numpy(np.float32),
    ], axis=1)
    series = wide[keys].reset_index(drop=True)

    calendar = con.execute("SELECT * FROM retail_marts.dim_calendar ORDER BY day_index").df()

    weeks = np.sort(calendar.wm_yr_wk.unique())
    week_col = pd.Series(np.arange(len(weeks)), index=weeks)
    index = series[["item_id", "store_id"]].assign(series_row=np.arange(len(series), dtype=np.int32))
    con.register("series_index", index)
    prices = con.execute(
        "SELECT s.series_row, p.wm_yr_wk, p.sell_price FROM raw_retail.sell_prices p "
        "JOIN series_index s USING (item_id, store_id)"
    ).fetchnumpy()
    con.close()
    by_week = np.full((len(series), len(weeks)), np.nan, dtype=np.float32)
    by_week[prices["series_row"], week_col.loc[prices["wm_yr_wk"]].to_numpy()] = prices["sell_price"]
    price = by_week[:, week_col.loc[calendar.wm_yr_wk].to_numpy()]

    n_days = units.shape[1]
    return M5(series, units, price[:, :n_days], calendar.iloc[:n_days].reset_index(drop=True))
