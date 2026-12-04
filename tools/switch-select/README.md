# switch-select (seed)

Screens power modules for a drive inverter: per-switch losses at the operating points, the junction
temperature in a peak-current transient, the highest peak current each module survives, footprint and
cost, a layout screen, and Pareto fronts over loss, footprint and cost.

This is the seed: the model and the datasheet chart readers as they were used for one design study,
before the tool is rebuilt on the di-tools contract (spec first, JSON config, results folder, golden
cases). Until then it reads YAML and CSV and isn't listed by `pydi list`.

```
pip install -e "python[switch-select]"
python -m pydi.tools.switch_select.sweep tools/switch-select/example/devices.yaml \
    --config tools/switch-select/example/sweep_config.yaml --out results/
```

| Here | What |
|---|---|
| `devices.template.yaml` | One device, every field commented. Values per switch, from your own datasheet |
| `example/` | Four clearly fictional devices, an illustrative config, a parts list and one layout rule |

The code is in `python/src/pydi/tools/switch_select/`:

- `sweep.py`: the model. SiC losses with synchronous rectification and dead time; IGBT losses from the
  closed-form sine-PWM expressions; switching energy piecewise-linear in current and interpolated in
  temperature, scaled with voltage; a rotating and a locked-rotor transient from the Zth curve or Foster
  terms; the screens (repetitive peak current, transient Tj, rated current, voltage, layout); the peak
  current each module survives (bisection on the transient check, capped by I_RM); Pareto fronts; plots.
  `static_pass` is the screen without its two peak-dependent checks, so the verdict at any peak
  requirement I is `static_pass and i_peak_cap_rms >= I`.
- `extract/`: chart readers for datasheet PDFs (`pip install -e "python[extract]"`). `pdf_charts` reads
  vector characteristic diagrams with axis calibration from the tick labels; `seg_charts` reads older
  sheets that draw each curve as short segments; `raster_digitize` traces charts embedded as images.
  They return curves in data units. Matching curves to quantities and temperatures, and checking them
  against the datasheet tables, is left to your own build script, which holds the part data.
