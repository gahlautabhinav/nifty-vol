"""Cox-Ross-Rubinstein binomial tree, European and American.

Backward induction on one 1-D array: O(N^2) time, O(N) memory. The American pricer
is a library feature tested against theory only; NIFTY index options are European.
"""
import numpy as np


def crr_price(S, K, tau, r, q, sigma, cp, n_steps, american=False):
    dt = tau / n_steps
    u = np.exp(sigma * np.sqrt(dt))
    d = 1.0 / u
    p = (np.exp((r - q) * dt) - d) / (u - d)
    disc = np.exp(-r * dt)
    u2j = u ** (2.0 * np.arange(n_steps + 1))  # node j at step i: S u^j d^(i-j) = S d^i u^(2j)
    V = np.maximum(cp * (S * d**n_steps * u2j - K), 0.0)
    for i in range(n_steps - 1, -1, -1):
        V = disc * (p * V[1:] + (1 - p) * V[:-1])
        if american:
            V = np.maximum(V, cp * (S * d**i * u2j[: i + 1] - K))
    return float(V[0])
