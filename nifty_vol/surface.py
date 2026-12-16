"""NIFTY surface pipeline per trade date (pre-registration §2.1, §3-§5, targets 8-10).

Per day: slices -> F_ref -> parity forward -> quote filters -> SVI -> arbitrage checks.
The arbitrage checks run on fitted slices only, so raw and fitted counts cover the same
slices and the same calendar pairs (consecutive fitted expiries on one trade date).
"""
from collections import Counter

import numpy as np
import pandas as pd

from nifty_vol.arb import GRID_N, butterfly_raw, butterfly_svi, calendar_raw, calendar_svi, overlap_grid
from nifty_vol.data import monthly_expiries, surface_slices
from nifty_vol.filters import ARB_REASONS, filter_quotes
from nifty_vol.forward import f_ref, parity_forward
from nifty_vol.svi import fit_svi
from nifty_vol.tradedays import tau_trading


def run_day(df: pd.DataFrame, d, cal_days) -> dict:
    """df = load_bhavcopy output for trade date d. Returns slices, drops, rejects, calendar pairs."""
    opt_exp = sorted(set(df.loc[df.kind != "FUT", "expiry"]))
    monthly = monthly_expiries(set(df.expiry))
    out = {"slices": [], "dropped": [], "rejects": Counter(), "quotes": {}, "calendar": []}
    for e in surface_slices(opt_exp, d, cal_days):
        tau = tau_trading(d, e, cal_days)
        sdf = df[df.expiry == e]
        Fr = f_ref(df, e, monthly)
        fit = parity_forward(sdf, Fr, tau)
        rec = {"date": d.isoformat(), "expiry": e.isoformat(), "tau": tau, "monthly": e in monthly, "F_ref": Fr}
        if fit is None:
            out["dropped"].append({**rec, "reason": "fewer than 5 parity pairs or non-positive D"})
            continue
        rec.update(F=fit.F, D=fit.D, r=fit.r, n_pairs=fit.n_pairs)
        if e in monthly:
            rec["fwd_minus_fut_bps"] = (fit.F - Fr) / Fr * 1e4
        kept, rej = filter_quotes(sdf, fit.F, fit.D, tau)
        out["rejects"].update(rej.reason)
        rec["bound_violations"] = int(rej.reason.isin(ARB_REASONS).sum())
        rec["n_quotes"] = len(kept)
        svi = fit_svi(kept.k, kept.w, tau)
        if svi is None:
            out["dropped"].append({**rec, "reason": "fewer than 8 filtered quotes"})
            continue
        calls = np.where(kept.cp == 1, kept.close, kept.close + fit.D * (fit.F - kept.strike))
        mono, conv = butterfly_raw(kept.strike.to_numpy(float), calls)
        kr = (float(kept.k.min()), float(kept.k.max()))
        rec.update(svi=list(svi.params), rmse_iv=svi.rmse_iv, k_range=kr, bfly_raw_monotonicity=mono,
                   bfly_raw_convexity=conv, bfly_svi=butterfly_svi(svi.params, np.linspace(*kr, GRID_N)))
        out["slices"].append(rec)
        out["quotes"][e] = kept[["strike", "cp", "close", "k", "iv", "w"]]
    fitted = out["slices"]
    for s1, s2 in zip(fitted, fitted[1:]):
        g = overlap_grid(s1["k_range"], s2["k_range"])
        q1, q2 = (out["quotes"][pd.Timestamp(s["expiry"]).date()] for s in (s1, s2))
        out["calendar"].append({
            "date": d.isoformat(), "near": s1["expiry"], "far": s2["expiry"], "grid_points": len(g),
            "raw": calendar_raw(q1.k, q1.w, q2.k, q2.w, g) if len(g) else 0,
            "svi": calendar_svi(s1["svi"], s2["svi"], g) if len(g) else 0,
        })
    return out


def summarise(days_out: list[dict], missing_days: list) -> dict:
    slices = [s for o in days_out for s in o["slices"]]
    dropped = [s for o in days_out for s in o["dropped"]]
    cal = [c for o in days_out for c in o["calendar"]]
    rejects = sum((o["rejects"] for o in days_out), Counter())
    with_fwd = slices + [s for s in dropped if "F" in s]
    gaps = [abs(s["fwd_minus_fut_bps"]) for s in with_fwd if s["monthly"]]
    rates = [s["r"] for s in with_fwd]
    vp = np.array([s["rmse_iv"] for s in slices]) * 100  # vol points
    med_gap = float(np.median(gaps))
    med, p90 = float(np.median(vp)), float(np.percentile(vp, 90))
    return {
        "counts": {"days_with_file": len(days_out), "days_missing": [str(d) for d in missing_days],
                   "slices_fitted": len(slices), "slices_dropped": len(dropped),
                   "dropped": [{k: s[k] for k in ("date", "expiry", "reason")} for s in dropped],
                   "quotes_kept": int(sum(s["n_quotes"] for s in slices)), "quotes_rejected_by_reason": dict(rejects)},
        "parity_forward": {"value": med_gap, "target": "median |F_parity - F_futures| / F_futures <= 10 bps, monthly slices",
                           "pass": med_gap <= 10, "n_monthly_slices": len(gaps), "max_abs_bps": float(max(gaps))},
        "implied_rate": {"min": float(min(rates)), "median": float(np.median(rates)), "max": float(max(rates)), "n_slices": len(rates)},
        "svi_rmse": {"value": {"median_vol_points": med, "p90_vol_points": p90},
                     "target": "median <= 0.5 and 90th percentile <= 1.5 vol points (fitted slices)",
                     "pass": med <= 0.5 and p90 <= 1.5, "n_fitted": len(slices), "max_vol_points": float(vp.max())},
        "arbitrage": {
            "note": "counts as found, no target; checks run on fitted slices (pre-registration §5)",
            "bound_violations": {"quotes": int(sum(s["bound_violations"] for s in slices)),
                                 "note": "OTM-only quotes above the 0.50 floor can only breach the upper bound (D*F or D*K)"},
            "butterfly_monotonicity_raw": {"violations": int(sum(s["bfly_raw_monotonicity"] for s in slices)),
                                           "slices_with_any": sum(s["bfly_raw_monotonicity"] > 0 for s in slices)},
            "butterfly_convexity_raw": {"violations": int(sum(s["bfly_raw_convexity"] for s in slices)),
                                        "slices_with_any": sum(s["bfly_raw_convexity"] > 0 for s in slices)},
            "butterfly_svi": {"grid_points": int(sum(s["bfly_svi"] for s in slices)),
                              "slices_with_any": sum(s["bfly_svi"] > 0 for s in slices), "grid_per_slice": GRID_N},
            "calendar_raw": {"grid_points": int(sum(c["raw"] for c in cal)), "pairs_with_any": sum(c["raw"] > 0 for c in cal),
                             "pairs": len(cal)},
            "calendar_svi": {"grid_points": int(sum(c["svi"] for c in cal)), "pairs_with_any": sum(c["svi"] > 0 for c in cal),
                             "pairs": len(cal)},
        },
    }
