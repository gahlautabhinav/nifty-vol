import itertools

import numpy as np
import pytest

from nifty_vol.bsm import bsm_price
from nifty_vol.tree import crr_price

R = 0.065
# Target 1 grid (docs/preregistration.md §8): 54 points
GRID = list(itertools.product([90.0, 100.0, 110.0], [0.1, 0.2, 0.4], [0.25, 0.5, 1.0], [1, -1]))


def test_european_matches_bsm_on_target_grid():
    errs = [abs(crr_price(100, K, t, R, 0, s, cp, 2000) - float(bsm_price(100, K, t, R, 0, s, cp))) for K, s, t, cp in GRID]
    assert len(errs) == 54 and max(errs) <= 1e-4 * 100


def test_atm_convergence_order():
    Ns = [250, 500, 1000, 2000, 4000]
    ref = float(bsm_price(100, 100, 1, R, 0, 0.2, 1))
    err = [abs(crr_price(100, 100, 1, R, 0, 0.2, 1, n) - ref) for n in Ns]
    slope = np.polyfit(np.log(Ns), np.log(err), 1)[0]
    assert -1.5 <= slope <= -0.5


def test_american_bounds_on_target_grid():
    for K, s, t, cp in GRID:
        eu = crr_price(100, K, t, R, 0, s, cp, 2000)
        am = crr_price(100, K, t, R, 0, s, cp, 2000, american=True)
        if cp == -1:
            assert am >= eu and am >= max(K - 100, 0)
        else:  # no dividends: early exercise of a call is never optimal
            assert am - eu <= 1e-10 * 100


def test_american_put_hull_example():
    # Hull, Options Futures and Other Derivatives: S = K = 50, r = 10%, sigma = 40%, T = 5 months, 5 steps
    assert crr_price(50, 50, 5 / 12, 0.1, 0, 0.4, -1, 5, american=True) == pytest.approx(4.48846, abs=1e-5)


def test_american_call_early_exercise_with_dividends():
    am = crr_price(100, 90, 1, R, 0.1, 0.2, 1, 2000, american=True)
    assert am - crr_price(100, 90, 1, R, 0.1, 0.2, 1, 2000) > 0.5


def test_american_put_converges():
    a, b = (crr_price(100, 100, 1, R, 0, 0.2, -1, n, american=True) for n in (2000, 4000))
    assert abs(a - b) < 1e-3
    assert a > float(bsm_price(100, 100, 1, R, 0, 0.2, -1))  # positive early-exercise premium
