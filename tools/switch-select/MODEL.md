# switch-select: the model (the tool's spec)

switch-select screens power modules for a drive inverter. For every module in the config it estimates:

- the losses and efficiency at each operating point;
- the junction temperature in a peak-current event;
- the highest peak current the module survives, and the highest switching frequency at which it
  survives the peak at standstill;
- the cost;
- the outline of one inverter's module set.

It then applies the screens and ranks the Pareto fronts over loss, footprint and cost.

Like every di-tools calculator it is a starting-point estimator. It uses closed-form or tabulated models
at fixed conditions, gives no substitute for a datasheet's own limits, and every output carries a
"confirm by" note. This file is its spec: the implementation follows it, and the golden cases are
computed from it.

Units: V, A, Hz (kHz where stated), s, °C, mm, mΩ, mJ, K/W. Currents are phase quantities; the model
derives the per-switch values.

## Inputs

The config's `inputs` (schema: [`config.schema.json`](config.schema.json); blank: [`template.json`](template.json);
fictional example: [`example.json`](example.json)) hold:

- `system`: bus voltage, inverters and phases per inverter, the switching frequency, the dead time.
- `loss_eval.tj_c`: the one junction temperature at which every part's losses are compared.
- `operating_points`: named points, each with I_ph,rms, modulation index M (peak phase voltage /
  (V_dc/2)) and displacement power factor cos φ. `continuous` is the loss objective; `peak` gives M and
  cos φ for the rotating transient.
- `transient`: the peak event (below).
- `cost`, `die_screen`, `screens`, `pareto`: below.
- `package_outlines`: per package class, the clip-to-clip outline, length along the mounting-clip axis
  × width.
- `layout_rules`: they pick each part's arrangement.
- `devices`: one entry per module, every value per switch position, from your own datasheet. The tool
  ships no part data.

A missing required input is an error. The few model constants (the half-wave integration grid, the
fixed-point iteration count, the bisection bounds) are stated below.

## Normalization to the inverter set

- Switch positions = n_inverters × phases × 2.
- Modules = ⌈legs / legs_per_module⌉: a half-bridge is one leg, a six-pack three.
- **Loss** = per-position loss × positions.
- **BOM cost** = unit price × modules. System cost adds `fixed_per_module` × modules and
  `system_adders_per_w_loss` × continuous loss.
- **Module area** = L × W × modules (the summed body footprint).

## Loss model, per switch position, at Tj = `loss_eval.tj_c`

Ipk = √2 · I_ph,rms. Temperature tables ({Tj: value}) are interpolated linearly and clamped at their
ends.

**SiC MOSFET, synchronous rectification.** The switch conducts its own half-wave forward and the other
half-wave in reverse:

- Conduction: (R_DS(on)(Tj) + r_pkg) · (Ipk/2)². `r_pkg_mohm` is any package or lead resistance the
  datasheet's R_DS(on) leaves out.
- Switching: f_sw · (1/2π) ∫₀^π [E_on + E_off + E_rr](Ipk·sin θ) dθ. The switch is hard-switched only in
  its active half-cycle.
- Dead time: 2 · t_dead · f_sw · V_SD(Tj) · Ipk/π. The body diode conducts during the two dead times
  of each period. A datasheet without V_SD (`vsd_v: null`) gives no dead-time loss, with a warning
  (optimistic).

**Si IGBT and diode, sine PWM.**

- IGBT conduction: V_ce0·Ipk·(1/2π + M·cos φ/8) + r_ce·Ipk²·(1/8 + M·cos φ/3π).
- Diode conduction: V_f0·Ipk·(1/2π − M·cos φ/8) + r_f·Ipk²·(1/8 − M·cos φ/3π).
- Switching: the same half-wave average, of E_on + E_off for the IGBT and E_rr for the diode.

**Switching energy E(I, Tj, V).** Each `sw_tables` entry gives E_on, E_off and E_rr against current at
one Tj and one reference voltage.

- Within the measured currents E is piecewise linear.
- Above them, a straight line fitted to the upper 40 % of the range.
- Below them, a straight line with the slope of the lower 40 %, which keeps the offset at zero current.
- E is floored at 0.
- Between table temperatures E is linear in Tj, and clamped outside them.
- Voltage scaling: E × (V_dc/V_ref)^kv, with kv_on, kv_off and kv_rr per device.
- A warning is raised where the operating point leans on extrapolation.

The half-wave average is taken numerically: the trapezoid rule on 721 points over [0, π].

**Efficiency.** P_out = n_inverters × 3 × (M·V_dc/(2√2)) × I_ph,rms × cos φ, and η = P_out / (P_out + loss).

**Loss at any frequency.** At a fixed Tj, conduction doesn't depend on f_sw, and switching and dead-time
loss are proportional to it. The results therefore also give P_cond and E_cycle = (P_sw + P_dead)/f_sw
at the continuous point, and loss(f) = P_cond + f · E_cycle exactly.

## Peak event (junction temperature)

There is no cold-plate model. The reference temperature is constant during the event: `t_case_c` plus
`t_ref_offset_c` for what the device's R_th is referenced to (`rth_ref`: case, heatsink or fluid).

- **Rotating** (`duration_s`): sinusoidal peak current at speed. ΔTj = per-position loss ×
  Zth(duration). For an IGBT, the IGBT and the diode are checked separately with their own Zth.
- **Locked** (`locked_duration_s`): standstill launch. One switch carries quasi-DC Ipk at duty
  `locked_duty`; both the active switch and its complement (diode or synchronous rectifier) are checked.
- **Losses during the event** are evaluated at the Tj they produce: a fixed point, six iterations from
  Tvj,op max, capped at Tvj,op max. `loss_at_tj: max` keeps them at Tvj,op max instead, which is more
  conservative.
- **Zth(t)**, in order of preference:
  - the datasheet curve (`zth_curve`, interpolated in log t);
  - Foster terms (`zth_foster`);
  - R_th, which is very conservative for short events.
- **Baseplate modules.** The case-to-heatsink layer (`rth_ch_kpw`) charges with the baseplate, as one
  first-order term with time constant `tau_ch_s`, rather than instantly.
- `transient.modes` lists the cases that screen; `info_modes` lists the cases reported for information.
- A part passes when Tj,peak ≤ Tvj,op max − `tj_margin_c` and I_RM ≥ √2 × the peak requirement. An
  `i_rm_a` of 0 means not specified, and the I_RM check is skipped.

**Peak capability.** The highest I_ph,rms that passes the screening transient. It is found by bisection
between 5 and 600 A rms, to 0.25 A; 600 means "600 or more". It is then capped by I_RM/√2, and the binding
limit (Tj or I_RM) is reported. So the verdict at any peak requirement I is `static_pass` and
peak capability ≥ I.

**Launch switching frequency** (information). The highest f_sw, found by bisection between 5 and 30 kHz
to 25 Hz, at which the part survives the full peak at standstill. The result can also be "below" 5 kHz
or "at or above" 30 kHz.

## Array geometry (one inverter)

From the device's `package_class` (its outline) and `ac_edge` (where the phase-output terminals are:
`short` side, `long` side or `middle`), the first matching layout rule picks the arrangement:

| Arrangement | Array length (phase outputs on one line) | Array width |
|---|---|---|
| `side_by_side` (three half-bridges, AC on a short side) | 3 × outline width | outline length |
| `end_to_end` (three half-bridges, AC on a long side) | 3 × outline length | outline width |
| `single` (one six-pack) | the longer side | the shorter side |
| `pending` (no arrangement chosen) | none | none |

The footprint is the bounding box, array length × width. A part with no outline or no matching rule
gets no geometry and a warning.

## Screens

A part fails, with the reason in `screen_fail`, if:

- I_RM < √2 × peak (`I_RM`), if `die_screen.require_i_rm`;
- the screening transient's Tj is above Tvj,op max − margin (`Tj`, the temperature alone), if
  `require_transient`;
- the rated current is below `min_i_nom_a` (`I_nom`);
- the blocking voltage is below `min_v_rating` (`V`);
- one of the optional maximums in `screens` is exceeded:
  - continuous loss (`loss`);
  - array length (`array length`);
  - footprint (`footprint`);
  - BOM cost (`BOM`).

  Pending parts aren't screened on array length or footprint.

`static_pass` is the screen without the peak-dependent checks (`I_RM`, `Tj`).

## Pareto

The objectives (`pareto.objectives`, all minimized) are typically continuous loss, footprint and BOM
cost. Over the passing parts (or all of them, if `require_transient_pass` is false) the tool marks the
non-dominated set in all objectives (`pareto`) and in each pair. A part with an objective missing, such
as a pending part's footprint, is on no front that uses it.

## Outputs

`results.json` holds, per device, keyed `<device id>.<quantity>`:

- the loss, conduction, switching and dead-time loss, and efficiency at every operating point;
- `tj_peak`;
- `peak_capability` and `peak_capability_limited_by`;
- `launch_fsw_max` and `launch_fsw_note`;
- `n_modules`, `bom_cost` and `module_area`;
- `arrangement`, `array_length`, `array_width` and `footprint`;
- `screen_pass`, `screen_fail`, `static_pass` and `pareto`.

It also holds a `summary.*` block: parts, passing parts, the Pareto set, the cheapest and the
lowest-loss passing part.

A quantity that doesn't exist for a part (a pending part's footprint, an unknown launch frequency) is
left out. The part's warnings say why.

The bench points are the switching energies of the Pareto parts at each operating point's peak
current, which is where the loss estimate leans hardest on the datasheet.

## Datasheet notes

- Use values at the gate voltage you will drive. +18/−3 V and +15/−4 V give different R_DS(on).
- Record the R_g behind the energy curves. Parts measured at very different R_g or di/dt aren't
  directly comparable.
- Note what R_th is referenced to (junction-case, junction-heatsink with a specified TIM, or
  junction-fluid with the cooler) and set `rth_ref` to match.
- Many SiC datasheets fold the body-diode recovery into E_on. Leave E_rr at zero then, to avoid counting
  it twice.
- Where R_DS(on) or V_ce(sat) is given at chip level, add the terminal-to-chip resistance as
  `r_pkg_mohm` (SiC) or in r_ce (IGBT).

## Golden cases

[`golden/`](golden/) holds four cases, each with the expected results worked out by hand from this file:

- `losses-three-parts`: three parts at one operating point. Its config is also the default config and
  `example.json`.
- `layout-and-cost`: the array geometry, cost and the array-length screen.
- `peak-single-rth`: the peak-event Tj, the Tj screen, the peak capability and the launch frequency.
- `peak-baseplate-and-irm`: the fluid reference offset, the baseplate layer, the I_RM screen and the I_RM cap.

In general the junction temperature and peak capability have no closed form: they come from a fixed-point
iteration and a bisection over tabulated Zth data. Cases 3 and 4 use parts built so that they do: constant
R_DS(on) and V_SD, switching energy proportional to current, and R_th alone (with the baseplate layer's
exponential in case 4). The losses then don't depend on Tj, Tj is linear in the loss, and the current at the Tj
limit solves a quadratic; the expected bisection result is the grid point below it. A full design study
reproduced with the tool, a parity case kept with the study because its part data is private, checks the
tabulated paths (Zth curves, Foster terms, temperature-dependent tables).
