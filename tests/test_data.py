import zipfile
from datetime import date
from pathlib import Path

import pytest

from nifty_vol.data import build_interim, load_bhavcopy, monthly_expiries, read_interim, surface_slices
from nifty_vol.tradedays import raw_path, trading_days

FIX = Path(__file__).parent / "fixtures"


def test_load_maps_columns_and_drops_other_rows():
    df = load_bhavcopy(FIX / "mini_fo.csv")
    assert list(df.columns) == ["date", "expiry", "kind", "strike", "close", "settle", "underlying", "volume", "oi", "lot"]
    assert len(df) == 4  # BANKNIFTY and a non-index (STO) row dropped
    assert sorted(df.kind) == ["CE", "CE", "FUT", "PE"]
    fut = df[df.kind == "FUT"].iloc[0]
    assert fut.close == 1003.5 and fut.settle == 1003.4 and fut.lot == 65 and fut.expiry == date(2026, 11, 24)
    ce = df[(df.kind == "CE") & (df.strike == 1000)].iloc[0]
    assert ce.close == 20.5 and ce.volume == 50 and ce.oi == 100 and ce.date == date(2026, 11, 2)


def test_no_nifty_rows_raises():
    with pytest.raises(ValueError, match="no NIFTY rows"):
        load_bhavcopy(FIX / "no_nifty_fo.csv")


def _zip(dst):
    with zipfile.ZipFile(dst, "w") as z:
        z.write(FIX / "mini_fo.csv", dst.name.removesuffix(".zip"))


def test_build_interim_checks_trade_date(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    _zip(raw_path(raw, date(2026, 11, 2)))
    out = tmp_path / "interim.csv"
    assert build_interim(raw, [date(2026, 11, 2)], out) == 4
    assert read_interim(out).expiry.iloc[0] == date(2026, 11, 24)
    _zip(raw_path(raw, date(2026, 11, 3)))  # file says 2 Nov
    with pytest.raises(ValueError, match="expected 2026-11-03"):
        build_interim(raw, [date(2026, 11, 2), date(2026, 11, 3)], out)


EXP = [date(2026, 11, d) for d in (4, 11, 18, 24)] + [date(2026, 12, d) for d in (1, 8, 15, 22, 29)] + [date(2027, 1, 25), date(2027, 2, 23)]


def test_monthly_expiries():
    assert monthly_expiries(EXP) == {date(2026, 11, 24), date(2026, 12, 29), date(2027, 1, 25), date(2027, 2, 23)}


def test_surface_slices_skips_short_tau_and_adds_monthlies():
    days = trading_days(date(2026, 11, 2), date(2027, 1, 31))
    # trade 2 Nov: 4 Nov has tau 2/252 < 3/252, so the nearest 4 start at 11 Nov
    s = surface_slices(EXP[:-1], date(2026, 11, 2), days)
    assert s == [date(2026, 11, 11), date(2026, 11, 18), date(2026, 11, 24), date(2026, 12, 1), date(2026, 12, 29), date(2027, 1, 25)]


def test_surface_slices_ignores_far_expiries_beyond_calendar():
    days = trading_days(date(2026, 11, 2), date(2027, 1, 31))
    exp = EXP[:-1] + [date(2027, 3, 30), date(2027, 6, 29)]  # far quarterlies beyond the calendar
    assert surface_slices(exp, date(2026, 11, 2), days)[-1] == date(2027, 1, 25)
