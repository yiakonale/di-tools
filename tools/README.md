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

switch-select (Python) is the first tool on the contract. Its spec is `MODEL.md` rather than a half-page
`spec.md`, because it is a screening model rather than a calculator. Its four golden cases cover the losses,
geometry and cost, and the peak event (Tj, peak capability, launch frequency) on parts built to have closed forms. The MATLAB calculators follow, each from its spec.
