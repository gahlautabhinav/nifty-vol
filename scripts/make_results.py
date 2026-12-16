"""Regenerate every number and figure behind the README.

    .venv/Scripts/python scripts/make_results.py pricers [--quick] [--out results]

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


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("part", choices=["pricers", "seed-robustness", "surface"])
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
