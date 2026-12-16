import warnings
from datetime import date

import numpy as np
import pandas as pd
import pytest

from nifty_vol.hedge import hedge_path, ols, realised_vol


def _gbm(rng, F0, sigma, n):
    z = rng.standard_normal(n)
    return F0 * np.exp(np.concatenate([[0.0], np.cumsum(sigma * np.sqrt(1 / 252) * z - 0.5 * sigma**2 / 252)]))


def _tau(n):
    return np.arange(n, -1, -1) / 252


def test_model_marked_regression_ex_last3():
    """Implementation check on synthetic GBM (sigma_real 15%, sigma_imp 12%, 21 days, 400 paths)."""
    rng = np.random.Generator(np.random.PCG64(7))
    n, ys, xs = 21, [], []
    for _ in range(400):
        F = _gbm(rng, 24000.0, 0.15, n)
        h = hedge_path(F, _tau(n), K=24000.0, sigma=0.12, r=0.06, lot=1, cost_bps=0)
        ys.append(h.pnl.to_numpy()[:-3])
        xs.append(h.gamma_term.to_numpy()[:-3])
    slope, intercept, r2 = ols(np.concatenate(ys), np.concatenate(xs))
    assert 0.85 <= slope <= 1.15
    assert r2 >= 0.85


def test_wrong_gamma_fails_the_band():
    """The band must reject a broken gamma term (doubled)."""
    rng = np.random.Generator(np.random.PCG64(8))
    n, ys, xs = 21, [], []
    for _ in range(200):
        F = _gbm(rng, 24000.0, 0.15, n)
        h = hedge_path(F, _tau(n), K=24000.0, sigma=0.12, r=0.06, lot=1, cost_bps=0)
        ys.append(h.pnl.to_numpy()[:-3])
        xs.append(2 * h.gamma_term.to_numpy()[:-3])
    slope, _, _ = ols(np.concatenate(ys), np.concatenate(xs))
    assert not 0.85 <= slope <= 1.15


def test_market_marks_telescope_when_endpoints_match():
    rng = np.random.Generator(np.random.PCG64(9))
    F = _gbm(rng, 24000.0, 0.15, 10)
    tau = _tau(10)
    model = hedge_path(F, tau, K=24100.0, sigma=0.13, r=0.0, lot=65, cost_bps=6)
    from nifty_vol.bsm import black76_price
    marks = black76_price(F, 24100.0, tau, 0.0, 0.13, 1) * np.r_[1.0, 1 + 0.05 * rng.standard_normal(9), 1.0]
    market = hedge_path(F, tau, K=24100.0, sigma=0.13, r=0.0, lot=65, cost_bps=6, marks=marks)
    assert market.pnl.sum() == pytest.approx(model.pnl.sum(), rel=1e-12)
    assert not np.allclose(market.pnl, model.pnl)


def test_columns_identity_and_lot_scaling():
    rng = np.random.Generator(np.random.PCG64(10))
    F = _gbm(rng, 24000.0, 0.15, 15)
    h1 = hedge_path(F, _tau(15), K=24000.0, sigma=0.12, r=0.06, lot=1, cost_bps=6)
    h75 = hedge_path(F, _tau(15), K=24000.0, sigma=0.12, r=0.06, lot=75, cost_bps=6)
    assert np.allclose(h1.pnl, h1.option_pnl + h1.hedge_pnl + h1.financing - h1.cost)
    assert np.allclose(h75.pnl, 75 * h1.pnl)
    assert np.allclose(h75.gamma_term, 75 * h1.gamma_term)


def test_costs_entry_and_rebalances_none_at_expiry():
    F = np.array([100.0, 101.0, 99.0, 100.5])
    tau = _tau(3)
    h = hedge_path(F, tau, K=100.0, sigma=0.2, r=0.0, lot=1, cost_bps=6)
    d = h.delta.to_numpy()
    expect = 6e-4 * np.abs(np.diff(np.r_[0.0, d])) * F[:-1]
    assert np.allclose(h.cost, expect)
    assert (hedge_path(F, tau, K=100.0, sigma=0.2, r=0.0, lot=1, cost_bps=0).cost == 0).all()


def test_expiry_day_payoff_no_warnings():
    F = np.array([100.0, 102.0, 105.0])
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        h = hedge_path(F, _tau(2), K=103.0, sigma=0.2, r=0.05, lot=1, cost_bps=0)
    # last mark is the payoff max(F_T - K, 0) = 2
    assert h.option_pnl.sum() == pytest.approx(2.0 - h.attrs["C0"])
    assert np.isfinite(h.to_numpy(float)).all()


def test_realised_vol_and_ols():
    F = np.array([100.0, 101.0, 100.0])
    l = np.log([1.01, 100 / 101])
    assert realised_vol(F) == pytest.approx(np.sqrt(252 * np.mean(l**2)))
    x = np.arange(10.0)
    s, i, r2 = ols(3 * x + 2, x)
    assert (s, i, r2) == pytest.approx((3, 2, 1))
    coef, i, r2 = ols(3 * x - x**2 + 1, np.c_[x, x**2])
    assert coef == pytest.approx([3, -1]) and i == pytest.approx(1) and r2 == pytest.approx(1)
