import json
import subprocess
import sys
from pathlib import Path

import pytest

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


@pytest.mark.nse_data
@pytest.mark.skipif(not any(RAW.glob("*.zip")), reason="needs the NSE bhavcopy files, which are not committed")
def test_hedge_quick(tmp_path):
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


def test_readme_render_is_idempotent_and_complete():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import readme

    root = Path(__file__).resolve().parents[1]
    b = readme.blocks(readme.load(root), {"total": 1, "nse_data": 1})
    text = (root / "README.md").read_text(encoding="utf-8")
    once = readme.render(text, b)
    assert readme.render(once, b) == once
    for name in b:  # every block has its markers, and nothing is left unfilled
        assert f"<!-- results:{name} -->" in once and f"<!-- /results:{name} -->" in once
    with pytest.raises(ValueError):
        readme.render("no markers", b)
