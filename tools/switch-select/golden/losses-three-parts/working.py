"""Expected results of the golden case, from MODEL.md's closed-form equations, written independently of the tool.

Uses only the standard library. Every switching-energy curve in config.json is a straight line E(I) = a + b I
(the table points lie on it exactly), so the half-wave average has the closed form
    (1/2pi) * integral_0^pi (a + b Ipk sin th) dth = a/2 + b Ipk/pi.
Run it to print expected.json; working.md shows the same arithmetic by hand.
"""
import json
import math

V_DC, F, TJ, T_DEAD = 600.0, 20e3, 125.0, 200e-9
I_RMS, M, PF = 50.0, 0.9, 0.9
IPK = I_RMS * math.sqrt(2)
N_POS = 2 * 3 * 2                                   # 2 inverters x 3 legs x 2 switch positions
P_OUT = 2 * 3 * (M * V_DC / (2 * math.sqrt(2))) * I_RMS * PF


def lin(t, ta, va, tb, vb):
    return va + (vb - va) * (t - ta) / (tb - ta)


def hw(a_mj, b_mj_per_a):
    """half-wave average energy per period [J] of E(I) = a + b I [mJ]"""
    return (a_mj / 2 + b_mj_per_a * IPK / math.pi) * 1e-3


def sic(r_on_mohm, vsd, sw_avg_j):
    cond = r_on_mohm * 1e-3 * (IPK / 2) ** 2
    sw = F * sw_avg_j
    dead = 2 * T_DEAD * F * vsd * IPK / math.pi
    return cond, sw, dead


out = {}


def put(dev, n_mod, price, cond, sw, dead):
    tot = (cond + sw + dead) * N_POS
    out.update({f"{dev}.conduction_loss_continuous": cond * N_POS, f"{dev}.switching_loss_continuous": sw * N_POS,
                f"{dev}.dead_time_loss_continuous": dead * N_POS, f"{dev}.loss_continuous": tot,
                f"{dev}.efficiency_continuous": 100 * P_OUT / (P_OUT + tot),
                f"{dev}.n_modules": n_mod, f"{dev}.bom_cost": price * n_mod})


# A: SiC half-bridge. R_DS(on) 10 mOhm at 25 C, 16 at 175 C; V_SD 4.0 / 3.7 V; one energy table at 125 C, 600 V:
# Eon = 0.20 + 0.012 I, Eoff = 0.05 + 0.003 I, no Err.
r_a = lin(TJ, 25, 10, 175, 16)
put("FICTIONAL-SIC-HB-A", 6, 100.0, *sic(r_a, lin(TJ, 25, 4.0, 175, 3.7), hw(0.20 + 0.05, 0.012 + 0.003)))

# C: SiC six-pack. R_DS(on) 8 / 12 / 13.4 mOhm at 25 / 150 / 175 C plus 0.8 mOhm package; V_SD 4.5 V (one value);
# energy tables at 25 and 175 C, 800 V: Eon slope 0.010 and 0.016 mJ/A on 0.30 mJ, Eoff 0.10 + 0.004 I at both,
# Err slope 0.001 and 0.004 on 0.05 mJ. At 125 C: weights 1/3 and 2/3; at 600 V: (600/800)^kv, kv 1, 1, 0.6.
w = (TJ - 25) / 150
k_on = k_off = 600 / 800
k_rr = (600 / 800) ** 0.6
e_c = (k_on * hw(0.30, (1 - w) * 0.010 + w * 0.016) + k_off * hw(0.10, 0.004)
       + k_rr * hw(0.05, (1 - w) * 0.001 + w * 0.004))
put("FICTIONAL-SIC-6P-C", 2, 250.0, *sic(lin(TJ, 25, 8, 150, 12) + 0.8, 4.5, e_c))

# B: IGBT six-pack. Vce0 0.9 / 0.8 V, rce 8 / 13 mOhm, Vf0 1.0 / 0.85 V, rf 7 / 10 mOhm at 25 / 150 C; one energy
# table at 125 C, 600 V: Eon = 1.0 + 0.05 I, Eoff = 1.2 + 0.04 I, Err = 0.8 + 0.02 I.
vce0, rce = lin(TJ, 25, 0.9, 150, 0.8), lin(TJ, 25, 8, 150, 13) * 1e-3
vf0, rf = lin(TJ, 25, 1.0, 150, 0.85), lin(TJ, 25, 7, 150, 10) * 1e-3
mc = M * PF
pc_t = vce0 * IPK * (1 / (2 * math.pi) + mc / 8) + rce * IPK ** 2 * (1 / 8 + mc / (3 * math.pi))
pc_d = vf0 * IPK * (1 / (2 * math.pi) - mc / 8) + rf * IPK ** 2 * (1 / 8 - mc / (3 * math.pi))
ps = F * (hw(1.0 + 1.2, 0.05 + 0.04) + hw(0.8, 0.02))
put("FICTIONAL-IGBT-6P-B", 2, 120.0, pc_t + pc_d, ps, 0.0)

if __name__ == "__main__":
    print(json.dumps({"tolerance": {"relative": 1e-4},
                      "note": "computed by working.py from MODEL.md's closed-form equations; see working.md",
                      "outputs": {k: round(v, 6) for k, v in out.items()}}, indent=2))
