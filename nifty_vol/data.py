"""Load NSE F&O bhavcopy (UDiFF) files and select surface slices.

Columns used (confirmed from the file header): TradDt, FinInstrmTp (IDO index option,
IDF index future), TckrSymb, XpryDt, StrkPric, OptnTp, ClsPric, SttlmPric, UndrlygPric,
TtlTradgVol, OpnIntrst, NewBrdLotQty. Dates are ISO (YYYY-MM-DD).
"""
from datetime import date
from pathlib import Path

import pandas as pd

from nifty_vol.tradedays import raw_path, tau_trading

COLS = {
    "TradDt": "date",
    "XpryDt": "expiry",
    "StrkPric": "strike",
    "ClsPric": "close",
    "SttlmPric": "settle",
    "UndrlygPric": "underlying",
    "TtlTradgVol": "volume",
    "OpnIntrst": "oi",
    "NewBrdLotQty": "lot",
}
OUT = ["date", "expiry", "kind", "strike", "close", "settle", "underlying", "volume", "oi", "lot"]


def load_bhavcopy(path) -> pd.DataFrame:
    raw = pd.read_csv(path, dtype=str)
    need = set(COLS) | {"FinInstrmTp", "TckrSymb", "OptnTp"}
    if not need <= set(raw.columns):
        raise ValueError(f"{path}: missing columns {sorted(need - set(raw.columns))}")
    n = raw[(raw.TckrSymb.str.strip() == "NIFTY") & raw.FinInstrmTp.isin(["IDO", "IDF"])]
    if n.empty:
        raise ValueError(f"no NIFTY rows in {path}")
    df = n.rename(columns=COLS)
    df["kind"] = n.OptnTp.where(n.FinInstrmTp == "IDO", "FUT").str.strip()
    for c in ("date", "expiry"):
        df[c] = pd.to_datetime(df[c], format="%Y-%m-%d").dt.date
    for c in ("strike", "close", "settle", "underlying", "volume", "oi"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["lot"] = pd.to_numeric(df["lot"], errors="coerce").astype("Int64")
    df.loc[df.kind == "FUT", "strike"] = float("nan")
    if not df.kind.isin(["CE", "PE", "FUT"]).all():
        raise ValueError(f"{path}: unexpected option types {sorted(set(df.kind) - {'CE', 'PE', 'FUT'})}")
    return df[OUT].reset_index(drop=True)


def build_interim(raw_dir: Path, days: list[date], out_csv: Path) -> int:
    """Append the NIFTY rows of each day's file to out_csv, one file at a time."""
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    rows = 0
    for i, d in enumerate(days):
        df = load_bhavcopy(raw_path(raw_dir, d))
        if (df.date != d).any():
            raise ValueError(f"{raw_path(raw_dir, d)} holds trade dates {sorted(set(df.date))}, expected {d}")
        df.to_csv(out_csv, mode="w" if i == 0 else "a", header=i == 0, index=False)
        rows += len(df)
    return rows


def read_interim(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    for c in ("date", "expiry"):
        df[c] = pd.to_datetime(df[c]).dt.date
    return df


def monthly_expiries(expiries) -> set[date]:
    """The last listed expiry in each calendar month."""
    last = {}
    for e in expiries:
        key = (e.year, e.month)
        last[key] = max(last.get(key, e), e)
    return set(last.values())


def surface_slices(expiries, trade: date, days: list[date]) -> list[date]:
    """Pre-registration §2.1: nearest 4 expiries with tau >= 3/252, plus the next 2
    monthly expiries (tau >= 3/252) not already included. `expiries` = all listed that day."""
    monthly_set = monthly_expiries(expiries)
    nearest, monthly = [], []
    for e in sorted(e for e in set(expiries) if e > trade):  # tau only as far as needed
        if len(nearest) == 4 and len(monthly) == 2:
            break
        if tau_trading(trade, e, days) < 3 / 252 - 1e-12:
            continue
        if len(nearest) < 4:
            nearest.append(e)
        elif e in monthly_set:
            monthly.append(e)
    return nearest + monthly
