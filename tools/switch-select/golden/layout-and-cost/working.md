# Golden case 2: array geometry, cost and the array-length screen

Worked out by hand from the layout rules in [`MODEL.md`](../../MODEL.md). The parts are those of case 1.
Two extra copies of part A differ only in where their phase outputs are:

- FICTIONAL-SIC-HB-A-LONG: on a long side;
- FICTIONAL-SIC-HB-A-CENTRE: in the middle.

The config sets a maximum array length of 150 mm.

Clip-to-clip outlines (config.json, `package_outlines`):

- Example 1: length 62.8 mm (along the clips) × width 33.8 mm;
- Example 2: 62.8 × 56.7 mm.

| Part | Rule | Array length | Array width | Footprint (one inverter) |
|---|---|---|---|---|
| A (AC on a short side) | side by side: length 3 × width, width = outline length | 3 × 33.8 = **101.4 mm** | **62.8 mm** | 101.4 × 62.8 = **6367.92 mm²** |
| A-LONG (AC on a long side) | end to end: length 3 × outline length, width = outline width | 3 × 62.8 = **188.4 mm** | **33.8 mm** | 188.4 × 33.8 = **6367.92 mm²** |
| A-CENTRE (AC in the middle) | pending: no geometry | none | none | none |
| C (six-pack) | single: the longer side is the length | **62.8 mm** | **56.7 mm** | 62.8 × 56.7 = **3560.76 mm²** |

Module area, the summed body footprint of the dual inverter, n_modules × L × W:

- A: 6 × 62.8 × 33.8 = **12 735.84 mm²**;
- C: 2 × 62.8 × 56.7 = **7121.52 mm²**.

BOM:

- A: 6 × 100 = **600**;
- C: 2 × 250 = **500**.

Array-length screen at 150 mm:

- A-LONG (188.4 mm) fails it. That is a static screen, so its `static_pass` is **false**.
- A (101.4 mm) and C (62.8 mm) pass.
- A-CENTRE is pending and isn't screened on array length or footprint, so it passes (**true**).

None of the four fails on voltage (all 1200 V). Whether a part passes the peak transient doesn't
enter `static_pass`.

The tool rounds footprints to 0.1 mm² (6367.9 and 3560.8), inside the 1e-4 relative tolerance.
