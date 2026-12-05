"""switch-select on the di-tools contract: JSON inputs in, outputs with "confirm by" notes out.

The model is sweep.py (tools/switch-select/MODEL.md). This module turns the config's inputs into the model's devices
and settings, evaluates every device at the one switching frequency, ranks the Pareto fronts, and returns the outputs
keyed "<device id>.<quantity>", plus a summary, warnings and bench points.
"""
from __future__ import annotations

import copy
import math
from typing import Any, Mapping

from . import sweep

CONFIRM = {
    "loss": "double-pulse test of E_on, E_off and E_rr at the bus voltage and the operating currents, and a loss "
            "measurement on the inverter (electrical or calorimetric) at the operating point",
    "eff": "the loss measurement at the operating point and the measured output power",
    "tj": "a thermal test of the peak event on the real cold plate, with a junction-temperature estimate "
          "(a temperature-sensitive electrical parameter or the module NTC with its Zth)",
    "peak": "a thermal test at the peak current on the real cold plate; I_RM from the datasheet",
    "launch": "a locked-rotor (standstill) thermal test at the peak current and the chosen switching frequency",
    "cost": "a distributor quote at the order quantity",
    "geometry": "the vendor's package drawing and the mechanical layout of the power stage",
    "screen": "follows from the values above and the thresholds in the config; confirm those values",
}

# (row key, output quantity, unit, confirm-by key); {op} expands to every operating point
PER_DEVICE = [
    ("loss_{op}_w", "loss_{op}", "W", "loss"),
    ("cond_{op}_w", "conduction_loss_{op}", "W", "loss"),
    ("sw_{op}_w", "switching_loss_{op}", "W", "loss"),
    ("dead_{op}_w", "dead_time_loss_{op}", "W", "loss"),
    ("eff_{op}_pct", "efficiency_{op}", "%", "eff"),
    ("tj_peak_c", "tj_peak", "degC", "tj"),
    ("i_peak_cap_rms", "peak_capability", "A rms", "peak"),
    ("i_peak_cap_by", "peak_capability_limited_by", "", "peak"),
    ("launch_fsw_max_khz", "launch_fsw_max", "kHz", "launch"),
    ("launch_fsw_note", "launch_fsw_note", "", "launch"),
    ("n_modules", "n_modules", "", "cost"),
    ("bom_cost", "bom_cost", "{cur}", "cost"),
    ("area_mm2", "module_area", "mm2", "geometry"),
    ("arrangement", "arrangement", "", "geometry"),
    ("array_length_mm", "array_length", "mm", "geometry"),
    ("array_width_mm", "array_width", "mm", "geometry"),
    ("bbox_area_mm2", "footprint", "mm2", "geometry"),
    ("screen_pass", "screen_pass", "", "screen"),
    ("screen_fail", "screen_fail", "", "screen"),
    ("static_pass", "static_pass", "", "screen"),
    ("pareto_3d", "pareto", "", "screen"),
]


def _numeric_keys(x: Any) -> Any:
    """JSON object keys are strings; the model's temperature tables ({25: 10, 175: 17}) need numbers."""
    if isinstance(x, dict):
        out = {k: _numeric_keys(v) for k, v in x.items()}
        try:
            return {float(k): v for k, v in out.items()} if out and all(_isnum(k) for k in out) else out
        except ValueError:
            return out
    if isinstance(x, list):
        return [_numeric_keys(v) for v in x]
    return x


def _isnum(k: str) -> bool:
    try:
        float(k)
        return True
    except (TypeError, ValueError):
        return False


def build(inputs: Mapping[str, Any]) -> tuple[list[dict], dict]:
    """The model's devices and settings from the config's inputs."""
    cfg = copy.deepcopy({k: v for k, v in inputs.items() if k not in ("devices", "package_outlines", "layout_rules")})
    cfg.setdefault("screens", {})
    cfg["_outlines"] = {o["package_class"]: o for o in inputs.get("package_outlines", [])}
    cfg["_layout_rules"] = [{"configuration": r["configuration"], "ac_edge": r.get("ac_edge", ""),
                             "arrangement": r["arrangement"], "why": r.get("why", "")} for r in inputs.get("layout_rules", [])]
    devs = []
    for d in inputs["devices"]:
        d = _numeric_keys(copy.deepcopy(dict(d)))
        if d.get("vsd_v") is None:
            d["vsd_v"] = {}                 # the model counts no dead-time loss without V_SD; run() warns
        d.setdefault("label", d["id"])
        devs.append(d)
    ids = [d["id"] for d in devs]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        raise ValueError(f"duplicate device ids: {', '.join(dup)}")
    return devs, cfg


def evaluate(inputs: Mapping[str, Any]) -> list[dict]:
    """One results row per device (the model's columns), with the Pareto flags."""
    devs, cfg = build(inputs)
    fsw = float(cfg["system"]["f_sw_hz"])
    rows = [sweep.evaluate(d, cfg, fsw) for d in devs]
    sweep.add_pareto(rows, cfg)
    return rows


def _out(value: Any, unit: str, confirm: str) -> dict | None:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is None:
        return None
    if hasattr(value, "item"):          # numpy scalar
        value = value.item()
    return {"value": value, "unit": unit, "confirm_by": CONFIRM[confirm]}


def run(inputs: Mapping[str, Any]) -> dict:
    rows = evaluate(inputs)
    cur = inputs.get("cost", {}).get("currency", "")
    ops = list(inputs["operating_points"])
    outputs: dict[str, dict] = {}
    warnings: list[str] = []
    for r in rows:
        for key, name, unit, conf in PER_DEVICE:
            for op in (ops if "{op}" in key else [None]):
                k = key.format(op=op) if op else key
                if k not in r:
                    continue
                o = _out(r[k], unit.format(cur=cur), conf)
                if o is not None:
                    outputs[f"{r['id']}.{name.format(op=op) if op else name}"] = o
        warnings += [f"{r['id']}: {w}" for w in r["warnings"].split("; ") if w]
    for d in inputs["devices"]:
        if d["tech"] == "sic_mosfet" and d.get("vsd_v") is None:
            warnings.append(f"{d['id']}: no V_SD given, dead-time loss not counted (optimistic)")

    passing = [r for r in rows if r["screen_pass"]]
    outputs["summary.n_devices"] = _out(len(rows), "", "screen")
    outputs["summary.n_passing"] = _out(len(passing), "", "screen")
    outputs["summary.pareto"] = _out(", ".join(r["id"] for r in rows if r["pareto_3d"]), "", "screen")
    if passing:
        cheap = min(passing, key=lambda r: r["bom_cost"] if math.isfinite(r["bom_cost"]) else math.inf)
        low = min(passing, key=lambda r: r["loss_cont_w"])
        outputs["summary.cheapest"] = _out(cheap["id"], "", "cost")
        outputs["summary.lowest_loss"] = _out(low["id"], "", "loss")

    # bench points: the switching energies of the Pareto parts at the currents the model leans on most
    sysc, tj = inputs["system"], inputs["loss_eval"]["tj_c"]
    bench = []
    for r in rows:
        if not r["pareto_3d"]:
            continue
        for name, op in inputs["operating_points"].items():
            bench.append({"label": f"{r['id']}: switching energies at the '{name}' peak current",
                          "params": {"device": r["id"], "v_dc": sysc["v_dc"], "i_a": round(op["i_ph_rms"] * sweep.SQ2, 1), "tj_c": tj}})
    return {"outputs": outputs, "warnings": warnings, "bench_points": bench}
