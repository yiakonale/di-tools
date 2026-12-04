"""Contract tests: the envelope, the results folder and the CLI, with a stand-in tool."""
import json

import pytest

from pydi import cli, registry, run
from pydi.contract import ContractError, Tool

SCHEMA = {
    "type": "object",
    "required": ["v_dc", "i_peak"],
    "properties": {"v_dc": {"type": "number", "exclusiveMinimum": 0}, "i_peak": {"type": "number", "exclusiveMinimum": 0}},
    "additionalProperties": False,
}


def _stand_in(inputs):
    p = inputs["v_dc"] * inputs["i_peak"]
    return {
        "outputs": {"power": {"value": p, "min": 0.9 * p, "max": 1.1 * p, "unit": "W", "confirm_by": "measure it"}},
        "warnings": [],
        "bench_points": [{"label": "rated", "params": dict(inputs)}],
    }


registry.register(Tool("contract-test", 1, SCHEMA, _stand_in))
GOOD = {"tool": "contract-test", "schema_version": 1, "name": "fictional", "inputs": {"v_dc": 600, "i_peak": 10}}


def test_results_folder(tmp_path):
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps(GOOD))
    res = run("contract-test", cfg, tmp_path / "out")
    assert res["outputs"]["power"]["value"] == 6000
    on_disk = json.loads((tmp_path / "out" / "results.json").read_text())
    prov = json.loads((tmp_path / "out" / "provenance.json").read_text())
    assert on_disk == res
    assert prov["language"] == "python" and len(prov["config_sha256"]) == 64


@pytest.mark.parametrize("change, message", [
    ({"tool": "other"}, "not 'contract-test'"),
    ({"schema_version": 2}, "reads 1"),
    ({"inputs": {"v_dc": 600}}, "'i_peak' is a required property"),      # a missing input is an error
    ({"extra": 1}, "Additional properties"),
])
def test_bad_configs_are_refused(tmp_path, change, message):
    with pytest.raises(ContractError, match=message):
        run("contract-test", {**GOOD, **change}, tmp_path)


def test_every_output_needs_confirm_by(tmp_path):
    registry.register(Tool("no-confirm", 1, SCHEMA, lambda i: {"outputs": {"x": {"value": 1, "unit": "A"}}}))
    with pytest.raises(ContractError, match="confirm_by"):
        run("no-confirm", {**GOOD, "tool": "no-confirm"}, tmp_path)


def test_cli(tmp_path, capsys):
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps(GOOD))
    assert cli.main(["run", "contract-test", str(cfg), "-o", str(tmp_path / "r")]) == 0
    assert cli.main(["run", "nope", str(cfg)]) == 2
    assert cli.main(["list"]) == 0
    assert "contract-test" in capsys.readouterr().out
