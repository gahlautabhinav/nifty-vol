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
    assert np.allclose(h1.financing, -0.06 * h1.mark * (1 / 252))  # premium financing -r*C_t*dt
    assert np.allclose(h1.hedge_pnl, -h1.delta * np.diff(F))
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


# ---- Task 3.2: paths from bhavcopy rows -------------------------------------------------

from nifty_vol.bsm import black76_price  # noqa: E402
from nifty_vol.hedge import analyse_path, build_paths, choose_window, hedge_rows  # noqa: E402
from nifty_vol.tradedays import trading_days  # noqa: E402

MONTHLY = [date(2025, 11, 25), date(2025, 12, 30), date(2026, 1, 27), date(2026, 2, 24), date(2026, 3, 30),
           date(2026, 4, 28), date(2026, 5, 26), date(2026, 6, 30), date(2026, 7, 28), date(2026, 8, 25),
           date(2026, 9, 29), date(2026, 10, 27), date(2026, 11, 23)]


def test_choose_window_fallback():
    cal = trading_days(date(2025, 11, 1), date(2026, 12, 31))
    have = set(cal)
    n, why, exp = choose_window(MONTHLY, cal, have)
    assert n == 12 and exp == MONTHLY
    n, why, exp = choose_window(MONTHLY, cal, have - {date(2026, 2, 10)})
    assert n == 6 and exp == MONTHLY[6:] and "2026-02-10" in why
    n, why, exp = choose_window(MONTHLY, cal, have - {date(2026, 2, 10), date(2026, 7, 1)})
    assert n == 0 and exp == [] and "2026-07-01" in why


CAL = [date(2026, 1, d) for d in (5, 6, 7, 8, 9)]  # entry 01-05, expiry 01-09: tau0 = 4/252


def _day(d, E, F, sigma=0.15, r=0.06, vols=None, strikes=range(23500, 24600, 100), lot=65, settle=None):
    """Rows for one day: futures + calls/puts of expiry E priced by Black-76 (parity holds exactly)."""
    tau = sum(d < x <= E for x in CAL) / 252
    rows = [dict(date=d, expiry=E, kind="FUT", strike=np.nan, close=F, settle=settle or F, underlying=F - 1.0,
                 volume=1000, oi=1000, lot=lot)]
    for K in strikes:
        for cp, kind in ((1, "CE"), (-1, "PE")):
            p = float(black76_price(F, K, tau, r, sigma, cp))
            v = (vols or {}).get((K, kind), 100)
            rows.append(dict(date=d, expiry=E, kind=kind, strike=float(K), close=round(p, 2), settle=p,
                             underlying=F - 1.0, volume=v, oi=500, lot=lot))
    return rows


def _rows(kw=None):
    kw = kw or {}
    E = CAL[-1]
    Fs = [24020.0, 24100.0, 23950.0, 24210.0, 24150.0]
    out = []
    for i, (d, F) in enumerate(zip(CAL, Fs)):
        out += _day(d, E, F, **(kw.get(i, {})))
    return pd.DataFrame(out)


def test_build_path_basic():
    paths, dropped = build_paths(_rows({4: {"settle": 24160.0}}), CAL, [CAL[0], CAL[-1]])
    assert dropped == [] and len(paths) == 1
    p = paths[0]
    assert p["K"] == 24000.0 and p["lot"] == 65 and p["entry"] == CAL[0]
    assert p["tau"][0] == pytest.approx(4 / 252) and p["tau"][-1] == 0
    assert p["F"][0] == 24020.0 and p["F"][-1] == 24160.0  # expiry day: futures SttlmPric (close is 24150)
    assert p["settle_minus_underlying"] == pytest.approx(24160.0 - 24149.0)
    assert p["D"] == pytest.approx(np.exp(-0.06 * 4 / 252), abs=2e-5)
    assert not p["flagged"].any()


def test_zero_volume_atm_uses_nearest_traded_strike():
    rows = _rows({0: {"vols": {(24000, "CE"): 0}}})
    p = build_paths(rows, CAL, [CAL[0], CAL[-1]])[0][0]
    assert p["K"] in (23900.0, 24100.0)
    assert p["K"] == 24100.0  # |24020 - 24100| = 80 < 120


def test_flagged_day_carries_prior_close():
    rows = _rows({2: {"vols": {(24000, "CE"): 0}}})
    p = build_paths(rows, CAL, [CAL[0], CAL[-1]])[0][0]
    assert list(p["flagged"]) == [False, False, True, False, False]
    assert p["marks"][2] == p["marks"][1]


def test_thin_entry_parity_drops_path():
    rows = _rows({0: {"strikes": range(23800, 24200, 100)}})  # 4 pairs < 5
    paths, dropped = build_paths(rows, CAL, [CAL[0], CAL[-1]])
    assert paths == [] and dropped[0]["expiry"] == "2026-01-09"


def test_hedge_rows_keeps_nearest_two_monthly():
    E1, E2, E3 = date(2026, 1, 27), date(2026, 2, 24), date(2026, 3, 30)
    wk = date(2026, 1, 13)
    df = pd.DataFrame([dict(date=date(2026, 1, 12), expiry=e, kind="FUT", strike=np.nan, close=1.0, settle=1.0,
                            underlying=1.0, volume=1, oi=1, lot=65) for e in (wk, E1, E2, E3)])
    assert set(hedge_rows(df, date(2026, 1, 12)).expiry) == {E1, E2}


def test_analyse_path_model_mark_equals_entry_close():
    p = build_paths(_rows(), CAL, [CAL[0], CAL[-1]])[0][0]
    a = analyse_path(p, p["r"])
    assert a["iv_reason"] == "ok"
    assert a["model"].mark.iloc[0] == pytest.approx(p["marks"][0], abs=1e-6)
    assert a["sigma_imp"] == pytest.approx(0.15, abs=2e-3)  # closes rounded to 0.01
    assert a["pnl_unit"][0] - a["pnl_unit"][6] == pytest.approx(a["model6"].cost.sum()) and a["model6"].cost.sum() > 0
    assert a["pnl_rs"][0] == pytest.approx(65 * a["pnl_unit"][0])


def test_market_iv_failure_carries_previous_iv_and_flags_the_day():
    rows = _rows()
    bad = (rows.date == CAL[3]) & (rows.kind == "CE") & (rows.strike == 24000.0)
    rows.loc[bad, "close"] = 100.0  # F = 24210 on that day: below D*(F - K) ~ 210
    p = build_paths(rows, CAL, [CAL[0], CAL[-1]])[0][0]
    a = analyse_path(p, p["r"])
    m = a["market"]
    assert a["iv_flags"] == {"below_lower": 1}
    assert list(m.iv_flagged) == [False, False, False, True]
    assert m.iv_mkt.iloc[3] == m.iv_mkt.iloc[2]
    assert m.vega_dsigma.iloc[2] == 0 and m.vega_dsigma.iloc[3] == 0  # carried IV, and no IV at expiry


def _pooled(seed, transform):
    rng = np.random.Generator(np.random.PCG64(seed))
    ys, xs = [], []
    for _ in range(12):  # one synthetic 12-path set, as in the calibration (pre-registration 8.1)
        F = _gbm(rng, 24000.0, 0.12, 23)
        h = hedge_path(F, _tau(23), K=24000.0, sigma=0.12, r=0.065, lot=1, cost_bps=0)
        ys.append(transform(h, np.diff(F))[:-3])
        xs.append(h.gamma_term.to_numpy()[:-3])
    return ols(np.concatenate(ys), np.concatenate(xs))


def test_wrong_delta_fails_the_band():
    slope, _, r2 = _pooled(11, lambda h, dF: h.pnl.to_numpy() - 0.05 * dF)  # delta off by 0.05
    assert not (0.85 <= slope <= 1.15 and r2 >= 0.85)


def test_financing_error_shows_only_in_the_intercept():
    """Limitation, not a target: a wrong financing term barely moves slope or R2, so the target-11
    band does not catch it (contrary to the wording of pre-registration 8.1); only the intercept moves."""
    ok = _pooled(11, lambda h, dF: h.pnl.to_numpy())
    flip = _pooled(11, lambda h, dF: h.pnl.to_numpy() - 2 * h.financing.to_numpy())
    assert flip[0] == pytest.approx(ok[0], abs=0.01) and flip[2] == pytest.approx(ok[2], abs=0.01)
    assert flip[1] - ok[1] > 0.1
