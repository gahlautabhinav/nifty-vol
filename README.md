# nifty-vol

An option-pricing library in Python (Black–Scholes–Merton and Black-76, CRR trees, variance-reduced Monte Carlo, Greeks, an implied-vol solver), a NIFTY volatility surface built from NSE end-of-day F&O data (put–call-parity forwards, SVI fits, static-arbitrage checks), and a futures delta-hedging experiment on NIFTY monthly options.

Every target was written down and tagged (`git tag preregistration`) before any pricing code existed and before any NSE price was looked at: [docs/preregistration.md](docs/preregistration.md). Changes made afterwards are dated amendments: [docs/preregistration-amendments.md](docs/preregistration-amendments.md). Misses are reported as misses, and every number in this README is written by `scripts/make_results.py` from files in `results/`.

![NIFTY SVI implied-vol smiles by expiry](results/figures/surface.png)

## What is in it

- **Pricers** (`nifty_vol/`): BSM with a dividend yield and Black-76 in closed form, with analytic Greeks; CRR binomial trees, European and American; Monte Carlo under exact GBM steps, chunked to keep memory flat, with antithetic variates and control variates for a European, an arithmetic-average Asian (geometric-Asian control) and a discretely monitored down-and-out barrier (checked against the Broadie–Glasserman–Kou-shifted closed form).
- **Implied vol:** Brent's method on Black-76, returning NaN with a reason instead of raising when no solution exists (`below_lower`, `above_upper`, `no_time`, `vol_out_of_bracket`, `low_vega`, `bad_input`).
- **NIFTY surface** for every trading day of November 2026: forward and discount factor per expiry from a put–call-parity regression, pre-registered quote filters, raw SVI per expiry, and butterfly and calendar checks on both the raw quotes and the fits.
- **Delta-hedging experiment**, with a notebook ([notebooks/delta_hedge.ipynb](notebooks/delta_hedge.ipynb)), on <!-- results:hedge_window -->
the 12 NIFTY monthly expiries from 2025-12 to 2026-11 (the full pre-registered window)
<!-- /results:hedge_window -->
- **Tests**, run by CI on every push: <!-- results:tests -->
93 tests; 1 skipped without the local NSE files (it needs `data/raw/`, which is not committed).
<!-- /results:tests -->

The American tree is tested against theory only. NIFTY index options are European and cash-settled, so it is never applied to NSE data.

## Pre-registered targets

<!-- results:targets -->
| # | What | Target | Result | |
|---|---|---|---|---|
| 1 | CRR European vs BSM (54 points, N = 2000) | max \|CRR − BSM\| ≤ 1e-4·S | 1.94e-05·S | ✅ pass |
| 2 | CRR American (same grid) | put ≥ European and intrinsic; call = European | 0 violations; max call gap 0·S | ✅ pass |
| 3a | MC standard error vs paths | log-log slope in [−0.55, −0.45] | -0.5051 | ✅ pass |
| 3b | MC European within 3 SE of BSM | ≥ 48 of 50 random points | 49 / 50 | ✅ pass |
| 4a | Antithetic variance reduction (equal paths) | ≥ 1.5× | 2.20× | ✅ pass |
| 4b | Geometric-Asian control variate | ≥ 20× | 2,735× | ✅ pass |
| 5 | Down-and-out barrier vs BGK-shifted closed form | \|MC − ref\| ≤ 3 SE + 0.005·ref | 0.0436 (tolerance 0.1018) | ✅ pass |
| 6 | Greeks, analytic vs central differences | every point within tolerance | 0 failures / 480 points | ✅ pass |
| 7 | Implied-vol round trip (Black-76) | max error ≤ 1e-6 | 1.36e-12 | ✅ pass |
| 8 | Parity forward vs futures, monthly slices | median ≤ 10 bps | 3.84 bps (n = 52, max 16.3) | ✅ pass |
| 9 | SVI fit, IV RMSE per slice | median ≤ 0.5, p90 ≤ 1.5 vol points | median 0.283, p90 0.422 (n = 114) | ✅ pass |
| 10 | Static-arbitrage counts | reported, no target | [below](#static-arbitrage) | — |
| 11 | Hedge implementation check (model marks, without the last 3 days) | slope in [0.85, 1.15], R² ≥ 0.85 | slope 1.006, R² 0.993 (n = 208) | ✅ pass |
| 12 | Hedge market content | reported, no target | [below](#delta-hedging-experiment) | — |

**12 of 12 pass lines pass, 0 missed** (targets 3 and 4 have two lines each).
<!-- /results:targets -->

<!-- results:seeds -->
Seed robustness (reported, no target): the stochastic targets 3a, 3b, 4a, 4b and 5 were re-run under 5 alternative seed sets fixed in advance. Each passes under 6 of 6 seed sets (`results/seed_robustness.json`).
<!-- /results:seeds -->

Amendments, each dated and committed separately from the tag ([details](docs/preregistration-amendments.md)):

- **A1, A2:** trading calendar extended into January and February 2027, because November 2026 slices include expiries that far out and NSE had not yet published its 2027 holidays.
- **A3:** a sensitivity view of the hedge with the RBI 91-day T-bill rate in place of the parity rate (added after the surface results showed the parity rate is not a usable funding rate; before any hedge code).
- **A4:** when the T-bill auction A3 selects had every bid rejected (no cut-off), the most recent earlier auction with a cut-off is used; decided before any T-bill-rate result existed. <!-- results:a4_count -->
This applies to 2 of the 12 entry dates.
<!-- /results:a4_count -->
- **A5:** a wording correction found after the hedge results: target 11 does **not** detect an error in the premium-financing term (it moves only the regression intercept, which has no target). The band and the result are unchanged.

## Pricers

![CRR convergence](results/figures/crr_convergence.png)

![Monte Carlo standard error against paths](results/figures/mc_convergence.png)

![Variance reduction at equal paths](results/figures/variance_reduction.png)

Conventions: time is trading days / 252 everywhere; vega is per unit vol, theta is −∂V/∂τ per year, rho is per unit rate. The Greek check uses central differences with bumps scaled to each point (for example h = 1e-3·S·σ√τ for delta and gamma) and a floating-point allowance for gamma; the exact grid and tolerances are in §7 of the pre-registration.

## NIFTY volatility surface

**Data.** NSE F&O bhavcopy (UDiFF format), every trading day from 2026-11-02 to 2026-11-30. Per day: the nearest 4 expiries with at least 3 trading days left, plus the next 2 monthly expiries. Quote filters, fixed in advance: the option close; traded volume and open interest both above zero; close ≥ ₹0.50; 0.85 ≤ K/F ≤ 1.15; out-of-the-money side only; τ ≥ 3/252; and the no-arbitrage bounds.

**Forward and discount factor.** For each slice, an OLS of C − P on K over strikes where both legs traded, within 5% of a reference futures price: the slope is −D and the intercept is D·F. This needs no dividend yield. Weekly expiries have no futures, so their reference is the monthly futures whose expiry is nearest (it only selects strikes).

<!-- results:surface_counts -->
19 trading days, 114 slices fitted, 0 dropped; 11,362 quotes kept. Rejected quotes by first failing filter: illiquid 8,533, itm_side 8,437, moneyness 1,558.
<!-- /results:surface_counts -->

![Parity forward minus futures close](results/figures/forward_vs_futures.png)

**SVI.** Raw SVI per slice on total variance, least squares from 12 starting points, with a ≥ 0 floor on the minimum total variance and bounds |ρ| ≤ 0.999, σ in [1e-4, 5], m within one unit of the strike range. <!-- results:svi_bounds -->
Fits at a bound (within 1e-6): 12 of 114 at |ρ| = 0.999, 2 at σ = 1e-4 (`results/svi_params.csv`).
<!-- /results:svi_bounds -->

![Filtered quotes and SVI fits, one day](results/figures/smiles_sample.png)

### Static arbitrage

Counts as found, no target. Puts are converted to calls by parity before the butterfly checks; calendar checks compare total variance of consecutive fitted expiries on a common log-moneyness grid.

<!-- results:arbitrage -->
| Check | Violations | Where |
|---|---|---|
| No-arbitrage bounds (raw quotes) | 0 | — |
| Butterfly, monotonicity (raw call prices) | 264 | 87 of 114 slices |
| Butterfly, convexity (raw call prices, > ₹0.05) | 4,145 | 114 of 114 slices |
| Butterfly, SVI (Durrleman g < 0, grid points) | 31 | 2 of 114 slices |
| Calendar, raw total variance (grid points) | 280 | 9 of 95 expiry pairs |
| Calendar, SVI total variance (grid points) | 224 | 4 of 95 expiry pairs |
<!-- /results:arbitrage -->

- Zero bound violations is a consequence of the filters, not a finding about the data: out-of-the-money quotes above the ₹0.50 floor can only breach the upper bound.
- Raw closes are end-of-day prices, not simultaneous quotes, and many strikes trade thinly, so the raw counts mix noise in closing prices with any genuine arbitrage; this table does not separate the two.

### The parity-implied rate

<!-- results:parity_rate -->
The rate implied by the parity fit, r = −ln D / τ, is **not a usable funding rate**: median 15.7% over 114 slices, range -323% to 338%, while the RBI 91-day T-bill cut-off yields used for the hedge ran from 5.21% to 5.73% (`data/rbi_tbill_91d.csv`). Its cause is not established. Changing how the fit is done does not remove it (`make_results.py rate-check`, reported, no target):

| Parity fit variant | Slices | Median r | Interquartile range |
|---|---|---|---|
| pre-registered rule | 114 | 15.7% | 6.6% to 30.5% |
| strikes 0.98–1.02 of F_ref only | 114 | 13.7% | 2.5% to 24.4% |
| both legs traded ≥ 100 contracts | 107 | 15.4% | 12.3% to 21.8% |
| settlement prices instead of closes | 114 | 18.5% | 9.8% to 44.5% |

The parity D also feeds the implied vols: the quote is divided by D before the vol is solved, so a low D raises the price fed to the solver, by 1.2% on the median slice and by 34% on the slice with the lowest D, 0.7444 (2026-11-19, expiry 2026-12-22, fitted on 7 pairs). The implied vol rises by about the same proportion near the money and by less in the wings.
<!-- /results:parity_rate -->

## Delta-hedging experiment

**Position.** Long 1 lot of the NIFTY call nearest the parity forward on entry day, hedged with the same-expiry NIFTY futures at the Black-76 delta, rebalanced once a day at the close. The hedge is fractional (not rounded to lots). P&L is reported per unit of the index for the regressions and in ₹ per lot (the contract's lot on entry day) for the table.

**Paths.** Path *k* enters at the close of the previous monthly expiry day and exits at final settlement of expiry *k* (the futures settlement price on expiry day). The entry implied vol is solved from the entry-day option close on the entry-day futures close with the parity discount factor, and held fixed.

**Daily P&L**, close to close, per unit: (C_{t+1} − C_t) − r·C_t·dt − δ_t·(F_{t+1} − F_t) − cost_t, with dt = 1/252. The option is marked at Black-76 with the fixed entry vol ("model marks"); entry and exit are the real close and the real settlement, so the per-path totals are real. Costs: 0 bps and a flat 6 bps of futures notional on every futures trade, labelled conservative (the largest single-trade cost in the window, a futures sell: STT plus exchange and SEBI charges with GST, is below it; §6.2 of the pre-registration itemises it).

**What the check shows.** With daily rebalancing the hedged P&L tracks ½·Γ·F²·((ΔF/F)² − σ²·dt) **approximately**. With model marks this follows from a Taylor expansion of the model itself, so target 11 verifies the hedging code and discretisation error; it is not an empirical finding. Near expiry gamma blows up and the approximation breaks down, which is why the target excludes the last 3 days of each path. It does not test the premium-financing term (amendment A5); that term is covered by unit tests.

<!-- results:hedge_summary -->
- **Implementation check (target 11), ✅ pass:** pooled over 12 paths without the last 3 days of each, slope 1.006, intercept -0.076, R² 0.993 (n = 208). All days (no target): slope 0.997, R² 0.911 (n = 244).
- **Implied minus realised vol** (no target): mean +0.61 vol points with the parity rate and +0.65 with the T-bill rate; implied above realised on 6 of 12 and 6 of 12 paths. With n = 12 this is no evidence either way.
- **Hedged P&L:** 9 of 12 paths lose at 0 bps, although implied exceeded realised (which predicts a loss for a long, hedged call) on only 6 of the 12. The P&L of a path is the gamma-weighted sum of its daily moves, so it depends on when the big moves came, not only on the average realised vol.
- **Market-marked view** (no target): R² of daily P&L on the gamma term alone 0.21, with vega·Δσ added 0.41 (n = 244): day-to-day changes in the option's own implied vol add about as much explanatory power as the gamma term. 0 zero-volume days; 10 days with no daily IV solution, carried forward and flagged.
- **Final settlement:** the largest gap between the futures settlement price and the underlying index close on expiry day, over all 12 expiries, is 0 index points.
<!-- /results:hedge_summary -->

![Daily hedged P&L against the gamma term](results/figures/hedge_regression.png)

Per path (positive P&L is a gain to the long-call, short-futures position):

<!-- results:hedge_paths -->
| # | Entry → expiry | K | Lot | Parity r at entry | Entry IV (parity r) | Entry IV (T-bill r) | Realised vol | ₹/lot, 0 bps | ₹/lot, 6 bps | ₹/lot, 0 bps (T-bill r) | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2025-11-25 → 2025-12-30 | 26,050 | 75 | 14.1% | 10.7% | 10.6% | 7.8% | -12,209 | -14,825 | -11,940 |  |
| 2 | 2025-12-30 → 2026-01-27 | 26,100 | 65 | 6.9% | 9.4% | 9.4% | 9.8% | -689 | -2,268 | -674 |  |
| 3 | 2026-01-27 → 2026-02-24 | 25,400 | 65 | 9.2% | 13.9% | 13.8% | 14.2% | -2,334 | -4,700 | -2,205 |  |
| 4 | 2026-02-24 → 2026-03-30 | 25,600 | 65 | 10.1% | 12.4% | 12.4% | 25.4% | +4,699 | +3,504 | +4,737 |  |
| 5 | 2026-03-30 → 2026-04-28 | 22,450 | 65 | -59.2% ⚑ | 30.0% | 31.4% | 20.3% | -4,845 | -5,856 | -6,149 | parity D = 1.0432 > 1; forward +21 bps vs futures; T-bill: fallback, auction rejected; used 2026-03-18 (A4) |
| 6 | 2026-04-28 → 2026-05-26 | 24,100 | 65 | 10.1% | 17.6% | 17.6% | 13.2% | -9,982 | -11,641 | -9,844 |  |
| 7 | 2026-05-26 → 2026-06-30 | 24,000 | 65 | 13.9% | 14.8% | 14.7% | 12.3% | -9,837 | -11,989 | -9,572 |  |
| 8 | 2026-06-30 → 2026-07-28 | 24,000 | 65 | 19.8% ⚑ | 13.3% | 13.2% | 11.6% | -9,547 | -11,692 | -9,140 |  |
| 9 | 2026-07-28 → 2026-08-25 | 24,100 | 65 | 13.9% | 11.9% | 11.9% | 7.2% | -8,743 | -10,204 | -8,600 |  |
| 10 | 2026-08-25 → 2026-09-29 | 24,450 | 65 | 2.6% | 9.4% | 9.4% | 9.9% | -1,174 | -2,248 | -1,191 |  |
| 11 | 2026-09-29 → 2026-10-27 | 22,850 | 65 | 24.2% ⚑ | 13.3% | 13.2% | 15.6% | +1,098 | -1,436 | +1,640 |  |
| 12 | 2026-10-27 → 2026-11-23 | 22,850 | 65 | 23.3% ⚑ | 15.9% | 15.7% | 17.9% | +2,218 | +1,263 | +2,205 | T-bill: fallback, auction rejected; used 2026-10-14 (A4) |

⚑ entry parity rate outside [0%, 15%] (amendment A3): paths 5, 8, 11, 12.
<!-- /results:hedge_paths -->

![Entry implied vol against realised vol](results/figures/vrp.png)

The T-bill rate is a calendar-year rate applied to τ in trading days / 252, the same approximation (252 trading days ≈ one calendar year) used for the parity rate.

## Data

- **NSE files are not committed** (NSE's terms restrict redistribution). `scripts/fetch_bhavcopy.py fetch` downloads them into `data/raw/`; if NSE blocks the script, download the listed dates by hand under the same names. `verify` checks them against `data/checksums.sha256` and checks the holiday list both ways (every trading day has a file; no listed holiday has one, from `data/holiday_probe.csv`).
- **What is committed** is derived output only: fitted forwards, discount factors and SVI parameters (`results/svi_params.csv`), aggregate counts (`results/surface.json`), the hedge results (`results/hedge.json`) and a daily hedge file with derived columns only (`results/hedge_paths.csv`: delta, gamma, P&L, gamma term, implied vol; no NSE prices), and figures.
- **History:** before first publication, result files in the P3–P4 commits were rewritten to drop raw NSE price columns; no reported number changed. Commit dates are the original ones.
- **Calendar:** `data/nse_holidays.csv`, from NSE circulars (cited in the file and in §1.2 of the pre-registration).
- **RBI 91-day T-bill cut-offs:** `data/rbi_tbill_91d.csv`, one RBI press-release URL per row; `tests/test_rbi_tbill.py` recomputes each yield from its cut-off price.

## Reproduce every number

```
py -3.10 -m venv .venv
.venv/Scripts/python -m pip install -e .[dev]          # bin/python on Linux and macOS
.venv/Scripts/python -m pytest -q
.venv/Scripts/python scripts/fetch_bhavcopy.py fetch   # then: verify
.venv/Scripts/python scripts/make_results.py pricers   # targets 1-7 and figures
.venv/Scripts/python scripts/make_results.py seed-robustness
.venv/Scripts/python scripts/make_results.py surface   # targets 8-10, needs data/raw/
.venv/Scripts/python scripts/make_results.py rate-check
.venv/Scripts/python scripts/make_results.py hedge     # targets 11-12, needs data/raw/
.venv/Scripts/python scripts/make_results.py readme    # writes the numbers into this README
jupyter nbconvert --to notebook --execute --inplace notebooks/delta_hedge.ipynb
```

Every seed is a named constant in `scripts/make_results.py`. `--quick` gives a smoke run and refuses to write into `results/`. `scripts/calibrate_targets.py` is the synthetic-data script that set the target bands before the tag (`results/target_calibration.json`).

## Layout

```
nifty_vol/   bsm, iv, tree, mc, targets (pricers); tradedays, data, forward, filters, svi, arb, surface; hedge
scripts/     fetch_bhavcopy.py, make_results.py, readme.py, calibrate_targets.py
tests/       pytest suites (synthetic fixtures only)
results/     JSON, CSV and figures behind every README number
notebooks/   delta_hedge.ipynb
data/        holiday calendar, checksums, holiday probe, RBI T-bill cut-offs (no NSE files)
docs/        preregistration.md, preregistration-amendments.md, design.md
```

Design notes, including the conventions and every choice the pre-registration left open: [docs/design.md](docs/design.md).

## Next

- An autocallable payoff on the Monte Carlo engine.
- A C++ Monte Carlo kernel with Python bindings.

## AI assistance

Claude (Anthropic) helped with code and drafts: the implementation, the data and results scripts and their runs, and drafts of these docs. Abhinav Gahlaut owns the design decisions, the pre-registered targets and amendments, and the reviews.

## License

MIT, see [LICENSE](LICENSE).
