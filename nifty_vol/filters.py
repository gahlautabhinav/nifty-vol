"""Pre-registered quote filters for the surface (pre-registration §3.2), in order."""
import numpy as np
import pandas as pd

from nifty_vol.iv import implied_vol

ARB_REASONS = {"below_lower", "above_upper"}  # only these count as arbitrage violations


def filter_quotes(slice_df: pd.DataFrame, F: float, D: float, tau: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (kept OTM quotes with `cp`, `k`, `iv`, `w`; rejected rows with `reason`).
    Each rejected row carries the first rule it fails."""
    df = slice_df[slice_df.kind.isin(["CE", "PE"])].copy()
    df["cp"] = np.where(df.kind == "CE", 1, -1)
    m = df.strike / F
    rules = [
        ("illiquid", ~((df.volume > 0) & (df.oi > 0))),
        ("price_floor", ~(df.close >= 0.50)),
        ("moneyness", ~((m >= 0.85) & (m <= 1.15))),
        ("itm_side", ~(((df.cp == 1) & (df.strike >= F)) | ((df.cp == -1) & (df.strike < F)))),
        ("short_tau", pd.Series(tau < 3 / 252 - 1e-12, index=df.index)),
    ]
    df["reason"] = None
    for name, bad in rules:
        df.loc[df.reason.isna() & bad, "reason"] = name
    r = -np.log(D) / tau
    todo = df.reason.isna()
    ivs = [implied_vol(float(p), F, float(K), tau, r, int(c)) for p, K, c in zip(df.close[todo], df.strike[todo], df.cp[todo])]
    df.loc[todo, "iv"] = [s for s, _ in ivs]
    df.loc[todo, "reason"] = [None if why == "ok" else why for _, why in ivs]
    kept = df[df.reason.isna()].drop(columns="reason").sort_values("strike").copy()
    kept["k"] = np.log(kept.strike / F)
    kept["w"] = kept.iv.astype(float) ** 2 * tau
    return kept, df[df.reason.notna()]
