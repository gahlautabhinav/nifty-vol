"""Fill README.md's number blocks from results/ (called as `make_results.py readme`).

Every number in the README sits between `<!-- results:NAME -->` and `<!-- /results:NAME -->`
and is written here from results/*.json, results/svi_params.csv and a pytest collection;
nothing between the markers is typed by hand. Running it twice gives the same file.
"""
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OK, MISS = "✅ pass", "❌ **miss**"


def _pf(b):
    return OK if b else MISS


def load(root: Path = ROOT) -> dict:
    res = root / "results"
    d = {k: json.loads((res / f"{k}.json").read_text()) for k in ("pricers", "seed_robustness", "surface", "hedge", "parity_rate_check")}
    with open(res / "svi_params.csv", newline="") as f:
        d["svi_params"] = list(csv.DictReader(f))
    with open(root / "data" / "rbi_tbill_91d.csv", newline="", encoding="utf-8") as f:
        d["tbill_yields"] = [float(r["cutoff_yield_pct"]) / 100 for r in csv.DictReader(f) if r["cutoff_yield_pct"].strip()]
    return d


def test_counts(root: Path = ROOT) -> dict:
    def collect(*extra):
        run = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", *extra], cwd=root,
                             capture_output=True, text=True)
        out = run.stdout
        m = re.search(r"(\d+)(?:/\d+)? tests? collected", out)
        if run.returncode != 0 or re.search(r"\d+ errors?\b", out) or not m:  # collection errors
            raise RuntimeError(f"could not count tests: {out[-300:]}")
        return int(m.group(1))

    return {"total": collect(), "nse_data": collect("-m", "nse_data")}


def blocks(d: dict, tests: dict) -> dict:
    p, s, h, rc = d["pricers"], d["surface"], d["hedge"], d["parity_rate_check"]
    b = {}

    t11 = h["target_11"]
    rows = [
        ("1", "CRR European vs BSM (54 points, N = 2000)", "max \\|CRR − BSM\\| ≤ 1e-4·S",
         f"{p['crr_european']['value']:.2e}·S", p["crr_european"]["pass"]),
        ("2", "CRR American (same grid)", "put ≥ European and intrinsic; call = European",
         f"{p['crr_american']['value']['put_violations']} violations; max call gap {p['crr_american']['value']['max_call_gap_over_S']:.2g}·S",
         p["crr_american"]["pass"]),
        ("3a", "MC standard error vs paths", "log-log slope in [−0.55, −0.45]", f"{p['mc_se_slope']['value']:.4f}", p["mc_se_slope"]["pass"]),
        ("3b", "MC European within 3 SE of BSM", "≥ 48 of 50 random points", f"{p['mc_within_3se_share']['value']} / 50",
         p["mc_within_3se_share"]["pass"]),
        ("4a", "Antithetic variance reduction (equal paths)", "≥ 1.5×", f"{p['vr_antithetic']['value']:.2f}×", p["vr_antithetic"]["pass"]),
        ("4b", "Geometric-Asian control variate", "≥ 20×", f"{p['vr_asian_control']['value']:,.0f}×", p["vr_asian_control"]["pass"]),
        ("5", "Down-and-out barrier vs BGK-shifted closed form", "\\|MC − ref\\| ≤ 3 SE + 0.005·ref",
         f"{p['barrier_bgk']['value']:.4f} (tolerance {p['barrier_bgk']['tolerance']:.4f})", p["barrier_bgk"]["pass"]),
        ("6", "Greeks, analytic vs central differences", "every point within tolerance",
         f"{p['greeks']['value']} failures / {p['greeks']['points']} points", p["greeks"]["pass"]),
        ("7", "Implied-vol round trip (Black-76)", "max error ≤ 1e-6", f"{p['iv_roundtrip']['value']:.2e}", p["iv_roundtrip"]["pass"]),
        ("8", "Parity forward vs futures, monthly slices", "median ≤ 10 bps",
         f"{s['parity_forward']['value']:.2f} bps (n = {s['parity_forward']['n_monthly_slices']}, max {s['parity_forward']['max_abs_bps']:.1f})",
         s["parity_forward"]["pass"]),
        ("9", "SVI fit, IV RMSE per slice", "median ≤ 0.5, p90 ≤ 1.5 vol points",
         f"median {s['svi_rmse']['value']['median_vol_points']:.3f}, p90 {s['svi_rmse']['value']['p90_vol_points']:.3f} (n = {s['svi_rmse']['n_fitted']})",
         s["svi_rmse"]["pass"]),
        ("11", "Hedge implementation check (model marks, without the last 3 days)", "slope in [0.85, 1.15], R² ≥ 0.85",
         f"slope {t11['value']['slope']:.3f}, R² {t11['value']['r2']:.3f} (n = {t11['value']['n']})", t11["pass"]),
    ]
    lines = ["| # | What | Target | Result | |", "|---|---|---|---|---|"]
    lines += [f"| {a} | {w} | {t} | {v} | {_pf(ok)} |" for a, w, t, v, ok in rows[:-1]]
    lines.append("| 10 | Static-arbitrage counts | reported, no target | [below](#static-arbitrage) | — |")
    a, w, t, v, ok = rows[-1]
    lines.append(f"| {a} | {w} | {t} | {v} | {_pf(ok)} |")
    lines.append("| 12 | Hedge market content | reported, no target | [below](#delta-hedging-experiment) | — |")
    n_pass = sum(ok for *_, ok in rows)
    lines.append("")
    lines.append(f"**{n_pass} of {len(rows)} pass lines pass, {len(rows) - n_pass} missed** (targets 3 and 4 have two lines each).")
    b["targets"] = "\n".join(lines)

    tab = d["seed_robustness"]["table"]
    worst = min(v["passes"] for v in tab.values())
    sets = {v["seed_sets"] for v in tab.values()}
    b["seeds"] = (f"Seed robustness (reported, no target): the stochastic targets 3a, 3b, 4a, 4b and 5 were re-run under "
                  f"{max(sets) - 1} alternative seed sets fixed in advance. Each passes under {worst} of {max(sets)} seed sets "
                  f"(`results/seed_robustness.json`).")

    c, a = s["counts"], s["arbitrage"]
    rej = ", ".join(f"{k} {v:,}" for k, v in c["quotes_rejected_by_reason"].items())
    b["surface_counts"] = (f"{c['days_with_file']} trading days, {c['slices_fitted']} slices fitted, {c['slices_dropped']} dropped; "
                           f"{c['quotes_kept']:,} quotes kept. Rejected quotes by first failing filter: {rej}.")

    b["arbitrage"] = "\n".join([
        "| Check | Violations | Where |", "|---|---|---|",
        f"| No-arbitrage bounds (raw quotes) | {a['bound_violations']['quotes']} | — |",
        f"| Butterfly, monotonicity (raw call prices) | {a['butterfly_monotonicity_raw']['violations']:,} | {a['butterfly_monotonicity_raw']['slices_with_any']} of {c['slices_fitted']} slices |",
        f"| Butterfly, convexity (raw call prices, > ₹0.05) | {a['butterfly_convexity_raw']['violations']:,} | {a['butterfly_convexity_raw']['slices_with_any']} of {c['slices_fitted']} slices |",
        f"| Butterfly, SVI (Durrleman g < 0, grid points) | {a['butterfly_svi']['grid_points']} | {a['butterfly_svi']['slices_with_any']} of {c['slices_fitted']} slices |",
        f"| Calendar, raw total variance (grid points) | {a['calendar_raw']['grid_points']} | {a['calendar_raw']['pairs_with_any']} of {a['calendar_raw']['pairs']} expiry pairs |",
        f"| Calendar, SVI total variance (grid points) | {a['calendar_svi']['grid_points']} | {a['calendar_svi']['pairs_with_any']} of {a['calendar_svi']['pairs']} expiry pairs |",
    ])

    ir = s["implied_rate"]
    v = {k: x for k, x in rc.items() if not k.startswith("_")}
    names = {"pre_registered": "pre-registered rule", "strikes_0.98_1.02": "strikes 0.98–1.02 of F_ref only",
             "both_legs_volume_ge_100": "both legs traded ≥ 100 contracts", "settlement_prices": "settlement prices instead of closes"}
    lo = min(d["svi_params"], key=lambda r: float(r["D"]))
    infl = sorted(1 / float(r["D"]) - 1 for r in d["svi_params"])
    med = (infl[(len(infl) - 1) // 2] + infl[len(infl) // 2]) / 2
    b["parity_rate"] = "\n".join([
        f"The rate implied by the parity fit, r = −ln D / τ, is **not a usable funding rate**: median {ir['median']:.1%} over "
        f"{ir['n_slices']} slices, range {ir['min']:.0%} to {ir['max']:.0%}, while the RBI 91-day T-bill cut-off yields used "
        f"for the hedge ran from {min(d['tbill_yields']):.2%} to {max(d['tbill_yields']):.2%} (`data/rbi_tbill_91d.csv`). Its cause is not established. Changing how the fit is done does not remove it "
        "(`make_results.py rate-check`, reported, no target):",
        "",
        "| Parity fit variant | Slices | Median r | Interquartile range |", "|---|---|---|---|",
        *[f"| {names[k]} | {x['n_slices']} | {x['median_r']:.1%} | {x['p25_r']:.1%} to {x['p75_r']:.1%} |" for k, x in v.items()],
        "",
        f"The parity D also feeds the implied vols: the quote is divided by D before the vol is solved, so a low D raises "
        f"the price fed to the solver, by {med:.1%} on the median slice and by {1 / float(lo['D']) - 1:.0%} on the slice with "
        f"the lowest D, {float(lo['D']):.4f} ({lo['date']}, expiry {lo['expiry']}, fitted on {lo['n_pairs']} pairs). The implied "
        "vol rises by about the same proportion near the money and by less in the wings.",
    ])

    rho = sum(abs(float(r["rho"])) >= 0.999 - 1e-6 for r in d["svi_params"])
    sig = sum(float(r["sigma"]) <= 1e-4 + 1e-6 for r in d["svi_params"])
    b["svi_bounds"] = (f"Fits at a bound (within 1e-6): {rho} of {len(d['svi_params'])} at |ρ| = 0.999, {sig} at σ = 1e-4 "
                       "(`results/svi_params.csv`).")

    paths = h["paths"]
    rows = ["| # | Entry → expiry | K | Lot | Parity r at entry | Entry IV (parity r) | Entry IV (T-bill r) | Realised vol | "
            "₹/lot, 0 bps | ₹/lot, 6 bps | ₹/lot, 0 bps (T-bill r) | Note |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for t in paths:
        pr, tb = t["parity_rate"], t["tbill_rate"]
        notes = []
        if t["parity"]["D"] > 1:
            notes.append(f"parity D = {t['parity']['D']:.4f} > 1; forward {t['parity_minus_futures_bps']:+.0f} bps vs futures")
        if isinstance(tb, dict) and tb["selection"].startswith("fallback"):
            notes.append(f"T-bill: fallback, auction rejected; used {tb['auction_date']} (A4)")
        tiv = f"{tb['sigma_imp']:.1%}" if isinstance(tb, dict) else "missing"
        trs = f"{tb['pnl_rs_per_lot']['0']:+,.0f}" if isinstance(tb, dict) else "missing"
        flag = " ⚑" if t["parity"]["r_outside_0_15pct"] else ""
        rows.append(f"| {t['path']} | {t['entry']} → {t['expiry']} | {t['K']:,.0f} | {t['lot']} | {t['parity']['r']:.1%}{flag} | "
                    f"{pr['sigma_imp']:.1%} | {tiv} | {t['sigma_real']:.1%} | {pr['pnl_rs_per_lot']['0']:+,.0f} | "
                    f"{pr['pnl_rs_per_lot']['6']:+,.0f} | {trs} | {'; '.join(notes)} |")
    flagged = [str(t["path"]) for t in paths if t["parity"]["r_outside_0_15pct"]]
    rows.append("")
    rows.append(f"⚑ entry parity rate outside [0%, 15%] (amendment A3): paths {', '.join(flagged)}.")
    b["hedge_paths"] = "\n".join(rows)

    vp, vt = h["target_12"]["vrp"]["parity_rate"], h["target_12"]["vrp"]["tbill_rate"]
    neg = sum(t["parity_rate"]["pnl_rs_per_lot"]["0"] < 0 for t in paths)
    mm = h["target_12"]["market_marked"]
    a_ = h["all_days_view"]
    b["hedge_summary"] = "\n".join([
        f"- **Implementation check (target 11), {_pf(t11['pass'])}:** pooled over {len(paths)} paths without the last 3 days of each, "
        f"slope {t11['value']['slope']:.3f}, intercept {t11['value']['intercept']:.3f}, R² {t11['value']['r2']:.3f} (n = {t11['value']['n']}). "
        f"All days (no target): slope {a_['slope']:.3f}, R² {a_['r2']:.3f} (n = {a_['n']}).",
        f"- **Implied minus realised vol** (no target): mean {vp['mean_vrp'] * 100:+.2f} vol points with the parity rate and "
        f"{vt['mean_vrp'] * 100:+.2f} with the T-bill rate; implied above realised on {vp['paths_sigma_imp_gt_real']} of {vp['n']} "
        f"and {vt['paths_sigma_imp_gt_real']} of {vt['n']} paths. With n = {vp['n']} this is no evidence either way.",
        f"- **Hedged P&L:** {neg} of {len(paths)} paths lose at 0 bps, although implied exceeded realised (which predicts a loss "
        f"for a long, hedged call) on only {vp['paths_sigma_imp_gt_real']} of the {vp['n']}. The P&L of a path is the gamma-weighted sum of "
        "its daily moves, so it depends on when the big moves came, not only on the average realised vol.",
        f"- **Market-marked view** (no target): R² of daily P&L on the gamma term alone {mm['all_days']['gamma_only_r2']:.2f}, "
        f"with vega·Δσ added {mm['all_days']['gamma_plus_vega_r2']:.2f} (n = {mm['all_days']['n']}): day-to-day changes in the "
        f"option's own implied vol add about as much explanatory power as the gamma term. {mm['flagged_option_days']} zero-volume "
        f"days; {sum(mm['market_iv_failures'].values())} days with no daily IV solution, carried forward and flagged.",
        f"- **Final settlement:** the largest gap between the futures settlement price and the underlying index close on "
        f"expiry day, over all {len(paths)} expiries, is {max(abs(t['settle_minus_underlying']) for t in paths):g} index points.",
    ])
    fb = sum(isinstance(t["tbill_rate"], dict) and t["tbill_rate"]["selection"].startswith("fallback") for t in paths)
    b["a4_count"] = f"This applies to {fb} of the {len(paths)} entry dates."
    w = h["window"]["monthly_expiries_used"]
    b["hedge_window"] = (f"the {h['window']['paths']} NIFTY monthly expiries from {w[1][:7]} to {w[-1][:7]} "
                         f"(the {'full pre-registered window' if h['window']['paths'] == 12 else 'fallback window'})")

    b["tests"] = (f"{tests['total']} tests; {tests['nse_data']} skipped without the local NSE files "
                  "(it needs `data/raw/`, which is not committed).")
    return b


def render(text: str, b: dict) -> str:
    for name, body in b.items():
        pat = re.compile(rf"(<!-- results:{re.escape(name)} -->).*?(<!-- /results:{re.escape(name)} -->)", re.S)
        if not pat.search(text):
            raise ValueError(f"README has no block results:{name}")
        text = pat.sub(lambda m: m.group(1) + "\n" + body + "\n" + m.group(2), text)
    return text


def write(path: Path = ROOT / "README.md"):
    text = path.read_text(encoding="utf-8")
    new = render(text, blocks(load(), test_counts()))
    path.write_text(new, encoding="utf-8", newline="\n")
    return new != text
