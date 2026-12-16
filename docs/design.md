# Design notes

Why the code is shaped the way it is, and every choice the [pre-registration](preregistration.md) left open. Results are in the [README](../README.md); this file holds no result numbers.

## Shape of the code

A flat package of vectorised NumPy functions, one module per concern, plus scripts:

| Module | Concern |
|---|---|
| `bsm` | BSM (rate r, yield q) and Black-76 prices and analytic Greeks; at τ = 0 the price is the payoff and delta is a step |
| `iv` | Black-76 implied vol by Brent, with a reason code instead of an exception |
| `tree` | CRR binomial, European and American, backward induction over one array (memory O(N)) |
| `mc` | exact-GBM Monte Carlo in chunks; antithetic and control variates; Asian and barrier payoffs |
| `targets` | the pre-registered pricer targets 1–7 |
| `tradedays`, `data` | NSE trading calendar, bhavcopy loading, slice selection |
| `forward`, `filters`, `svi`, `arb`, `surface` | parity forwards, quote filters, SVI, arbitrage checks, the per-day surface pipeline |
| `hedge` | the futures delta hedge, path building from bhavcopy rows, regressions |

`scripts/make_results.py` regenerates every result file and, through `scripts/readme.py`, every README number; `scripts/fetch_bhavcopy.py` downloads and verifies the NSE files; `scripts/calibrate_targets.py` set the target bands on synthetic data before the tag.

Two alternatives were considered and rejected. A QuantLib-style object model (instrument, process and engine classes) would have tripled the code for no new result. Wrapping an existing pricing library would have removed the pricing work the project exists to show; closed forms serve as test oracles instead.

## Conventions

- **Time:** trading days / 252 everywhere (surface, parity rates, SVI, hedge). τ counts NSE trading days strictly after the trade date up to and including the expiry, so end-of-day quotes and close-of-day expiry are close-to-close. One convention avoids weekend artefacts in short weekly slices and keeps the surface and the hedge consistent. External annual rates (the RBI T-bill) are applied to this τ, which treats 252 trading days as one calendar year.
- **Option type:** `cp = +1` call, `−1` put. **Greeks:** vega per unit vol, theta = −∂V/∂τ per year, rho per unit rate. For Black-76, rho is taken at fixed F (= −τV).
- **Randomness:** `numpy.random.Generator(PCG64(seed))`, every seed a named constant in `make_results.py`.

## Pricers

- **Monte Carlo** draws at most 100,000 paths per chunk and keeps running sums, so memory does not grow with the path count. With antithetic variates, n draws are n/2 pairs and the standard error comes from the pair means. Control-variate coefficients are estimated from the same sample (a negligible bias, stated in the pre-registration).
- **Barrier reference:** the continuous-monitoring Reiner–Rubinstein down-and-out formula at the Broadie–Glasserman–Kou shifted barrier H·exp(−0.5826·σ·√dt), against discretely monitored MC.
- **Greek checks** use central differences with bumps scaled to the point (spot bumps ∝ σS√τ, relative bumps for vega and theta), plus a floating-point allowance for gamma. With fixed bumps, a correct implementation fails part of the grid by construction; the calibration script showed this before the tag.
- **Implied vol:** Brent on [1e-4, 5]. A price at or outside the no-arbitrage bounds returns `below_lower` or `above_upper`, the only two reasons counted as arbitrage. Inside the bounds, a root outside the bracket is `vol_out_of_bracket`, and a root where vega is below 1e-8·F is `low_vega`.

## Surface

- **Loading:** each bhavcopy file is read on its own and cut to NIFTY index options and futures at once (low-memory machine). Columns come from the UDiFF header: `ClsPric` for options and futures, `SttlmPric` on expiry day, `TtlTradgVol`, `OpnIntrst`, `NewBrdLotQty`.
- **Monthly expiry** means the last listed expiry in its calendar month, read from `XpryDt`.
- **Weekly reference price:** weeklies have no futures, so the strike window of the parity fit is centred on the close of the monthly futures whose expiry is nearest the weekly's, with ties going to the earlier one. This reading of the pre-registration's "nearest monthly futures" was fixed before any NSE data was processed. The reference only selects strikes; it never enters the fitted forward.
- **Parity fit:** duplicate rows for one strike keep the most-traded one; unpaired strikes are ignored; a fit with D ≤ 0 is dropped like one with fewer than 5 pairs.
- **SVI fit:** `scipy.optimize.least_squares` on total variance from 12 starting points (ρ ∈ {−0.7, −0.3, 0.3} × m ∈ {0, median k} × σ ∈ {0.02, 0.1}), tolerances 1e-10 and at most 500 evaluations per start, keeping the best fit. Bounds: b ≥ 0, |ρ| ≤ 0.999, σ in [1e-4, 5], m within one unit beyond the observed log-moneyness range, and a + bσ√(1 − ρ²) ≥ 0 (non-negative minimum variance). The README reports how many fits end on a bound.
- **Arbitrage checks** run on fitted slices only, so the raw and fitted counts cover the same slices and the same expiry pairs. Puts become calls by parity, C = P + D(F − K). Butterfly checks on raw prices count breaches larger than one tick (₹0.05). SVI butterfly uses Durrleman's g(k) on 201 points over the fitted range. Calendar checks use 201 points over the overlapping log-moneyness range of consecutive fitted expiries, interpolating raw total variance linearly in k, with tolerance 1e-6.

## Hedge

- **Data volume:** for each day only the two nearest monthly expiries on or after that day are kept. That covers the held contract on every path day, including the entry day, when the previous contract expires.
- **Strike:** nearest the parity forward on entry day, ties to the lower strike. If that call did not trade, the nearest call that did trade is used.
- **Hedge P&L per row** (close t to close t+1): lot·[(C_{t+1} − C_t) − r·C_t·dt − δ_t·(F_{t+1} − F_t)] − cost_t. The cost is charged on the entry trade and every rebalance, never at expiry (futures cash-settle). The option's last value is max(F_T − K, 0) with F_T the futures settlement price.
- **Market-marked view:** the hedge is the same (delta at the fixed entry vol); only the option's marks change to its daily closes. The daily implied vol is solved on that day's futures close with D_t = exp(−r·τ_t). Where no solution exists, the previous day's vol is carried and the day is flagged. On expiry day τ = 0 there is no vol, so the last day's Δσ is 0. The vega in vega·Δσ is taken at day t's market vol.
- **Rates:** the primary run uses the entry-day parity rate, r = −ln D / τ_0. The sensitivity run (amendments A3 and A4) uses the RBI 91-day T-bill cut-off yield, converted from a 365-day simple yield to a continuous rate, r = (365/91)·ln(1 + y·91/365).
- **What the regression can and cannot detect:** with model marks, a wrong delta or gamma breaks the slope or R², but a wrong financing term moves only the intercept (amendment A5). Unit tests check the financing and hedge columns directly.

## Data handling

NSE's terms restrict redistribution, so no NSE file or raw NSE price is committed. `results/` holds fitted parameters, aggregate counts, derived daily hedge columns and figures. Tests use small synthetic fixtures; the one test that needs the real files is marked `nse_data` and skips without them.

## Known limitations

- Raw option closes are end-of-day prices, not simultaneous quotes, and many strikes are thin. The raw arbitrage counts therefore mix closing-price noise with any genuine arbitrage.
- The parity-implied rate is far from Indian money-market rates and its cause is not established; it also feeds the implied vols through D. The T-bill sensitivity view shows how much the hedge's market content depends on it.
- Twelve hedge paths are too few to say anything about the volatility risk premium; that part is reported without a target.
- The 2027 NSE holiday list was not published when the calendar was extended (amendments A1, A2); a later holiday on or before a used expiry would change that slice's τ by 1/252 per day.
