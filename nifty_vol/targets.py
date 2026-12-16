"""Evaluators for the pre-registered pricer targets 1-7 (docs/preregistration.md §8).

Each returns a dict with at least {"value", "target", "pass"}; extra keys carry the
data behind the number. Seeds are passed in by scripts/make_results.py, which owns them.
"""
import itertools

import numpy as np

from nifty_vol.bsm import black76_greeks, black76_price, bsm_greeks, bsm_price
from nifty_vol.iv import implied_vol
from nifty_vol.mc import barrier_dao_call, bgk_barrier, mc_asian_call, mc_barrier_dao_call, mc_european
from nifty_vol.tree import crr_price

R = 0.065
EPS = np.finfo(float).eps
CRR_GRID = list(itertools.product([90.0, 100.0, 110.0], [0.1, 0.2, 0.4], [0.25, 0.5, 1.0], [1, -1]))


def _t(value, target, ok, **extra):
    return {"value": value, "target": target, "pass": bool(ok), **extra}


# 1, 2: CRR
def crr_european(n_steps=2000, conv_ns=(250, 500, 1000, 2000, 4000)):
    errs = [abs(crr_price(100, K, t, R, 0, s, cp, n_steps) - float(bsm_price(100, K, t, R, 0, s, cp))) for K, s, t, cp in CRR_GRID]
    ref = float(bsm_price(100, 100, 1, R, 0, 0.2, 1))
    conv = [abs(crr_price(100, 100, 1, R, 0, 0.2, 1, n) - ref) for n in conv_ns]
    slope = float(np.polyfit(np.log(conv_ns), np.log(conv), 1)[0])
    worst = max(errs) / 100
    return _t(worst, "max |CRR(N=2000) - BSM| / S <= 1e-4 over 54 points", worst <= 1e-4, points=len(errs),
              atm_convergence={"N": list(conv_ns), "abs_error": conv, "loglog_slope_no_target": slope})


def crr_american(n_steps=2000):
    put_viol, call_gap = 0, 0.0
    for K, s, t, cp in CRR_GRID:
        eu = crr_price(100, K, t, R, 0, s, cp, n_steps)
        am = crr_price(100, K, t, R, 0, s, cp, n_steps, american=True)
        if cp == -1:
            put_viol += int(am < eu or am < max(K - 100, 0))
        else:
            call_gap = max(call_gap, abs(am - eu) / 100)
    ok = put_viol == 0 and call_gap <= 1e-10
    return _t({"put_violations": put_viol, "max_call_gap_over_S": call_gap},
              "American put >= European put and >= intrinsic; |American - European call|/S <= 1e-10", ok)


# 3: MC error vs paths
def mc_se_slope(seed, ns=(1_000, 10_000, 100_000, 1_000_000)):
    se = [mc_european(100, 100, 1, R, 0, 0.2, 1, n, seed=seed + i).se for i, n in enumerate(ns)]
    slope = float(np.polyfit(np.log(ns), np.log(se), 1)[0])
    return _t(slope, "OLS slope of log SE on log n in [-0.55, -0.45]", -0.55 <= slope <= -0.45, n=list(ns), se=se)


def mc_within_3se(grid_seed, mc_seed, n_points=50, n_paths=100_000):
    g = np.random.Generator(np.random.PCG64(grid_seed))
    m, s, t = g.uniform(0.8, 1.2, n_points), g.uniform(0.1, 0.5, n_points), g.uniform(0.1, 1.0, n_points)
    hits = 0
    for i in range(n_points):
        res = mc_european(100, 100 * m[i], t[i], R, 0, s[i], 1, n_paths, seed=mc_seed + i)
        hits += abs(res.price - float(bsm_price(100, 100 * m[i], t[i], R, 0, s[i], 1))) <= 3 * res.se
    need = int(np.ceil(0.95 * n_points))
    return _t(int(hits), f"at least {need} of {n_points} points within 3 SE", hits >= need, points=n_points)


# 4: variance reduction at equal paths
def vr_antithetic(seed, n_paths=200_000):
    plain = mc_european(100, 100, 1, R, 0, 0.2, 1, n_paths, seed=seed)
    anti = mc_european(100, 100, 1, R, 0, 0.2, 1, n_paths, seed=seed, antithetic=True)
    f = (plain.se / anti.se) ** 2
    return _t(f, "SE^2 plain / SE^2 antithetic >= 1.5", f >= 1.5, plain=plain._asdict(), antithetic=anti._asdict())


def vr_asian_control(seed, n_paths=200_000):
    plain = mc_asian_call(100, 100, 0.5, R, 0, 0.2, 126, n_paths, seed=seed)
    cv = mc_asian_call(100, 100, 0.5, R, 0, 0.2, 126, n_paths, seed=seed, control=True)
    f = (plain.se / cv.se) ** 2
    return _t(f, "SE^2 plain / SE^2 control variate >= 20", f >= 20, plain=plain._asdict(), control=cv._asdict())


# 5: barrier
def barrier_bgk(seed, n_paths=200_000, n_steps=126):
    ref = barrier_dao_call(100, 100, bgk_barrier(90, 0.2, 0.5 / n_steps), 0.5, R, 0, 0.2)
    res = mc_barrier_dao_call(100, 100, 90, 0.5, R, 0, 0.2, n_steps, n_paths, seed=seed)
    diff, tol = abs(res.price - ref), 3 * res.se + 0.005 * ref
    return _t(diff, "|MC - ref| <= 3 SE + 0.005 ref", diff <= tol, tolerance=tol, mc=res._asdict(), ref=ref,
              continuous_closed_form=barrier_dao_call(100, 100, 90, 0.5, R, 0, 0.2))


# 6: Greeks
RTOL = {"delta": 1e-5, "gamma": 1e-4, "vega": 1e-5, "theta": 1e-5, "rho": 1e-5}
GREEK_GRID = list(itertools.product([0.7, 0.85, 1, 1.15, 1.3], [0.05, 0.2, 0.5, 1.0], [1 / 252, 1 / 52, 0.25, 1], [1, -1]))


def _fd(price, S, tau, r, sigma):
    h, hv, ht = 1e-3 * S * sigma * np.sqrt(tau), 1e-4 * sigma, 1e-4 * tau
    return h, {
        "delta": (price(S + h, tau, r, sigma) - price(S - h, tau, r, sigma)) / (2 * h),
        "gamma": (price(S + h, tau, r, sigma) - 2 * price(S, tau, r, sigma) + price(S - h, tau, r, sigma)) / h**2,
        "vega": (price(S, tau, r, sigma + hv) - price(S, tau, r, sigma - hv)) / (2 * hv),
        "theta": -(price(S, tau + ht, r, sigma) - price(S, tau - ht, r, sigma)) / (2 * ht),
        "rho": (price(S, tau, r + 1e-5, sigma) - price(S, tau, r - 1e-5, sigma)) / 2e-5,
    }


def greek_failures():
    """(failures, n_points): failures lists (model, q, K/S, sigma, tau, cp, greek)."""
    fails, n = [], 0
    for model, q in [("bsm", 0.0), ("bsm", 0.02), ("black76", None)]:
        for m, s, t, cp in GREEK_GRID:
            n += 1
            K = 100.0 * m
            if model == "bsm":
                price = lambda S_, t_, r_, s_: float(bsm_price(S_, K, t_, r_, q, s_, cp))  # noqa: E731
                A = bsm_greeks(100.0, K, t, R, q, s, cp)
            else:
                price = lambda S_, t_, r_, s_: float(black76_price(S_, K, t_, r_, s_, cp))  # noqa: E731
                A = black76_greeks(100.0, K, t, R, s, cp)
            h, fd = _fd(price, 100.0, t, R, s)
            V = abs(price(100.0, t, R, s))
            for k, rt in RTOL.items():
                tol = rt * abs(float(A[k])) + 1e-8 + (10 * EPS * V / h**2 if k == "gamma" else 0.0)
                if not abs(fd[k] - float(A[k])) <= tol:
                    fails.append((model, q, m, s, t, cp, k))
    return fails, n


def greeks():
    fails, n = greek_failures()
    return _t(len(fails), f"0 failures over {n} points x 5 Greeks", not fails, points=n, failures=fails)


# 7: IV round-trip
OOB_CASES = [  # (price, K, tau, cp, expected reason) on F = 100, r = 0.065
    (float(np.exp(-R * 0.5) * 10.0), 90.0, 0.5, 1, "below_lower"),
    (0.0, 120.0, 0.5, 1, "below_lower"),
    (0.0, 80.0, 0.5, -1, "below_lower"),
    (float(1.01 * np.exp(-R * 0.5) * 100.0), 100.0, 0.5, 1, "above_upper"),
    (float(np.exp(-R * 0.5) * 100.0), 100.0, 0.5, -1, "above_upper"),
    (float(0.9 * np.exp(-R * 0.5) * 10.0), 90.0, 0.5, 1, "below_lower"),  # strictly below
    (float(1.01 * np.exp(-R * 0.5) * 100.0), 100.0, 0.5, -1, "above_upper"),  # strictly above D*K
    (5.0, 100.0, 0.0, 1, "no_time"),
]


def iv_roundtrip():
    worst, used, failed = 0.0, 0, 0
    for s, m, t, cp in itertools.product(np.linspace(0.05, 1.0, 20), np.linspace(0.7, 1.3, 13), [1 / 252, 1 / 52, 0.25, 0.5, 1], [1, -1]):
        K = 100.0 * m
        if float(black76_greeks(100.0, K, t, R, s, cp)["vega"]) < 1e-4 * 100.0:
            continue
        used += 1
        v, why = implied_vol(float(black76_price(100.0, K, t, R, s, cp)), 100.0, K, t, R, cp)
        if why != "ok":
            failed += 1
        else:
            worst = max(worst, abs(v - s))
    oob_ok = _oob_ok()
    ok =failed == 0 and worst <= 1e-6 and oob_ok
    return _t(worst, "max |sigma_hat - sigma| <= 1e-6 (vega >= 1e-4 F); out-of-bounds prices -> NaN + reason", ok,
              points=used, unsolved=failed, out_of_bounds_cases_ok=oob_ok)


def _oob_ok():
    for p, K, t, cp, want in OOB_CASES:
        v, why = implied_vol(p, 100.0, K, t, R, cp)
        if not (np.isnan(v) and why == want):
            return False
    return True
