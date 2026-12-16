# Pre-registration

Written and committed on 2026-12-16, before any pricing, data-processing or hedging code existed, and tagged `preregistration`. Everything below was fixed before any NSE price was looked at. The only NSE data inspected before the tag was the column header of one F&O bhavcopy file, to learn the field names.

The rules are simple. A target that is missed is reported as a miss. A rule that turns out to be unworkable is changed only in a later, separately committed and dated amendment that says what changed and why, and the README lists every amendment.

## 1. Data

### 1.1 Source
- **NSE F&O bhavcopy, UDiFF format.** UDiFF replaced the legacy format on 2024-07-08. There is one zipped CSV per trading day, at `https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_YYYYMMDD_F_0000.csv.zip`.
- **Fields used** (names from the file header): `TradDt`, `FinInstrmTp` (`IDO` index option, `IDF` index future), `TckrSymb` (`NIFTY`), `XpryDt`, `StrkPric`, `OptnTp` (`CE`/`PE`), `ClsPric`, `SttlmPric`, `TtlTradgVol`, `OpnIntrst`, `NewBrdLotQty`.
- **No raw NSE file is committed.** The repo holds the fetch script, `data/checksums.sha256` and derived outputs. If NSE blocks the script, files are downloaded by hand and verified against the checksums.

### 1.2 Trading calendar
- **Definition:** trading days are weekdays minus NSE F&O trading holidays, listed in `data/nse_holidays.csv`:
  - 2025: circular [NSE/FAOP/65588](https://nsearchives.nseindia.com/content/circulars/FAOP65588.pdf), 2024-12-13;
  - 2026: circular [NSE/FAOP/71777](https://nsearchives.nseindia.com/content/circulars/FAOP71777.pdf), 2025-12-12;
  - plus 2026-01-15, added by [NSE/FAOP/72262](https://nsearchives.nseindia.com/content/circulars/FAOP72262.pdf) (2026-01-12).
- **Muhurat sessions** (2025-10-21, and Sunday 2026-11-08) are not trading days for this study, even if a file exists for them.
- **Unexpected closures:** if NSE publishes no file for a weekday that is not on the list, the day counts as missing. If an NSE circular is later found declaring that day a holiday, the day is added to the CSV with that citation. This is a calendar correction made before any results are looked at; the decision never depends on prices.

### 1.3 Price fields
- **Futures close:** NSE defines it as "calculated on the basis of the last half an hour weighted average price on NSE of such contract" ([NSE, settlement price](https://www.nseindia.com/static/products-services/equity-derivatives-settlement-price)).
- **Illiquid futures:** NSE settles un-expired illiquid futures at the theoretical price F = S·e^{rt}.
- **Final settlement** of both index futures and index options is the closing price of the NIFTY index in NSE's capital market segment on the last trading day (same source).
- **Option close:** we found no NSE document defining the daily close (`ClsPric`) of an option contract. It is used as published. The volume > 0 filter (§3) is the guard against stale closes.
- **Expected noise:** option and futures closes may be computed over different windows. This is an expected source of noise in the parity-vs-futures comparison (§4).
- **Closing Auction Session:** NSE introduced a CAS in the equity cash segment from 2026-08-03 ([NSE/FAOP/75472](https://nsearchives.nseindia.com/content/circulars/FAOP75472.pdf)). This changes how underlying closes, and so the index close, are formed. It does not change this design.

## 2. Sample windows

### 2.1 Surface window
- **Days:** every trading day from 2026-11-02 to 2026-11-30 (19 trading days; 2026-11-10 and 2026-11-24 are holidays).
- **Slices per day:**
  - the nearest 4 NIFTY expiries with at least 3 trading days to expiry;
  - plus the next 2 monthly expiries not already included.
  - "Monthly" means the last expiry in its calendar month, read from `XpryDt`. The Nov 2026 monthly expiry is therefore whatever the file says; the last Tuesday, 2026-11-24, is a holiday.

### 2.2 Hedge window
- **Expiries:** the 12 NIFTY monthly expiries in the calendar months Dec 2025 to Nov 2026, identified from `XpryDt`.
- **Path timing:** path *k* enters at the close of the previous monthly expiry day and exits at final settlement on expiry *k*.
  - Path 1 enters on the Nov 2025 monthly expiry day.
  - Paths are contiguous and do not overlap.
- **Fallback:** if any trading day of the 12-path window is missing after a manual download attempt, the study uses the 6 most recent monthly expiries (Jun to Nov 2026) instead.
  - If those are also incomplete, the README reports what is missing; nothing else is substituted.
  - The trigger is data availability only, never results.

### 2.3 Missing data in the surface window
- **Days:** a trading day whose file cannot be obtained is dropped and listed.
- **Slices:** a slice with fewer than 5 parity pairs (§4) or fewer than 8 filtered quotes (§5) is dropped and listed.
- No other days or expiries are substituted.

## 3. Conventions and quote filters

### 3.1 Conventions
- **Time:** trading days / 252 everywhere (surface, rates, SVI, hedge). τ = (number of trading days after the trade date up to and including the expiry date) / 252. Everything is close-to-close; expiry is at the close.
- **Option type:** `cp` = +1 for a call, −1 for a put.
- **Units:** vega per unit vol, theta = −∂V/∂τ per year, rho per unit rate.

### 3.2 Quote filters for the surface
Applied in this order, per (trade date, expiry, strike, type), before any implied vol is computed:
1. **Price field:** `ClsPric`. `SttlmPric` and `LastPric` are not used for options.
2. **Liquidity:** `TtlTradgVol` > 0 and `OpnIntrst` > 0 on that day.
3. **Price floor:** close ≥ ₹0.50 (ten ticks).
4. **Moneyness:** 0.85 ≤ K/F ≤ 1.15, where F is the parity forward of the slice (§4).
5. **Out-of-the-money only:** calls with K ≥ F, puts with K < F.
6. **Time:** τ ≥ 3/252.
7. **No-arbitrage bounds:**
   - the bounds are D·max(F − K, 0) to D·F for calls, and D·max(K − F, 0) to D·K for puts;
   - a quote outside them, or within 1e-12·F of a bound, gets no implied vol;
   - it is counted in the violations table and excluded from the fit.

## 4. Forwards and rates (per trade date and expiry)
- **Fit:** OLS of C − P on K over strikes where both call and put pass filter 2 (liquidity) and 0.95 ≤ K/F_ref ≤ 1.05. The slope is −D and the intercept is D·F.
  - At least 5 pairs are needed; otherwise the slice is dropped and listed.
  - Duplicate rows for a strike are de-duplicated; unpaired strikes are ignored.
- **F_ref** only selects strikes and never enters the fitted forward. NIFTY futures exist only for monthly expiries.
  - Monthly slice: the same-day close of that expiry's futures.
  - Weekly slice: the same-day close of the nearest monthly futures.
- **Implied rate:** r = −ln D / τ, reported as a range.
- **Monthly expiries only:** the parity forward is compared with the same expiry's futures close, in bps. Weeklies have no futures contract, so the comparison and its target do not apply to them.

## 5. SVI and static-arbitrage checks
- **Model:** raw SVI on total implied variance, w(k) = a + b(ρ(k − m) + √((k − m)² + σ²)), with k = ln(K/F).
- **Fit:** `scipy.optimize.least_squares`, unweighted in total variance, from a fixed set of starting points. Constraints: b ≥ 0, |ρ| < 1, σ > 0, a + bσ√(1 − ρ²) ≥ 0.
- **Minimum data:** at least 8 filtered quotes per slice. Slices with fewer are dropped, counted and listed, and excluded from the RMSE targets.
- **Fit error:** RMSE in implied vol, sqrt(mean((√(w_fit/τ) − √(w/τ))²)), reported with the number of slices fitted and dropped.
- **Butterfly, raw quotes:**
  - out-of-the-money puts are converted to calls by C = P + D(F − K);
  - per slice, with strikes sorted K_1 < K_2 < …:
    - a **monotonicity violation** is C(K_{i+1}) − C(K_i) > ₹0.05;
    - a **convexity violation** is C(K_i) − [C(K_{i−1}) + (C(K_{i+1}) − C(K_{i−1}))·(K_i − K_{i−1})/(K_{i+1} − K_{i−1})] > ₹0.05, i.e. the price lies more than one tick above the chord of its neighbours (this handles uneven strike spacing).
- **Butterfly, SVI fits:** a violation is any point of a fixed 201-point k-grid over the slice's fitted k-range where Durrleman's g(k) < −1e-10.
- **Calendar:**
  - for consecutive expiries on the same trade date, total variance at fixed k must be non-decreasing in maturity;
  - it is checked on a fixed 201-point k-grid over the overlapping k-range, for raw quotes (linear interpolation in k) and for the SVI fits;
  - tolerance: 1e-6 in total variance.
- **Arbitrage reporting:** a violations table (counts by check, raw vs fitted) and a surface figure. Violation counts have no pass/fail target; they are reported as found.

## 6. Delta-hedging experiment

### 6.1 Design
- **Position:** long 1 lot of the call whose strike is nearest the parity forward on entry day.
  - If that strike has zero traded volume on entry day, use the nearest strike that traded.
  - The lot size is `NewBrdLotQty` on entry day. NIFTY's lot changed from 75 to 65 ([NSE/FAOP/70616](https://nsearchives.nseindia.com/content/circulars/FAOP70616.pdf), 2025-10-03). For monthly contracts, the last expiry with lot 75 is 2025-12-30 and the first with lot 65 is 2026-01-27, so path 1 has lot 75.
  - P&L is therefore reported both per unit of the index (lot = 1) and in ₹ per lot. The lot is the held contract's `NewBrdLotQty` on entry day; if that differs from the lot at expiry, per-unit results are unaffected and the ₹ figure uses the entry-day lot. All regressions use per-unit P&L, so paths with different lots pool cleanly.
- **Hedge:** same-expiry NIFTY futures, sized by Black-76 delta ∂C/∂F, rebalanced once a day at the close. The hedge is **fractional**, not rounded to lots: with one option lot, rounding to whole futures lots would swamp the effect being measured.
- **Volatility:** the implied vol at entry, solved (Black-76) from the entry-day option close on the entry-day **futures close F_0** of the same expiry, with the entry-day parity discount factor D. This makes the day-0 model mark equal the real entry close. The vol is held fixed for the path. The rate r = −ln D / τ_0 comes from the same discount factor and is also held fixed; on later days D_t = exp(−r·τ_t).
- **Entry fit too thin:** if the entry-day parity fit for the held expiry has fewer than 5 pairs, the path is dropped and listed. That is a data rule, not a missing day, so it does not trigger the fallback of §2.2.
- **Daily P&L** from close t to close t+1:
  - lot · [(C_{t+1} − C_t) − r·C_t·dt − δ_t·(F_{t+1} − F_t)] − cost_t, with dt = 1/252;
  - premium financing (the r·C·dt term) is included;
  - financing of futures margin is ignored as second order;
  - F is the futures `ClsPric` of the held expiry on each day before expiry. On expiry day F is the final settlement price, taken as the futures `SttlmPric` on that day; P2 compares it with `UndrlygPric` and reports any difference. The option's last value is max(F_T − K, 0).
- **Daily marks:** the held call is marked each day at the Black-76 price at the fixed entry implied vol.
  - Entry is the real entry-day close and exit is the real final settlement, so per-path totals are real; the intermediate marks telescope out.
  - With daily rebalancing, P&L ≈ ½·Γ·F²·(σ_realised² − σ_implied²)·dt holds **approximately**: there is discrete-hedging error and there are higher-order terms.
- **Realised vol:** σ_realised = sqrt(252 · mean(ln(F_{t+1}/F_t)²)) over the path's daily futures prices. It is zero-mean, to match the gamma term.

### 6.2 Costs
- **Two runs:** 0 bps, and a flat **6 bps** of futures notional on every futures trade, both buy and sell. 6 bps is at or above the cost of every single futures trade in the window (table below), so it is labelled conservative.
- **Timing:** the cost applies to the entry trade and to each daily rebalance, as cost = 6·1e-4 · |Δδ| · F · lot. There is no cost at expiry, because futures cash-settle at the final settlement price.
- **Components** (per side, as a fraction of futures notional):
  - **STT on futures sells:** 0.02% until 2026-03-31, 0.05% from 2026-04-01 (Union Budget 2026-27; [Business Today](https://www.businesstoday.in/markets/story/stt-hike-on-fo-trades-to-take-effect-from-april-1-trading-costs-to-rise-522428-2026-03-26), [ICICI Direct](https://www.icicidirect.com/ilearn/futures-and-options/articles/stt-changes-in-budget-2026-what-f-o-traders-should-know)).
  - **NSE transaction charge, equity futures:** ₹183 per crore each side, 0.00183% ([NSE/FA/73061](https://nsearchives.nseindia.com/content/circulars/FA73061.pdf), effective 2026-03-01; the total outflow is unchanged from before).
  - **SEBI turnover fee:** ₹10 per crore, 0.0001%.
  - **Stamp duty on futures buys:** 0.002%. Sources for this and the SEBI fee are brokers, not NSE ([Navia](https://navia.co.in/blog/zero-brokerage-on-fo-charges-you-still-pay/)); NSE's own stamp-duty page lists 0.002% for commodity futures only.
  - **GST at 18%** on the transaction charge and the SEBI fee.
  - Brokerage and slippage are not itemised.
- **Per-side totals** (bps of futures notional):

  | Period | Sell | Buy |
  |---|---|---|
  | until 2026-03-31 | 2.23 (STT 2.00 + 0.23) | 0.43 (stamp 0.20 + 0.23) |
  | from 2026-04-01 | 5.23 (STT 5.00 + 0.23) | 0.43 (stamp 0.20 + 0.23) |

  Here 0.23 = exchange charge 0.183 + SEBI fee 0.01 + 18% GST on both (0.035). The largest single-trade cost is 5.23 bps, below the flat 6 bps.
- **Excluded:** the option's own entry and exit costs. They are identical whether or not the option is hedged, and they do not affect the gamma check. For reference, STT on options from 2026-04-01 is 0.15% of premium on sells and 0.15% on exercise (same Budget sources).

### 6.3 Reports
- **Implementation check (pre-registered target):**
  - OLS, with intercept, of daily hedged P&L per unit of the index (model marks, 0 bps) on ½·Γ·F²·((ΔF/F)² − σ_implied²·dt), pooled over all path-days;
  - reports slope, intercept and R²;
  - with model marks at a fixed σ_implied this relation follows from a Taylor expansion of the model itself, so it is an implementation check, not an empirical result. The README words it as "verifies the hedging code and discretisation error";
  - **the target applies to the view without the last 3 trading days of each path.** The all-days view is reported with no target. Reason: the Taylor approximation behind the relation breaks down near expiry, where gamma blows up as τ approaches dt, so even correct code with unlimited paths gives an all-days slope of about 0.88–1.05 and R² of 0.87–0.94 (§8.1).
- **Market content (reported, no target; n = 12 is too small):**
  1. Per path: entry date, strike, lot, σ_implied at entry, σ_realised, and the sign and size of the hedged P&L at 0 bps and at 6 bps. Across paths: the mean of σ_implied − σ_realised (the volatility risk premium) and a sign count of paths with σ_implied > σ_realised.
  2. A market-marked daily view: the same hedge with the held call marked at its daily close, and the daily implied vol solved from that close on the same day's futures close with D_t = exp(−r·τ_t). It reports R² of daily hedged P&L on the gamma term alone, and on the gamma term plus vega·Δσ_implied.
     - Days where that IV solve returns no solution: the day is flagged and the previous day's IV is carried forward.
     - Days the held strike did not trade (volume 0): the last close is carried forward, the day is flagged, and the count of flagged days is reported.

## 7. Pricer methods affecting targets
- **Monte Carlo:**
  - GBM with exact log-normal steps; `numpy.random.Generator(PCG64(seed))` with fixed seeds;
  - chunks of at most 100,000 paths with running sums.
  - **Antithetic, "equal paths":** n draws means n/2 antithetic pairs, compared with n plain draws. The antithetic SE is computed from the n/2 pair means, not from n draws treated as independent. The variance-reduction factor is SE²_plain / SE²_reduced at equal n.
  - **Control variates:** discounted S_T for the European; the discrete geometric-average Asian closed form for the arithmetic Asian; the European call for the barrier. β is estimated from the same sample (a negligible-bias choice).
- **Barrier:** discretely monitored down-and-out call. Reference value: the continuous-monitoring closed form (Reiner–Rubinstein) at the Broadie–Glasserman–Kou shifted barrier H·exp(−0.5826·σ·√dt).
- **Greeks cross-check:**
  - all finite differences are central;
  - grid: S = 100 (BSM) and F = 100 (Black-76); K/S ∈ {0.7, 0.85, 1, 1.15, 1.3}; σ ∈ {0.05, 0.2, 0.5, 1.0}; τ ∈ {1/252, 1/52, 0.25, 1}; calls and puts; r = 0.065; q ∈ {0, 0.02} for BSM;
  - prices are homogeneous of degree 1 in (S, K), so relative errors at S = 100 carry over to NIFTY's index level;
  - tolerance |FD − analytic| ≤ rtol·|analytic| + 1e-8. For gamma only, a floating-point round-off allowance of 10·ε·|V|/h² is added, with ε the float64 machine epsilon (about 2.2e-16) and V the price.

  | Greek | Definition | Bump (central) | rtol |
  |---|---|---|---|
  | delta | ∂V/∂S | h = 1e-3·S·σ√τ | 1e-5 |
  | gamma | ∂²V/∂S², 3-point second difference | h = 1e-3·S·σ√τ | 1e-4 |
  | vega | ∂V/∂σ, per unit vol | h = 1e-4·σ (relative) | 1e-5 |
  | theta | −∂V/∂τ, per year | h = 1e-4·τ (relative) | 1e-5 |
  | rho | ∂V/∂r, per unit rate | h = 1e-5 | 1e-5 |

  A closed-form check of this exact grid, bumps and tolerances (BSM, independent of this repo's code) passed every point before the tag. With fixed bumps for vega (1e-4) and theta (1e-5 years), and without the gamma round-off allowance, 26 of 320 points had failed by construction.

- **Seeds:** every seed is a named constant in `scripts/make_results.py`, fixed in the first commit that uses it.
- **Implied vol:** Brent (`scipy.optimize.brentq`) on [1e-4, 5], xtol 1e-12, solved on the Black-76 price.
  - A price outside the bounds of §3.2, item 7, returns NaN with a reason (`below_lower`, `above_upper`).
  - τ = 0 returns `no_time`.
  - Vega at the root below 1e-8·F returns `low_vega`.

## 8. Targets

| # | Area | Target |
|---|---|---|
| 1 | CRR European vs BSM | \|CRR(N = 2000) − BSM\| ≤ 1e-4·S at every point of S = 100, K ∈ {90, 100, 110}, σ ∈ {0.1, 0.2, 0.4}, τ ∈ {0.25, 0.5, 1}, r = 0.065, q = 0, calls and puts (54 points). The ATM call's log-log slope of \|error\| over even N ∈ {250, 500, 1000, 2000, 4000} is reported, expected near −1, no target |
| 2 | CRR American | on the target-1 grid, N = 2000: American put ≥ European put and ≥ intrinsic at every point; American call − European call ≤ 1e-10·S (q = 0) |
| 3 | MC error vs paths | (a) plain MC, European call S = K = 100, σ = 0.2, τ = 1, r = 0.065, q = 0: OLS slope of log SE on log n over n ∈ {10³, 10⁴, 10⁵, 10⁶} in [−0.55, −0.45]. (b) Plain MC European call within 3 SE of BSM at ≥ 95% (at least 48) of a 50-point grid drawn once from a fixed seed: S = 100, K/S ~ U[0.8, 1.2], σ ~ U[0.1, 0.5], τ ~ U[0.1, 1], r = 0.065, q = 0, n = 100,000 per point. A correct MC fails "all 50 within 3 SE" about 13% of the time, hence 95% |
| 4 | Variance reduction at equal paths (n = 200,000) | (a) antithetic ≥ 1.5× for the European call S = K = 100, σ = 0.2, τ = 1, r = 0.065, q = 0. (b) Geometric-Asian control variate ≥ 20× for the arithmetic-average call S = K = 100, σ = 0.2, τ = 0.5, r = 0.065, q = 0, 126 equally spaced monitoring dates |
| 5 | Barrier | down-and-out call, S = K = 100, H = 90, τ = 0.5, σ = 0.2, r = 0.065, q = 0, 126 monitoring dates, plain MC with n = 200,000: \|MC − ref\| ≤ 3·SE + 0.005·ref, where ref is the continuous closed form at the BGK-shifted barrier |
| 6 | Greeks | every grid point within the §7 tolerance, BSM and Black-76 |
| 7 | IV round-trip | Black-76, F = 100, r = 0.065, calls and puts: max \|σ̂ − σ\| ≤ 1e-6 on σ ∈ linspace(0.05, 1.0, 20), K/F ∈ linspace(0.7, 1.3, 13), τ ∈ {1/252, 1/52, 0.25, 0.5, 1}, restricted to points with vega ≥ 1e-4·F; out-of-bounds prices return NaN with a reason |
| 8 | Parity forward | median \|F_parity − F_futures\| / F ≤ 10 bps, monthly expiries only |
| 9 | SVI fit | median per-slice IV RMSE ≤ 0.5 vol points; 90th percentile ≤ 1.5 vol points (fitted slices only; counts reported) |
| 10 | Arbitrage | definitions in §5; counts reported, no target |
| 11 | Hedge implementation check | model marks, per unit, 0 bps, **view without the last 3 trading days of each path**: slope in [0.85, 1.15] and R² ≥ 0.85. All-days view reported, no target |
| 12 | Hedge market content | per-path table, volatility risk premium with sign count, market-marked view: reported, no target |

### 8.1 How the bands were set
The targets were checked by `scripts/calibrate_targets.py` (output: `results/target_calibration.json`). It runs on synthetic data only, with its own closed forms and seeded GBM paths, before any NSE price was looked at and before any `nifty_vol` code existed. The script is committed before this tag.

- **Greeks (target 6):** the pre-registered bumps and tolerances give 0 failures on the 320-point BSM grid. The earlier fixed-bump spec gave 26 failures by construction (gamma 8, vega 12, theta 6).
- **Reachability (targets 4b, 5), 50,000 paths:** Asian control-variate factor about 2,700 (target ≥ 20). Barrier |MC − ref| = 0.026 against a tolerance of 0.169.
- **Hedge check (target 11):** share of 200 seeded sets of 12 synthetic 23-day paths (implied vol 12%, correct code) that pass each candidate band:

  | Realised vol | All days, [0.9, 1.1], R² ≥ 0.9 | Without last 3 days, [0.9, 1.1], R² ≥ 0.9 | **Without last 3 days, [0.85, 1.15], R² ≥ 0.85 (chosen)** | All days, [0.8, 1.2], R² ≥ 0.8 |
  |---|---|---|---|---|
  | 8% | 46% | 100% | **100%** | 94% |
  | 12% | 88% | 98% | **99.5%** | 98% |
  | 16% | 76% | 91.5% | **97.5%** | 95.5% |
  | 20% | 57% | 77% | **92.5%** | 90.5% |

  The chosen band is the one correct code passes most reliably over a realistic range of realised vol, while still failing for a wrong delta, gamma or financing term.

### 8.2 Items not independently verified at the tag
These are stated as found; each will be checked, and any correction made in a dated amendment:
- **The 2026 holiday rows** in `data/nse_holidays.csv`, transcribed by Claude from NSE circulars FAOP/71777 and FAOP/72262. Abhinav is checking them against the circulars.
- **The Budget 2026-27 STT rates** (futures sell 0.02% → 0.05%, options 0.15%), from secondary sources only (business press, broker sites); no Finance Act text was read.
- **The NIFTY lot change 75 → 65** and its expiry schedule, read by Claude from NSE/FAOP/70616 only.
- **The definition of the option `ClsPric`:** not found in any NSE document (§1.3).

## 9. What counts as a miss
Each line below is a pass condition. Each is reported in `results/*.json` as `{"value", "target", "pass"}`, and the README shows the same pass/miss.
1. Every one of the 54 CRR points within 1e-4·S of BSM.
2. Every American/European inequality of target 2 holds.
3. (a) SE slope in [−0.55, −0.45]; (b) at least 48 of 50 grid points within 3 SE.
4. (a) Antithetic factor ≥ 1.5; (b) Asian control-variate factor ≥ 20.
5. Barrier \|MC − ref\| ≤ 3·SE + 0.005·ref.
6. Every Greek grid point within its tolerance, BSM and Black-76.
7. IV round-trip max error ≤ 1e-6 on the restricted grid, and every out-of-bounds test price returns NaN with the right reason.
8. Median parity-vs-futures gap ≤ 10 bps over monthly slices.
9. Median SVI IV RMSE ≤ 0.5 vol points and 90th percentile ≤ 1.5 vol points.
11. Hedge regression without the last 3 days of each path: slope in [0.85, 1.15] and R² ≥ 0.85.

A miss stays a miss: filters, windows, seeds and targets are not changed after results are seen. Any genuine error found later (a bug, a misread field) is fixed in a dated amendment that shows the result before and after the fix.

Sources were accessed on 2026-12-16.

## 10. Scope
- **Out of v1:** the autocall payoff and the C++ Monte Carlo kernel (listed under "Next").
- **The American CRR pricer** is tested against theory only. NIFTY index options are European and cash-settled, so it is not applied to NSE data.
