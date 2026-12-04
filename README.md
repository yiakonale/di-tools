# di-tools

Starting-point design calculators for drive inverters: switch selection, gate driver, discharge
resistor, loss map and drive cycle. Each tool turns a few datasheet values into worst-case ranges
from closed-form equations, with a "confirm by" note on every output and a short list of bench
test points. They are estimators for a first design, not a replacement for the bench.

Pre-alpha: the contract, layout, tests and packaging are in place; no tool is released yet.
switch-select has its first code, the seed below, not yet on the contract.

## Tools

| Tool | Estimates | Language | State |
|---|---|---|---|
| switch-select | Power module screening: losses, junction temperature, cost, area | Python | seed ([`tools/switch-select`](tools/switch-select)) |
| gate-driver-calc | Gate resistor, driver peak current and dissipation | MATLAB | planned |
| disch-res-calc | Discharge resistor against a rule entered as inputs | MATLAB | planned |
| loss-map-calc | Inverter loss map over the torque-speed plane | MATLAB | planned |
| drive-cycle-calc | Energy and losses over a drive cycle | MATLAB | planned |

## Two languages, one contract

Every tool, in Python or MATLAB, reads a JSON config and writes a results folder in the same form
(see [`docs/tool-contract.md`](docs/tool-contract.md)). The language-neutral part of a tool, its spec,
schema, template, fictional example and golden cases, lives in `tools/<tool>/`; only the
implementation is language-specific. A MATLAB tool can be ported to Python without its interface
changing, and must pass the same golden cases.

```
docs/
  tool-contract.md        the contract
  contract/               JSON Schemas for the config envelope and results.json
tools/<tool>/             spec, config schema, template, example, golden cases (language-neutral)
python/                   PyPI package pyditools (import and CLI: pydi)
  src/pydi/               contract, CLI, tool registry
  src/pydi/tools/<name>/  Python tool implementations
  tests/
matlab/                   MATLAB toolbox (R2026b), namespace ditools
  toolbox/+ditools/       contract, run, list
  toolbox/+ditools/+tools/+<name>/   MATLAB tool implementations
  tests/
  buildfile.m             buildtool: check, test, package (.mltbx)
```

## Use

Python 3.11 or later:

```
pip install pyditools        # not on PyPI yet
pydi list
pydi run <tool> config.json -o results/
```

MATLAB R2026b: add `matlab/toolbox` to the path (or install the `.mltbx`), then

```matlab
ditools.run("<tool>", "config.json", "results")
```

or from a shell: `matlab -batch "ditools.run('<tool>','config.json','results')"`.

## No part data

This repository ships no component data and no datasheets. A config holds only the values a tool
needs, taken from your own datasheet; each tool has a schema, a blank template and one clearly
fictional example.

## Development

- Python: `pip install -e "python[test]"`, then `pytest python/tests`.
- MATLAB: `cd matlab`, then `buildtool` (code issues and tests) or `buildtool package`.
- switch-select seed: `pip install -e "python[test,switch-select]"` (add `extract` for the datasheet
  chart readers).
- CI runs both on GitHub's runners, plus a secret scan.

## Licence

MIT, see [`LICENSE`](LICENSE).
