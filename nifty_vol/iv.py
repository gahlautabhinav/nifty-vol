"""Black-76 implied volatility (Brent) with explicit no-solution reasons.

Reasons: "ok"; "bad_input" (non-finite price or cp not +/-1); "no_time" (tau <= 0);
"below_lower" / "above_upper" (price outside, or within 1e-12*F of, the no-arbitrage
bounds; only these two count as arbitrage violations); "vol_out_of_bracket" (inside the
bounds but the root lies outside the solver's vol bracket [1e-4, 5]); "low_vega" (vega
at the root < 1e-8*F, so the vol is not meaningfully determined by the price).
"""
import numpy as np
from scipy.optimize import brentq

from nifty_vol.bsm import black76_greeks, black76_price

VOL_LO, VOL_HI = 1e-4, 5.0


def implied_vol(price, F, K, tau, r, cp):
    if not np.isfinite(price) or cp not in (1, -1):
        return np.nan, "bad_input"
    if tau <= 0:
        return np.nan, "no_time"
    D = np.exp(-r * tau)
    lower = D * max(cp * (F - K), 0.0)
    upper = D * (F if cp == 1 else K)
    if price <= lower + 1e-12 * F:
        return np.nan, "below_lower"
    if price >= upper - 1e-12 * F:
        return np.nan, "above_upper"

    def f(s):
        return float(black76_price(F, K, tau, r, s, cp)) - price

    if f(VOL_LO) > 0 or f(VOL_HI) < 0:
        return np.nan, "vol_out_of_bracket"
    s = brentq(f, VOL_LO, VOL_HI, xtol=1e-12)
    if float(black76_greeks(F, K, tau, r, s, cp)["vega"]) < 1e-8 * F:
        return np.nan, "low_vega"
    return s, "ok"


def implied_vol_array(price, F, K, tau, r, cp):
    args = np.broadcast_arrays(*map(np.asarray, (price, F, K, tau, r, cp)))
    out = [implied_vol(*(float(a[i]) for a in args[:5]), int(args[5][i])) for i in np.ndindex(args[0].shape)]
    vols = np.array([v for v, _ in out], dtype=float).reshape(args[0].shape)
    reasons = np.array([w for _, w in out], dtype=object).reshape(args[0].shape)
    return vols, reasons
