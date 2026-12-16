import importlib.util
import sys
from datetime import date
from pathlib import Path

from nifty_vol.tradedays import raw_path, trading_days

spec = importlib.util.spec_from_file_location("fetch_bhavcopy", Path(__file__).resolve().parents[1] / "scripts" / "fetch_bhavcopy.py")
fb = importlib.util.module_from_spec(spec)
sys.modules["fetch_bhavcopy"] = fb
spec.loader.exec_module(fb)

S, E = date(2026, 11, 2), date(2026, 11, 6)


def _setup(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    monkeypatch.setattr(fb, "RAW", raw)
    monkeypatch.setattr(fb, "CHECKSUMS", tmp_path / "checksums.sha256")
    monkeypatch.setattr(fb, "PROBE", tmp_path / "probe.csv")
    for d in trading_days(S, E):
        raw_path(raw, d).write_bytes(f"PK{d}".encode())
    fb.write_checksums(S, E)
    (tmp_path / "probe.csv").write_text("date,http_status,result\n2026-11-10,404,no file\n")
    return raw


def test_verify_ok_then_each_failure(tmp_path, monkeypatch):
    raw = _setup(tmp_path, monkeypatch)
    assert fb.verify(S, E) == []
    raw_path(raw, date(2026, 11, 3)).write_bytes(b"PKchanged")
    assert fb.verify(S, E) == [f"checksum mismatch: {raw_path(raw, date(2026, 11, 3)).name}"]
    raw_path(raw, date(2026, 11, 4)).unlink()
    p = fb.verify(S, E)
    assert "missing file for trading day 2026-11-04" in p and any(x.startswith("checksummed file absent") for x in p)


def test_verify_flags_probe_file_on_holiday_but_not_muhurat(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    (tmp_path / "probe.csv").write_text("date,http_status,result\n2026-11-08,200,file\n")
    assert fb.verify(S, E) == []
    (tmp_path / "probe.csv").write_text("date,http_status,result\n2026-11-10,200,file\n")
    assert fb.verify(S, E) == ["NSE served a file for listed holiday 2026-11-10"]
