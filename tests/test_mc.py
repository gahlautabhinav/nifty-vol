import numpy as np
import pytest

from nifty_vol.bsm import bsm_price
from nifty_vol.mc import (
    barrier_dao_call,
    bgk_barrier,
    geometric_asian_call,
    mc_asian_call,
    mc_barrier_dao_call,
    mc_european,
)

S = K = 100.0
R = 0.065


@pytest.mark.parametrize("antithetic,control", [(False, False), (True, False), (False, True), (True, True)])
@pytest.mark.parametrize("cp", [1, -1])
def test_european_within_3se(antithetic, control, cp):
    res = mc_european(S, K, 1.0, R, 0.0, 0.2, cp, 200_000, seed=1, antithetic=antithetic, control=control)
    assert abs(res.price - float(bsm_price(S, K, 1.0, R, 0.0, 0.2, cp))) <= 3 * res.se
    assert res.n_paths == 200_000


def test_same_seed_same_result():
    a = mc_european(S, K, 1.0, R, 0.0, 0.2, 1, 50_000, seed=3, antithetic=True)
    b = mc_european(S, K, 1.0, R, 0.0, 0.2, 1, 50_000, seed=3, antithetic=True)
    assert a == b


def test_odd_antithetic_raises():
    with pytest.raises(ValueError):
        mc_european(S, K, 1.0, R, 0.0, 0.2, 1, 200_001, seed=1, antithetic=True)


def test_tiny_chunk_raises():
    with pytest.raises(ValueError):
        mc_european(S, K, 1.0, R, 0.0, 0.2, 1, 10, seed=1, antithetic=True, chunk=1)


def test_remainder_chunk():
    res = mc_european(S, K, 1.0, R, 0.0, 0.2, 1, 250_000, seed=1, chunk=100_000)
    assert res.n_paths == 250_000
    whole = mc_european(S, K, 1.0, R, 0.0, 0.2, 1, 250_000, seed=1, chunk=250_000)
    assert res.price == pytest.approx(whole.price, abs=1e-12)  # same stream, different chunking


def test_se_scales_as_inverse_sqrt_n():
    small = mc_european(S, K, 1.0, R, 0.0, 0.2, 1, 10_000, seed=5).se
    large = mc_european(S, K, 1.0, R, 0.0, 0.2, 1, 1_000_000, seed=5).se
    assert 8 <= small / large <= 12


def test_antithetic_se_uses_pair_means():
    plain = mc_european(S, K, 1.0, R, 0.0, 0.2, 1, 200_000, seed=2)
    anti = mc_european(S, K, 1.0, R, 0.0, 0.2, 1, 200_000, seed=2, antithetic=True)
    assert (plain.se / anti.se) ** 2 > 1.5  # would be ~1 if the n draws were treated as independent


# ---- Asian ----
def test_geometric_closed_form_vs_mc():
    ref = geometric_asian_call(S, K, 0.5, R, 0.0, 0.2, 126)
    res = mc_asian_call(S, K, 0.5, R, 0.0, 0.2, 126, 100_000, seed=11, geometric=True)
    assert abs(res.price - ref) <= 3 * res.se


def test_geometric_closed_form_one_date_is_european():
    assert geometric_asian_call(S, K, 0.5, R, 0.01, 0.2, 1) == pytest.approx(float(bsm_price(S, K, 0.5, R, 0.01, 0.2, 1)), abs=1e-12)


def test_arithmetic_asian_control_agrees_and_below_european():
    plain = mc_asian_call(S, K, 0.5, R, 0.0, 0.2, 126, 100_000, seed=12)
    cv = mc_asian_call(S, K, 0.5, R, 0.0, 0.2, 126, 100_000, seed=12, control=True)
    assert abs(plain.price - cv.price) <= 3 * np.hypot(plain.se, cv.se)
    assert cv.price < float(bsm_price(S, K, 0.5, R, 0.0, 0.2, 1))
    assert (plain.se / cv.se) ** 2 > 20


# ---- Barrier ----
def test_barrier_closed_form_limits():
    vanilla = float(bsm_price(S, K, 0.5, R, 0.0, 0.2, 1))
    assert barrier_dao_call(S, K, 1e-6 * S, 0.5, R, 0.0, 0.2) == pytest.approx(vanilla, abs=1e-10)
    assert barrier_dao_call(S, K, 90.0, 0.5, R, 0.0, 0.2) < vanilla
    with pytest.raises(ValueError):
        barrier_dao_call(S, K, 105.0, 0.5, R, 0.0, 0.2)


def test_bgk_shifts_down_barrier_lower():
    assert bgk_barrier(90.0, 0.2, 0.5 / 126) < 90.0


def test_discrete_barrier_vs_bgk():
    n = 126
    ref = barrier_dao_call(S, K, bgk_barrier(90.0, 0.2, 0.5 / n), 0.5, R, 0.0, 0.2)
    res = mc_barrier_dao_call(S, K, 90.0, 0.5, R, 0.0, 0.2, n, 100_000, seed=13)
    assert abs(res.price - ref) <= 3 * res.se + 0.005 * ref
    cv = mc_barrier_dao_call(S, K, 90.0, 0.5, R, 0.0, 0.2, n, 100_000, seed=13, control=True)
    assert abs(res.price - cv.price) <= 3 * np.hypot(res.se, cv.se)
