import itertools

import numpy as np
import pytest

from nifty_vol.bsm import black76_greeks, black76_price, bsm_greeks, bsm_price

EPS = np.finfo(float).eps


def test_bsm_reference_values():
    assert bsm_price(100, 100, 1, 0.05, 0, 0.2, 1) == pytest.approx(10.450583572185565, abs=1e-10)
    assert bsm_price(100, 100, 1, 0.05, 0, 0.2, -1) == pytest.approx(5.573526022256971, abs=1e-10)
    # Hull, Options Futures and Other Derivatives, example 15.6
    assert bsm_price(42, 40, 0.5, 0.1, 0, 0.2, 1) == pytest.approx(4.7594, abs=1e-4)
    assert bsm_price(42, 40, 0.5, 0.1, 0, 0.2, -1) == pytest.approx(0.8086, abs=1e-4)


def test_put_call_parity_random_grid():
    g = np.random.default_rng(0)
    S, K = 100.0, g.uniform(60, 140, 500)
    tau, r, q, s = g.uniform(0.01, 2, 500), g.uniform(0, 0.1, 500), g.uniform(0, 0.05, 500), g.uniform(0.05, 1, 500)
    lhs = bsm_price(S, K, tau, r, q, s, 1) - bsm_price(S, K, tau, r, q, s, -1)
    assert np.max(np.abs(lhs - (S * np.exp(-q * tau) - K * np.exp(-r * tau)))) < 1e-12


def test_black76_is_bsm_with_q_equal_r():
    F, K, tau, r, s = 100.0, np.linspace(70, 130, 13), 0.3, 0.065, 0.25
    for cp in (1, -1):
        assert np.max(np.abs(black76_price(F, K, tau, r, s, cp) - bsm_price(F, K, tau, r, r, s, cp))) < 1e-12


def test_expiry_returns_payoff_without_warnings():
    K = np.array([90.0, 100.0, 110.0])
    with np.errstate(divide="raise", invalid="raise"):
        for cp in (1, -1):
            assert np.array_equal(bsm_price(100, K, 0.0, 0.065, 0.0, 0.2, cp), np.maximum(cp * (100 - K), 0))
            assert np.array_equal(black76_price(100, K, 0.0, 0.065, 0.2, cp), np.maximum(cp * (100 - K), 0))
            g = black76_greeks(100, K, 0.0, 0.065, 0.2, cp)
            assert np.array_equal(g["delta"], cp * (cp * (100 - K) > 0))
            assert all(np.all(g[k] == 0) for k in ("gamma", "vega", "theta", "rho"))


RTOL = {"delta": 1e-5, "gamma": 1e-4, "vega": 1e-5, "theta": 1e-5, "rho": 1e-5}


def _fd_greeks(price, S, tau, r, sigma):
    """Central differences with the bumps of docs/preregistration.md §7."""
    h, hv, ht = 1e-3 * S * sigma * np.sqrt(tau), 1e-4 * sigma, 1e-4 * tau
    return h, {
        "delta": (price(S + h, tau, r, sigma) - price(S - h, tau, r, sigma)) / (2 * h),
        "gamma": (price(S + h, tau, r, sigma) - 2 * price(S, tau, r, sigma) + price(S - h, tau, r, sigma)) / h**2,
        "vega": (price(S, tau, r, sigma + hv) - price(S, tau, r, sigma - hv)) / (2 * hv),
        "theta": -(price(S, tau + ht, r, sigma) - price(S, tau - ht, r, sigma)) / (2 * ht),
        "rho": (price(S, tau, r + 1e-5, sigma) - price(S, tau, r - 1e-5, sigma)) / 2e-5,
    }


GRID = list(itertools.product([0.7, 0.85, 1, 1.15, 1.3], [0.05, 0.2, 0.5, 1.0], [1 / 252, 1 / 52, 0.25, 1], [1, -1]))


def greek_failures():
    """All (model, point, greek) that miss the pre-registered tolerance; used by tests and make_results."""
    fails, n, r = [], 0, 0.065
    cases = [("bsm", q) for q in (0.0, 0.02)] + [("black76", None)]
    for model, q in cases:
        for m, s, t, cp in GRID:
            n += 1
            K = 100.0 * m
            if model == "bsm":
                price = lambda S_, t_, r_, s_: float(bsm_price(S_, K, t_, r_, q, s_, cp))  # noqa: E731
                A = bsm_greeks(100.0, K, t, r, q, s, cp)
            else:
                price = lambda S_, t_, r_, s_: float(black76_price(S_, K, t_, r_, s_, cp))  # noqa: E731
                A = black76_greeks(100.0, K, t, r, s, cp)
            h, fd = _fd_greeks(price, 100.0, t, r, s)
            V = abs(price(100.0, t, r, s))
            for k, rt in RTOL.items():
                tol = rt * abs(float(A[k])) + 1e-8 + (10 * EPS * V / h**2 if k == "gamma" else 0.0)
                if not abs(fd[k] - float(A[k])) <= tol:
                    fails.append((model, q, m, s, t, cp, k))
    return fails, n


def test_greeks_fd_grid():
    fails, n = greek_failures()
    assert n == 480  # 320 BSM (q = 0, 0.02) + 160 Black-76
    assert fails == []
