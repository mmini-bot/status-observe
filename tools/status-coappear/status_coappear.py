#!/usr/bin/env python3
"""Read-only observation of which AgentStatus schema v1 endpoints appear together.

The caller's argument order is the only order. Co-appearance is only an
observation; it does not mean the endpoints are the same process, cooperating,
or that anyone may reassign work.
"""

from __future__ import annotations

import argparse
from itertools import combinations
import json
from pathlib import Path
import sys
from typing import Any


class InputError(ValueError):
    """An input cannot be read or does not have a usable snapshot shape."""


def _endpoint(item: Any, location: str) -> str:
    if not isinstance(item, dict):
        raise InputError(f"{location}: snapshot must be a JSON object")
    if not item:
        raise InputError(f"{location}: empty object {{}} (level 0 projection) is not a usable snapshot")
    if "schema" in item:
        schema = item["schema"]
        if type(schema) is not int or schema != 1:
            raise InputError(f"{location}: unsupported schema (expected integer 1)")
    if "agent_id" not in item:
        raise InputError(f"{location}: missing required field 'agent_id'")
    agent_id = item["agent_id"]
    if not isinstance(agent_id, str) or not agent_id.strip():
        raise InputError(f"{location}: 'agent_id' must be a non-empty string")
    return agent_id


def load_snapshot_agents(source: str) -> list[str]:
    try:
        text = Path(source).read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        if isinstance(exc, OSError) and exc.strerror:
            reason = exc.strerror
        else:
            reason = str(exc)
        raise InputError(f"{source}: failed to read file: {reason}") from exc

    try:
        data = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise InputError(f"{source}: invalid JSON: {exc}") from exc

    collection = False
    if isinstance(data, list):
        items = data
        collection = True
    elif isinstance(data, dict):
        if not data:
            raise InputError(f"{source}: empty object {{}} (level 0 projection) is not a usable snapshot")
        if set(data) == {"agents"}:
            if not isinstance(data["agents"], list):
                raise InputError(f"{source}: 'agents' must be a JSON array of snapshot objects")
            items = data["agents"]
            collection = True
        elif "agents" in data and "agent_id" not in data:
            raise InputError(f"{source}: unsupported wrapper object shape")
        else:
            items = [data]
    else:
        raise InputError(
            f"{source}: unsupported top-level JSON shape; expected a snapshot object, "
            'a JSON array of snapshots, or {"agents": [...]}'
        )

    result: set[str] = set()
    for index, item in enumerate(items):
        location = f"{source}[{index}]" if collection else source
        agent_id = _endpoint(item, location)
        if agent_id in result:
            raise InputError(f"{source}: duplicate agent_id {agent_id!r}")
        result.add(agent_id)
    return sorted(result)


def build_coappear(paths: list[str]) -> dict[str, Any]:
    if not paths:
        raise ValueError("at least one snapshot file is required")

    series = [load_snapshot_agents(path) for path in paths]

    positions: list[dict[str, Any]] = []
    pair_positions: dict[tuple[str, str], list[int]] = {}
    all_agents: set[str] = set()
    shared_agents: set[str] = set()

    for index, (path, agents) in enumerate(zip(paths, series)):
        positions.append({
            "index": index,
            "path": path,
            "agent_ids": agents,
            "count": len(agents),
        })
        all_agents.update(agents)
        if len(agents) >= 2:
            shared_agents.update(agents)
            for a, b in combinations(agents, 2):
                pair_positions.setdefault((a, b), []).append(index)

    pairs = [
        {
            "agents": [a, b],
            "positions": pair_positions[(a, b)],
            "count": len(pair_positions[(a, b)]),
        }
        for a, b in sorted(pair_positions)
    ]
    solo_only = sorted(all_agents - shared_agents)

    return {
        "inputs": list(paths),
        "snapshot_count": len(series),
        "positions": positions,
        "pairs": pairs,
        "solo_only": solo_only,
        "summary": {
            "distinct_agent_count": len(all_agents),
            "pair_count": len(pairs),
            "solo_only_count": len(solo_only),
        },
    }


def _error(message: str) -> None:
    text = f"error: {message}\n"
    encoding = getattr(sys.stderr, "encoding", None) or "utf-8"
    sys.stderr.write(text.encode(encoding, errors="backslashreplace").decode(encoding))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="status_coappear.py",
        usage="%(prog)s SNAPSHOT [SNAPSHOT ...]",
        description="Read-only co-appearance report for locally saved AgentStatus schema v1 snapshots.",
    )
    parser.add_argument("snapshots", nargs="*", metavar="SNAPSHOT", help="Snapshot JSON files in caller order")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        return 2 if code not in (0, None) else 0
    if not args.snapshots:
        _error("at least one SNAPSHOT file is required")
        return 2

    try:
        report = build_coappear(args.snapshots)
        output = json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        try:
            output.encode(encoding)
        except UnicodeEncodeError:
            output = json.dumps(report, indent=2, ensure_ascii=True, sort_keys=True) + "\n"
    except (InputError, RecursionError, ValueError) as exc:
        _error(str(exc))
        return 1

    sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
