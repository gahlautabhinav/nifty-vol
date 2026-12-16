import numpy as np
import pytest

from nifty_vol.bsm import black76_greeks, black76_price, bsm_price
from nifty_vol.targets import greek_failures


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


def test_greeks_fd_grid():
    fails, n = greek_failures()
    assert n == 480  # 320 BSM (q = 0, 0.02) + 160 Black-76
    assert fails == []
