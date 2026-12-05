"""switch-select: power module screening for a drive inverter (losses, junction temperature in the peak event, peak
capability, cost, the module array's outline, screens and Pareto fronts). Spec: tools/switch-select/MODEL.md.

  run(inputs)  the tool on the di-tools contract (`pydi run switch-select config.json`)
  sweep        the model, and its YAML and CSV command line with plots
  extract      chart readers for datasheet PDFs (pip install "pyditools[extract]")

Needs the switch-select extra (numpy, pyyaml, matplotlib); imported only when the tool runs, so `pydi list` works
without it.
"""
NAME = "switch-select"
SCHEMA_VERSION = 1


def run(inputs):
    from .tool import run as _run
    return _run(inputs)
