#!/usr/bin/env python3
"""Read-only visibility report for locally saved AgentStatus schema v1 snapshots.

The caller's argument order is the only order. Visibility is an observation,
not a judgment that a field was wrongly withheld, and seeing status is not
authority to reassign, take over, restart, or stop work.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

COMPARABLE_FIELDS: tuple[tuple[str, str], ...] = (
    ("availability", "effective"),
    ("availability", "since"),
    ("availability", "process"),
    ("availability", "hang_suspected"),
    ("progress", "phase"),
    ("progress", "step"),
    ("progress", "steps_total"),
)

COMPARABLE_FIELD_NAMES: tuple[str, ...] = tuple(
    f"{section}.{key}" for section, key in COMPARABLE_FIELDS
)


class InputError(ValueError):
    """An input cannot be read or does not have a usable snapshot shape."""


def _filter_withheld(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    result: list[str] = []
    for entry in raw:
        if not isinstance(entry, str):
            continue
        if entry.startswith("sensitive") or "sensitive." in entry:
            continue
        result.append(entry)
    return result


def _inspect_endpoint(item: Any, location: str) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise InputError(f"{location}: snapshot must be a JSON object")
    if not item:
        raise InputError(
            f"{location}: empty object {{}} (level 0 projection) is not a usable snapshot"
        )
    if "schema" in item:
        schema = item["schema"]
        if type(schema) is not int or schema != 1:
            raise InputError(f"{location}: unsupported schema (expected integer 1)")
    if "agent_id" not in item:
        raise InputError(f"{location}: missing required field 'agent_id'")
    agent_id = item["agent_id"]
    if not isinstance(agent_id, str) or not agent_id.strip():
        raise InputError(f"{location}: 'agent_id' must be a non-empty string")

    raw_level = item.get("level")
    level = raw_level if isinstance(raw_level, str) else None

    fields: dict[str, str] = {}
    for section, key in COMPARABLE_FIELDS:
        container = item.get(section)
        present = isinstance(container, dict) and key in container
        fields[f"{section}.{key}"] = "present" if present else "omitted"

    withheld = _filter_withheld(item.get("withheld"))

    return {
        "agent_id": agent_id,
        "level": level,
        "fields": fields,
        "withheld": withheld,
    }


def load_snapshot_visibility(source: str) -> list[dict[str, Any]]:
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
            raise InputError(
                f"{source}: empty object {{}} (level 0 projection) is not a usable snapshot"
            )
        if set(data) == {"agents"}:
            if not isinstance(data["agents"], list):
                raise InputError(
                    f"{source}: 'agents' must be a JSON array of snapshot objects"
                )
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

    seen: set[str] = set()
    endpoints: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        location = f"{source}[{index}]" if collection else source
        entry = _inspect_endpoint(item, location)
        agent_id = entry["agent_id"]
        if agent_id in seen:
            raise InputError(f"{source}: duplicate agent_id {agent_id!r}")
        seen.add(agent_id)
        endpoints.append(entry)

    endpoints.sort(key=lambda e: e["agent_id"])
    return endpoints


def build_visibility(paths: list[str]) -> dict[str, Any]:
    if not paths:
        raise ValueError("at least one snapshot file is required")

    snapshots: list[dict[str, Any]] = []
    by_agent: dict[str, dict[str, Any]] = {}

    for index, path in enumerate(paths):
        endpoints = load_snapshot_visibility(path)
        snapshots.append(
            {
                "index": index,
                "path": path,
                "endpoints": endpoints,
            }
        )
        for entry in endpoints:
            agent_id = entry["agent_id"]
            acc = by_agent.get(agent_id)
            if acc is None:
                acc = {
                    "agent_id": agent_id,
                    "positions": [],
                    "fields": {
                        name: {"present": 0, "omitted": 0}
                        for name in COMPARABLE_FIELD_NAMES
                    },
                }
                by_agent[agent_id] = acc
            acc["positions"].append(index)
            for name in COMPARABLE_FIELD_NAMES:
                state = entry["fields"][name]
                acc["fields"][name][state] += 1

    endpoint_summaries = [
        {
            "agent_id": acc["agent_id"],
            "positions": acc["positions"],
            "observation_count": len(acc["positions"]),
            "fields": acc["fields"],
        }
        for _, acc in sorted(by_agent.items())
    ]

    return {
        "inputs": list(paths),
        "snapshot_count": len(paths),
        "snapshots": snapshots,
        "endpoints": endpoint_summaries,
    }


def _error(message: str) -> None:
    text = f"error: {message}\n"
    encoding = getattr(sys.stderr, "encoding", None) or "utf-8"
    sys.stderr.write(text.encode(encoding, errors="backslashreplace").decode(encoding))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="status_visibility.py",
        usage="%(prog)s SNAPSHOT [SNAPSHOT ...]",
        description=(
            "Read-only visibility report for locally saved AgentStatus schema v1 "
            "snapshots, in argument order."
        ),
    )
    parser.add_argument(
        "snapshots",
        nargs="*",
        metavar="SNAPSHOT",
        help="Snapshot JSON files in caller order",
    )
    args = parser.parse_args(argv)
    if not args.snapshots:
        parser.error("at least one SNAPSHOT file is required")

    try:
        report = build_visibility(args.snapshots)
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
