import json
import subprocess
import sys
from pathlib import Path

KEYS = ["crr_european", "crr_american", "mc_se_slope", "mc_within_3se_share", "vr_antithetic", "vr_asian_control",
        "barrier_bgk", "greeks", "iv_roundtrip"]


def test_pricers_quick(tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts" / "make_results.py"
    subprocess.run([sys.executable, str(script), "pricers", "--quick", "--out", str(tmp_path)], check=True)
    res = json.loads((tmp_path / "pricers.json").read_text())
    for k in KEYS:
        assert {"value", "target", "pass"} <= res[k].keys(), k
    assert res["_meta"]["quick"] is True
    refused = subprocess.run([sys.executable, str(script), "pricers", "--quick"], capture_output=True)
    assert refused.returncode != 0  # quick numbers never overwrite results/
    for f in ("crr_convergence", "mc_convergence", "variance_reduction"):
        assert (tmp_path / "figures" / f"{f}.png").stat().st_size > 0


def test_seed_robustness_quick(tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts" / "make_results.py"
    subprocess.run([sys.executable, str(script), "seed-robustness", "--quick", "--out", str(tmp_path)], check=True)
    table = json.loads((tmp_path / "seed_robustness.json").read_text())["table"]
    assert set(table) == {"mc_se_slope", "mc_within_3se_share", "vr_antithetic", "vr_asian_control", "barrier_bgk"}
    assert all(v["seed_sets"] == 6 and len(v["values"]) == 6 for v in table.values())


def test_tbill_conversion(tmp_path):
    import math
    from datetime import date

    import pytest

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import make_results as mr

    f = tmp_path / "t.csv"
    f.write_text("entry_date,auction_date,announced_date,cutoff_price,cutoff_yield_pct,url,note\n"
                 "2026-01-27,2026-01-21,2026-01-21,98.6,5.6,https://example,\n"
                 "2026-02-24,,,,,,missing: page unreachable\n")
    tb = mr._tbill(f)
    assert list(tb) == [date(2026, 1, 27)]  # a missing row stays missing
    y, r = tb[date(2026, 1, 27)]["y"], tb[date(2026, 1, 27)]["r"]
    assert tb[date(2026, 1, 27)]["selection"] == "A3"
    assert y == pytest.approx(0.056) and r == pytest.approx(365 / 91 * math.log(1 + 0.056 * 91 / 365))
    assert r < y  # continuous rate below the simple yield


RAW = Path(__file__).resolve().parents[1] / "data" / "raw"


def test_hedge_quick(tmp_path):
    import pytest

    if not any(RAW.glob("*.zip")):
        pytest.skip("needs the NSE bhavcopy files, which are not committed")
    script = Path(__file__).resolve().parents[1] / "scripts" / "make_results.py"
    subprocess.run([sys.executable, str(script), "hedge", "--quick", "--out", str(tmp_path)], check=True)
    res = json.loads((tmp_path / "hedge.json").read_text())
    assert res["_meta"]["quick"] is True and len(res["paths"]) == 2
    assert {"value", "target", "pass"} <= res["target_11"].keys()
    header = (tmp_path / "hedge_paths.csv").read_text().splitlines()[0].split(",")
    assert {"option_flagged", "iv_market_flagged", "pnl_model", "gamma_term"} <= set(header)
    assert not {"F", "mark_model", "mark_market", "close"} & set(header)  # no raw NSE prices in results/
    assert not {"F0", "C0", "F_T_settle"} & set(res["paths"][0])
    for f in ("hedge_regression", "vrp"):
        assert (tmp_path / "figures" / f"{f}.png").stat().st_size > 0
