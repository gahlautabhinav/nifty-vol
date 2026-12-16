from datetime import date

import pytest

from nifty_vol.tradedays import (
    CALENDAR_END,
    holiday_with_file,
    missing_days,
    raw_path,
    tau_trading,
    trading_days,
)


def _csv(tmp_path, rows):
    p = tmp_path / "hol.csv"
    p.write_text("date,description,source_url\n" + "".join(f"{d},x,y\n" for d in rows))
    return p


def test_tau_week_with_holiday(tmp_path):
    hol = _csv(tmp_path, ["2026-11-10"])
    days = trading_days(date(2026, 11, 9), date(2026, 11, 20), hol)
    assert date(2026, 11, 10) not in days
    # trade Mon 9 Nov, expiry Mon 16 Nov: 11, 12, 13, 16 (10 is a holiday)
    assert tau_trading(date(2026, 11, 9), date(2026, 11, 16), days) == pytest.approx(4 / 252)
    assert tau_trading(date(2026, 11, 16), date(2026, 11, 16), days) == 0.0


def test_tau_beyond_calendar_raises():
    days = trading_days(date(2026, 11, 2), CALENDAR_END)
    with pytest.raises(ValueError):
        tau_trading(date(2026, 11, 2), date(2027, 3, 30), days)


def test_real_calendar_november_2026():
    assert len(trading_days(date(2026, 11, 2), date(2026, 11, 30))) == 19  # pre-registration §2.1


def test_missing_days(tmp_path):
    hol = _csv(tmp_path, ["2026-11-10"])
    days = trading_days(date(2026, 11, 9), date(2026, 11, 13), hol)
    for d in days:
        if d != date(2026, 11, 12):
            raw_path(tmp_path, d).write_bytes(b"PK")
    assert missing_days(days, tmp_path) == [date(2026, 11, 12)]


def test_holiday_with_file_both_directions(tmp_path):
    hol = _csv(tmp_path, ["2026-11-10", "2026-11-08"])  # 8 Nov 2026 is the Muhurat session
    raw_path(tmp_path, date(2026, 11, 8)).write_bytes(b"PK")
    assert holiday_with_file(date(2026, 11, 1), date(2026, 11, 30), tmp_path, hol) == []  # Muhurat exempt
    raw_path(tmp_path, date(2026, 11, 10)).write_bytes(b"PK")
    assert holiday_with_file(date(2026, 11, 1), date(2026, 11, 30), tmp_path, hol) == [date(2026, 11, 10)]
