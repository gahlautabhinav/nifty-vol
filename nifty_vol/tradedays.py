"""NSE F&O trading calendar (docs/preregistration.md §1.2, §3.1).

Trading days are weekdays minus the holidays in data/nse_holidays.csv. Muhurat sessions
are not trading days for this study even when NSE publishes a file for them.
"""
import csv
from datetime import date, timedelta
from pathlib import Path

HOLIDAYS_CSV = Path(__file__).resolve().parents[1] / "data" / "nse_holidays.csv"
MUHURAT = {date(2025, 10, 21), date(2026, 11, 8)}
RAW_NAME = "BhavCopy_NSE_FO_0_0_0_{:%Y%m%d}_F_0000.csv.zip"

# Sample windows (pre-registration §2). The hedge window starts on the Nov 2025 monthly
# expiry day, read from the data; fetching from 2025-11-17 covers it with margin.
SURFACE_WINDOW = (date(2026, 11, 2), date(2026, 11, 30))
FETCH_WINDOW = (date(2025, 11, 17), date(2026, 11, 30))
CALENDAR_END = date(2027, 2, 28)  # amendments A1, A2


def holidays(holidays_csv: Path = HOLIDAYS_CSV) -> set[date]:
    with open(holidays_csv, newline="") as f:
        return {date.fromisoformat(r["date"]) for r in csv.DictReader(f)}


def weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def trading_days(start: date, end: date, holidays_csv: Path = HOLIDAYS_CSV) -> list[date]:
    hol = holidays(holidays_csv)
    return [d for d in weekdays(start, end) if d not in hol]


def tau_trading(trade: date, expiry: date, days: list[date]) -> float:
    """Trading days strictly after `trade` up to and including `expiry`, over 252."""
    if expiry > days[-1]:
        raise ValueError(f"expiry {expiry} is beyond the calendar end {days[-1]}")
    return sum(trade < d <= expiry for d in days) / 252


def raw_path(raw_dir: Path, d: date) -> Path:
    return Path(raw_dir) / RAW_NAME.format(d)


def missing_days(days: list[date], raw_dir: Path) -> list[date]:
    """Trading days with no bhavcopy file."""
    return [d for d in days if not raw_path(raw_dir, d).exists()]


def holiday_with_file(start: date, end: date, raw_dir: Path, holidays_csv: Path = HOLIDAYS_CSV) -> list[date]:
    """Listed holidays in [start, end] that nonetheless have a bhavcopy file (Muhurat exempt)."""
    return sorted(d for d in holidays(holidays_csv) if start <= d <= end and d not in MUHURAT and raw_path(raw_dir, d).exists())
