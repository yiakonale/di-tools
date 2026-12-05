"""switch-select: the golden cases on the contract, the input checks, the layout rules, and the sweep command line."""
import copy
import csv
import json
import math
import subprocess
import sys

import pytest

pytest.importorskip("numpy")
pytest.importorskip("yaml")
pytest.importorskip("matplotlib")

from pydi import registry, run  # noqa: E402
from pydi.contract import ContractError, asset_dir  # noqa: E402
from pydi.tools.switch_select import sweep  # noqa: E402

TOOL = asset_dir() / "tools" / "switch-select"
EXAMPLE = TOOL / "example"
GOLDEN = sorted(p for p in (TOOL / "golden").iterdir() if p.is_dir())


def test_listed_as_a_tool():
    assert "switch-select" in registry.all_tools()


def test_example_is_golden_case_1():
    assert json.loads((TOOL / "example.json").read_text()) == json.loads((TOOL / "golden" / "losses-three-parts" / "config.json").read_text())


@pytest.mark.parametrize("case", GOLDEN, ids=[p.name for p in GOLDEN])
def test_golden_case(case, tmp_path):
    exp = json.loads((case / "expected.json").read_text())
    got = run("switch-select", case / "config.json", tmp_path)["outputs"]
    rel = exp["tolerance"]["relative"]
    for key, want in exp["outputs"].items():
        assert key in got, f"{key} missing"
        v = got[key]["value"]
        if isinstance(want, (bool, str)):
            assert v == want, f"{key}: {v!r} != {want!r}"
        else:
            assert abs(v - want) <= rel * max(abs(want), 1e-9) + 1e-12, f"{key}: {v} vs {want}"
    for key in exp.get("absent", []):
        assert key not in got, f"{key} should be absent"
    assert all(o["confirm_by"] for o in got.values())


def test_a_missing_input_is_an_error(tmp_path):
    cfg = json.loads((TOOL / "example.json").read_text())
    bad = copy.deepcopy(cfg)
    del bad["inputs"]["devices"][0]["v_rating"]
    with pytest.raises(ContractError, match="v_rating"):
        run("switch-select", bad, tmp_path)
    bad = copy.deepcopy(cfg)
    del bad["inputs"]["devices"][2]["rth_jc_diode_kpw"]                    # an IGBT needs its diode's R_th
    with pytest.raises(ContractError, match="rth_jc_diode_kpw"):
        run("switch-select", bad, tmp_path)
    with pytest.raises(ContractError):
        run("switch-select", TOOL / "template.json", tmp_path)             # the blank template is all gaps


def test_array_geometry():
    outlines = {"P": {"package_class": "P", "outline_length_mm": "60", "outline_width_mm": "30"}}
    rules = [{"configuration": "half_bridge", "ac_edge": "short", "arrangement": "side_by_side", "why": ""},
             {"configuration": "half_bridge", "ac_edge": "long", "arrangement": "end_to_end", "why": ""},
             {"configuration": "half_bridge", "ac_edge": "middle", "arrangement": "pending", "why": ""},
             {"configuration": "sixpack", "ac_edge": "", "arrangement": "single", "why": ""}]
    hb = {"package_type": "half_bridge", "package_class": "P"}
    g = sweep.array_geometry({**hb, "ac_edge": "short"}, outlines, rules)
    assert (g["arrangement"], g["array_length_mm"], g["array_width_mm"], g["bbox_area_mm2"]) == ("side_by_side", 90, 60, 5400)
    g = sweep.array_geometry({**hb, "ac_edge": "long"}, outlines, rules)
    assert (g["array_length_mm"], g["array_width_mm"]) == (180, 30)
    g = sweep.array_geometry({**hb, "ac_edge": "middle"}, outlines, rules)
    assert g["arrangement"] == "pending" and math.isnan(g["bbox_area_mm2"]) and "pending" in g["why"]
    g = sweep.array_geometry({**hb}, outlines, rules)                       # an AC edge not read: no rule, no geometry
    assert g["arrangement"] == "" and "no arrangement rule" in g["why"]
    g = sweep.array_geometry({"package_type": "sixpack", "package_class": "P"}, outlines, rules)
    assert (g["arrangement"], g["array_length_mm"], g["array_width_mm"]) == ("single", 60, 30)
    assert "no outline" in sweep.array_geometry({**hb, "package_class": "Q", "ac_edge": "short"}, outlines, rules)["why"]


def test_parts_list_price_check():
    devs = [{"id": "a", "price": 10.0}, {"id": "b", "price": 10.0}, {"id": "c", "price": 1.0}]
    sweep.apply_parts(devs, {"a": {"unit_price": "10", "topology": "t", "package_class": "", "ac_edge": "short"},
                             "b": {"unit_price_eur": "11"}})
    assert devs[0]["topology"] == "t" and devs[0]["ac_edge"] == "short" and "package_class" not in devs[0]
    assert "_price_mismatch" not in devs[0]
    assert "differs" in devs[1]["_price_mismatch"]
    assert devs[2]["_price_mismatch"] == "not in the parts list"


def test_sweep_command_line_on_the_fictional_example(tmp_path):
    out = tmp_path / "results"
    r = subprocess.run([sys.executable, "-m", "pydi.tools.switch_select.sweep", str(EXAMPLE / "devices.yaml"),
                        "--config", str(EXAMPLE / "sweep_config.yaml"), "--out", str(out), "--fsw", "20000", "10000"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rows = list(csv.DictReader(open(out / "results.csv", encoding="utf-8")))
    assert len(rows) == 8                                                   # 4 devices x 2 switching frequencies
    by = {(r["id"], r["f_sw_khz"]): r for r in rows}
    long_ac = by[("FAKE-SiC-HB-20m", "20.0")]
    assert long_ac["arrangement"] == "end_to_end" and float(long_ac["array_length_mm"]) == pytest.approx(188.4)
    assert "array length" in long_ac["screen_fail"] and long_ac["static_pass"] == "False"   # config: at most 150 mm
    assert long_ac["pareto_3d"] == "False"                                  # a failed screen keeps it off the fronts
    assert by[("FAKE-SiC-HB-10m", "20.0")]["arrangement"] == "side_by_side"
    assert by[("FAKE-SiC-6P-15m", "20.0")]["arrangement"] == "single"
    # at a fixed Tj the loss is P_cond + f E_cycle, so the 20 kHz row predicts the 10 kHz one
    for dev in ("FAKE-SiC-HB-10m", "FAKE-IGBT-6P-75A"):
        a, b = by[(dev, "20.0")], by[(dev, "10.0")]
        pred = float(a["p_cond_cont_w"]) + 10e3 * (float(a["e_sw_cont_mj"]) + float(a["e_dead_cont_mj"])) / 1e3
        assert pred == pytest.approx(float(b["loss_cont_w"]), abs=0.01)
    for png in ("pareto_fronts", "loss_breakdown", "die_screen", "peak_capability"):
        assert (out / f"{png}.png").stat().st_size > 10_000


def test_no_vsd_is_explicit_and_warned(tmp_path):
    cfg = json.loads((TOOL / "example.json").read_text())
    with pytest.raises(ContractError, match="vsd_v"):
        bad = copy.deepcopy(cfg)
        del bad["inputs"]["devices"][0]["vsd_v"]
        run("switch-select", bad, tmp_path)
    cfg["inputs"]["devices"][0]["vsd_v"] = None
    res = run("switch-select", cfg, tmp_path)
    assert res["outputs"]["FICTIONAL-SIC-HB-A.dead_time_loss_continuous"]["value"] == 0
    assert any("no V_SD" in w for w in res["warnings"])
