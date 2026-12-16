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
