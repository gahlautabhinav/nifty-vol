"""Amendments A3/A4: the committed RBI 91-day T-bill cut-offs are internally consistent."""
import csv
from datetime import date
from pathlib import Path

CSV = Path(__file__).resolve().parents[1] / "data" / "rbi_tbill_91d.csv"
ENTRIES = ["2025-11-25", "2025-12-30", "2026-01-27", "2026-02-24", "2026-03-30", "2026-04-28",
           "2026-05-26", "2026-06-30", "2026-07-28", "2026-08-25", "2026-09-29", "2026-10-27"]


def test_rbi_yields_recompute_from_price():
    rows = list(csv.DictReader(open(CSV, newline="", encoding="utf-8")))
    assert [r["entry_date"] for r in rows] == ENTRIES
    for r in rows:
        assert r["url"].startswith("https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid="), r
        assert date.fromisoformat(r["announced_date"]) <= date.fromisoformat(r["entry_date"]), r
        y = (100 / float(r["cutoff_price"]) - 1) * 365 / 91 * 100  # simple yield, 365-day basis
        assert abs(y - float(r["cutoff_yield_pct"])) <= 5e-5, (r["entry_date"], y)
    fallback = {r["entry_date"]: r["auction_date"] for r in rows if r["note"].startswith("fallback: auction rejected")}
    assert fallback == {"2026-03-30": "2026-03-18", "2026-10-27": "2026-10-14"}  # amendment A4
