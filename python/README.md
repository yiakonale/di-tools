# pyditools

Starting-point design calculators for drive inverters, from
[di-tools](https://github.com/yiakonale/di-tools). Install `pyditools`; import and run as `pydi`.

```
pydi list
pydi run <tool> config.json -o results/
```

Every tool reads a JSON config and writes a results folder (`results.json` with a "confirm by"
note on every output, `provenance.json`, tables and figures). See the
[tool contract](https://github.com/yiakonale/di-tools/blob/main/docs/tool-contract.md).

Pre-alpha: no tools are released yet.
