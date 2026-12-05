"""Expected results of golden case 4, from MODEL.md's closed-form equations, written independently of the tool.

Uses only the standard library. The parts are case 3's closed-form SiC half-bridge (constant R_DS(on) and V_SD,
E = k I through zero, no E_rr, no Zth curve or Foster terms), with three changes:

- R_th is junction to fluid (rth_ref "fluid"): the reference temperature is t_case_c + t_ref_offset_c.fluid = 60 C.
- 0.1 K/W of the 0.4 K/W is the case-to-heatsink layer under the baseplate (rth_ch_kpw), which charges with time
  constant tau_ch_s: Zth(t) = (R_th - R_ch) + R_ch (1 - exp(-t / tau_ch)).
- I_RM is given: 250 A (Q) and 120 A (S), which caps the peak capability at I_RM / sqrt(2).

Run it to print expected.json; working.md shows the same arithmetic by hand.
"""
import json
import math

F, T_DEAD = 20e3, 200e-9
R, VSD, K = 10e-3, 4.0, (0.012 + 0.004) * 1e-3
RTH, RCH, TAU = 0.4, 0.1, 0.7
TVJ, MARGIN = 175.0, 5.0
T_REF = 65.0 - 5.0                                  # t_case_c + the fluid offset
T_LIM = TVJ - MARGIN
I_REQ, DUTY, T_ROT, T_LOCK = 100.0, 0.5, 1.0, 0.05

A = R / 4
B = (F * K + 2 * T_DEAD * F * VSD) / math.pi


def zth(t):
    return (RTH - RCH) + RCH * (1 - math.exp(-t / TAU))


def bisect_grid(x, lo, hi, steps):
    h = (hi - lo) / 2 ** steps
    j = math.floor((x - lo) / h)
    return lo + j * h


z_rot, z_lock = zth(T_ROT), zth(T_LOCK)
ipk_req = I_REQ * math.sqrt(2)
p_rot = A * ipk_req ** 2 + B * ipk_req
tj = T_REF + z_rot * p_rot
p_max = (T_LIM - T_REF) / z_rot
i_star = (-B + math.sqrt(B ** 2 + 4 * A * p_max)) / (2 * A) / math.sqrt(2)
i_tj = bisect_grid(i_star, 5.0, 600.0, 12)
f_star = ((T_LIM - T_REF) / z_lock - DUTY * R * ipk_req ** 2) / (K * ipk_req)
print(f"# Zth(1 s) = {z_rot:.6f} K/W, Zth(50 ms) = {z_lock:.6f} K/W; P_rot = {p_rot:.4f} W, Tj = {tj:.4f} C; "
      f"Tj-limited I* = {i_star:.4f} A rms (grid {i_tj:.4f}); launch f* = {f_star:.0f} Hz")

out = {}
for dev, i_rm in (("FICTIONAL-SIC-HB-Q", 250.0), ("FICTIONAL-SIC-HB-S", 120.0)):
    cap_rm = i_rm / math.sqrt(2)
    rm_ok = i_rm >= ipk_req
    fails = ([] if rm_ok else ["I_RM"]) + ([] if tj <= T_LIM else ["Tj"])
    out.update({
        f"{dev}.tj_peak": round(tj, 6),
        f"{dev}.peak_capability": round(min(i_tj, cap_rm), 6),
        f"{dev}.peak_capability_limited_by": "I_RM" if cap_rm < i_tj else "Tj",
        f"{dev}.launch_fsw_max": 30.0 if f_star >= 30e3 else None,
        f"{dev}.launch_fsw_note": "at or above" if f_star >= 30e3 else None,
        f"{dev}.screen_pass": not fails,
        f"{dev}.screen_fail": ",".join(fails),
        f"{dev}.static_pass": True,
    })
assert None not in out.values()     # the launch frequency is at or above 30 kHz here
print(json.dumps({"tolerance": {"relative": 1e-4},
                  "note": "computed by working.py from MODEL.md's closed-form equations; see working.md",
                  "outputs": out}, indent=2))
