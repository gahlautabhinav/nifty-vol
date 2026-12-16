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
