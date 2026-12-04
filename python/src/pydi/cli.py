"""pydi: the command line for the di-tools Python tools."""
from __future__ import annotations

import argparse
import sys

from . import __version__, run
from .contract import ContractError
from .registry import all_tools


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="pydi", description="di-tools: starting-point inverter design calculators")
    p.add_argument("--version", action="version", version=f"pydi {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="list the tools")
    r = sub.add_parser("run", help="run a tool on a JSON config and write a results folder")
    r.add_argument("tool")
    r.add_argument("config", help="path to the JSON config")
    r.add_argument("-o", "--out", default="results", help="results folder (default: ./results)")
    a = p.parse_args(argv)

    if a.cmd == "list":
        tools = all_tools()
        print("\n".join(sorted(tools)) if tools else "no tools yet")
        return 0
    try:
        results = run(a.tool, a.config, a.out)
    except (ContractError, KeyError, FileNotFoundError) as e:
        print(f"pydi: {e}", file=sys.stderr)
        return 2
    for w in results["warnings"]:
        print(f"warning: {w}", file=sys.stderr)
    print(f"{a.tool}: {len(results['outputs'])} outputs written to {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
