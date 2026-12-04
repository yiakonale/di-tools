"""The tool contract (docs/tool-contract.md): JSON config in, results folder out."""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

import jsonschema

from . import __version__


def asset_dir() -> Path:
    """The contract assets: bundled in the wheel, or at the repository root when run from source."""
    bundled = Path(__file__).parent / "_assets"
    if bundled.is_dir():
        return bundled
    root = Path(__file__).resolve().parents[3]
    return root  # docs/contract and tools/ sit here in a checkout


def _contract_schema(name: str) -> dict:
    base = asset_dir()
    path = base / "contract" / name if (base / "contract").is_dir() else base / "docs" / "contract" / name
    return json.loads(path.read_text(encoding="utf-8"))


class ContractError(ValueError):
    """A config or a result that breaks the contract."""


@dataclass(frozen=True)
class Tool:
    """One tool: its name, the schema version it reads, its inputs schema and its function."""
    name: str
    schema_version: int
    schema: Mapping[str, Any]
    run: Callable[[Mapping[str, Any]], Mapping[str, Any]]   # inputs -> outputs, warnings, bench_points


def load_config(config: str | Path | Mapping[str, Any]) -> tuple[dict, str]:
    """The config as a dict, and the SHA-256 of its JSON (the file's bytes when given a path)."""
    if isinstance(config, (str, Path)):
        raw = Path(config).read_bytes()
        return json.loads(raw), hashlib.sha256(raw).hexdigest()
    data = dict(config)
    raw = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    return data, hashlib.sha256(raw).hexdigest()


def _validate(instance: Any, schema: Mapping[str, Any], what: str) -> None:
    errors = sorted(jsonschema.Draft202012Validator(schema).iter_errors(instance), key=lambda e: list(e.path))
    if errors:
        lines = [f"  {'/'.join(map(str, e.path)) or '(top)'}: {e.message}" for e in errors]
        raise ContractError(f"{what} does not match its schema:\n" + "\n".join(lines))


def run_tool(tool: Tool, config: str | Path | Mapping[str, Any], out_dir: str | Path) -> dict:
    """Validate the config, run the tool, write and validate the results folder. Returns results.json."""
    started = datetime.now(timezone.utc)
    cfg, cfg_sha = load_config(config)
    _validate(cfg, _contract_schema("config.schema.json"), "config")
    if cfg["tool"] != tool.name:
        raise ContractError(f"config is for '{cfg['tool']}', not '{tool.name}'")
    if cfg["schema_version"] != tool.schema_version:
        raise ContractError(f"config schema_version {cfg['schema_version']}; {tool.name} reads {tool.schema_version}")
    _validate(cfg["inputs"], tool.schema, f"{tool.name} inputs")

    produced = dict(tool.run(cfg["inputs"]))
    results = {
        "tool": tool.name,
        "schema_version": tool.schema_version,
        "outputs": produced.get("outputs", {}),
        "warnings": list(produced.get("warnings", [])),
        "bench_points": list(produced.get("bench_points", [])),
    }
    _validate(results, _contract_schema("results.schema.json"), "results")

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    provenance = {
        "tool": tool.name,
        "tool_version": __version__,
        "package": "pyditools",
        "language": "python",
        "runtime": f"Python {platform.python_version()} ({sys.platform})",
        "config_sha256": cfg_sha,
        "config_name": cfg.get("name", ""),
        "started": started.isoformat(timespec="seconds"),
        "finished": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    (out / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    return results
