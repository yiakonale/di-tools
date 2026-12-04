# tools

The language-neutral half of each tool (see `docs/tool-contract.md`), one folder per tool:

```
tools/<tool>/
  spec.md               half-page spec, written before the code
  config.schema.json    JSON Schema for the config's `inputs`
  template.json         blank config
  example.json          one clearly fictional example part
  golden/<case>/        config.json, expected.json and the working (the first case is the default config)
```

switch-select (Python) comes first, so far as a seed (see its README); the MATLAB calculators follow,
each from its spec.
