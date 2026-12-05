# Golden case 4: peak event with a fluid-referenced R_th, a baseplate layer and the I_RM cap

Worked out by hand from [`MODEL.md`](../../MODEL.md); [`working.py`](working.py) repeats the arithmetic with the
standard library and prints `expected.json`.

## The parts

Case 3's closed-form SiC half-bridge (10 mΩ and 4.0 V at every Tj; E_on + E_off = 16 µJ/A × I through zero; no
E_rr; no Zth curve or Foster terms), changed in three ways:

- R_th = 0.4 K/W is **junction to fluid** (`rth_ref` "fluid"). The config's fluid offset is −5 K, so
  T_ref = 65 − 5 = **60 °C**.
- 0.1 K/W of it is the case-to-heatsink layer under the baseplate (`rth_ch_kpw`), which charges with
  τ_ch = 0.7 s: Zth(t) = (0.4 − 0.1) + 0.1 (1 − e^(−t/0.7)).
- I_RM is given: Q 250 A, S 120 A.

Same system and limit as case 3: 600 V, 20 kHz, 200 ns, peak requirement 100 A rms (Ipk = 141.421 A), pass limit
175 − 5 = 170 °C.

## Zth

- Rotating, 1 s: 0.3 + 0.1 × (1 − e^(−1.428571)) = 0.3 + 0.1 × 0.760349 = **0.376035 K/W**.
- Locked, 50 ms: 0.3 + 0.1 × (1 − e^(−0.071429)) = 0.3 + 0.1 × 0.068938 = **0.306894 K/W**.

## Rotating event: Tj

The loss per position is case 3's, 65.8456 W (the thermal changes don't touch it, and nothing depends on Tj).

Tj = 60 + 0.376035 × 65.8456 = **84.7602 °C** for both parts, below 170 °C.

## I_RM screen and peak capability

The peak requirement needs I_RM ≥ 141.421 A:

- Q: 250 A, passes. `screen_pass` **true**, `screen_fail` empty.
- S: 120 A, fails. `screen_pass` **false**, `screen_fail` = **I_RM** only: its Tj is fine, so `Tj` isn't
  listed.

`static_pass` leaves out the peak-dependent checks (I_RM, Tj): **true** for both.

The Tj-limited capability, as in case 3 with P_max = (170 − 60)/0.376035 = 292.5260 W:
Ipk* = (−0.112045 + √(0.012554 + 4 × 0.0025 × 292.5260))/0.005 = 320.394 A, I* = **226.5514 A rms** (the
bisection reports 226.5271).

The I_RM cap is I_RM/√2:

| Part | I_RM/√2 | Capability | Limited by |
|---|---|---|---|
| Q | 250/√2 = 176.7767 | min(226.53, 176.78) = **176.776695 A rms** | **I_RM** |
| S | 120/√2 = 84.8528 | min(226.53, 84.85) = **84.852814 A rms** | **I_RM** |

The capped values are exact (no bisection grid), so this case pins the I_RM branch exactly.

## Launch frequency

Active switch at standstill: 100 + 2.26274e-3 f W, as in case 3. Tj reaches 170 °C at
f* = ((170 − 60)/0.306894 − 100)/2.26274e-3 = (358.430 − 100)/2.26274e-3 = 114 211 Hz, above the 30 kHz end of
the search. So `launch_fsw_max` = **30.0 kHz** with the note **"at or above"**, for both parts.

## What the case checks

The fluid reference offset, the baseplate layer's first-order charging at two durations, the I_RM screen on its
own, the I_RM cap on the peak capability and its reported limit, and the top end of the launch search.
