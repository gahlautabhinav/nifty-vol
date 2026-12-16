from datetime import date

import numpy as np
import pandas as pd
import pytest

from nifty_vol.bsm import black76_price
from nifty_vol.surface import run_day, summarise
from nifty_vol.tradedays import CALENDAR_END, tau_trading, trading_days

D0 = date(2026, 11, 2)
DAYS = trading_days(D0, CALENDAR_END)
F, R = 1000.0, 0.065


def _day():
    rows = []
    for e, vol in ((date(2026, 12, 15), 0.14), (date(2026, 12, 29), 0.15), (date(2027, 1, 25), 0.16)):
        tau = tau_trading(D0, e, DAYS)
        Fe = F * np.exp(0.0 * tau)
        for K in np.arange(850.0, 1151.0, 10.0):
            sig = vol - 0.2 * np.log(K / Fe)  # put skew
            for kind, cp in (("CE", 1), ("PE", -1)):
                rows.append(dict(date=D0, expiry=e, kind=kind, strike=K, close=float(black76_price(Fe, K, tau, R, sig, cp)), volume=5, oi=5))
        if e.day >= 25:  # monthly: has a futures row
            rows.append(dict(date=D0, expiry=e, kind="FUT", strike=np.nan, close=Fe + 0.5, volume=5, oi=5))
    return pd.DataFrame(rows)


def test_run_day_end_to_end():
    out = run_day(_day(), D0, DAYS)
    assert [s["expiry"] for s in out["slices"]] == ["2026-12-15", "2026-12-29", "2027-01-25"]
    s = out["slices"][1]
    assert s["F"] == pytest.approx(F, abs=1e-6) and s["r"] == pytest.approx(R, abs=1e-8)
    assert s["fwd_minus_fut_bps"] == pytest.approx(-0.5 / 1000.5 * 1e4, abs=1e-6)  # futures set 0.5 above F
    assert "fwd_minus_fut_bps" not in out["slices"][0]  # weekly: no futures comparison
    assert all(x["bfly_raw_convexity"] == 0 and x["bfly_raw_monotonicity"] == 0 for x in out["slices"])
    assert [c["svi"] for c in out["calendar"]] == [0, 0]
    res = summarise([out], [])
    assert res["parity_forward"]["pass"] and res["parity_forward"]["n_monthly_slices"] == 2
    assert res["svi_rmse"]["value"]["median_vol_points"] < 0.5
    assert res["counts"]["quotes_rejected_by_reason"]["itm_side"] > 0


def test_thin_slice_dropped():
    df = _day()
    thin = df[(df.expiry != date(2026, 12, 15)) | ((df.strike >= 980) & (df.strike <= 1020))]
    out = run_day(thin, D0, DAYS)
    assert out["dropped"] == [] or out["dropped"][0]["reason"] in ("fewer than 8 filtered quotes", "fewer than 5 parity pairs")
    assert out["dropped"][0]["expiry"] == "2026-12-15"
