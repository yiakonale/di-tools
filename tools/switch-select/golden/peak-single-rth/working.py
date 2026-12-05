"""Expected results of golden case 3, from MODEL.md's closed-form equations, written independently of the tool.

Uses only the standard library. Both parts are SiC half-bridges built so that the peak event has a closed form:
R_DS(on) is the same at every Tj, V_SD too, E_on and E_off are straight lines through zero (E = k I, the table points
lie on them exactly), there is no E_rr, and the only thermal datum is R_th (no Zth curve, no Foster terms, no case-
to-heatsink layer), so Zth(t) = R_th at every duration. The losses then don't depend on Tj, the fixed point is
reached at once, and the per-position loss is a quadratic in the peak current Ipk:

    rotating:  P = R Ipk^2 / 4 + (f (k_on + k_off) + 2 t_dead f V_SD) Ipk / pi
    locked:    active switch P = d R Ipk^2 + f (k_on + k_off) Ipk; its complement (1 - d) R Ipk^2 + 2 t_dead f V_SD Ipk

Run it to print expected.json; working.md shows the same arithmetic by hand.
"""
import json
import math

F, T_DEAD = 20e3, 200e-9
R = 10e-3                               # ohm, both parts
VSD = 4.0                               # V
K = (0.012 + 0.004) * 1e-3              # J/A: E_on 0.012 mJ/A + E_off 0.004 mJ/A
TVJ, MARGIN, T_REF = 175.0, 5.0, 65.0   # rth_ref "case": offset 0
I_REQ, DUTY = 100.0, 0.5                # transient.i_ph_rms; locked_duty
T_LIM = TVJ - MARGIN                    # the pass limit, 170 C

A = R / 4                                               # W/A^2 (rotating)
B = (F * K + 2 * T_DEAD * F * VSD) / math.pi            # W/A   (rotating)


def p_rot(ipk):
    return A * ipk ** 2 + B * ipk


def bisect_grid(x, lo, hi, steps):
    """The bisection in MODEL.md keeps lo <= x < hi and halves until the bracket is within tolerance; it returns the
    lower end, which is the largest point of lo + (hi - lo) j / 2^steps at or below x."""
    h = (hi - lo) / 2 ** steps
    j = math.floor((x - lo) / h)
    return lo + j * h, (x - lo) / h - j      # the value and how far x sits past it (as a fraction of a step)


out, absent = {}, []
for dev, rth in (("FICTIONAL-SIC-HB-P", 0.75), ("FICTIONAL-SIC-HB-R", 2.0)):
    ipk_req = I_REQ * math.sqrt(2)
    tj = T_REF + rth * p_rot(ipk_req)
    # peak capability: the I_ph,rms at which Tj reaches the limit; P_max = (T_lim - T_ref) / R_th
    p_max = (T_LIM - T_REF) / rth
    ipk_star = (-B + math.sqrt(B ** 2 + 4 * A * p_max)) / (2 * A)
    i_star = ipk_star / math.sqrt(2)
    cap, frac_cap = bisect_grid(i_star, 5.0, 600.0, 12)       # 595 / 2^12 = 0.145 A <= 0.25 A
    # launch frequency: the active switch is the hotter one (f K Ipk > 2 t_dead f V_SD Ipk); solve for f
    p_lock_max = (T_LIM - T_REF) / rth
    f_star = (p_lock_max - DUTY * R * ipk_req ** 2) / (K * ipk_req)
    out[f"{dev}.tj_peak"] = round(tj, 6)
    out[f"{dev}.peak_capability"] = round(cap, 6)
    out[f"{dev}.peak_capability_limited_by"] = "Tj"
    passed = tj <= T_LIM
    out[f"{dev}.screen_pass"] = passed
    out[f"{dev}.screen_fail"] = "" if passed else "Tj"
    out[f"{dev}.static_pass"] = True
    if f_star < 5e3:
        out[f"{dev}.launch_fsw_note"] = "below"
        absent.append(f"{dev}.launch_fsw_max")
    elif f_star >= 30e3:
        out[f"{dev}.launch_fsw_max"], out[f"{dev}.launch_fsw_note"] = 30.0, "at or above"
    else:
        f_grid, frac_f = bisect_grid(f_star, 5e3, 30e3, 10)   # 25000 / 2^10 = 24.4 Hz <= 25 Hz
        out[f"{dev}.launch_fsw_max"] = round(f_grid / 1e3, 6)
        out[f"{dev}.launch_fsw_note"] = ""
    print(f"# {dev}: P_rot(Ipk_req) = {p_rot(ipk_req):.4f} W, Tj = {tj:.4f} C; P_max = {p_max:.4f} W, "
          f"Ipk* = {ipk_star:.4f} A, I* = {i_star:.4f} A rms (grid {cap:.6f}, {frac_cap:.2f} step past it); "
          f"f* = {f_star:.1f} Hz")

print(json.dumps({"tolerance": {"relative": 1e-4},
                  "note": "computed by working.py from MODEL.md's closed-form equations; see working.md",
                  "outputs": out, "absent": absent}, indent=2))
