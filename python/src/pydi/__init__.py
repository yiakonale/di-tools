"""di-tools for Python (PyPI: pyditools). See docs/tool-contract.md in the repository."""
from __future__ import annotations

__version__ = "0.0.1.dev0"


def run(tool, config, out_dir):
    """Run a tool on a config (path or dict) and write its results folder. Returns results.json."""
    from .contract import run_tool
    from .registry import get
    return run_tool(get(tool), config, out_dir)
