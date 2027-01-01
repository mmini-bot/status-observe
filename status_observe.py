#!/usr/bin/env python3
"""AgentStatus snapshot observation. The overall roadmap has no corresponding item, so this is not force-mapped. This is the consolidated read-only entry for the plugins merged into this group.

Usage:
  python3 status_observe.py list
  python3 status_observe.py <original-plugin> [args...]

Each original plugin keeps its own command-line behavior. Arguments after the
original plugin name are passed through unchanged, and the exit code is the
original plugin's exit code.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TOOLS = ROOT / "tools"


def tool_names() -> list[str]:
    if not TOOLS.is_dir():
        return []
    return sorted(p.name for p in TOOLS.iterdir() if p.is_dir())


def script_for(name: str) -> Path | None:
    folder = TOOLS / name
    if not folder.is_dir() or name not in tool_names():
        return None
    candidate = folder / (name.replace("-", "_") + ".py")
    if candidate.is_file():
        return candidate
    pys = sorted(p for p in folder.glob("*.py") if not p.name.startswith("test_"))
    return pys[0] if len(pys) == 1 else None


def usage() -> str:
    lines = [
        "AgentStatus snapshot observation. The overall roadmap has no corresponding item, so this is not force-mapped.",
        "",
        "usage:",
        "  python3 status_observe.py list",
        "  python3 status_observe.py <original-plugin> [args...]",
        "",
        "original plugins:",
    ]
    lines.extend(f"  {n}" for n in tool_names())
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        sys.stdout.write(usage())
        return 0 if argv else 2
    if argv[0] == "list":
        if len(argv) != 1:
            sys.stderr.write("list takes no arguments\n")
            return 2
        sys.stdout.write("\n".join(tool_names()) + "\n")
        return 0
    name = argv[0]
    script = script_for(name)
    if script is None:
        sys.stderr.write(f"unknown original plugin: {name}\n")
        sys.stderr.write(usage())
        return 2
    proc = subprocess.run([sys.executable, "-B", str(script), *argv[1:]])
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
