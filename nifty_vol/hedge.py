"""Futures delta hedge of a long call (docs/preregistration.md §6).

Engine: one path of daily closes F_0..F_n (F_n = final settlement) and tau_0..tau_n
(tau_n = 0). Long `lot` calls, short delta_t futures (Black-76 delta at the fixed entry
vol), fractional, rebalanced at each close. Row t covers close t -> close t+1:

    pnl_t = lot * [(C_{t+1} - C_t) - r*C_t*dt - delta_t*(F_{t+1} - F_t)] - cost_t,  dt = 1/252
    cost_t = cost_bps * 1e-4 * |delta_t - delta_{t-1}| * F_t * lot  (delta_{-1} = 0; none at expiry)
    gamma_term_t = lot * 0.5 * Gamma_t * F_t^2 * ((dF/F)^2 - sigma^2 * dt)

C_t is the Black-76 mark at the fixed vol (model marks) or a given array (market marks);
the hedge itself is the same either way. C_n is the payoff max(F_n - K, 0).
"""
import numpy as np
import pandas as pd

from nifty_vol.bsm import black76_greeks, black76_price

DT = 1 / 252


def hedge_path(F, tau, K, sigma, r, lot, cost_bps, marks=None) -> pd.DataFrame:
    F, tau = np.asarray(F, float), np.asarray(tau, float)
    if F.shape != tau.shape or F.ndim != 1 or len(F) < 2 or tau[-1] != 0:
        raise ValueError("F and tau must be equal-length 1-D arrays (>= 2 closes) with tau[-1] == 0")
    g = black76_greeks(F[:-1], K, tau[:-1], r, sigma, 1)
    delta, gamma = g["delta"], g["gamma"]
    C = black76_price(F, K, tau, r, sigma, 1) if marks is None else np.asarray(marks, float).copy()
    C[-1] = max(F[-1] - K, 0.0)
    dF = np.diff(F)
    trade = np.abs(np.diff(np.r_[0.0, delta]))
    out = pd.DataFrame({
        "F": F[:-1], "tau": tau[:-1], "mark": C[:-1], "delta": delta, "gamma": gamma,
        "option_pnl": lot * np.diff(C),
        "hedge_pnl": -lot * delta * dF,
        "financing": -lot * r * C[:-1] * DT,
        "cost": cost_bps * 1e-4 * trade * F[:-1] * lot,
        "gamma_term": lot * 0.5 * gamma * F[:-1] ** 2 * ((dF / F[:-1]) ** 2 - sigma**2 * DT),
    })
    out["pnl"] = out.option_pnl + out.hedge_pnl + out.financing - out.cost
    out.attrs["C0"] = float(C[0])
    return out


def realised_vol(F) -> float:
    """Zero-mean close-to-close estimator: sqrt(252 * mean(ln(F_{t+1}/F_t)^2))."""
    lr = np.diff(np.log(np.asarray(F, float)))
    return float(np.sqrt(252 * np.mean(lr**2)))


def ols(y, x):
    """OLS with intercept. x 1-D -> (slope, intercept, r2); x 2-D -> (coef array, intercept, r2)."""
    y, x = np.asarray(y, float), np.asarray(x, float)
    X = np.c_[np.ones(len(y)), x]
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    r2 = 1 - resid @ resid / np.sum((y - y.mean()) ** 2)
    coef = beta[1] if x.ndim == 1 else beta[1:]
    return coef, float(beta[0]), float(r2)


# ---- paths from bhavcopy rows (pre-registration §2.2, §6.1) -------------------------------

from collections import Counter  # noqa: E402

from nifty_vol.data import monthly_expiries  # noqa: E402
from nifty_vol.forward import parity_forward  # noqa: E402
from nifty_vol.iv import implied_vol  # noqa: E402
from nifty_vol.tradedays import tau_trading  # noqa: E402


def hedge_rows(df: pd.DataFrame, d) -> pd.DataFrame:
    """One day's NIFTY rows cut to the nearest 2 monthly expiries on or after d (low RAM).
    That covers the held expiry on every path day, including the entry day."""
    keep = sorted(e for e in monthly_expiries(df.expiry) if e >= d)[:2]
    return df[df.expiry.isin(keep)]


def choose_window(monthly: list, cal: list, available: set) -> tuple[int, str, list]:
    """§2.2: monthly = the 13 monthly expiries Nov 2025..Nov 2026 (path k enters on monthly[k-1]).
    12 paths if every trading day from monthly[0] to monthly[-1] has a file; otherwise the 6 most
    recent (enter on monthly[-7]); otherwise none, with what is missing."""
    def gaps(lo):
        return [d for d in cal if lo <= d <= monthly[-1] and d not in available]

    m12 = gaps(monthly[0])
    if not m12:
        return 12, "all trading days of the 12-path window present", list(monthly)
    m6 = gaps(monthly[-7])
    why12 = "missing in the 12-path window: " + ", ".join(map(str, m12))
    if not m6:
        return 6, why12, list(monthly[-7:])
    return 0, why12 + "; missing in the 6-path window: " + ", ".join(map(str, m6)), []


def _calls(day: pd.DataFrame) -> pd.DataFrame:
    c = day[day.kind == "CE"].sort_values("volume", ascending=False).drop_duplicates("strike")
    return c.set_index("strike")


def build_paths(rows: pd.DataFrame, cal: list, monthly: list) -> tuple[list, list]:
    """Path k enters at the close of monthly[k-1] and exits at final settlement of monthly[k]."""
    paths, dropped = [], []
    by_day = {d: g for d, g in rows.groupby("date")}
    for entry, E in zip(monthly[:-1], monthly[1:]):
        days = [d for d in cal if entry <= d <= E]
        ent = by_day[entry][by_day[entry].expiry == E]
        fut0 = ent[ent.kind == "FUT"]
        if fut0.empty:
            raise ValueError(f"no futures row for {E} on {entry}")
        F0, tau0 = float(fut0.close.iloc[0]), tau_trading(entry, E, cal)
        fit = parity_forward(ent, F0, tau0)
        if fit is None:
            dropped.append({"expiry": str(E), "entry": str(entry), "reason": "entry parity fit: fewer than 5 pairs or non-positive D"})
            continue
        calls = _calls(ent)
        order = sorted(calls.index, key=lambda k: (abs(k - fit.F), k))  # ties to the lower strike
        K = next((k for k in order if calls.volume[k] > 0), None)
        if K is None:
            dropped.append({"expiry": str(E), "entry": str(entry), "reason": "no call of the held expiry traded on entry day"})
            continue
        F, marks, flagged = [], [], []
        for d in days:
            day = by_day[d][by_day[d].expiry == E]
            fut = day[day.kind == "FUT"]
            if fut.empty:
                raise ValueError(f"no futures row for {E} on {d}")
            F.append(float(fut.settle.iloc[0] if d == E else fut.close.iloc[0]))
            c = _calls(day)
            traded = K in c.index and c.volume[K] > 0
            if d == E:
                marks.append(np.nan)  # replaced by the payoff max(F_T - K, 0)
                flagged.append(False)
            else:
                marks.append(float(c.close[K]) if traded else marks[-1])
                flagged.append(not traded)
        last = by_day[E][(by_day[E].expiry == E) & (by_day[E].kind == "FUT")]
        paths.append({
            "expiry": E, "entry": entry, "days": days, "K": float(K), "lot": int(calls.lot[K]),
            "F": np.array(F), "tau": np.array([tau_trading(d, E, cal) for d in days]),
            "marks": np.array(marks), "flagged": np.array(flagged),
            "D": fit.D, "r": fit.r, "F_parity": fit.F, "n_pairs": fit.n_pairs,
            "settle_minus_underlying": float(last.settle.iloc[0] - last.underlying.iloc[0]),
        })
    return paths, dropped


def analyse_path(p: dict, r: float) -> dict:
    """Entry IV from the entry close on F_0 with D_0 = exp(-r*tau_0), held fixed; model-marked
    hedge at 0 and 6 bps; market-marked hedge (per unit, 0 bps) with the daily market IV
    solved on the same day's F with D_t = exp(-r*tau_t), carried forward where it fails."""
    F, tau, K, C0 = p["F"], p["tau"], p["K"], float(p["marks"][0])
    sigma, reason = implied_vol(C0, F[0], K, tau[0], r, 1)
    out = {"iv_reason": reason, "sigma_imp": sigma, "sigma_real": realised_vol(F)}
    if reason != "ok":
        return out
    model = {b: hedge_path(F, tau, K, sigma, r, 1, b) for b in (0, 6)}
    market = hedge_path(F, tau, K, sigma, r, 1, 0, marks=p["marks"])
    iv, iv_flag, flags = [], [], Counter()
    for t in range(len(F) - 1):
        s, why = implied_vol(float(p["marks"][t]), F[t], K, tau[t], r, 1)
        if why != "ok":
            flags[why] += 1
            s = iv[-1] if iv else sigma
        iv.append(s)
        iv_flag.append(why != "ok")
    iv = np.array(iv)
    vega = black76_greeks(F[:-1], K, tau[:-1], r, iv, 1)["vega"]
    market["iv_mkt"] = iv
    market["iv_flagged"] = iv_flag
    market["vega_dsigma"] = vega * np.diff(np.r_[iv, iv[-1]])  # no IV at tau = 0: last d-sigma is 0
    out.update({
        "model": model[0], "model6": model[6], "market": market, "iv_flags": dict(flags),
        "pnl_unit": {b: float(m.pnl.sum()) for b, m in model.items()},
        "pnl_rs": {b: float(p["lot"] * m.pnl.sum()) for b, m in model.items()},
        "pnl_unit_market": float(market.pnl.sum()),
    })
    return out
