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
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nifty_vol import targets  # noqa: E402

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


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("part", choices=["pricers", "seed-robustness"])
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
    res = pricers(a.out, a.quick)
    for k, v in res.items():
        if not k.startswith("_"):
            print(f"{k:22s} {'PASS' if v['pass'] else 'MISS'}  value={v['value']}")
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
