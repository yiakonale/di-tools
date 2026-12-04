# di-tools: briefing for Claude Code

A public repository. Keep it free of anything private: no component data or datasheets, no test
data, no names of private projects, machines or people, no secrets.

- Every tool follows `docs/tool-contract.md`: JSON config in, results folder out, a "confirm by"
  note on every output, golden cases computed independently of the tool.
- Language-neutral parts of a tool go in `tools/<tool>/`; implementations in `python/src/pydi/tools/`
  or `matlab/toolbox/+ditools/+tools/`. Changing an implementation's language must not change its
  interface.
- Commits: author `yiakonale <98855524+yiakonale@users.noreply.github.com>`, no co-author or
  attribution trailers.
- Don't upload to PyPI until the user says so; check the name with canipypi first.
- Before a commit: `pytest python/tests`, and `buildtool` in `matlab/`.
