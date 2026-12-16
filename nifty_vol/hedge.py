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
