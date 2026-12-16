import numpy as np
import pytest

from nifty_vol.bsm import black76_price
from nifty_vol.iv import implied_vol, implied_vol_array
from nifty_vol.targets import iv_roundtrip

F, R = 100.0, 0.065


def test_roundtrip_grid():
    res = iv_roundtrip()
    assert res["points"] > 1000 and res["unsolved"] == 0
    assert res["value"] <= 1e-6 and res["pass"]


@pytest.mark.parametrize(
    "price,K,tau,cp,reason",
    [
        (np.exp(-R * 0.5) * 10.0, 90.0, 0.5, 1, "below_lower"),  # exactly intrinsic (discounted)
        (0.0, 120.0, 0.5, 1, "below_lower"),  # zero price, OTM call
        (0.0, 80.0, 0.5, -1, "below_lower"),  # zero price, OTM put
        (1.01 * np.exp(-R * 0.5) * F, 100.0, 0.5, 1, "above_upper"),
        (np.exp(-R * 0.5) * 100.0, 100.0, 0.5, -1, "above_upper"),  # put at D*K
        (5.0, 100.0, 0.0, 1, "no_time"),
    ],
)
def test_no_solution_reasons(price, K, tau, cp, reason):
    v, why = implied_vol(price, F, K, tau, R, cp)
    assert np.isnan(v) and why == reason


def test_array_wrapper():
    K = np.array([90.0, 100.0, 110.0])
    p = black76_price(F, K, 0.25, R, 0.2, 1)
    vols, reasons = implied_vol_array(np.append(p, 0.0), F, np.append(K, 120.0), 0.25, R, 1)
    assert np.allclose(vols[:3], 0.2, atol=1e-9) and list(reasons) == ["ok", "ok", "ok", "below_lower"]
