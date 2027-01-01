#!/usr/bin/env python3
"""Read-only presence report for locally saved AgentStatus schema v1 snapshots.

The caller's argument order is the only order. Presence and absence are
observations, not authority to reassign work, and an absence is not itself an
exception.
"""

from __future__ import annotations

import argparse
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


def load_snapshots(source: str) -> set[str]:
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
    return result


def _range(start: int, end: int) -> dict[str, int]:
    return {"start_index": start, "end_index": end, "length": end - start + 1}


def build_presence(paths: list[str]) -> dict[str, Any]:
    if not paths:
        raise ValueError("at least one snapshot file is required")
    series = [load_snapshots(path) for path in paths]
    endpoints = []
    for agent_id in sorted({agent_id for snapshot in series for agent_id in snapshot}):
        present = [index for index, snapshot in enumerate(series) if agent_id in snapshot]
        first = present[0]
        last = present[-1]
        runs = [[first, first]]
        for index in present[1:]:
            if index == runs[-1][1] + 1:
                runs[-1][1] = index
            else:
                runs.append([index, index])
        spans = [_range(start, end) for start, end in runs]
        gaps = [
            _range(previous[1] + 1, following[0] - 1)
            for previous, following in zip(runs, runs[1:])
        ]

        endpoints.append({
            "agent_id": agent_id,
            "first_index": first,
            "last_index": last,
            "present_count": len(present),
            "leading_absent": first,
            "trailing_absent": len(series) - 1 - last,
            "span_count": len(spans),
            "gap_count": len(gaps),
            "spans": spans,
            "gaps": gaps,
        })

    return {
        "inputs": list(paths),
        "snapshot_count": len(series),
        "endpoints": endpoints,
    }


def _error(message: str) -> None:
    text = f"error: {message}\n"
    encoding = getattr(sys.stderr, "encoding", None) or "utf-8"
    sys.stderr.write(text.encode(encoding, errors="backslashreplace").decode(encoding))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="status_presence.py",
        usage="%(prog)s SNAPSHOT [SNAPSHOT ...]",
        description="Read-only presence report for locally saved AgentStatus schema v1 snapshots, in argument order.",
    )
    parser.add_argument("snapshots", nargs="*", metavar="SNAPSHOT", help="Snapshot JSON files in caller order")
    args = parser.parse_args(argv)
    if not args.snapshots:
        parser.error("at least one SNAPSHOT file is required")

    try:
        report = build_presence(args.snapshots)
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
