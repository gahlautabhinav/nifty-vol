"""Regenerate every number and figure behind the README.

    .venv/Scripts/python scripts/make_results.py pricers [--quick] [--out results]

`readme` writes every README number from results/ (between <!-- results:NAME --> markers).
`rate-check` re-fits the parity rate under robustness variants into <out>/parity_rate_check.json.
`hedge` runs the delta-hedging experiment (targets 11-12, amendment A3) into <out>/hedge.json.
`pricers` evaluates the pre-registered targets 1-7 (docs/preregistration.md §8) and
writes <out>/pricers.json plus convergence figures. --quick shrinks path and step
counts for a smoke run (CI and tests); its numbers are not the reported ones.
"""
import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nifty_vol import targets  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

# Seeds: fixed here, once, before the first run that reports them (pre-registration §7).
SEED_SE_SLOPE = 20261216
SEED_3SE_GRID = 1101
SEED_3SE_MC = 2202
SEED_VR_ANTITHETIC = 3303
SEED_VR_ASIAN = 4404
SEED_BARRIER = 5505

# Seed-robustness check (reported only, no target): the stochastic targets 3a, 3b, 4a, 4b
# and 5 re-run under 5 alternative seed sets, fixed here before that run.
ALT_SEED_SETS = [
    {"se_slope": 11, "grid": 12, "mc": 13, "anti": 14, "asian": 15, "barrier": 16},
    {"se_slope": 21, "grid": 22, "mc": 23, "anti": 24, "asian": 25, "barrier": 26},
    {"se_slope": 31, "grid": 32, "mc": 33, "anti": 34, "asian": 35, "barrier": 36},
    {"se_slope": 41, "grid": 42, "mc": 43, "anti": 44, "asian": 45, "barrier": 46},
    {"se_slope": 51, "grid": 52, "mc": 53, "anti": 54, "asian": 55, "barrier": 56},
]

INK, INK2, BLUE = "#191919", "#666666", "#257de0"


def _style(ax, title, xlabel, ylabel):
    ax.set_title(title, color=INK, fontsize=11, loc="left")
    ax.set_xlabel(xlabel, color=INK2)
    ax.set_ylabel(ylabel, color=INK2)
    ax.tick_params(colors=INK2)
    ax.grid(True, which="major", color="#e6e6e6", linewidth=0.8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#bbbbbb")


def _figures(res, figdir):
    figdir.mkdir(parents=True, exist_ok=True)

    conv = res["crr_european"]["atm_convergence"]
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.loglog(conv["N"], conv["abs_error"], color=BLUE, lw=2, marker="o", ms=8)
    n0, e0 = conv["N"][0], conv["abs_error"][0]
    ax.loglog([n0, conv["N"][-1]], [e0, e0 * n0 / conv["N"][-1]], color=INK2, lw=1, ls="--")
    ax.annotate("slope -1", (conv["N"][-1], e0 * n0 / conv["N"][-1]), color=INK2, fontsize=9,
                xytext=(4, 4), textcoords="offset points")
    _style(ax, f"CRR vs BSM, ATM call (fitted slope {conv['loglog_slope_no_target']:.2f})", "steps N", "|CRR - BSM|")
    fig.tight_layout()
    fig.savefig(figdir / "crr_convergence.png", dpi=150)
    plt.close(fig)

    se = res["mc_se_slope"]
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.loglog(se["n"], se["se"], color=BLUE, lw=2, marker="o", ms=8)
    ax.loglog([se["n"][0], se["n"][-1]], [se["se"][0], se["se"][0] * (se["n"][0] / se["n"][-1]) ** 0.5],
              color=INK2, lw=1, ls="--")
    ax.annotate("slope -1/2", (se["n"][-1], se["se"][0] * (se["n"][0] / se["n"][-1]) ** 0.5), color=INK2, fontsize=9,
                xytext=(4, 4), textcoords="offset points")
    _style(ax, f"Monte Carlo standard error, European call (fitted slope {se['value']:.3f})", "paths n", "standard error")
    fig.tight_layout()
    fig.savefig(figdir / "mc_convergence.png", dpi=150)
    plt.close(fig)

    labels = ["Antithetic\n(European call)", "Geometric control\n(arithmetic Asian)"]
    vals = [res["vr_antithetic"]["value"], res["vr_asian_control"]["value"]]
    fig, ax = plt.subplots(figsize=(6, 3))
    ax.barh(labels, vals, color=BLUE, height=0.45)
    ax.set_xscale("log")
    for y, (v, tgt) in enumerate(zip(vals, (1.5, 20))):
        ax.annotate(f"{v:,.1f}x (target >= {tgt}x)", (v, y), xytext=(4, 0), textcoords="offset points",
                    va="center", color=INK, fontsize=9)
    ax.set_xlim(1, max(vals) * 30)
    _style(ax, "Variance reduction at equal paths (n = 200,000)", "variance reduction factor (log scale)", "")
    fig.tight_layout()
    fig.savefig(figdir / "variance_reduction.png", dpi=150)
    plt.close(fig)


def pricers(out: Path, quick: bool):
    q = quick
    steps = dict(n_steps=200, conv_ns=(50, 100, 200, 400)) if q else {}
    n_mc = 20_000 if q else 200_000
    res = {
        "crr_european": targets.crr_european(**steps),
        "crr_american": targets.crr_american(n_steps=200 if q else 2000),
        "mc_se_slope": targets.mc_se_slope(SEED_SE_SLOPE, ns=(1_000, 10_000, 100_000) if q else (1_000, 10_000, 100_000, 1_000_000)),
        "mc_within_3se_share": targets.mc_within_3se(SEED_3SE_GRID, SEED_3SE_MC, n_paths=10_000 if q else 100_000),
        "vr_antithetic": targets.vr_antithetic(SEED_VR_ANTITHETIC, n_paths=n_mc),
        "vr_asian_control": targets.vr_asian_control(SEED_VR_ASIAN, n_paths=n_mc),
        "barrier_bgk": targets.barrier_bgk(SEED_BARRIER, n_paths=n_mc),
        "greeks": targets.greeks(),
        "iv_roundtrip": targets.iv_roundtrip(),
    }
    res["_meta"] = {"quick": q, "seeds": {k: v for k, v in globals().items() if k.startswith("SEED_")}}
    out.mkdir(parents=True, exist_ok=True)
    (out / "pricers.json").write_text(json.dumps(res, indent=1, default=float))
    _figures(res, out / "figures")
    return res


def _stochastic(seeds, quick=False):
    n_mc = 20_000 if quick else 200_000
    return {
        "mc_se_slope": targets.mc_se_slope(seeds["se_slope"], ns=(1_000, 10_000, 100_000) if quick else (1_000, 10_000, 100_000, 1_000_000)),
        "mc_within_3se_share": targets.mc_within_3se(seeds["grid"], seeds["mc"], n_paths=10_000 if quick else 100_000),
        "vr_antithetic": targets.vr_antithetic(seeds["anti"], n_paths=n_mc),
        "vr_asian_control": targets.vr_asian_control(seeds["asian"], n_paths=n_mc),
        "barrier_bgk": targets.barrier_bgk(seeds["barrier"], n_paths=n_mc),
    }


def seed_robustness(out: Path, quick: bool):
    """Targets 3a, 3b, 4a, 4b, 5 under the reported seeds plus ALT_SEED_SETS; no target."""
    main_set = {"se_slope": SEED_SE_SLOPE, "grid": SEED_3SE_GRID, "mc": SEED_3SE_MC, "anti": SEED_VR_ANTITHETIC,
                "asian": SEED_VR_ASIAN, "barrier": SEED_BARRIER}
    sets = [main_set] + ALT_SEED_SETS
    runs = [_stochastic(s, quick) for s in sets]
    table = {}
    for k in runs[0]:
        vals = [float(r[k]["value"]) for r in runs]
        table[k] = {"target": runs[0][k]["target"], "values": vals, "min": min(vals), "median": float(sorted(vals)[len(vals) // 2]),
                    "max": max(vals), "passes": sum(r[k]["pass"] for r in runs), "seed_sets": len(sets)}
    res = {"table": table, "seed_sets": sets, "_meta": {"quick": quick, "note": "reported only, no target; set 0 is the reported seed set"}}
    out.mkdir(parents=True, exist_ok=True)
    (out / "seed_robustness.json").write_text(json.dumps(res, indent=1, default=float))
    return table


FIG_DAY = "2026-11-30"  # smile figures: last trading day of the surface window, fixed before any surface run


def surface(out: Path, quick: bool):
    import csv

    import numpy as np

    from nifty_vol.data import load_bhavcopy
    from nifty_vol.surface import run_day, summarise
    from nifty_vol.svi import svi_w
    from nifty_vol.tradedays import CALENDAR_END, SURFACE_WINDOW, missing_days, raw_path, trading_days

    raw = ROOT / "data" / "raw"
    cal = trading_days(SURFACE_WINDOW[0], CALENDAR_END)
    days = trading_days(*SURFACE_WINDOW)[: 2 if quick else None]
    miss = missing_days(days, raw)
    outs, fig_day, expiries_seen = [], None, set()
    for d in days:
        if d in miss:
            continue
        df = load_bhavcopy(raw_path(raw, d))
        expiries_seen |= set(df.expiry)
        o = run_day(df, d, cal)
        if d.isoformat() == FIG_DAY or (quick and d == days[-1]):
            fig_day = {"slices": o["slices"], "quotes": o["quotes"]}
        o["quotes"] = None  # ponytail: keep quotes for the figure day only (low RAM)
        outs.append(o)
        print(d, "fitted", len(o["slices"]), "dropped", len(o["dropped"]))
    res = summarise(outs, miss)
    from nifty_vol.tradedays import holidays

    used = {date.fromisoformat(s["expiry"]) for o in outs for s in o["slices"]}
    jan = sorted(e for e in used if (e.year, e.month) == (2027, 1))
    feb = sorted(e for e in used if (e.year, e.month) == (2027, 2))
    res["_meta"] = {"quick": quick, "fig_day": FIG_DAY, "window": [str(x) for x in SURFACE_WINDOW],
                    "amendment_A1_check": {"jan_2027_slice_expiries": [str(e) for e in jan],
                                           "all_before_2027_01_26": all(e < date(2027, 1, 26) for e in jan)},
                    "amendment_A2_check": {"feb_2027_slice_expiries": [str(e) for e in feb],
                                           "listed_2027_holidays_on_or_before_last_feb_expiry":
                                               [str(h) for h in sorted(holidays()) if h.year == 2027 and feb and h <= feb[-1] and h > date(2027, 1, 26)]},
                    "implementation": {"svi_bounds": "rho in [-0.999, 0.999], sigma in [1e-4, 5], m in [k_min - 1, k_max + 1], c = a + b*sigma*sqrt(1-rho^2) >= 0",
                                       "svi_starts": "12: rho {-0.7,-0.3,0.3} x m {0, median k} x sigma {0.02, 0.1}; xtol=ftol=gtol 1e-10, max_nfev 500 per start",
                                       "weekly_F_ref": "monthly futures whose expiry is nearest the slice expiry (ties to the earlier)"}}
    out.mkdir(parents=True, exist_ok=True)
    (out / "surface.json").write_text(json.dumps(res, indent=1, default=float))
    slices = [s for o in outs for s in o["slices"]]
    with open(out / "svi_params.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "expiry", "tau", "monthly", "F", "D", "r", "n_pairs", "n_quotes", "a", "b", "rho", "m", "sigma", "rmse_vol_points"])
        for s in slices:
            w.writerow([s["date"], s["expiry"], f"{s['tau']:.6f}", s["monthly"], f"{s['F']:.4f}", f"{s['D']:.8f}", f"{s['r']:.6f}",
                        s["n_pairs"], s["n_quotes"], *(f"{x:.8g}" for x in s["svi"]), f"{s['rmse_iv'] * 100:.4f}"])
    _surface_figures(fig_day, slices, out / "figures", np, svi_w)
    return res


def _surface_figures(day, slices, figdir, np, svi_w):
    figdir.mkdir(parents=True, exist_ok=True)
    fit = day["slices"]
    shades = plt.cm.Blues(np.linspace(0.45, 0.95, len(fit)))
    fig, ax = plt.subplots(figsize=(7.5, 4.6), dpi=130)
    for s, c in zip(fit, shades):
        k = np.linspace(*s["k_range"], 201)
        ax.plot(k, np.sqrt(svi_w(k, *s["svi"]) / s["tau"]) * 100, color=c, lw=2, label=f"{s['expiry']} ({round(s['tau'] * 252)}d)")
    ax.legend(title="expiry (trading days)", frameon=False, fontsize=8, title_fontsize=8, labelcolor=INK)
    _style(ax, f"NIFTY SVI implied vol by expiry, {day['slices'][0]['date']} close", "log-moneyness k = ln(K/F)", "implied vol (%)")
    fig.tight_layout()
    fig.savefig(figdir / "surface.png")
    plt.close(fig)

    n = len(fit)
    cols = 3
    fig, axes = plt.subplots((n + cols - 1) // cols, cols, figsize=(10, 3.0 * ((n + cols - 1) // cols)), dpi=130, squeeze=False)
    for ax, s in zip(axes.flat, fit):
        q = day["quotes"][date.fromisoformat(s["expiry"])]
        k = np.linspace(*s["k_range"], 201)
        ax.plot(k, np.sqrt(svi_w(k, *s["svi"]) / s["tau"]) * 100, color=BLUE, lw=2)
        ax.scatter(q.k, q.iv.astype(float) * 100, s=14, color=INK, zorder=3)
        _style(ax, f"{s['expiry']}  n={s['n_quotes']}  RMSE {s['rmse_iv'] * 100:.2f} vp", "k", "IV (%)")
    for ax in list(axes.flat)[n:]:
        ax.axis("off")
    fig.suptitle("Filtered quotes (dots) and SVI fit (line)", x=0.01, ha="left", color=INK, fontsize=11)
    fig.tight_layout()
    fig.savefig(figdir / "smiles_sample.png")
    plt.close(fig)

    mon = [s for s in slices if s["monthly"]]
    fig, ax = plt.subplots(figsize=(7.5, 4), dpi=130)
    dates = [np.datetime64(s["date"]) for s in mon]
    gaps = [s["fwd_minus_fut_bps"] for s in mon]
    ax.scatter(dates, gaps, s=30, color=BLUE, zorder=3)
    ax.axhline(0, color=INK2, lw=1, ls="--")
    med = float(np.median(np.abs(gaps)))
    _style(ax, f"Parity forward minus futures close, monthly slices (median |gap| {med:.1f} bps)", "trade date", "bps")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(figdir / "forward_vs_futures.png")
    plt.close(fig)


HEDGE_QUICK_FROM = date(2026, 9, 29)  # --quick: last 2 paths only (smoke run, not reported)
R_FLAG = (0.0, 0.15)  # amendment A3: flag entry parity r outside [0%, 15%]
ORANGE, AQUA = "#f47230", "#00b894"


def _tbill(path):
    """Amendments A3/A4: entry date -> RBI 91-day T-bill cut-off y, continuous r, auction used."""
    import csv
    import math

    out = {}
    if not path.exists():
        return out
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            if row["cutoff_yield_pct"].strip():
                y = float(row["cutoff_yield_pct"]) / 100
                out[date.fromisoformat(row["entry_date"])] = {
                    "y": y, "r": 365 / 91 * math.log(1 + y * 91 / 365), "auction_date": row["auction_date"], "url": row["url"],
                    "selection": "fallback: auction rejected (amendment A4)" if row["note"].startswith("fallback: auction rejected") else "A3"}
    return out


def hedge(out: Path, quick: bool):
    import numpy as np
    import pandas as pd

    from nifty_vol.data import load_bhavcopy, monthly_expiries
    from nifty_vol.hedge import analyse_path, build_paths, choose_window, hedge_rows, ols
    from nifty_vol.tradedays import CALENDAR_END, FETCH_WINDOW, missing_days, raw_path, trading_days

    raw = ROOT / "data" / "raw"
    cal = trading_days(FETCH_WINDOW[0], CALENDAR_END)
    days = [d for d in cal if (HEDGE_QUICK_FROM if quick else FETCH_WINDOW[0]) <= d <= FETCH_WINDOW[1]]
    miss = set(missing_days(days, raw))
    rows = pd.concat([hedge_rows(load_bhavcopy(raw_path(raw, d)), d) for d in days if d not in miss], ignore_index=True)
    lo = HEDGE_QUICK_FROM if quick else date(2025, 11, 1)
    monthly = sorted(e for e in monthly_expiries(rows.expiry) if lo <= e <= date(2026, 11, 30))
    if quick:
        n_win, why, used = len(monthly) - 1, "quick smoke run", monthly
    else:
        if len(monthly) != 13:
            raise ValueError(f"expected 13 monthly expiries Nov 2025..Nov 2026, found {monthly}")
        n_win, why, used = choose_window(monthly, cal, set(days) - miss)
    paths, dropped = build_paths(rows, cal, used) if used else ([], [])
    del rows
    tb_csv = ROOT / "data" / "rbi_tbill_91d.csv"
    if not quick and not tb_csv.exists():
        raise FileNotFoundError(f"{tb_csv} is committed; its absence is a file problem, not missing RBI data")
    tb = _tbill(tb_csv)

    table, daily, ivfail = [], [], []
    pool = {"model": [], "market": []}
    for i, p in enumerate(paths, 1):
        a = analyse_path(p, p["r"])
        ext = analyse_path(p, tb[p["entry"]]["r"]) if p["entry"] in tb else None
        if a["iv_reason"] != "ok":
            ivfail.append({"path": i, "expiry": str(p["expiry"]), "reason": a["iv_reason"]})
            continue
        row = {"path": i, "entry": str(p["entry"]), "expiry": str(p["expiry"]), "n_days": len(p["days"]) - 1,
               "K": p["K"], "lot": p["lot"],  # no raw NSE price is written to results/ (redistribution, §1.1)
               "parity_minus_futures_bps": (p["F_parity"] / float(p["F"][0]) - 1) * 1e4,
               "settle_minus_underlying": p["settle_minus_underlying"],
               "parity": {"D": p["D"], "r": p["r"], "n_pairs": p["n_pairs"], "F": p["F_parity"],
                          "r_outside_0_15pct": not R_FLAG[0] <= p["r"] <= R_FLAG[1]},
               "sigma_real": a["sigma_real"],
               "parity_rate": {"sigma_imp": a["sigma_imp"], "vrp": a["sigma_imp"] - a["sigma_real"],
                               "pnl_per_unit": a["pnl_unit"], "pnl_rs_per_lot": a["pnl_rs"]},
               "flagged_option_days": int(p["flagged"].sum()), "market_iv_flags": a["iv_flags"],
               "pnl_per_unit_market_marks": a["pnl_unit_market"]}
        if ext is None:
            row["tbill_rate"] = "missing: no RBI primary-source yield for this entry date"
        elif ext["iv_reason"] != "ok":
            row["tbill_rate"] = f"entry IV solve failed: {ext['iv_reason']}"
        else:
            t = tb[p["entry"]]
            y, r = t["y"], t["r"]
            row["tbill_rate"] = {"y_cutoff": y, "r_cont": r, "auction_date": t["auction_date"], "selection": t["selection"],
                                 "url": t["url"], "D0": float(np.exp(-r * p["tau"][0])),
                                 "sigma_imp": ext["sigma_imp"], "vrp": ext["sigma_imp"] - ext["sigma_real"],
                                 "pnl_per_unit": ext["pnl_unit"], "pnl_rs_per_lot": ext["pnl_rs"]}
        table.append(row)
        m, k = a["model"], a["market"]
        n = len(m)
        pool["model"].append(pd.DataFrame({"pnl": m.pnl, "x": m.gamma_term, "last3": np.arange(n) >= n - 3}))
        pool["market"].append(pd.DataFrame({"pnl": k.pnl, "x": k.gamma_term, "v": k.vega_dsigma, "last3": np.arange(n) >= n - 3}))
        daily.append(pd.DataFrame({"path": i, "date": [str(d) for d in p["days"][:-1]], "tau": m.tau,  # derived columns only
                                   "option_flagged": p["flagged"][:-1],
                                   "delta": m.delta, "gamma": m.gamma, "pnl_model": m.pnl, "cost_6bps": a["model6"].cost,
                                   "gamma_term": m.gamma_term, "pnl_market": k.pnl, "iv_market": k.iv_mkt,
                                   "iv_market_flagged": k.iv_flagged,
                                   "vega_dsigma": k.vega_dsigma}))

    def reg(df, cols):
        coef, icpt, r2 = ols(df.pnl, df[cols].to_numpy() if len(cols) > 1 else df[cols[0]])
        return {"coef": np.atleast_1d(coef).tolist(), "intercept": icpt, "r2": r2, "n": len(df)}

    res = {"window": {"paths": n_win, "why": why, "monthly_expiries_used": [str(e) for e in used],
                      "missing_files": [str(d) for d in sorted(miss)]},
           "dropped_paths": dropped, "entry_iv_failed": ivfail, "paths": table}
    if table:
        mod = pd.concat(pool["model"], ignore_index=True)
        mkt = pd.concat(pool["market"], ignore_index=True)
        ex = reg(mod[~mod.last3], ["x"])
        ok = 0.85 <= ex["coef"][0] <= 1.15 and ex["r2"] >= 0.85
        res["target_11"] = {"value": {"slope": ex["coef"][0], "intercept": ex["intercept"], "r2": ex["r2"], "n": ex["n"]},
                            "target": "view without the last 3 trading days of each path: slope in [0.85, 1.15] and R^2 >= 0.85",
                            "pass": bool(ok)}
        a_ = reg(mod, ["x"])
        res["all_days_view"] = {"slope": a_["coef"][0], "intercept": a_["intercept"], "r2": a_["r2"], "n": a_["n"], "target": None}

        def vrp(key):
            v = [t[key]["vrp"] for t in table if isinstance(t.get(key), dict)]
            return {"n": len(v), "mean_vrp": float(np.mean(v)) if v else None, "paths_sigma_imp_gt_real": int(sum(x > 0 for x in v))}

        res["target_12"] = {
            "vrp": {"parity_rate": vrp("parity_rate"), "tbill_rate": vrp("tbill_rate")},
            "market_marked": {
                "all_days": {"gamma_only_r2": reg(mkt, ["x"])["r2"], "gamma_plus_vega_r2": reg(mkt, ["x", "v"])["r2"], "n": len(mkt)},
                "ex_last3": {"gamma_only_r2": reg(mkt[~mkt.last3], ["x"])["r2"],
                             "gamma_plus_vega_r2": reg(mkt[~mkt.last3], ["x", "v"])["r2"], "n": int((~mkt.last3).sum())},
                "flagged_option_days": sum(t["flagged_option_days"] for t in table),
                "market_iv_failures": {k: sum(t["market_iv_flags"].get(k, 0) for t in table)
                                       for k in sorted({k for t in table for k in t["market_iv_flags"]})},
            },
            "target": None,
        }
    res["_meta"] = {"quick": quick, "pnl_units": "per unit = index points per 1 unit of the index; Rs per lot = per unit x entry-day lot",
                    "market_iv_rule": "solved on the day's futures close with D_t = exp(-r tau_t); no solution -> previous day's IV carried, flagged; "
                                      "no IV at expiry (tau = 0), so the last day's d-sigma is 0",
                    "vega_in_market_view": "Black-76 vega at day t's market IV",
                    "rates": "primary: entry parity r = -ln D / tau_0; sensitivity (amendment A3): RBI 91-day T-bill, r = (365/91) ln(1 + y 91/365); "
                             "amendment A4: if the selected auction has no cut-off (all bids rejected), the most recent earlier 91-day auction with one"}
    out.mkdir(parents=True, exist_ok=True)
    (out / "hedge.json").write_text(json.dumps(res, indent=1, default=float))
    if daily:
        pd.concat(daily, ignore_index=True).to_csv(out / "hedge_paths.csv", index=False, float_format="%.8g")
        _hedge_figures(pd.concat(pool["model"], ignore_index=True), table, res, out / "figures", np)
    return res


def _hedge_figures(mod, table, res, figdir, np):
    figdir.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(7.5, 4.8), dpi=130)
    for sel, c, lab in ((~mod.last3, BLUE, "regressed (all but the last 3 days)"), (mod.last3, ORANGE, "last 3 days of each path")):
        ax.scatter(mod.x[sel], mod.pnl[sel], s=18, color=c, edgecolor="white", linewidth=0.5, label=lab, zorder=3)
    lim = [min(mod.x.min(), mod.pnl.min()), max(mod.x.max(), mod.pnl.max())]
    ax.plot(lim, lim, color=INK2, lw=1, ls="--", label="y = x")
    t = res["target_11"]["value"]
    ax.legend(frameon=False, fontsize=8, labelcolor=INK)
    _style(ax, f"Daily hedged P&L vs gamma term, model marks (slope {t['slope']:.3f}, R² {t['r2']:.3f})",
           "½ Γ F² ((ΔF/F)² − σ²dt), index points", "hedged P&L, index points")
    fig.tight_layout()
    fig.savefig(figdir / "hedge_regression.png")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.5, 4.2), dpi=130)
    x = np.arange(len(table))
    ax.plot(x, [t["sigma_real"] * 100 for t in table], "o", ms=8, color=AQUA, label="realised vol", zorder=3)
    ax.plot(x, [t["parity_rate"]["sigma_imp"] * 100 for t in table], "o", ms=8, color=BLUE, label="entry IV, parity rate", zorder=3)
    tb = [(i, t["tbill_rate"]["sigma_imp"] * 100) for i, t in enumerate(table) if isinstance(t["tbill_rate"], dict)]
    if tb:
        ax.plot(*zip(*tb), "o", ms=8, mfc="none", mew=2, color=ORANGE, label="entry IV, T-bill rate (A3)", zorder=4)
    ax.set_xticks(x, [t["expiry"][:7] for t in table], rotation=45)
    ax.legend(frameon=False, fontsize=8, labelcolor=INK)
    _style(ax, "Entry implied vol vs realised vol, by monthly expiry", "expiry month", "vol (%)")
    fig.tight_layout()
    fig.savefig(figdir / "vrp.png")
    plt.close(fig)


RATE_VARIANTS = {  # robustness check of the parity-implied rate (reported, no target; P2 review)
    "pre_registered": {},
    "strikes_0.98_1.02": {"window": (0.98, 1.02)},
    "both_legs_volume_ge_100": {"min_volume": 100},
    "settlement_prices": {"price": "settle"},
}


def rate_check(out: Path, quick: bool):
    """Median parity-implied rate over the surface slices under each variant of RATE_VARIANTS."""
    import numpy as np

    from nifty_vol.data import load_bhavcopy, monthly_expiries, surface_slices
    from nifty_vol.forward import f_ref, parity_forward
    from nifty_vol.tradedays import CALENDAR_END, SURFACE_WINDOW, missing_days, raw_path, tau_trading, trading_days

    raw = ROOT / "data" / "raw"
    cal = trading_days(SURFACE_WINDOW[0], CALENDAR_END)
    days = trading_days(*SURFACE_WINDOW)[: 2 if quick else None]
    rates = {k: [] for k in RATE_VARIANTS}
    for d in days:
        if d in missing_days([d], raw):
            continue
        df = load_bhavcopy(raw_path(raw, d))
        monthly = monthly_expiries(set(df.expiry))
        for e in surface_slices(sorted(set(df.loc[df.kind != "FUT", "expiry"])), d, cal):
            sdf, tau, Fr = df[df.expiry == e], tau_trading(d, e, cal), f_ref(df, e, monthly)
            for k, kw in RATE_VARIANTS.items():
                fit = parity_forward(sdf, Fr, tau, **kw)
                if fit is not None:
                    rates[k].append(fit.r)
    res = {k: {"n_slices": len(v), "median_r": float(np.median(v)), "p25_r": float(np.percentile(v, 25)),
               "p75_r": float(np.percentile(v, 75))} for k, v in rates.items()}
    res["_meta"] = {"quick": quick, "note": "reported, no target; rate r = -ln D / tau from the parity OLS"}
    out.mkdir(parents=True, exist_ok=True)
    (out / "parity_rate_check.json").write_text(json.dumps(res, indent=1))
    return res


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("part", choices=["pricers", "seed-robustness", "surface", "hedge", "rate-check", "readme"])
    p.add_argument("--quick", action="store_true")
    p.add_argument("--out", type=Path, default=Path("results"))
    a = p.parse_args(argv)
    if a.quick and a.out.resolve() == (Path(__file__).resolve().parents[1] / "results"):
        p.error("--quick numbers are not the reported ones: give --out a directory other than results/")
    t0 = time.time()
    if a.part == "seed-robustness":
        for k, v in seed_robustness(a.out, a.quick).items():
            print(f"{k:22s} {v['passes']}/{v['seed_sets']} pass  min={v['min']:.4g} median={v['median']:.4g} max={v['max']:.4g}")
        print(f"done in {time.time() - t0:.0f}s")
        return
    if a.part == "readme":
        import readme

        print("README.md updated" if readme.write() else "README.md already up to date")
        return
    if a.part == "rate-check":
        print(json.dumps(rate_check(a.out, a.quick), indent=1))
        print(f"done in {time.time() - t0:.0f}s")
        return
    if a.part == "hedge":
        res = hedge(a.out, a.quick)
        print(json.dumps({k: res.get(k) for k in ("window", "dropped_paths", "entry_iv_failed", "target_11", "all_days_view", "target_12")},
                         indent=1, default=float))
        print(f"done in {time.time() - t0:.0f}s")
        return
    if a.part == "surface":
        res = surface(a.out, a.quick)
        for k in ("parity_forward", "svi_rmse"):
            print(f"{k:22s} {'PASS' if res[k]['pass'] else 'MISS'}  value={res[k]['value']}")
        print(json.dumps({"counts": {k: v for k, v in res["counts"].items() if k != "dropped"}, "arbitrage": res["arbitrage"],
                          "implied_rate": res["implied_rate"], "A1": res["_meta"]["amendment_A1_check"],
                          "A2": res["_meta"]["amendment_A2_check"]}, indent=1, default=float))
        print(f"done in {time.time() - t0:.0f}s")
        return
    res = pricers(a.out, a.quick)
    for k, v in res.items():
        if not k.startswith("_"):
            print(f"{k:22s} {'PASS' if v['pass'] else 'MISS'}  value={v['value']}")
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
