"""Pre-registration calibration on synthetic data only (no NSE data, no nifty_vol code).

Run before the `preregistration` tag to check that the pre-registered targets can be
met by correct code, and to set the hedge implementation-check band (target 11).
Everything here uses its own closed forms (scipy.stats.norm), seeded RNGs and
synthetic GBM paths.

    .venv/Scripts/python scripts/calibrate_targets.py

Sections:
  1. Greeks grid (target 6): closed-form BSM Greeks vs central finite differences with
     the pre-registered bumps and tolerances, plus the earlier fixed-bump spec.
  2. Variance reduction / barrier reachability (targets 4b, 5).
  3. Hedge implementation check (target 11): pass rates of candidate bands over
     200 seeded sets of 12 synthetic 23-day paths per realised vol.
Writes results/target_calibration.json.
"""
import itertools
import json
from pathlib import Path

import numpy as np
from scipy.stats import norm

EPS = np.finfo(float).eps


# ---------- 1. Greeks grid ----------
def bsm_price(S, K, t, r, q, s, cp):
    st = s * np.sqrt(t)
    d1 = (np.log(S / K) + (r - q + 0.5 * s * s) * t) / st
    d2 = d1 - st
    return cp * (S * np.exp(-q * t) * norm.cdf(cp * d1) - K * np.exp(-r * t) * norm.cdf(cp * d2))


def bsm_greeks(S, K, t, r, q, s, cp):
    st = s * np.sqrt(t)
    d1 = (np.log(S / K) + (r - q + 0.5 * s * s) * t) / st
    d2 = d1 - st
    dq, dr = np.exp(-q * t), np.exp(-r * t)
    return dict(
        delta=cp * dq * norm.cdf(cp * d1),
        gamma=dq * norm.pdf(d1) / (S * st),
        vega=S * dq * norm.pdf(d1) * np.sqrt(t),
        theta=-(S * dq * norm.pdf(d1) * s / (2 * np.sqrt(t)))
        + cp * (q * S * dq * norm.cdf(cp * d1) - r * K * dr * norm.cdf(cp * d2)),  # -dV/dtau
        rho=cp * K * t * dr * norm.cdf(cp * d2),
    )


def greeks_grid(relative_bumps: bool, gamma_roundoff: bool) -> dict:
    rtol = dict(delta=1e-5, gamma=1e-4, vega=1e-5, theta=1e-5, rho=1e-5)
    fails = {k: 0 for k in rtol}
    S, r, n = 100.0, 0.065, 0
    for m, s, t, cp, q in itertools.product(
        [0.7, 0.85, 1, 1.15, 1.3], [0.05, 0.2, 0.5, 1.0], [1 / 252, 1 / 52, 0.25, 1], [1, -1], [0, 0.02]
    ):
        n += 1
        K = m * S
        P = lambda S_=S, t_=t, r_=r, s_=s: bsm_price(S_, K, t_, r_, q, s_, cp)  # noqa: E731
        A = bsm_greeks(S, K, t, r, q, s, cp)
        h = 1e-3 * S * s * np.sqrt(t)
        hv = 1e-4 * s if relative_bumps else 1e-4
        ht = 1e-4 * t if relative_bumps else 1e-5
        fd = dict(
            delta=(P(S + h) - P(S - h)) / (2 * h),
            gamma=(P(S + h) - 2 * P() + P(S - h)) / h**2,
            vega=(P(s_=s + hv) - P(s_=s - hv)) / (2 * hv),
            theta=-(P(t_=t + ht) - P(t_=t - ht)) / (2 * ht),
            rho=(P(r_=r + 1e-5) - P(r_=r - 1e-5)) / 2e-5,
        )
        for k in rtol:
            tol = rtol[k] * abs(A[k]) + 1e-8
            if k == "gamma" and gamma_roundoff:
                tol += 10 * EPS * abs(P()) / h**2
            if not abs(fd[k] - A[k]) <= tol:
                fails[k] += 1
    return {"points": n, "failures": fails, "total_failures": sum(fails.values())}


# ---------- 2. Variance reduction / barrier reachability ----------
def reachability(n_paths=50_000, seed=7) -> dict:
    S = K = 100.0
    r, s, T, n = 0.065, 0.2, 0.5, 126
    dt = T / n
    g = np.random.default_rng(seed)
    Z = g.standard_normal((n_paths, n))  # 50k x 126 floats, ~50 MB
    X = np.log(S) + np.cumsum((r - 0.5 * s * s) * dt + s * np.sqrt(dt) * Z, axis=1)
    P = np.exp(X)
    disc = np.exp(-r * T)
    arith = disc * np.maximum(P.mean(1) - K, 0)
    geo = disc * np.maximum(np.exp(X.mean(1)) - K, 0)
    beta = np.cov(arith, geo)[0, 1] / geo.var()
    vr_asian = arith.var() / (arith - beta * geo).var()

    def bs_call(T_):
        d1 = (np.log(S / K) + (r + 0.5 * s * s) * T_) / (s * np.sqrt(T_))
        return S * norm.cdf(d1) - K * np.exp(-r * T_) * norm.cdf(d1 - s * np.sqrt(T_))

    def dao_closed(H):  # Reiner-Rubinstein down-and-out call, H < K, q = 0
        lam = (r + 0.5 * s * s) / s**2
        y = np.log(H * H / (S * K)) / (s * np.sqrt(T)) + lam * s * np.sqrt(T)
        cdi = S * (H / S) ** (2 * lam) * norm.cdf(y) - K * np.exp(-r * T) * (H / S) ** (2 * lam - 2) * norm.cdf(
            y - s * np.sqrt(T)
        )
        return bs_call(T) - cdi

    H = 90.0
    dao = disc * np.maximum(P[:, -1] - K, 0) * (P.min(1) > H)
    ref = dao_closed(H * np.exp(-0.5826 * s * np.sqrt(dt)))
    m, se = dao.mean(), dao.std() / np.sqrt(n_paths)
    return {
        "n_paths": n_paths,
        "seed": seed,
        "asian_control_variate_factor": round(float(vr_asian), 1),
        "barrier_mc": round(float(m), 4),
        "barrier_se": round(float(se), 4),
        "barrier_bgk_ref": round(float(ref), 4),
        "barrier_abs_diff": round(float(abs(m - ref)), 4),
        "barrier_tolerance": round(float(3 * se + 0.005 * ref), 4),
    }


# ---------- 3. Hedge implementation check ----------
DT, R, SIG_IMP = 1 / 252, 0.065, 0.12


def b76(F, K, t, s):
    D = np.exp(-R * t)
    if t <= 0:
        return max(F - K, 0.0), D * (F > K), 0.0
    st = s * np.sqrt(t)
    d1 = (np.log(F / K) + 0.5 * st * st) / st
    d2 = d1 - st
    return D * (F * norm.cdf(d1) - K * norm.cdf(d2)), D * norm.cdf(d1), D * norm.pdf(d1) / (F * st)


def hedge_regression(sig_real, seed, n_days=23, n_paths=12, drop_last=0):
    """Per-unit model-marked daily hedged P&L vs the gamma term; returns (slope, R^2)."""
    g = np.random.default_rng(seed)
    Y, X = [], []
    for _ in range(n_paths):
        F = [25000.0]
        for _ in range(n_days):
            F.append(F[-1] * np.exp(sig_real * np.sqrt(DT) * g.standard_normal() - 0.5 * sig_real**2 * DT))
        K = round(F[0] / 50) * 50
        for t in range(n_days - drop_last):
            tau = (n_days - t) * DT
            C, d, G = b76(F[t], K, tau, SIG_IMP)
            C1, _, _ = b76(F[t + 1], K, tau - DT, SIG_IMP)
            Y.append(C1 - C - R * C * DT - d * (F[t + 1] - F[t]))
            X.append(0.5 * G * F[t] ** 2 * (((F[t + 1] - F[t]) / F[t]) ** 2 - SIG_IMP**2 * DT))
    X, Y = np.array(X), np.array(Y)
    slope = np.polyfit(X, Y, 1)[0]
    return slope, np.corrcoef(X, Y)[0, 1] ** 2


def hedge_pass_rates(n_sets=200) -> list:
    bands = {
        "all_days_0.9_1.1_r2_0.9": (0, 0.9, 1.1, 0.9),
        "ex_last3_0.9_1.1_r2_0.9": (3, 0.9, 1.1, 0.9),
        "ex_last3_0.85_1.15_r2_0.85 (pre-registered)": (3, 0.85, 1.15, 0.85),
        "all_days_0.8_1.2_r2_0.8": (0, 0.8, 1.2, 0.8),
    }
    rows = []
    for sr in (0.08, 0.12, 0.16, 0.20):
        runs = {dl: [hedge_regression(sr, seed, drop_last=dl) for seed in range(n_sets)] for dl in (0, 3)}
        row = {"sigma_real": sr}
        for name, (dl, lo, hi, r2) in bands.items():
            row[name] = float(np.mean([lo <= b <= hi and q >= r2 for b, q in runs[dl]]))
        rows.append(row)
        print(row, flush=True)
    return rows


if __name__ == "__main__":
    out = {
        "greeks_preregistered": greeks_grid(relative_bumps=True, gamma_roundoff=True),
        "greeks_earlier_fixed_bumps": greeks_grid(relative_bumps=False, gamma_roundoff=False),
        "reachability": reachability(),
    }
    print(json.dumps(out, indent=1), flush=True)
    out["hedge"] = {
        "setup": "12 paths x 23 trading days, GBM, F0=25000, ATM strike (50-pt grid), sigma_imp=0.12, "
        "r=0.065, dt=1/252, model marks, per unit, 200 seeded sets (seeds 0-199) per realised vol",
        "pass_rates": hedge_pass_rates(),
    }
    Path("results").mkdir(exist_ok=True)
    Path("results/target_calibration.json").write_text(json.dumps(out, indent=1))
