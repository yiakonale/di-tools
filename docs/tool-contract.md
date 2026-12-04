# The tool contract

Every tool in di-tools, in either language, has the same interface. A tool can therefore be
rewritten in another language (MATLAB to Python, for the planned port) without anything that uses
it changing: its configs, results, golden cases and CLI stay the same.

## A tool is

| Part | Where | Language-neutral? |
|---|---|---|
| Half-page spec: what it estimates, the closed-form equations, the worst-case assumptions, the gross-error checks | `tools/<tool>/spec.md` | yes |
| Config schema (JSON Schema, draft 2020-12) | `tools/<tool>/config.schema.json` | yes |
| Blank template and one clearly fictional example part | `tools/<tool>/template.json`, `tools/<tool>/example.json` | yes |
| Golden cases: config, expected results and the working, computed from the spec independently of the tool | `tools/<tool>/golden/<case>/` | yes |
| Implementation | `python/src/pydi/tools/<tool_name>/` or `matlab/toolbox/+ditools/+tools/+<tool_name>/` | no |

The repository ships no component data and no datasheets (decision 47): a config holds only the
values a tool needs, taken by the user from their own datasheet.

## Config in

One JSON file. Every config has the same envelope, checked by
[`docs/contract/config.schema.json`](contract/config.schema.json); the tool's own schema
checks `inputs`.

```json
{
  "tool": "gate-driver-calc",
  "schema_version": 1,
  "name": "Example part (fictional)",
  "inputs": { }
}
```

## Results folder out

```
<out>/
  results.json      outputs, each with a value or range and a "confirm by" note; warnings; bench points
  provenance.json   tool, tool version, implementation language and runtime, config SHA-256, times
  tables/           Parquet, one file per table (optional)
  figures/          SVG and PNG (optional)
```

`results.json` (checked by [`docs/contract/results.schema.json`](contract/results.schema.json)):

```json
{
  "tool": "gate-driver-calc",
  "schema_version": 1,
  "outputs": {
    "peak_gate_current": { "value": 4.2, "min": 3.6, "max": 5.1, "unit": "A",
                           "confirm_by": "double-pulse test: measure the gate current at turn-on" }
  },
  "warnings": [],
  "bench_points": [ { "label": "turn-on at the rated current", "params": { "i_d": 100, "v_dc": 600 } } ]
}
```

- Every output carries `confirm_by` (decision 46): the calculators are starting-point
  estimators, not a substitute for the bench.
- `bench_points` is the short list of suggested test points that a DPT campaign config can read.
- A missing input is an error, never a silent default.

## Calling a tool

| | Python | MATLAB |
|---|---|---|
| Function | `pydi.run("<tool>", config, out_dir)` | `ditools.run("<tool>", config, outDir)` |
| CLI | `pydi run <tool> config.json -o results/` | `matlab -batch "ditools.run('<tool>','config.json','results')"` |
| List tools | `pydi list` | `ditools.list()` |

`config` is a path to the JSON file or the decoded config itself. Every tool also ships a GUI
(App Designer for MATLAB) with no logic in it: it builds a config and calls the same function.

## Tests

- **Contract tests** in both languages check the envelope and the results folder against the
  schemas in `docs/contract/`.
- **Golden cases** (decision 48): two or three per tool; the first is also the default config. A
  tool's test suite runs every case in `tools/<tool>/golden/` and compares with the expected results
  within the stated tolerance. At the port, the Python implementation must pass the same cases as
  the MATLAB one (parity).
