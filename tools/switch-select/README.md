# switch-select

Screens power modules for a drive inverter. For each module it estimates:

- the losses and efficiency at the operating points;
- the junction temperature in the peak-current event;
- the highest peak current it survives, and its launch switching frequency;
- the cost;
- the outline of one inverter's module set.

It then applies the screens and builds the Pareto fronts over loss, footprint and cost. The model and
every input are in [`MODEL.md`](MODEL.md), which is the tool's spec.

```
pip install -e "python[switch-select]"
pydi run switch-select tools/switch-select/example.json -o results/
```

| Here | What |
|---|---|
| `MODEL.md` | The spec: the model, the screens, the outputs |
| `config.schema.json` | JSON Schema for the config's `inputs` |
| `template.json` | A blank config, with one device |
| `example.json` | Three clearly fictional parts (also golden case 1 and the default config) |
| `golden/` | Four golden cases (losses; layout and cost; two peak-event cases): config, expected results and the working, computed by hand from `MODEL.md` |
| `devices.template.yaml`, `example/` | The YAML and CSV form for the sweep command line below |

The code is in `python/src/pydi/tools/switch_select/`:

- `tool.py`: the tool on the contract. JSON inputs in; outputs keyed `<device id>.<quantity>`, each
  with a "confirm by" note.
- `sweep.py`: the model. It also has a command line that reads YAML device files and CSV part lists,
  sweeps several switching frequencies, computes the peak-capability grid (`--grid`) and draws the
  plots:

  ```
  python -m pydi.tools.switch_select.sweep tools/switch-select/example/devices.yaml \
      --config tools/switch-select/example/sweep_config.yaml --out results/
  ```

- `extract/`: chart readers for datasheet PDFs (`pip install -e "python[extract]"`).
  - `pdf_charts` reads vector characteristic diagrams, calibrating the axes from the tick labels.
  - `seg_charts` reads older sheets that draw each curve as short segments.
  - `raster_digitize` traces charts embedded as images.

  They return curves in data units. Matching curves to quantities and temperatures, and checking them
  against the datasheet tables, is left to your own build script, which holds the part data.
