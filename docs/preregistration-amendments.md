# Pre-registration amendments

Each amendment is dated and committed separately from the tagged pre-registration (`preregistration`, e721f7b). The README lists them all.

## A1 — 2026-12-16: trading calendar extended to 2027-01-31

**What changed.** The calendar (§1.2) covered 2025 and 2026 only. It now runs to 2027-01-31: weekdays, minus the listed holidays, plus one 2027 holiday, Republic Day (2027-01-26), added to `data/nse_holidays.csv`. Computing τ for an expiry after 2027-01-31 raises an error instead of guessing.

**Why.** On November 2026 trade dates, the surface slices of §2.1 ("next 2 monthly expiries") include the January 2027 monthly expiry. Its τ (§3.1) needs trading days in January 2027. NSE had not published its 2027 F&O holiday circular when this was written (searched 2026-12-16). Republic Day is a fixed national holiday and has been an NSE trading holiday every year. It is also the last Tuesday of January 2027, so the January monthly expiry should fall on 2027-01-25, before any 2027 holiday. If that holds, no 2027 holiday falls between a November 2026 trade date and that expiry, and the extension cannot change any τ. The January expiry date read from `XpryDt` checks this assumption; the surface results report it.

**When.** Before any surface result was computed. At this point the only NSE data inspected was one file's column header.

**Effect on targets.** None to definitions or thresholds. If NSE's 2027 list later adds a holiday before 2027-01-25, the τ of January 2027 slices changes by 1/252 per added day; this would be reported in a further amendment.

## A2 — 2026-12-16: trading calendar extended to 2027-02-28

**What changed.** The calendar end moves from 2027-01-31 (A1) to 2027-02-28. No holiday is added for February 2027.

**Why.** A1 missed a case: on the last days of the surface window, the nearest 4 expiries already include the December monthly, so the "next 2 monthly" slices are January and **February** 2027 (expiry 2027-02-23 in the 2026-11-30 file). τ for that slice needs February 2027 trading days. NSE's 2027 holiday list was still unpublished (searched 2026-12-16). A third-party 2027 calendar ([calendarlabs](https://www.calendarlabs.com/nse-market-holidays-2027/), not an NSE source) lists no weekday NSE holiday in February 2027; its first after Republic Day is Maha Shivaratri on Saturday 2027-03-06.

**When.** Before any surface result. The trigger was the first surface run stopping with "expiry 2027-03-30 is beyond the calendar end". That run also showed `surface_slices` computing τ for every listed expiry, including far quarterlies it never selects; that was fixed in the same commit. No fit, forward or count was produced.

**Effect on targets.** None to definitions or thresholds. If NSE's 2027 list adds a weekday holiday on or before 2027-02-23, the τ of every February 2027 slice is overstated by 1/252 per such day. This would be reported in a further amendment, with results before and after.

## A3 — 2026-12-16: external-rate sensitivity view for the hedge

**What changed.** Nothing in the primary hedge (§6) changes. It runs exactly as pre-registered, with the entry-day parity discount factor D setting the entry implied vol, the premium-financing rate and D_t on later days. Three additions, all reported with no target:

1. **Sensitivity view: external rate.** The same 12 paths are run a second time with the parity D replaced by one from the RBI 91-day Treasury bill.
   - **Rate:** y = the cut-off yield of the most recent 91-day T-bill auction whose result was announced on or before the path's entry date. The source is RBI's own auction-result press releases. Each value and its URL go into `data/rbi_tbill_91d.csv`, committed.
   - **Conversion:** y is quoted as an annualised simple yield on a 365-day basis. It is converted to a continuous rate r = (365/91)·ln(1 + y·91/365). This rate is used with the project's τ (trading days / 252, §3.1): D_0 = exp(−r·τ_0) and D_t = exp(−r·τ_t). Everything else in §6 is unchanged.
   - **Re-solved:** the entry implied vol is solved again from the same entry close and F_0 with this D_0.
   - **Reported per path, under both rates:** entry implied vol, σ_implied − σ_realised (VRP), and hedged P&L at 0 and 6 bps. Across paths: the mean VRP and the sign count under each rate.
   - **Missing data:** if the RBI primary source cannot be obtained for a path's entry date, that path's sensitivity row is reported as missing. No other source is substituted.
2. **Per-path table:** each path also shows the entry-day parity D and r = −ln D/τ_0, and flags any path whose entry r lies outside [0%, 15%].
3. **README, surface section:** it states that the parity-implied rate is not a usable funding rate (median 15.7% over the 114 Nov 2026 slices, range −322% to +338%) and that the cause is not established. A liquid-only check (both legs with volume ≥ 100) leaves the centre near 15–16%, so thin strikes do not explain it, and the README claims no cause.

**Why.** P2 showed the parity rate is implausible as a funding rate; Indian short rates were about 5–7% in the window. In the primary hedge that rate does three things: it biases the entry implied vol (C/D grows as D falls), it sets premium financing, and so it shifts the volatility-risk-premium view. Target 11 (the implementation check) is self-consistent under any D and is unaffected. The market-content results (target 12) are not.

**When.** After the P2 surface results; before any P3 hedge code was written or run. No hedge number existed. The view was added on the project coordinator's review of P2.

**Effect on targets.** None. Target 11 and its band are unchanged. Target 12 gains a second, labelled column. The primary result stays the parity-D run.
