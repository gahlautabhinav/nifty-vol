"""Put-call parity forward and discount factor per slice (pre-registration §4)."""
from typing import NamedTuple

import numpy as np
import pandas as pd


class ForwardFit(NamedTuple):
    F: float
    D: float
    r: float
    n_pairs: int


def _liquid(df: pd.DataFrame) -> pd.DataFrame:
    return df[(df.volume > 0) & (df.oi > 0)]


def parity_forward(slice_df: pd.DataFrame, F_ref: float, tau: float, window=(0.95, 1.05), min_volume=0,
                   price="close") -> ForwardFit | None:
    """OLS of C - P on K over strikes where both legs pass the liquidity filter and
    0.95 <= K/F_ref <= 1.05. Slope = -D, intercept = D*F. None if fewer than 5 pairs.
    The keyword arguments exist only for the reported robustness check (make_results.py
    rate-check); the pre-registered fit uses the defaults."""
    opt = _liquid(slice_df[slice_df.kind.isin(["CE", "PE"])])
    opt = opt[(opt.volume >= min_volume) & (opt.strike / F_ref >= window[0]) & (opt.strike / F_ref <= window[1])]
    # ponytail: duplicate (strike, type) rows keep the most traded one
    opt = opt.sort_values("volume", ascending=False).drop_duplicates(["strike", "kind"])
    wide = opt.pivot(index="strike", columns="kind", values=price).dropna()
    if len(wide) < 5 or "CE" not in wide or "PE" not in wide:
        return None
    K = wide.index.to_numpy(float)
    slope, intercept = np.polyfit(K, (wide.CE - wide.PE).to_numpy(float), 1)
    D = -slope
    if not D > 0:
        return None
    return ForwardFit(F=float(intercept / D), D=float(D), r=float(-np.log(D) / tau), n_pairs=len(wide))


def f_ref(day_df: pd.DataFrame, expiry, monthly: set) -> float:
    """Same-expiry futures close for a monthly slice; for a weekly, the close of the monthly
    futures whose expiry is nearest to the slice's (ties to the earlier). This is our reading
    of §4 "nearest monthly futures", fixed before any NSE run; it is not always the front month."""
    fut = day_df[day_df.kind == "FUT"]
    if expiry in monthly:
        row = fut[fut.expiry == expiry]
        if row.empty:
            raise ValueError(f"no futures row for monthly expiry {expiry}")
        return float(row.close.iloc[0])
    gap = fut.expiry.map(lambda e: (abs((e - expiry).days), e))
    return float(fut.loc[gap.idxmin(), "close"])
