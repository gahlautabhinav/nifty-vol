from datetime import date

import numpy as np
import pandas as pd
import pytest

from nifty_vol.arb import butterfly_raw, butterfly_svi, calendar_raw, calendar_svi, overlap_grid
from nifty_vol.bsm import black76_price
from nifty_vol.filters import filter_quotes
from nifty_vol.forward import f_ref, parity_forward
from nifty_vol.svi import durrleman_g, fit_svi, svi_w

F, R, TAU = 100.0, 0.065, 20 / 252
D = np.exp(-R * TAU)


def _slice(strikes, sigma=0.2, vol=10, oi=10):
    rows = []
    for K in strikes:
        for kind, cp in (("CE", 1), ("PE", -1)):
            rows.append(dict(kind=kind, strike=float(K), close=float(black76_price(F, K, TAU, R, sigma, cp)), volume=vol, oi=oi))
    return pd.DataFrame(rows)


# --- parity forward (§4)
def test_parity_recovers_forward_and_discount():
    fit = parity_forward(_slice(np.arange(95, 106)), F_ref=100.0, tau=TAU)
    assert fit.F == pytest.approx(F, abs=1e-10) and fit.D == pytest.approx(D, abs=1e-10)
    assert fit.r == pytest.approx(R, abs=1e-8) and fit.n_pairs == 11


def test_parity_ignores_unpaired_dedups_and_needs_five_pairs():
    df = _slice([96, 98, 100, 102, 104])
    dup = df.iloc[[0]].assign(close=999.0, volume=1)  # less-traded duplicate of the 96 call
    lone = pd.DataFrame([dict(kind="CE", strike=101.0, close=50.0, volume=10, oi=10)])  # no put
    fit = parity_forward(pd.concat([df, dup, lone]), F_ref=100.0, tau=TAU)
    assert fit.n_pairs == 5 and fit.F == pytest.approx(F, abs=1e-10)
    assert parity_forward(_slice([96, 98, 100, 102]), F_ref=100.0, tau=TAU) is None
    assert parity_forward(_slice([96, 98, 100, 102, 104], vol=0), F_ref=100.0, tau=TAU) is None  # illiquid


def test_parity_robustness_variants():
    df = _slice(np.arange(95, 106), vol=200)
    assert parity_forward(df, 100.0, TAU, window=(0.98, 1.02)).n_pairs == 5
    df.loc[df.strike >= 103, "volume"] = 50
    assert parity_forward(df, 100.0, TAU, min_volume=100).n_pairs == 8
    settle = df.close + np.where(df.kind == "CE", 0.5, 0.0)  # C - P shifted by 0.5 at every strike
    fit = parity_forward(df.assign(settle=settle), 100.0, TAU, price="settle")
    assert fit.F == pytest.approx(F + 0.5 / D, abs=1e-9)  # intercept D*F rises by 0.5
    assert parity_forward(df.assign(settle=settle), 100.0, TAU).F == pytest.approx(F, abs=1e-10)  # default: closes


def test_f_ref_monthly_and_weekly():
    fut = pd.DataFrame(dict(kind="FUT", expiry=[date(2026, 11, 23), date(2026, 12, 29)], close=[101.0, 102.0]))
    monthly = {date(2026, 11, 23), date(2026, 12, 29)}
    assert f_ref(fut, date(2026, 12, 29), monthly) == 102.0
    assert f_ref(fut, date(2026, 11, 17), monthly) == 101.0  # weekly: nearest monthly futures
    assert f_ref(fut, date(2026, 12, 15), monthly) == 102.0  # nearer Dec than Nov: not the front month
    with pytest.raises(ValueError):
        f_ref(fut, date(2027, 1, 25), monthly | {date(2027, 1, 25)})


# --- quote filters (§3.2)
def test_filters_one_reason_each():
    base = dict(kind="CE", strike=105.0, close=float(black76_price(F, 105, TAU, R, 0.2, 1)), volume=10, oi=10)
    rows = [
        base,  # kept
        dict(base, volume=0),  # illiquid
        dict(base, strike=110.0, close=0.3),  # price_floor
        dict(base, strike=120.0, close=1.0),  # moneyness
        dict(base, kind="PE", close=6.0),  # itm_side: put above F
        dict(base, close=float(D * F) + 1.0),  # above_upper
    ]
    kept, rej = filter_quotes(pd.DataFrame(rows), F, D, TAU)
    assert list(rej.reason)[:5] == ["illiquid", "price_floor", "moneyness", "itm_side", "above_upper"]
    assert np.isfinite(kept.iv.astype(float)).all() and 105.0 in set(kept.strike)
    _, rej_t = filter_quotes(pd.DataFrame([base]), F, D, 2 / 252)
    assert list(rej_t.reason) == ["short_tau"]


# --- SVI (§5)
P_OK = (0.01, 0.1, -0.4, 0.02, 0.15)
P_VOGT = (-0.0410, 0.1331, 0.3060, 0.3586, 0.4153)  # Gatheral & Jacquier's butterfly-arbitrage example


def test_svi_recovers_noise_free():
    k = np.linspace(-0.15, 0.15, 25)
    fit = fit_svi(k, svi_w(k, *P_OK), TAU)
    assert fit.rmse_iv < 1e-6 and fit.n == 25
    assert fit_svi(k[:7], svi_w(k[:7], *P_OK), TAU) is None


def test_durrleman():
    k = np.linspace(-1.5, 1.5, 301)
    assert durrleman_g(k, P_OK).min() >= 0
    assert durrleman_g(k, P_VOGT).min() < 0
    assert butterfly_svi(P_OK, k) == 0 and butterfly_svi(P_VOGT, k) > 0


# --- arbitrage counts (§5)
def test_butterfly_raw():
    K = np.array([90, 95, 100, 102.5, 105, 110.0])
    C = np.array([black76_price(F, x, TAU, R, 0.2, 1) for x in K])
    assert butterfly_raw(K, C) == (0, 0)
    bumped = C.copy()
    bumped[2] += 0.5
    assert butterfly_raw(K, bumped) == (0, 1)
    small = C.copy()
    small[2] += 0.04  # under one tick
    assert butterfly_raw(K, small) == (0, 0)
    assert butterfly_raw(K, C[::-1].copy())[0] > 0  # increasing in K


def test_calendar():
    g = overlap_grid((-0.1, 0.1), (-0.05, 0.2))
    assert len(g) == 201 and g[0] == -0.05 and g[-1] == 0.1
    k = np.linspace(-0.1, 0.2, 31)
    w1, w2 = np.full(31, 0.01), np.full(31, 0.02)
    assert calendar_raw(k, w1, k, w2, g) == 0
    w2b = w2.copy()
    w2b[15] = 0.005  # k = 0.05: one grid point lands exactly on it
    assert calendar_raw(k, w1, k, w2b, np.array([0.05])) == 1
    assert calendar_svi(P_OK, (0.02,) + P_OK[1:], g) == 0
    assert calendar_svi((0.02,) + P_OK[1:], P_OK, g) == 201
