#!/usr/bin/env python3
"""
Switch-selection sweep.

Computes conduction + switching losses per device at the configured operating points,
scales everything to the full inverter set (half-bridge x3 per inverter, six-pack x1),
runs a peak-load transient junction-temperature check, applies the die and layout screens,
and builds Pareto fronts.

Usage (pip install "pyditools[switch-select]"):
    python -m pydi.tools.switch_select.sweep devices.yaml [more.yaml ...] --config sweep_config.yaml [--out results/]
        [--fsw 10000 8000]

A seed: the model as it was used for one study, not yet on the di-tools contract (JSON config, results folder).

Optional config entries (paths relative to the config file):
    parts: a CSV with one row per device_id; its topology, package_class and ac_edge columns are added to
           each device, and its first unit_price* column is checked against the device file's price.
    layout_screen.rules: a CSV (package_class, configuration, allowed_ac_edge, why). A device whose package
           class and configuration match a rule passes only if its ac_edge is the allowed one.
"""
import argparse
import csv
import math
import os
import sys

import numpy as np
import yaml

SQ2 = math.sqrt(2.0)


# --------------------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------------------
def tinterp(table, tj):
    """Linear interpolation of a {tj_c: value} table, clamped at the ends."""
    if table is None or table == {}:
        return None
    if not isinstance(table, dict):
        return float(table)
    ks = sorted(float(k) for k in table)
    vs = [float(table[k]) if k in table else float(table[int(k)]) for k in ks]
    return float(np.interp(tj, ks, vs))


def _fit(i, e):
    """E(I) from datasheet points: piecewise-linear inside the measured range; above it, linear
    extrapolation fitted to the upper 40 % of the range; below it, linear extrapolation with the slope
    of the lower 40 % (keeps the C_oss-related offset instead of forcing E(0) = 0), floored at 0."""
    i, e = np.asarray(i, float), np.asarray(e, float)
    if len(i) == 0 or not np.any(e):
        return lambda x: np.zeros_like(np.asarray(x, float))
    o = np.argsort(i); i, e = i[o], e[o]
    up = i >= i[0] + 0.6 * (i[-1] - i[0])
    if up.sum() >= 2:
        slope, icpt = np.polyfit(i[up], e[up], 1)
    else:
        slope = (e[-1] - e[0]) / max(i[-1] - i[0], 1e-9); icpt = e[-1] - slope * i[-1]
    slope = max(slope, 0.0)
    lo_m = i <= i[0] + 0.4 * (i[-1] - i[0])
    s_lo = np.polyfit(i[lo_m], e[lo_m], 1)[0] if lo_m.sum() >= 2 else slope
    s_lo = max(s_lo, 0.0)

    def f(x):
        x = np.asarray(x, float)
        y = np.interp(x, i, e)
        hi = x > i[-1]
        y = np.where(hi, e[-1] + slope * (x - i[-1]), y)
        lo = x < i[0]
        y = np.where(lo, e[0] - s_lo * (i[0] - x), y)
        return np.maximum(y, 0.0)
    return f


class SwModel:
    """Switching energy E(I, Tj, Vdc) built from one or more datasheet tables."""

    def __init__(self, dev):
        self.tables = sorted(dev.get("sw_tables", []), key=lambda t: t["tj_c"])
        if not self.tables:
            raise ValueError(f"{dev['id']}: no sw_tables")
        self.kv = {"on": dev.get("kv_on", 1.0), "off": dev.get("kv_off", 1.0), "rr": dev.get("kv_rr", 0.6)}
        self.fits = []
        for t in self.tables:
            self.fits.append({
                "tj": t["tj_c"], "v": t["v_ref"],
                "on": _fit(t["i_a"], t["eon_mj"]),
                "off": _fit(t["i_a"], t["eoff_mj"]),
                "rr": _fit(t["i_a"], t.get("err_mj", [0] * len(t["i_a"]))),
                "imax": max(t["i_a"]), "imin": min(t["i_a"]),
            })

    def energy_j(self, kind, i, tj, vdc):
        """Energy per event [J] for kind in {on, off, rr}. Interpolates between table temperatures."""
        tjs = [f["tj"] for f in self.fits]
        if tj <= tjs[0] or len(tjs) == 1:
            pair = [(self.fits[0], 1.0)]
        elif tj >= tjs[-1]:
            pair = [(self.fits[-1], 1.0)]
        else:
            k = np.searchsorted(tjs, tj)
            a, b = self.fits[k - 1], self.fits[k]
            w = (tj - a["tj"]) / (b["tj"] - a["tj"])
            pair = [(a, 1 - w), (b, w)]
        e = 0.0
        for f, w in pair:
            e = e + w * f[kind](i) * (vdc / f["v"]) ** self.kv[kind]
        return e * 1e-3

    def extrapolating(self, ipk):
        return ipk > 1.05 * max(f["imax"] for f in self.fits)

    def low_extrapolating(self, ipk):
        """True if a meaningful part of the half-sine sits below the lowest datasheet current."""
        return min(f["imin"] for f in self.fits) > 0.3 * ipk


def r_on_total(dev, tj):
    """R_DS(on) [mOhm] at Tj plus package resistance per switch position, if the datasheet
    specifies R_DS(on) as 'devices only' (Wolfspeed)."""
    return tinterp(dev["rds_on_mohm"], tj) + float(dev.get("r_pkg_mohm", 0.0))


def zth(foster, rth, t, curve=None):
    """Zth(t): datasheet curve (log-t interpolation) if given, else Foster model, else Rth (conservative)."""
    if curve:
        tt, zz = np.asarray(curve["t_s"], float), np.asarray(curve["z_kpw"], float)
        if t >= tt.max():
            return float(max(zz[-1], rth or 0))
        return float(np.interp(math.log10(t), np.log10(tt), zz))
    if foster:
        return float(sum(r * (1 - math.exp(-t / tau)) for r, tau in zip(foster["r"], foster["tau"])))
    return float(rth)


def zth_dev(dev, t, diode=False, tau_ch=0.7):
    """Junction -> reference Zth of one device. Datasheet Zth (curve or Foster) is junction-case for baseplate
    modules; the case-to-heatsink layer (rth_ch_kpw) sits under the baseplate, so it only charges as the
    baseplate heats: modelled as one first-order term with tau_ch = R_th,CH(module) x C_baseplate (~0.7 s for
    an EconoPACK 4 copper baseplate). Before 2026-11-28 it was applied instantly, which roughly doubled the
    50 ms launch impedance of baseplate modules."""
    sfx = "_diode" if diode else ""
    rch = dev.get(f"rth_ch{sfx}_kpw", 0.0) or 0.0
    rth = dev[f"rth_jc{sfx}_kpw"] - rch
    z = zth(dev.get(f"zth_foster{sfx}"), rth, t, dev.get(f"zth_curve{sfx}"))
    return z + rch * (1 - math.exp(-t / tau_ch))


# half-wave averages for a sinusoid i = Ipk sin(theta)
_TH = np.linspace(0, math.pi, 721)


def halfwave_avg(fun, ipk):
    """(1/2pi) * integral_0^pi fun(Ipk sin th) d th  -> average over a full fundamental period."""
    return float(np.trapezoid(fun(ipk * np.sin(_TH)), _TH) / (2 * math.pi))


# --------------------------------------------------------------------------------------
# per-switch loss models
# --------------------------------------------------------------------------------------
def mosfet_losses(dev, sw, ipk, vdc, fsw, tj, t_dead):
    """One switch position of a SiC MOSFET leg with synchronous rectification. Returns dict [W]."""
    rds = r_on_total(dev, tj) * 1e-3
    # sync rect: the switch conducts its own half-wave forward and the other half-wave in reverse
    # -> I_rms,switch = Ipk / 2  (= I_ph,rms / sqrt2)
    p_cond = rds * (ipk / 2) ** 2
    # hard switching only in the half-cycle where this switch is the active one
    p_sw_on = fsw * halfwave_avg(lambda i: sw.energy_j("on", i, tj, vdc), ipk)
    p_sw_off = fsw * halfwave_avg(lambda i: sw.energy_j("off", i, tj, vdc), ipk)
    p_rr = fsw * halfwave_avg(lambda i: sw.energy_j("rr", i, tj, vdc), ipk)
    # body diode during the two dead times per period, in the reverse half-wave
    vsd = tinterp(dev.get("vsd_v"), tj) or 0.0
    p_dt = 2 * t_dead * fsw * vsd * ipk / math.pi
    return {"cond": p_cond, "sw": p_sw_on + p_sw_off + p_rr, "dead": p_dt}


def igbt_losses(dev, sw, ipk, vdc, fsw, tj, m, pf):
    """One switch position (IGBT + its antiparallel diode), sine-PWM closed-form conduction. Returns dict [W]."""
    vce0, rce = tinterp(dev["vce0_v"], tj), tinterp(dev["rce_mohm"], tj) * 1e-3
    vf0, rf = tinterp(dev["vf0_v"], tj), tinterp(dev["rf_mohm"], tj) * 1e-3
    mc = m * pf
    pc_t = vce0 * ipk * (1 / (2 * math.pi) + mc / 8) + rce * ipk ** 2 * (1 / 8 + mc / (3 * math.pi))
    pc_d = vf0 * ipk * (1 / (2 * math.pi) - mc / 8) + rf * ipk ** 2 * (1 / 8 - mc / (3 * math.pi))
    ps_t = fsw * halfwave_avg(lambda i: sw.energy_j("on", i, tj, vdc) + sw.energy_j("off", i, tj, vdc), ipk)
    ps_d = fsw * halfwave_avg(lambda i: sw.energy_j("rr", i, tj, vdc), ipk)
    return {"cond": pc_t + pc_d, "sw": ps_t + ps_d, "dead": 0.0,
            "_t": pc_t + ps_t, "_d": pc_d + ps_d}


def switch_losses(dev, sw, ipk, vdc, fsw, tj, m, pf, t_dead):
    if dev["tech"] == "sic_mosfet":
        return mosfet_losses(dev, sw, ipk, vdc, fsw, tj, t_dead)
    if dev["tech"] == "si_igbt":
        return igbt_losses(dev, sw, ipk, vdc, fsw, tj, m, pf)
    raise ValueError(f"{dev['id']}: unknown tech {dev['tech']}")


# --------------------------------------------------------------------------------------
# transient check
# --------------------------------------------------------------------------------------
def transient_check(dev, sw, cfg, fsw):
    tr, sysc = cfg["transient"], cfg["system"]
    ipk = tr["i_ph_rms"] * SQ2
    vdc = sysc["v_dc"]
    tref = tr.get("t_ref_c", {})
    tc = tref.get(dev.get("rth_ref", "case"), tr["t_case_c"])
    tau_ch = tr.get("tau_ch_s", 0.7)
    tjmax = dev["tvj_op_max_c"]
    iterate = tr.get("loss_at_tj", "iterate") == "iterate"

    def cands_for(mode, tj):
        t = tr["duration_s"] if mode == "rotating" else tr.get("locked_duration_s", tr["duration_s"])
        z_t, z_d = zth_dev(dev, t, False, tau_ch), zth_dev(dev, t, True, tau_ch) if dev["tech"] == "si_igbt" else None
        out = []
        if mode == "rotating":
            l = switch_losses(dev, sw, ipk, vdc, fsw, tj, cfg["operating_points"]["peak"]["m"],
                              cfg["operating_points"]["peak"]["pf"], sysc["t_dead_s"])
            if dev["tech"] == "sic_mosfet":
                out.append(("mosfet", l["cond"] + l["sw"] + l["dead"], z_t))
            else:
                out += [("igbt", l["_t"], z_t), ("diode", l["_d"], z_d)]
        else:
            d = tr["locked_duty"]
            esw = sw.energy_j("on", ipk, tj, vdc) + sw.energy_j("off", ipk, tj, vdc)
            err = sw.energy_j("rr", ipk, tj, vdc)
            if dev["tech"] == "sic_mosfet":
                rds = r_on_total(dev, tj) * 1e-3
                vsd = tinterp(dev.get("vsd_v"), tj) or 0.0
                out.append(("active", d * rds * ipk ** 2 + fsw * esw, z_t))
                out.append(("sync-rect", (1 - d) * rds * ipk ** 2 + fsw * err + 2 * sysc["t_dead_s"] * fsw * vsd * ipk, z_t))
            else:
                vce = tinterp(dev["vce0_v"], tj) + tinterp(dev["rce_mohm"], tj) * 1e-3 * ipk
                vf = tinterp(dev["vf0_v"], tj) + tinterp(dev["rf_mohm"], tj) * 1e-3 * ipk
                out.append(("igbt", d * vce * ipk + fsw * esw, z_t))
                out.append(("diode", (1 - d) * vf * ipk + fsw * err, z_d))
        return out

    out = {}
    for mode in tr["modes"]:
        # losses at the junction temperature they produce (fixed point, capped at Tvj,op max);
        # loss_at_tj: "max" evaluates them at Tvj,op max throughout (the old, more conservative setting)
        tj = tjmax
        for _ in range(6 if iterate else 1):
            worst = max(cands_for(mode, tj), key=lambda c: tc + c[1] * c[2])
            tjp = tc + worst[1] * worst[2]
            if not iterate:
                break
            tj = min(max(tjp, tc), tjmax)
        out[mode] = {"tj_c": tjp, "p_w": worst[1], "where": worst[0]}
    worst_mode = max(out, key=lambda k: out[k]["tj_c"])
    tj_peak = out[worst_mode]["tj_c"]
    margin = dev["tvj_op_max_c"] - tj_peak
    i_rm_ok = dev.get("i_rm_a", 0) == 0 or dev["i_rm_a"] >= ipk
    return {
        "tj_peak_c": tj_peak, "tj_margin_c": margin, "tj_worst_mode": worst_mode,
        "tj_worst_where": out[worst_mode]["where"],
        **{f"tj_{k}_c": v["tj_c"] for k, v in out.items()},
        "i_rm_ok": i_rm_ok,
        "transient_pass": bool(margin >= tr["tj_margin_c"] and i_rm_ok),
    }


def peak_capability(dev, sw, cfg, fsw, lo=5.0, hi=600.0, tol=0.25):
    """Largest peak phase current [A rms] the device survives for the configured transient
    (same duration, locked-rotor case, reference temperature). Bisection on the Tj check;
    the I_RM limit is applied separately so the binding constraint can be reported."""
    import copy
    c = copy.deepcopy(cfg)
    c["transient"]["tj_margin_c"] = cfg["transient"]["tj_margin_c"]

    def ok(i):
        c["transient"]["i_ph_rms"] = i
        r = transient_check(dev, sw, c, fsw)
        return r["tj_margin_c"] >= cfg["transient"]["tj_margin_c"]
    if not ok(lo):
        i_tj = 0.0
    else:
        a, b = lo, hi
        if ok(b):
            i_tj = b
        else:
            while b - a > tol:
                m = 0.5 * (a + b)
                a, b = (m, b) if ok(m) else (a, m)
            i_tj = a
    i_rm = dev.get("i_rm_a", 0) / SQ2 if dev.get("i_rm_a") else float("inf")
    return min(i_tj, i_rm), ("I_RM" if i_rm < i_tj else "Tj"), i_tj, i_rm


# --------------------------------------------------------------------------------------
# module fields and the layout screen
# --------------------------------------------------------------------------------------
def load_parts(path):
    """{device_id: row} from the parts CSV."""
    with open(path, newline="", encoding="utf-8") as fh:
        return {r["device_id"]: r for r in csv.DictReader(fh)}


def load_layout_rules(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def apply_parts(devs, parts):
    """Copy topology, package_class and ac_edge from the parts list onto each device; flag price mismatches
    and devices the parts list doesn't know."""
    for d in devs:
        p = parts.get(d["id"])
        if p is None:
            d["_price_mismatch"] = "not in the parts list"
            continue
        for k in ("topology", "package_class", "ac_edge"):
            if p.get(k):
                d[k] = p[k]
        col = next((k for k in p if k.startswith("unit_price")), None)
        try:
            want = float((p.get(col) if col else "") or "nan")
        except ValueError:
            want = float("nan")
        have = d.get("price", float("nan"))
        if math.isfinite(want) and not (abs(have - want) < 0.005):
            d["_price_mismatch"] = f"device file price {have} differs from the parts list {want}"


def layout_check(dev, rules):
    """The first rule matching the device's package class and configuration decides; no rule, no constraint.
    An AC edge that wasn't read fails a matching rule (it can't be shown to pass)."""
    for r in rules:
        if r["package_class"] == dev.get("package_class") and r["configuration"] == dev["package_type"]:
            tag = f"{r['package_class']} {r['configuration']}: AC on the {r['allowed_ac_edge']} edge"
            edge = dev.get("ac_edge") or ""
            if edge == r["allowed_ac_edge"]:
                return {"pass": True, "rule": tag, "why": ""}
            seen = f"AC edge {edge}" if edge else "AC edge not read"
            return {"pass": False, "rule": tag, "why": f"layout: needs {tag.split(': ')[1]} ({seen})"}
    return {"pass": True, "rule": "", "why": ""}


# --------------------------------------------------------------------------------------
# evaluate one design point
# --------------------------------------------------------------------------------------
def evaluate(dev, cfg, fsw):
    sysc = cfg["system"]
    sw = SwModel(dev)
    vdc, tj = sysc["v_dc"], cfg["loss_eval"]["tj_c"]
    n_pos = sysc["n_inverters"] * sysc["phases_per_inverter"] * 2           # switch positions total (12)
    n_legs = sysc["n_inverters"] * sysc["phases_per_inverter"]             # 6 legs
    legs_per_mod = dev.get("legs_per_module", 1 if dev["package_type"] == "half_bridge" else 3)
    n_mod = math.ceil(n_legs / legs_per_mod)

    row = {"id": dev["id"], "label": dev.get("label", dev["id"]), "vendor": dev.get("vendor", ""), "tech": dev["tech"],
           "package_type": dev["package_type"], "package": dev.get("package", ""),
           "f_sw_khz": fsw / 1e3, "n_modules": n_mod, "warnings": []}

    for name, op in cfg["operating_points"].items():
        ipk = op["i_ph_rms"] * SQ2
        if sw.extrapolating(ipk):
            row["warnings"].append(f"E_sw extrapolated above datasheet range at '{name}'")
        if sw.low_extrapolating(ipk):
            row["warnings"].append(f"E_sw extrapolated below datasheet range at '{name}'")
        l = switch_losses(dev, sw, ipk, vdc, fsw, tj, op["m"], op["pf"], sysc["t_dead_s"])
        cond, swl, dead = l["cond"] * n_pos, l["sw"] * n_pos, l["dead"] * n_pos
        tot = cond + swl + dead
        # output power for efficiency (sine-PWM fundamental, both inverters)
        v_ph = op["m"] * vdc / (2 * SQ2)
        p_out = sysc["n_inverters"] * 3 * v_ph * op["i_ph_rms"] * op["pf"]
        row.update({
            f"loss_{name}_w": tot,
            f"cond_{name}_w": cond,
            f"sw_{name}_w": swl,
            f"dead_{name}_w": dead,
            f"eff_{name}_pct": 100 * p_out / (p_out + tot),
            f"p_out_{name}_kw": p_out / 1e3,
        })
    # short aliases used by pareto config
    row["loss_cont_w"] = row.get("loss_continuous_w")

    L, W, H = dev["dims_mm"]
    row["area_mm2"] = L * W * n_mod
    row["volume_cm3"] = L * W * H * n_mod / 1e3
    cc = cfg.get("cost", {})
    price = dev.get("price", dev.get("price_usd", float("nan")))
    row["unit_price"] = price
    row["bom_cost"] = price * n_mod
    add = cc.get("system_adders_per_w_loss", {})
    row["loss_driven_cost"] = sum(add.values()) * row["loss_cont_w"] if add else 0.0
    row["system_cost"] = row["bom_cost"] + cc.get("fixed_per_module", 0.0) * n_mod + row["loss_driven_cost"]
    # die-size proxies (per switch): bigger die -> lower Rds(on)/Vce slope and lower Rth
    row["i_nom_a"] = dev.get("i_nom_a", float("nan"))
    row["i_rm_a"] = dev.get("i_rm_a", float("nan"))
    row["rth_jc_kpw"] = dev.get("rth_jc_kpw", float("nan"))
    if dev["tech"] == "sic_mosfet":
        row["r_on_hot_mohm"] = r_on_total(dev, dev["tvj_op_max_c"])
    else:
        row["r_on_hot_mohm"] = tinterp(dev["rce_mohm"], dev["tvj_op_max_c"])
    row.update(transient_check(dev, sw, cfg, fsw))
    cap, by, cap_tj, cap_rm = peak_capability(dev, sw, cfg, fsw)
    row["i_peak_cap_rms"] = cap
    row["i_peak_cap_by"] = by
    row["i_peak_cap_tj_rms"] = cap_tj
    row["i_peak_cap_irm_rms"] = cap_rm
    ds = cfg.get("die_screen", {})
    reasons = []
    if ds.get("require_i_rm", True) and not row["i_rm_ok"]:
        reasons.append("I_RM")
    if ds.get("require_transient", True) and not row["transient_pass"]:
        reasons.append("Tj")
    if ds.get("min_i_nom_a", 0) and not (row["i_nom_a"] >= ds["min_i_nom_a"]):
        reasons.append("I_nom")
    row["v_rating"] = dev.get("v_rating", 1200)
    if ds.get("min_v_rating", 0) and row["v_rating"] < ds["min_v_rating"]:
        reasons.append("V")
    # module fields and the layout screen
    for k in ("topology", "package_class", "ac_edge"):
        row[k] = dev.get(k, "")
    lay = layout_check(dev, cfg.get("_layout_rules", []))
    row["layout_rule"] = lay["rule"]
    row["layout_pass"] = lay["pass"]
    if not lay["pass"]:
        reasons.append("layout")
        row["warnings"].append(lay["why"])
    if dev.get("_price_mismatch"):
        row["warnings"].append(dev["_price_mismatch"])
    row["screen_fail"] = ",".join(reasons)
    row["screen_pass"] = not reasons
    # the screens that don't depend on the peak current: with i_peak_cap_rms they give the pass/fail at any peak
    # requirement (screen_pass == static_pass and i_peak_cap_rms >= transient.i_ph_rms)
    row["static_pass"] = not [x for x in reasons if x not in ("I_RM", "Tj")]
    if not math.isfinite(row["bom_cost"]) or row["bom_cost"] == 0:
        row["warnings"].append("no price, excluded from cost fronts")
    if not dev.get("zth_foster") and not dev.get("zth_curve"):
        row["warnings"].append("no Zth data, transient uses Rth (conservative)")
    row["rth_ref"] = dev.get("rth_ref", "case")
    row["tvj_op_max_c"] = dev["tvj_op_max_c"]
    row["vgs_on_v"] = dev.get("vgs_on_v")
    if not row["i_rm_ok"]:
        row["warnings"].append(f"I_RM {dev['i_rm_a']} A < peak {cfg['transient']['i_ph_rms'] * SQ2:.1f} A")
    row["warnings"] = "; ".join(row["warnings"])
    return row


# --------------------------------------------------------------------------------------
# pareto
# --------------------------------------------------------------------------------------
def pareto_mask(X):
    """Non-dominated mask for minimization. X: (n, k)."""
    X = np.asarray(X, float)
    n = len(X)
    keep = np.ones(n, bool)
    for i in range(n):
        if not np.all(np.isfinite(X[i])):
            keep[i] = False
            continue
        dom = np.all(X <= X[i], axis=1) & np.any(X < X[i], axis=1)
        if dom.any():
            keep[i] = False
    return keep


def add_pareto(rows, cfg):
    objs = cfg["pareto"]["objectives"]
    pool = [r for r in rows if r["screen_pass"] or not cfg["pareto"].get("require_transient_pass", True)]
    for r in rows:
        r["pareto_3d"] = False
    if pool:
        mask = pareto_mask([[r[o] for o in objs] for r in pool])
        for r, k in zip(pool, mask):
            r["pareto_3d"] = bool(k)
    for a in range(len(objs)):
        for b in range(a + 1, len(objs)):
            key = f"pareto_{objs[a]}__{objs[b]}"
            for r in rows:
                r[key] = False
            if pool:
                mask = pareto_mask([[r[objs[a]], r[objs[b]]] for r in pool])
                for r, k in zip(pool, mask):
                    r[key] = bool(k)


# --------------------------------------------------------------------------------------
# plotting
# --------------------------------------------------------------------------------------
LABELS = {
    "loss_cont_w": "Total loss, continuous point [W]",
    "area_mm2": "Module footprint, dual inverter [mm²]",
    "bom_cost": "Module BOM cost, dual inverter [{cur}]",
    "system_cost": "System cost, dual inverter [{cur}]",
    "volume_cm3": "Module volume, dual inverter [cm³]",
}
TECH_COLOR = {"sic_mosfet": "#2a78d6", "si_igbt": "#eb6834"}   # categorical slots 1, 2
TECH_NAME = {"sic_mosfet": "SiC MOSFET", "si_igbt": "Si IGBT"}
# vendor colours: fixed categorical order (validated palette slots 1-6), never cycled
VENDOR_ORDER = ["Infineon", "Wolfspeed", "Navitas", "onsemi", "ROHM", "ST", "Semikron"]
SLOTS = ["#2a78d6", "#eb6834", "#1baf7a", "#e87ba4", "#6250d6", "#008300", "#eda100"]  # validated for the 5 vendors in use


def color_of(r):
    v = r.get("vendor", "")
    return SLOTS[VENDOR_ORDER.index(v)] if v in VENDOR_ORDER else INK2


def vendor_handles(rows):
    from matplotlib.lines import Line2D
    present = [v for v in VENDOR_ORDER if any(r.get("vendor") == v for r in rows)]
    return [Line2D([], [], marker="o", ls="", color=SLOTS[VENDOR_ORDER.index(v)], label=v, ms=8) for v in present]


def frontier(rows, xk, yk, x_low=True, y_high=True):
    """Rows not dominated in (x, y) with the given directions, sorted by x."""
    sx = 1 if x_low else -1
    sy = -1 if y_high else 1
    pts = [(sx * r[xk], sy * r[yk]) for r in rows]
    keep = []
    for i, (a, b) in enumerate(pts):
        if not any((c <= a and d <= b) and (c < a or d < b) for j, (c, d) in enumerate(pts) if j != i):
            keep.append(rows[i])
    return sorted(keep, key=lambda r: r[xk])
PKG_MARKER = {"half_bridge": "o", "sixpack": "s"}
PKG_NAME = {"half_bridge": "half-bridge ×6", "sixpack": "six-pack ×2"}
MARKERS = {("sic_mosfet", "half_bridge"): ("o", "SiC half-bridge ×6"), ("sic_mosfet", "sixpack"): ("s", "SiC six-pack ×2"),
           ("si_igbt", "half_bridge"): ("D", "IGBT half-bridge ×6"), ("si_igbt", "sixpack"): ("^", "IGBT six-pack ×2")}


def marker_of(r):
    return MARKERS[(r["tech"], r["package_type"])][0]


def marker_handles(rows):
    from matplotlib.lines import Line2D
    keys = [k for k in MARKERS if any((r["tech"], r["package_type"]) == k for r in rows)]
    return [Line2D([], [], marker=MARKERS[k][0], ls="", color=INK2, label=MARKERS[k][1], ms=8) for k in keys]
INK, INK2, MUTED, SURF = "#0b0b0b", "#52514e", "#b5b4ae", "#fcfcfb"


def _style(ax):
    ax.set_facecolor(SURF)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(MUTED)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.grid(True, color="#e6e5e0", lw=0.8)
    ax.set_axisbelow(True)


def place_labels(ax, pts, texts, colors, fontsize=8):
    """Greedy non-overlapping label placement around points (display-space collision test)."""
    # merge labels of (near-)coincident points, within 0.5 % of the axis span in display space
    fig = ax.figure
    fig.canvas.draw()
    disp = [ax.transData.transform(p_) for p_ in pts]
    bb = ax.get_window_extent()
    tolx, toly = 0.005 * bb.width, 0.005 * bb.height
    groups = {}
    for k, (p_, t_, c_) in enumerate(zip(pts, texts, colors)):
        for key, g in groups.items():
            if abs(disp[k][0] - g[3][0]) <= tolx and abs(disp[k][1] - g[3][1]) <= toly:
                g[1].append(t_)
                break
        else:
            groups[k] = [p_, [t_], c_, disp[k]]
    pts = [g[0] for g in groups.values()]
    texts = [" / ".join(g[1]) for g in groups.values()]
    colors = [g[2] for g in groups.values()]
    fig = ax.figure
    fig.canvas.draw()
    rend = fig.canvas.get_renderer()
    placed = []
    pt_disp = [ax.transData.transform(p) for p in pts]
    cands = [(6, 4, "left", "bottom"), (6, -4, "left", "top"), (-6, 4, "right", "bottom"),
             (-6, -4, "right", "top"), (0, 9, "center", "bottom"), (0, -9, "center", "top"),
             (10, 14, "left", "bottom"), (10, -14, "left", "top"), (-10, 14, "right", "bottom"),
             (-10, -14, "right", "top"), (14, 24, "left", "bottom"), (14, -24, "left", "top")]
    order = sorted(range(len(pts)), key=lambda k: pt_disp[k][1])
    for k in order:
        best = None
        for dx, dy, ha, va in cands:
            t = ax.annotate(texts[k], pts[k], xytext=(dx, dy), textcoords="offset points", ha=ha, va=va,
                            fontsize=fontsize, color=colors[k],
                            arrowprops=dict(arrowstyle="-", lw=0.5, color=MUTED, shrinkA=1, shrinkB=4))
            bb = t.get_window_extent(rend).expanded(1.04, 1.1)
            hits = sum(bb.overlaps(b) for b in placed)
            hits += sum(bb.contains(*pd) for j, pd in enumerate(pt_disp) if j != k)
            inside = ax.get_window_extent(rend).contains(bb.x0, bb.y0) and ax.get_window_extent(rend).contains(bb.x1, bb.y1)
            score = hits * 10 + (0 if inside else 25)
            if best is None or score < best[0]:
                if best is not None:
                    best[1].remove()
                best = (score, t, bb)
                if score == 0:
                    break
            else:
                t.remove()
        placed.append(best[2])


def plot_all(rows, cfg, outdir):
    cur = cfg.get("cost", {}).get("currency", "USD")
    for k in ("bom_cost", "system_cost"):
        LABELS[k] = LABELS[k].replace("{cur}", cur)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    objs = cfg["pareto"]["objectives"]
    pairs = [(objs[a], objs[b]) for a in range(len(objs)) for b in range(a + 1, len(objs))]
    multi_f = len({r["f_sw_khz"] for r in rows}) > 1
    lab = (lambda r: f"{r['label']} @{r['f_sw_khz']:g}k") if multi_f else (lambda r: r["label"])

    fig, axes = plt.subplots(1, len(pairs), figsize=(6.2 * len(pairs), 5.2), facecolor=SURF)
    axes = np.atleast_1d(axes)
    for ax, (x, y) in zip(axes, pairs):
        _style(ax)
        key = f"pareto_{x}__{y}"
        for r in rows:
            ok = r["screen_pass"]
            ax.scatter(r[x], r[y], s=70, marker=marker_of(r),
                       c=color_of(r) if ok else "none",
                       edgecolors=SURF if ok else MUTED, linewidths=2 if ok else 1.2, zorder=3)
        front = sorted([r for r in rows if r[key]], key=lambda r: r[x])
        if front:
            xs, ys = [front[0][x]], [front[0][y]]
            for r in front[1:]:
                xs += [r[x], r[x]]
                ys += [ys[-1], r[y]]
            ax.plot(xs, ys, color=INK2, lw=1.5, ls="--", zorder=2)
            ax.scatter([r[x] for r in front], [r[y] for r in front], s=210, facecolors="none",
                       edgecolors=INK2, linewidths=1.2, zorder=2)
        # log axes: objectives span >10x (IGBTs at 20 kHz); fronts are invariant to monotone scaling
        from matplotlib.ticker import FuncFormatter, LogLocator
        ax.set_xscale("log"); ax.set_yscale("log")
        for a in (ax.xaxis, ax.yaxis):
            a.set_major_locator(LogLocator(subs=(1, 2, 5)))
            a.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
            a.set_minor_formatter(FuncFormatter(lambda v, _: ""))
        ax.margins(x=0.08, y=0.12)
        shown = [r for r in rows if r[key]]   # label the front; everything else is in results.csv
        place_labels(ax, [(r[x], r[y]) for r in shown], [lab(r) for r in shown], [INK for r in shown])
        ax.set_xlabel(LABELS.get(x, x), color=INK2, fontsize=10)
        ax.set_ylabel(LABELS.get(y, y), color=INK2, fontsize=10)
        ax.set_title(f"{LABELS.get(y, y).split(',')[0]} vs {LABELS.get(x, x).split(',')[0].lower()}",
                     color=INK, fontsize=11, loc="left")
    handles = vendor_handles(rows)
    handles += marker_handles(rows)
    handles += [Line2D([], [], marker="o", ls="", mfc="none", mec=MUTED, label="fails a screen", ms=8),
                Line2D([], [], color=INK2, ls="--", marker="o", mfc="none", ms=11, label="Pareto front")]
    fig.legend(handles=handles, loc="upper center", ncol=len(handles), frameon=False, fontsize=9,
               labelcolor=INK2, bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    p1 = os.path.join(outdir, "pareto_fronts.png")
    fig.savefig(p1, dpi=160, facecolor=SURF)
    plt.close(fig)

    # loss breakdown, sorted
    rs = sorted(rows, key=lambda r: r["loss_cont_w"])
    fig, ax = plt.subplots(figsize=(9, 0.42 * len(rs) + 1.6), facecolor=SURF)
    _style(ax)
    ax.grid(True, axis="x", color="#e6e5e0")
    ax.grid(False, axis="y")
    yy = np.arange(len(rs))
    c = np.array([r["cond_continuous_w"] for r in rs])
    s = np.array([r["sw_continuous_w"] + r["dead_continuous_w"] for r in rs])
    ax.barh(yy, c, height=0.6, color="#2a78d6", edgecolor=SURF, linewidth=2, label="conduction")
    ax.barh(yy, s, left=c, height=0.6, color="#eb6834", edgecolor=SURF, linewidth=2, label="switching (+dead time)")
    for i, r in enumerate(rs):
        tag = "" if r["screen_pass"] else f"  (fails: {r['screen_fail']})"
        ax.text(c[i] + s[i], i, f"  {c[i] + s[i]:.0f} W{tag}", va="center", fontsize=8, color=INK2)
    ax.set_yticks(yy, [lab(r) for r in rs], fontsize=8, color=INK)
    ax.invert_yaxis()
    ax.set_xlabel("Total loss at continuous point, dual inverter [W]", color=INK2)
    ax.set_title("Loss breakdown", color=INK, loc="left", fontsize=11, pad=10)
    ax.legend(frameon=False, fontsize=9, labelcolor=INK2, loc="upper right", ncol=1)
    ax.set_xlim(0, (c + s).max() * 1.25)
    fig.tight_layout()
    p2 = os.path.join(outdir, "loss_breakdown.png")
    fig.savefig(p2, dpi=160, facecolor=SURF)
    plt.close(fig)

    # die-size screen: rated current (die-size proxy) vs BOM cost and vs peak-load Tj margin
    fig, axs = plt.subplots(1, 2, figsize=(13.5, 5.4), facecolor=SURF)
    ipk = cfg["transient"]["i_ph_rms"] * SQ2
    floor = -150.0
    ax = axs[0]; _style(ax)
    for r in rows:
        ok = r["screen_pass"]
        ax.scatter(r["i_nom_a"], r["bom_cost"], s=70, marker=marker_of(r),
                   c=color_of(r) if ok else "none", edgecolors=SURF if ok else MUTED,
                   linewidths=2 if ok else 1.2, zorder=3)
    ax.set_xscale("log"); ax.set_yscale("log")
    from matplotlib.ticker import FuncFormatter, LogLocator
    plain = FuncFormatter(lambda v, _: f"{v:g}")
    for a in (ax.xaxis, ax.yaxis):
        a.set_major_locator(LogLocator(subs=(1, 2, 5)))
        a.set_major_formatter(plain); a.set_minor_formatter(FuncFormatter(lambda v, _: ""))
    ax.set_xlabel("Rated current per switch, I_nom [A]  (die-size proxy)", color=INK2)
    ax.set_ylabel(LABELS["bom_cost"], color=INK2)
    ax.set_title("What a big-enough die costs", color=INK, loc="left", fontsize=11)
    fr = frontier(rows, "bom_cost", "i_nom_a")
    place_labels(ax, [(r["i_nom_a"], r["bom_cost"]) for r in fr], [lab(r) for r in fr],
                 [INK if r["screen_pass"] else INK2 for r in fr])

    ax = axs[1]; _style(ax)
    for r in rows:
        ok = r["screen_pass"]
        m = r["tj_margin_c"]
        y = max(m, floor)
        ax.scatter(r["i_nom_a"], y, s=70 if m >= floor else 90,
                   marker=marker_of(r) if m >= floor else "v",
                   c=color_of(r) if ok else "none", edgecolors=SURF if ok else MUTED,
                   linewidths=2 if ok else 1.2, zorder=3)
    ax.axhline(cfg["transient"]["tj_margin_c"], color=INK2, lw=1.2, ls=":")
    ax.axhline(floor, color=MUTED, lw=0.8)
    ax.set_xscale("log")
    ax.xaxis.set_major_locator(LogLocator(subs=(1, 2, 5)))
    ax.xaxis.set_major_formatter(plain); ax.xaxis.set_minor_formatter(FuncFormatter(lambda v, _: ""))
    ax.set_ylim(floor - 25, max(r["tj_margin_c"] for r in rows) + 40)
    ax.text(ax.get_xlim()[1], cfg["transient"]["tj_margin_c"], "Tvj,op max ", ha="right", va="bottom",
            fontsize=8, color=INK2)
    ax.text(ax.get_xlim()[1], floor, "▼ = off scale, value in label ", ha="right", va="top", fontsize=7.5, color=INK2)
    ax.set_xlabel("Rated current per switch, I_nom [A]  (die-size proxy)", color=INK2)
    ax.set_ylabel("Tj margin at peak load [K]", color=INK2)
    ax.set_title(f"Peak-load Tj margin ({cfg['transient']['i_ph_rms']:g} A rms, {cfg['transient']['duration_s']:g} s; launch)",
                 color=INK, loc="left", fontsize=11)
    fr = frontier(rows, "bom_cost", "i_nom_a")
    tl = [lab(r) + ("" if r["tj_margin_c"] >= floor else f" ({r['tj_margin_c']:.0f} K)") for r in fr]
    place_labels(ax, [(r["i_nom_a"], max(r["tj_margin_c"], floor)) for r in fr], tl,
                 [INK if r["screen_pass"] else INK2 for r in fr])
    fig.legend(handles=handles[:-1], loc="upper center", ncol=min(len(handles) - 1, 6), frameon=False, fontsize=9,
               labelcolor=INK2, bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.88 if len(handles) > 7 else 0.92))
    p3 = os.path.join(outdir, "die_screen.png")
    fig.savefig(p3, dpi=160, facecolor=SURF)
    plt.close(fig)
    # peak-current capability: what each module can survive, vs cost and loss
    fig, axs = plt.subplots(1, 2, figsize=(13.5, 5.4), facecolor=SURF)
    req = cfg["transient"]["i_ph_rms"]
    cont = cfg["operating_points"]["continuous"]["i_ph_rms"]
    for ax, (xk, xl) in zip(axs, [("bom_cost", LABELS["bom_cost"]), ("loss_cont_w", LABELS["loss_cont_w"])]):
        _style(ax)
        for r in rows:
            ok = r["i_peak_cap_rms"] >= req
            mk = marker_of(r)
            ax.scatter(r[xk], r["i_peak_cap_rms"], s=70, marker=mk,
                       c=color_of(r) if ok else "none",
                       edgecolors=SURF if ok else MUTED, linewidths=2 if ok else 1.2, zorder=3)
        ax.axhline(req, color=INK2, lw=1.2, ls=":")
        ax.axhline(cont, color=MUTED, lw=1.0, ls="--")
        from matplotlib.ticker import FuncFormatter, LogLocator
        ax.set_yscale("log")
        ax.yaxis.set_major_locator(LogLocator(subs=(1, 2, 5)))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
        ax.yaxis.set_minor_formatter(FuncFormatter(lambda v, _: ""))
        ax.text(ax.get_xlim()[1], req, f"current peak req. {req:g} A ", ha="right", va="bottom", fontsize=8, color=INK2)
        ax.text(ax.get_xlim()[1], cont, f"continuous {cont:g} A ", ha="right", va="bottom", fontsize=8, color=INK2)
        if xk in ("bom_cost", "loss_cont_w"):
            ax.set_xscale("log")
            from matplotlib.ticker import FuncFormatter, LogLocator
            ax.xaxis.set_major_locator(LogLocator(subs=(1, 2, 5)))
            ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
            ax.xaxis.set_minor_formatter(FuncFormatter(lambda v, _: ""))
        ax.set_xlabel(xl, color=INK2)
        ax.set_ylabel("Max peak phase current survived [A rms]", color=INK2)
        fr = frontier(rows, xk, "i_peak_cap_rms")
        xs, ys = [fr[0][xk]], [fr[0]["i_peak_cap_rms"]]
        for r in fr[1:]:
            xs += [r[xk], r[xk]]
            ys += [ys[-1], r["i_peak_cap_rms"]]
        ax.plot(xs, ys, color=INK2, lw=1.2, ls="--", zorder=2)
        place_labels(ax, [(r[xk], r["i_peak_cap_rms"]) for r in fr], [lab(r) for r in fr],
                     [INK if r["i_peak_cap_rms"] >= req else INK2 for r in fr])
    tr = cfg["transient"]
    axs[0].set_title(f"Peak capability vs cost  ({tr['duration_s']:g} s, launch {tr.get('locked_duration_s', 0) * 1e3:g} ms)",
                     color=INK, loc="left", fontsize=11)
    axs[1].set_title("Peak capability vs continuous-point loss  (frontier: most amps per watt)", color=INK, loc="left", fontsize=11)
    h2 = vendor_handles(rows)
    h2 += marker_handles(rows)
    h2 += [Line2D([], [], marker="o", ls="", mfc="none", mec=MUTED, label="below current peak requirement", ms=8),
           Line2D([], [], color=INK2, ls="--", label="best capability for the money (labelled)")]
    fig.legend(handles=h2, loc="upper center", ncol=min(len(h2), 6), frameon=False, fontsize=9, labelcolor=INK2,
               bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.88 if len(h2) > 6 else 0.92))
    p4 = os.path.join(outdir, "peak_capability.png")
    fig.savefig(p4, dpi=160, facecolor=SURF)
    plt.close(fig)
    return [p1, p2, p3, p4]


# --------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("devices", nargs="+")
    ap.add_argument("--config", required=True, help="sweep config (YAML)")
    ap.add_argument("--out", default="results")
    ap.add_argument("--fsw", type=float, nargs="+", help="switching frequencies [Hz], overriding system.f_sw_hz")
    a = ap.parse_args()

    cfg = yaml.safe_load(open(a.config, encoding="utf-8"))
    devs = []
    for f in a.devices:
        devs += yaml.safe_load(open(f, encoding="utf-8"))["devices"]
    here = os.path.dirname(os.path.abspath(a.config))
    if cfg.get("parts"):
        apply_parts(devs, load_parts(os.path.join(here, cfg["parts"])))
    rules_file = (cfg.get("layout_screen") or {}).get("rules")
    cfg["_layout_rules"] = load_layout_rules(os.path.join(here, rules_file)) if rules_file else []
    fsws = a.fsw or cfg["system"]["f_sw_hz"]
    fsws = fsws if isinstance(fsws, list) else [fsws]

    rows = []
    for d in devs:
        for f in fsws:
            try:
                rows.append(evaluate(d, cfg, float(f)))
            except Exception as e:  # keep going, report
                print(f"[skip] {d.get('id')}: {e}", file=sys.stderr)
    if not rows:
        sys.exit("no devices evaluated")
    add_pareto(rows, cfg)

    os.makedirs(a.out, exist_ok=True)
    import csv
    cols = list(rows[0].keys())
    with open(os.path.join(a.out, "results.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()})
    pngs = plot_all(rows, cfg, a.out)

    hdr = f"{'id':<26}{'fsw':>5}{'mods':>5}{'cond W':>8}{'sw W':>8}{'tot W':>8}{'eta %':>7}{'area':>8}{'BOM':>8}{'Tj pk':>7}{'Ipk cap':>9}{'pass':>6}{'front':>6}"
    print(hdr)
    print("-" * len(hdr))
    for r in sorted(rows, key=lambda r: r["loss_cont_w"]):
        print(f"{r['id']:<26}{r['f_sw_khz']:>5.0f}{r['n_modules']:>5}{r['cond_continuous_w']:>8.0f}"
              f"{r['sw_continuous_w'] + r['dead_continuous_w']:>8.0f}{r['loss_cont_w']:>8.0f}"
              f"{r['eff_continuous_pct']:>7.2f}{r['area_mm2']:>8.0f}{r['bom_cost']:>8.0f}"
              f"{r['tj_peak_c']:>7.0f}{r['i_peak_cap_rms']:>6.0f}{r['i_peak_cap_by'][:2]:>3}{'Y' if r['screen_pass'] else 'N':>6}{'*' if r['pareto_3d'] else '':>6}")
        if r["warnings"]:
            print(f"    ! {r['warnings']}")
    print(f"\nwrote {a.out}/results.csv, " + ", ".join(pngs))


if __name__ == "__main__":
    main()
