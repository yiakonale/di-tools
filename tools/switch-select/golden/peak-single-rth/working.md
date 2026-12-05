# Golden case 3: peak-event Tj, peak capability and launch frequency (single R_th)

Worked out by hand from [`MODEL.md`](../../MODEL.md); [`working.py`](working.py) repeats the arithmetic with the
standard library and prints `expected.json`.

## The parts

Two fictional SiC half-bridges, P and R, built so that the peak event has a closed form. They differ only in R_th.

- R_DS(on) = 10 mΩ at every Tj (the table is 10 at 25 °C and 10 at 175 °C), no package resistance.
- V_SD = 4.0 V at every Tj.
- One energy table at 125 °C and 600 V (the bus voltage, so no voltage scaling): E_on = 0.012 mJ/A × I and
  E_off = 0.004 mJ/A × I, straight lines through zero. No E_rr. So k = k_on + k_off = 16 µJ/A.
- No Zth curve, no Foster terms, no case-to-heatsink layer: Zth(t) = R_th at every duration.
  P: R_th = 0.75 K/W; R: R_th = 2.0 K/W. Both case-referenced, so T_ref = t_case_c = 65 °C.
- Tvj,op max = 175 °C and `tj_margin_c` = 5 K: the pass limit is **170 °C**. No I_RM (0: not checked).

System: V_dc = 600 V, f_sw = 20 kHz, t_dead = 200 ns. Peak requirement 100 A rms, so Ipk = 141.421 A.

Because nothing depends on Tj, the losses at Tvj,op max equal the losses at any Tj, and the fixed point (six
iterations from Tvj,op max) lands at once.

## Rotating event (the screen): Tj

Per switch position, from the SiC loss model with Ipk = √2 · I:

- conduction R (Ipk/2)² = A · Ipk², with A = 0.010/4 = 0.0025 W/A²;
- switching f · (1/2π) ∫₀^π k Ipk sin θ dθ = f k Ipk/π;
- dead time 2 t_dead f V_SD Ipk/π.

So P(Ipk) = A Ipk² + B Ipk, with B = (f k + 2 t_dead f V_SD)/π = (20000 × 16e-6 + 2 × 200e-9 × 20000 × 4.0)/π
= (0.32 + 0.032)/π = **0.112045 W/A**.

At Ipk = 141.421 A: P = 0.0025 × 20000 + 0.112045 × 141.421 = 50 + 15.8456 = **65.8456 W**.

| Part | Tj = 65 + R_th × P | Verdict |
|---|---|---|
| P | 65 + 0.75 × 65.8456 = **114.3842 °C** | ≤ 170: passes |
| R | 65 + 2.0 × 65.8456 = **196.6911 °C** | > 170: fails, `screen_fail` = **Tj** |

Neither has a voltage or other static screen to fail, so `static_pass` is **true** for both.

## Peak capability

The current at which Tj reaches 170 °C: P_max = (170 − 65)/R_th, then A Ipk² + B Ipk = P_max:

Ipk* = (−B + √(B² + 4 A P_max)) / (2A), I* = Ipk*/√2.

| Part | P_max | Ipk* | I* |
|---|---|---|---|
| P | 105/0.75 = 140 W | (−0.112045 + √(0.012554 + 1.4))/0.005 = 215.2928 A | **152.2350 A rms** |
| R | 105/2.0 = 52.5 W | (−0.112045 + √(0.012554 + 0.525))/0.005 = 124.2271 A | **87.8419 A rms** |

The tool finds I* by bisection between 5 and 600 A rms to 0.25 A and reports the lower end of the last bracket.
Twelve halvings bring the bracket to 595/4096 = 0.145264 A, so the result is the largest point of
5 + 0.145264 j at or below I*:

- P: j = ⌊(152.2350 − 5)/0.145264⌋ = ⌊1013.57⌋ = 1013, so 5 + 1013 × 595/4096 = **152.152100 A rms**;
- R: j = ⌊(87.8419 − 5)/0.145264⌋ = ⌊570.29⌋ = 570, so 5 + 570 × 595/4096 = **87.800293 A rms**.

I* sits 0.57 and 0.29 of a step past its grid point, far from a step edge, so the result doesn't hang on
rounding. The limit is **Tj** for both (no I_RM).

## Launch frequency (locked rotor, information)

At standstill one switch carries the full Ipk at duty d = 0.5 for 50 ms (Zth(50 ms) = R_th here):

- active switch: d R Ipk² + f k Ipk = 0.5 × 0.010 × 20000 + f × 16e-6 × 141.421 = 100 + 2.26274e-3 f W;
- its complement: (1 − d) R Ipk² + 2 t_dead f V_SD Ipk = 100 + 2.26274e-4 f W.

The active switch is the hotter. Tj reaches 170 °C at f* = ((170 − 65)/R_th − 100) / 2.26274e-3:

- P: (140 − 100)/2.26274e-3 = **17 677.7 Hz**. The bisection between 5 and 30 kHz to 25 Hz takes ten halvings
  (25000/1024 = 24.414 Hz), so the result is 5000 + 24.414 j with j = ⌊12 677.7/24.414⌋ = ⌊519.28⌋ = 519:
  5000 + 519 × 25000/1024 = 17 670.898 Hz = **17.670898 kHz**, note empty.
- R: (52.5 − 100)/2.26274e-3 is negative: the part fails at 5 kHz already. The note is **"below"** and
  `launch_fsw_max` is **absent**.

## What the case checks

The fixed-point iteration, Zth from R_th alone, the rotating-event loss sum (conduction, switching and dead time),
the Tj screen with its margin, the peak-capability bisection, and both outcomes of the launch bisection inside and
below its range. The tool's half-wave average is the trapezoid rule on 721 points; its error on ∫ sin θ is 1.6e-6
relative, inside the tolerance (1e-4 relative).
