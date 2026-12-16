"""Monte Carlo under risk-neutral GBM with antithetic and control variates.

Paths use exact log-normal steps and are simulated in chunks of at most `chunk` draws,
advancing one time step at a time, so memory is O(chunk) whatever the number of
monitoring dates. Only running sums are kept.

Antithetic, "equal paths" (docs/preregistration.md §7): n_paths draws = n_paths/2
pairs; the SE comes from the n_paths/2 pair means. Control variates: beta is
estimated from the same sample.
"""
from typing import NamedTuple

import numpy as np
from scipy.stats import norm

from nifty_vol.bsm import bsm_price


class MCResult(NamedTuple):
    price: float
    se: float
    n_paths: int


class _Acc:
    """Running sums of (Y, X) over independent samples."""

    def __init__(self):
        self.n = 0
        self.sy = self.syy = self.sx = self.sxx = self.sxy = 0.0

    def add(self, y, x):
        self.n += y.size
        self.sy += y.sum()
        self.syy += (y * y).sum()
        self.sx += x.sum()
        self.sxx += (x * x).sum()
        self.sxy += (x * y).sum()

    def result(self, control_mean=None, n_paths=None):
        n = self.n
        my, mx = self.sy / n, self.sx / n
        vyy = (self.syy - n * my * my) / (n - 1)
        if control_mean is None:
            return MCResult(my, float(np.sqrt(max(vyy, 0.0) / n)), n_paths)
        vxx = (self.sxx - n * mx * mx) / (n - 1)
        vxy = (self.sxy - n * mx * my) / (n - 1)
        beta = vxy / vxx
        resid = max(vyy - beta * vxy, 0.0)  # Var(Y - beta X) at the fitted beta
        return MCResult(my - beta * (mx - control_mean), float(np.sqrt(resid / n)), n_paths)


def _run(payoff, n_steps, S, tau, r, q, sigma, n_paths, seed, antithetic, chunk):
    """payoff(path_stats) -> (Y, X); path_stats has 'last', 'mean', 'logmean', 'min' over monitoring dates."""
    if antithetic and n_paths % 2:
        raise ValueError("antithetic sampling needs an even n_paths")
    if chunk < 2:
        raise ValueError("chunk must be at least 2")
    if antithetic:
        chunk -= chunk % 2  # keep pairs whole within a chunk
    rng = np.random.Generator(np.random.PCG64(seed))
    dt = tau / n_steps
    drift, vol = (r - q - 0.5 * sigma * sigma) * dt, sigma * np.sqrt(dt)
    acc, done = _Acc(), 0
    while done < n_paths:
        m = min(chunk, n_paths - done)
        signs = (1.0, -1.0) if antithetic else (1.0,)
        k = m // len(signs)  # independent draws in this chunk
        logs = [np.full(k, np.log(S)) for _ in signs]
        ssum = [np.zeros(k) for _ in signs]
        lsum = [np.zeros(k) for _ in signs]
        smin = [np.full(k, np.inf) for _ in signs]
        for _ in range(n_steps):
            z = rng.standard_normal(k)
            for a, sgn in enumerate(signs):
                logs[a] += drift + sgn * vol * z
                s = np.exp(logs[a])
                ssum[a] += s
                lsum[a] += logs[a]
                np.minimum(smin[a], s, out=smin[a])
        ys, xs = zip(
            *(
                payoff({"last": np.exp(logs[a]), "mean": ssum[a] / n_steps, "logmean": lsum[a] / n_steps, "min": smin[a]})
                for a in range(len(signs))
            )
        )
        acc.add(np.mean(ys, axis=0), np.mean(xs, axis=0))  # pair means when antithetic
        done += m
    return acc


def mc_european(S, K, tau, r, q, sigma, cp, n_paths, seed, antithetic=False, control=False, chunk=100_000):
    """Control variate: discounted S_T, known mean S exp(-q tau)."""
    disc = np.exp(-r * tau)

    def payoff(p):
        return disc * np.maximum(cp * (p["last"] - K), 0.0), disc * p["last"]

    acc = _run(payoff, 1, S, tau, r, q, sigma, n_paths, seed, antithetic, chunk)
    return acc.result(S * np.exp(-q * tau) if control else None, n_paths)


def geometric_asian_call(S, K, tau, r, q, sigma, n_steps):
    """Discrete geometric-average call, monitoring at t_i = i tau / n, i = 1..n."""
    n = n_steps
    mu = np.log(S) + (r - q - 0.5 * sigma * sigma) * tau * (n + 1) / (2 * n)
    sg = sigma * np.sqrt(tau * (n + 1) * (2 * n + 1) / (6 * n * n))
    d1 = (mu - np.log(K) + sg * sg) / sg
    return float(np.exp(-r * tau) * (np.exp(mu + 0.5 * sg * sg) * norm.cdf(d1) - K * norm.cdf(d1 - sg)))


def mc_asian_call(S, K, tau, r, q, sigma, n_steps, n_paths, seed, antithetic=False, control=False, chunk=100_000,
                  geometric=False):
    """Arithmetic-average call (geometric=True prices the geometric payoff, for testing).
    Control variate: the geometric-average payoff, known mean geometric_asian_call."""
    disc = np.exp(-r * tau)

    def payoff(p):
        geo = disc * np.maximum(np.exp(p["logmean"]) - K, 0.0)
        return (geo if geometric else disc * np.maximum(p["mean"] - K, 0.0)), geo

    acc = _run(payoff, n_steps, S, tau, r, q, sigma, n_paths, seed, antithetic, chunk)
    return acc.result(geometric_asian_call(S, K, tau, r, q, sigma, n_steps) if control else None, n_paths)


def barrier_dao_call(S, K, H, tau, r, q, sigma):
    """Continuously monitored down-and-out call, H <= K (Reiner-Rubinstein: C - C_di)."""
    if H > K:
        raise ValueError("barrier_dao_call implements H <= K only")
    st = sigma * np.sqrt(tau)
    lam = (r - q + 0.5 * sigma * sigma) / sigma**2
    y = np.log(H * H / (S * K)) / st + lam * st
    cdi = S * np.exp(-q * tau) * (H / S) ** (2 * lam) * norm.cdf(y) - K * np.exp(-r * tau) * (H / S) ** (
        2 * lam - 2
    ) * norm.cdf(y - st)
    return float(bsm_price(S, K, tau, r, q, sigma, 1) - cdi)


def bgk_barrier(H, sigma, dt):
    """Broadie-Glasserman-Kou continuity correction for a down barrier monitored every dt."""
    return H * np.exp(-0.5826 * sigma * np.sqrt(dt))


def mc_barrier_dao_call(S, K, H, tau, r, q, sigma, n_steps, n_paths, seed, antithetic=False, control=False,
                        chunk=100_000):
    """Down-and-out call monitored at t_i = i tau / n, i = 1..n. Control variate: the European call."""
    disc = np.exp(-r * tau)

    def payoff(p):
        call = disc * np.maximum(p["last"] - K, 0.0)
        return call * (p["min"] > H), call

    acc = _run(payoff, n_steps, S, tau, r, q, sigma, n_paths, seed, antithetic, chunk)
    return acc.result(float(bsm_price(S, K, tau, r, q, sigma, 1)) if control else None, n_paths)
