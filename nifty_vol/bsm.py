"""Black-Scholes-Merton and Black-76 prices and analytic Greeks.

Conventions (docs/preregistration.md §3.1): cp = +1 call, -1 put; tau in years
(trading days / 252 in this project); vega per unit vol; theta = -dV/dtau per year;
rho per unit rate. All functions broadcast over array inputs. At tau = 0 the price is
the payoff, delta is the step function and the other Greeks are 0.
"""
import numpy as np
from scipy.stats import norm


def _d1_d2(S, K, tau, r, q, sigma):
    live = tau > 0
    t = np.where(live, tau, 1.0)  # dummy value where expired, masked out by callers
    st = sigma * np.sqrt(t)
    d1 = (np.log(S / K) + (r - q + 0.5 * sigma * sigma) * t) / st
    return live, t, st, d1, d1 - st


def bsm_price(S, K, tau, r, q, sigma, cp):
    S, K, tau, r, q, sigma, cp = np.broadcast_arrays(*map(np.asarray, (S, K, tau, r, q, sigma, cp)))
    live, t, _, d1, d2 = _d1_d2(S, K, tau, r, q, sigma)
    v = cp * (S * np.exp(-q * t) * norm.cdf(cp * d1) - K * np.exp(-r * t) * norm.cdf(cp * d2))
    return np.where(live, v, np.maximum(cp * (S - K), 0.0))


def bsm_greeks(S, K, tau, r, q, sigma, cp):
    S, K, tau, r, q, sigma, cp = np.broadcast_arrays(*map(np.asarray, (S, K, tau, r, q, sigma, cp)))
    live, t, st, d1, d2 = _d1_d2(S, K, tau, r, q, sigma)
    dq, dr, pdf = np.exp(-q * t), np.exp(-r * t), norm.pdf(d1)
    Nd1, Nd2 = norm.cdf(cp * d1), norm.cdf(cp * d2)
    g = {
        "delta": cp * dq * Nd1,
        "gamma": dq * pdf / (S * st),
        "vega": S * dq * pdf * np.sqrt(t),
        "theta": -S * dq * pdf * sigma / (2 * np.sqrt(t)) + cp * (q * S * dq * Nd1 - r * K * dr * Nd2),
        "rho": cp * K * t * dr * Nd2,
    }
    step = cp * (cp * (S - K) > 0)
    return {k: np.where(live, v, step if k == "delta" else 0.0) for k, v in g.items()}


def black76_price(F, K, tau, r, sigma, cp):
    """Black-76 on a forward/futures price F, discount factor D = exp(-r tau)."""
    return bsm_price(F, K, tau, r, r, sigma, cp)


def black76_greeks(F, K, tau, r, sigma, cp):
    """delta = dV/dF, gamma = d2V/dF2; theta at fixed F and r; rho at fixed F = -tau V."""
    g = bsm_greeks(F, K, tau, r, r, sigma, cp)  # BSM with q = r is Black-76 for every Greek but rho
    g["rho"] = -np.asarray(tau) * black76_price(F, K, tau, r, sigma, cp)
    return g
