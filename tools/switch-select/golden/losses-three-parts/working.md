# Golden case 1: losses of three fictional parts at one operating point

The expected values are worked out here from the closed-form equations in [`MODEL.md`](../../MODEL.md),
independently of the tool. [`working.py`](working.py) repeats the same arithmetic in plain Python, with no
import from the tool, and writes [`expected.json`](expected.json). The three parts are fictional. Every
switching-energy table lies exactly on a straight line E(I) = a + b·I, so the half-wave average has a
closed form and needs no numerical integration.

## Operating point (config.json)

- 600 V bus, 20 kHz, dead time 200 ns, losses at Tj = 125 °C.
- Continuous point: I_ph = 50 A rms, M = 0.9, cos φ = 0.9, so Ipk = 50·√2 = 70.7107 A.
- Dual inverter: 2 × 3 legs × 2 positions = 12 switch positions.
  - half-bridge: 6 modules;
  - six-pack: 2 modules.
- Output power: 6 × (0.9·600/(2√2)) × 50 × 0.9 = 6 × 190.919 × 45 = 51 548 W.
- Half-wave average of E = a + b·I over i = Ipk·sin θ:

  (1/2π)∫₀^π (a + b·Ipk·sin θ) dθ = a/2 + b·Ipk/π, with Ipk/π = 22.5079 A.

## A: SiC half-bridge (FICTIONAL-SIC-HB-A)

| Quantity | Working | Per position | × 12 |
|---|---|---|---|
| R_DS(on) at 125 °C | 10 + (16 − 10)·100/150 = 14 mΩ | | |
| Conduction | 0.014 × (70.7107/2)² = 0.014 × 1250 | 17.5000 W | **210.000 W** |
| E_on + E_off line | a = 0.20 + 0.05 = 0.25 mJ, b = 0.012 + 0.003 = 0.015 mJ/A | | |
| Switching | 20 000 × (0.125 + 0.015 × 22.5079) mJ = 20 000 × 0.462618 mJ | 9.25237 W | **111.028 W** |
| V_SD at 125 °C | 4.0 + (3.7 − 4.0)·100/150 = 3.8 V | | |
| Dead time | 2 × 200 ns × 20 kHz × 3.8 × 22.5079 | 0.684240 W | **8.211 W** |
| Total | | 27.4366 W | **329.239 W** |
| Efficiency | 51 548 / (51 548 + 329.24) | | **99.3654 %** |
| BOM | 6 × 100 | | **600** |

## C: SiC six-pack (FICTIONAL-SIC-6P-C)

Two energy tables (25 and 175 °C), both at 800 V, so two corrections apply:

- 125 °C: weights 1/3 (25 °C table) and 2/3 (175 °C table);
- 600 V: E × (600/800)^kv, with kv_on = kv_off = 1 (factor 0.75) and kv_rr = 0.6 (factor 0.75^0.6 = 0.841466).

| Quantity | Working | Per position | × 12 |
|---|---|---|---|
| R_DS(on) at 125 °C | 8 + (12 − 8)·100/125 = 11.2 mΩ, + 0.8 mΩ package = 12.0 mΩ | | |
| Conduction | 0.012 × 1250 | 15.0000 W | **180.000 W** |
| E_on at 125 °C | 0.30 + (0.010/3 + 0.016·2/3)·I = 0.30 + 0.014·I | | |
| P_on | 20 000 × 0.75 × (0.15 + 0.014 × 22.5079) mJ = 15 × 0.465111 | 6.97666 W | |
| P_off | 15 × (0.05 + 0.004 × 22.5079) = 15 × 0.140032 | 2.10047 W | |
| E_rr at 125 °C | 0.05 + (0.001/3 + 0.004·2/3)·I = 0.05 + 0.003·I | | |
| P_rr | 20 × 0.841466 × (0.025 + 0.003 × 22.5079) = 16.8293 × 0.0925237 | 1.55711 W | |
| Switching | 6.97666 + 2.10047 + 1.55711 | 10.6342 W | **127.611 W** |
| Dead time | 2 × 200 ns × 20 kHz × 4.5 × 22.5079 | 0.810284 W | **9.723 W** |
| Total | | 26.4445 W | **317.334 W** |
| Efficiency | 51 548 / (51 548 + 317.33) | | **99.3882 %** |
| BOM | 2 × 250 | | **500** |

## B: IGBT six-pack (FICTIONAL-IGBT-6P-B)

At 125 °C, by linear interpolation between 25 and 150 °C (weight 100/125 = 0.8):

- V_ce0 = 0.82 V, r_ce = 12.0 mΩ;
- V_f0 = 0.88 V, r_f = 9.4 mΩ.

M·cos φ = 0.81, Ipk² = 5000 A².

| Quantity | Working | Per position | × 12 |
|---|---|---|---|
| IGBT conduction | 0.82 × 70.7107 × (1/2π + 0.81/8) + 0.012 × 5000 × (1/8 + 0.81/3π) = 57.9828 × 0.260405 + 60 × 0.210944 = 15.0990 + 12.6567 | 27.7557 W | |
| Diode conduction | 0.88 × 70.7107 × (1/2π − 0.81/8) + 0.0094 × 5000 × (1/8 − 0.81/3π) = 62.2254 × 0.057905 + 47 × 0.039056 = 3.6032 + 1.8356 | 5.4388 W | |
| Conduction | | 33.1945 W | **398.333 W** |
| IGBT switching | E_on + E_off = 2.2 + 0.09·I: 20 000 × (1.1 + 0.09 × 22.5079) mJ = 20 000 × 3.125711 mJ | 62.5142 W | |
| Diode recovery | E_rr = 0.8 + 0.02·I: 20 000 × (0.4 + 0.02 × 22.5079) mJ = 20 000 × 0.850158 mJ | 17.0032 W | |
| Switching | | 79.5174 W | **954.209 W** |
| Total | | 112.712 W | **1352.54 W** |
| Efficiency | 51 548 / (51 548 + 1352.54) | | **97.4432 %** |
| BOM | 2 × 120 | | **240** |

## Tolerance

Relative 1e-4. The tool takes the half-wave average with a 721-point trapezoid rule, which differs from
the closed form by about 1e-6. The junction temperatures, peak capability and screens are not part of
this case: they depend on the thermal model's fixed-point iteration, not on a closed form. The model
was checked against the study it came from instead.
