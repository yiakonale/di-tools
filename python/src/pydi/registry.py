"""Finds the tools: each is a subpackage of pydi.tools with NAME, SCHEMA_VERSION and run(inputs)."""
from __future__ import annotations

import importlib
import json
import pkgutil

from . import tools as _tools_pkg
from .contract import Tool, asset_dir

_extra: dict[str, Tool] = {}


def register(tool: Tool) -> None:
    """Add a tool that doesn't live in pydi.tools (used by the contract tests)."""
    _extra[tool.name] = tool


def _schema_for(name: str) -> dict:
    path = asset_dir() / "tools" / name / "config.schema.json"
    return json.loads(path.read_text(encoding="utf-8"))


def all_tools() -> dict[str, Tool]:
    found: dict[str, Tool] = {}
    for info in pkgutil.iter_modules(_tools_pkg.__path__):
        mod = importlib.import_module(f"{_tools_pkg.__name__}.{info.name}")
        if not hasattr(mod, "NAME"):    # a seed not yet on the contract (switch_select): not a runnable tool
            continue
        found[mod.NAME] = Tool(mod.NAME, mod.SCHEMA_VERSION, _schema_for(mod.NAME), mod.run)
    found.update(_extra)
    return found


def get(name: str) -> Tool:
    tools = all_tools()
    if name not in tools:
        raise KeyError(f"no tool '{name}' (available: {', '.join(sorted(tools)) or 'none yet'})")
    return tools[name]
