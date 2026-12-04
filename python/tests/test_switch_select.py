"""switch-select seed: the sweep runs end to end on the fictional example, and the layout screen works."""
import csv
import subprocess
import sys

import pytest

pytest.importorskip("numpy")
pytest.importorskip("yaml")
pytest.importorskip("matplotlib")

from pydi import registry  # noqa: E402
from pydi.contract import asset_dir  # noqa: E402
from pydi.tools.switch_select import sweep  # noqa: E402

EXAMPLE = asset_dir() / "tools" / "switch-select" / "example"


def test_seed_is_not_listed_as_a_tool():
    assert "switch-select" not in registry.all_tools()


def test_layout_rule():
    rules = [{"package_class": "P1", "configuration": "half_bridge", "allowed_ac_edge": "short", "why": ""}]
    hb = {"package_type": "half_bridge", "package_class": "P1"}
    assert sweep.layout_check({**hb, "ac_edge": "short"}, rules)["pass"]
    assert not sweep.layout_check({**hb, "ac_edge": "long"}, rules)["pass"]
    assert not sweep.layout_check(hb, rules)["pass"]                       # an AC edge not read can't pass
    assert sweep.layout_check({"package_type": "sixpack", "package_class": "P1"}, rules)["pass"]   # no rule
    assert sweep.layout_check({**hb, "ac_edge": "long"}, [])["pass"]


def test_parts_list_price_check():
    devs = [{"id": "a", "price": 10.0}, {"id": "b", "price": 10.0}, {"id": "c", "price": 1.0}]
    sweep.apply_parts(devs, {"a": {"unit_price": "10", "topology": "t", "package_class": "", "ac_edge": "short"},
                             "b": {"unit_price": "11"}})
    assert devs[0]["topology"] == "t" and devs[0]["ac_edge"] == "short" and "package_class" not in devs[0]
    assert "_price_mismatch" not in devs[0]
    assert "differs" in devs[1]["_price_mismatch"]
    assert devs[2]["_price_mismatch"] == "not in the parts list"


def test_sweep_on_the_fictional_example(tmp_path):
    out = tmp_path / "results"
    run = subprocess.run([sys.executable, "-m", "pydi.tools.switch_select.sweep", str(EXAMPLE / "devices.yaml"),
                          "--config", str(EXAMPLE / "sweep_config.yaml"), "--out", str(out), "--fsw", "20000", "10000"],
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    rows = list(csv.DictReader(open(out / "results.csv", encoding="utf-8")))
    assert len(rows) == 8                                                   # 4 devices x 2 switching frequencies
    by = {(r["id"], r["f_sw_khz"]): r for r in rows}
    long_ac = by[("FAKE-SiC-HB-20m", "20.0")]
    assert long_ac["layout_pass"] == "False" and "layout" in long_ac["screen_fail"]
    assert long_ac["pareto_3d"] == "False"                                  # a failed screen keeps it off the fronts
    assert by[("FAKE-SiC-HB-10m", "20.0")]["layout_pass"] == "True"
    assert by[("FAKE-SiC-6P-15m", "20.0")]["layout_rule"] == ""             # no rule for its package class
    assert all(float(r["loss_cont_w"]) > 0 for r in rows)
    for png in ("pareto_fronts", "loss_breakdown", "die_screen", "peak_capability"):
        assert (out / f"{png}.png").stat().st_size > 10_000
