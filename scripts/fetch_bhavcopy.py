"""Fetch and verify NSE F&O bhavcopy files (UDiFF format).

    .venv/Scripts/python scripts/fetch_bhavcopy.py fetch            # download missing files
    .venv/Scripts/python scripts/fetch_bhavcopy.py write-checksums  # after a complete download
    .venv/Scripts/python scripts/fetch_bhavcopy.py verify           # exit 1 on any problem

URL: https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_YYYYMMDD_F_0000.csv.zip
Files go to data/raw/ (gitignored: NSE terms restrict redistribution). If NSE blocks the
script, download the dates it prints by hand into data/raw/ under the same names.

`fetch` also probes every listed holiday in the window and writes the HTTP status to
data/holiday_probe.csv (committed). With `verify`, this checks the holiday list in both
directions: every trading day has a file, and no listed holiday has one (Muhurat exempt).
"""
import argparse
import csv
import hashlib
import sys
import time
from datetime import date
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nifty_vol.tradedays import (  # noqa: E402
    FETCH_WINDOW,
    MUHURAT,
    RAW_NAME,
    holiday_with_file,
    holidays,
    missing_days,
    raw_path,
    trading_days,
)

RAW = ROOT / "data" / "raw"
CHECKSUMS = ROOT / "data" / "checksums.sha256"
PROBE = ROOT / "data" / "holiday_probe.csv"
URL = "https://nsearchives.nseindia.com/content/fo/" + RAW_NAME
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "application/zip,*/*",
}


def _get(session, d):
    r = session.get(URL.format(d), headers=HEADERS, timeout=30)
    return r.status_code, (r.content if r.status_code == 200 and r.content[:2] == b"PK" else None)


def fetch(start, end, delay=1.0):
    RAW.mkdir(parents=True, exist_ok=True)
    s = requests.Session()
    failed = []
    for d in trading_days(start, end):
        p = raw_path(RAW, d)
        if p.exists():
            continue
        code, body = _get(s, d)
        if body is None:
            failed.append((d, code))
        else:
            p.write_bytes(body)
        time.sleep(delay)
    probes = []
    for d in sorted(h for h in holidays() if start <= h <= end and h.weekday() < 5):
        code, body = _get(s, d)
        probes.append((d.isoformat(), code, "file" if body else "no file"))
        if body is not None and d not in MUHURAT:
            raw_path(RAW, d).write_bytes(body)  # kept so that verify flags it
        time.sleep(delay)
    with open(PROBE, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "http_status", "result"])
        w.writerows(probes)
    for d, code in failed:
        print(f"MISSING {d} (HTTP {code}): download by hand to {raw_path(RAW, d)}")
    print(f"trading-day files missing: {len(failed)}; holidays probed: {len(probes)}")


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write_checksums(start, end):
    lines = [f"{_sha(raw_path(RAW, d))}  {raw_path(RAW, d).name}" for d in trading_days(start, end) if raw_path(RAW, d).exists()]
    CHECKSUMS.write_text("\n".join(lines) + "\n")
    print(f"wrote {len(lines)} checksums")


def verify(start, end) -> list[str]:
    problems = [f"missing file for trading day {d}" for d in missing_days(trading_days(start, end), RAW)]
    problems += [f"listed holiday {d} has a bhavcopy file" for d in holiday_with_file(start, end, RAW)]
    if not CHECKSUMS.exists():
        problems.append(f"{CHECKSUMS} not found")
    else:
        want = dict(line.split()[::-1] for line in CHECKSUMS.read_text().splitlines() if line.strip())
        for name, digest in want.items():
            p = RAW / name
            if not p.exists():
                problems.append(f"checksummed file absent: {name}")
            elif _sha(p) != digest:
                problems.append(f"checksum mismatch: {name}")
    if PROBE.exists():
        with open(PROBE, newline="") as f:
            for r in csv.DictReader(f):
                if r["result"] == "file" and date.fromisoformat(r["date"]) not in MUHURAT:
                    problems.append(f"NSE served a file for listed holiday {r['date']}")
    else:
        problems.append(f"{PROBE} not found (run fetch)")
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["fetch", "write-checksums", "verify"])
    ap.add_argument("--start", type=date.fromisoformat, default=FETCH_WINDOW[0])
    ap.add_argument("--end", type=date.fromisoformat, default=FETCH_WINDOW[1])
    ap.add_argument("--delay", type=float, default=1.0)
    a = ap.parse_args(argv)
    if a.command == "fetch":
        fetch(a.start, a.end, a.delay)
    elif a.command == "write-checksums":
        write_checksums(a.start, a.end)
    else:
        problems = verify(a.start, a.end)
        for p in problems:
            print("FAIL", p)
        print("verify:", "OK" if not problems else f"{len(problems)} problem(s)")
        sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
