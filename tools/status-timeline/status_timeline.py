#!/usr/bin/env python3
"""Read-only timeline of locally saved AgentStatus schema v1 snapshots.

The caller's argument order is the only order. Observations are not authority
to reassign work, and a difference is not itself an exception.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

FIELDS = (
    ("availability.effective", "availability", "effective"),
    ("availability.hang_suspected", "availability", "hang_suspected"),
    ("availability.process", "availability", "process"),
    ("availability.since", "availability", "since"),
    ("progress.phase", "progress", "phase"),
    ("progress.step", "progress", "step"),
    ("progress.steps_total", "progress", "steps_total"),
)

Snapshots = dict[str, dict[str, Any]]


class InputError(ValueError):
    """An input cannot be read or does not have a usable snapshot shape."""


def _project(item: Any, location: str) -> tuple[str, dict[str, Any]]:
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

    # Retain only the allowed fields and the structure needed to classify them.
    projected: dict[str, Any] = {}
    for block_name in ("availability", "progress"):
        if block_name in item:
            block = item[block_name]
            if isinstance(block, dict):
                projected[block_name] = {
                    key: block[key]
                    for _, parent, key in FIELDS
                    if parent == block_name and key in block
                }
            else:
                projected[block_name] = None
    return agent_id, projected


def load_snapshots(source: str) -> Snapshots:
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

    result: Snapshots = {}
    for index, item in enumerate(items):
        location = f"{source}[{index}]" if collection else source
        agent_id, projected = _project(item, location)
        if agent_id in result:
            raise InputError(f"{source}: duplicate agent_id {agent_id!r}")
        result[agent_id] = projected
    return result


def _values(snapshot: dict[str, Any]) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for field, parent, key in FIELDS:
        block = snapshot.get(parent)
        if isinstance(block, dict) and key in block:
            values[field] = block[key]
    return values


def _same(left: Any, right: Any) -> bool:
    return type(left) is type(right) and left == right


def compare_pair(before: Snapshots, after: Snapshots) -> dict[str, Any]:
    result: dict[str, Any] = {
        "appeared": sorted(after.keys() - before.keys()),
        "disappeared": sorted(before.keys() - after.keys()),
        "changed": [],
        "unchanged": [],
        "not_comparable": [],
    }
    for agent_id in sorted(before.keys() & after.keys()):
        left, right = before[agent_id], after[agent_id]
        details: list[str] = []
        for side, snapshot in (("earlier", left), ("later", right)):
            if not isinstance(snapshot.get("availability"), dict):
                details.append(f"{side} snapshot missing or invalid 'availability' object")
        for side, snapshot in (("earlier", left), ("later", right)):
            if "progress" in snapshot and not isinstance(snapshot["progress"], dict):
                details.append(f"{side} snapshot has invalid 'progress' object")

        left_values, right_values = _values(left), _values(right)
        changes: list[dict[str, Any]] = []
        unavailable: list[dict[str, Any]] = []
        compared = 0

        for field, _, _ in FIELDS:
            has_left = field in left_values
            has_right = field in right_values
            if has_left and has_right:
                a, b = left_values[field], right_values[field]
                if a is None or b is None:
                    unavailable.append({"field": field, "reason": "null_value"})
                else:
                    compared += 1
                    if not _same(a, b):
                        changes.append({"field": field, "before": a, "after": b})
            elif has_left:
                unavailable.append({"field": field, "present_in": "earlier", "omitted_in": "later"})
            elif has_right:
                unavailable.append({"field": field, "present_in": "later", "omitted_in": "earlier"})

        if changes:
            result["changed"].append({"agent_id": agent_id, "changes": changes})

        if details or unavailable or compared == 0:
            entry: dict[str, Any] = {"agent_id": agent_id}
            if details or (compared == 0 and not unavailable):
                entry["reason"] = "unusable_snapshot"
                entry["details"] = details or ["no comparable fields present in either snapshot"]
            else:
                entry["reason"] = "field_omitted_on_one_side"
            if unavailable:
                entry["fields"] = unavailable
            result["not_comparable"].append(entry)
        elif not changes:
            result["unchanged"].append(agent_id)
    return result


def build_timeline(paths: list[str]) -> dict[str, Any]:
    if len(paths) < 2:
        raise ValueError("at least two snapshot files are required")
    series = [load_snapshots(path) for path in paths]
    steps = []
    for index in range(len(series) - 1):
        step = {
            "from_index": index,
            "to_index": index + 1,
            "from_path": paths[index],
            "to_path": paths[index + 1],
        }
        step.update(compare_pair(series[index], series[index + 1]))
        steps.append(step)

    agent_ids = sorted({agent_id for snapshot in series for agent_id in snapshot})
    trails = []
    for agent_id in agent_ids:
        observations = []
        for index, snapshot in enumerate(series):
            if agent_id in snapshot:
                observations.append({
                    "index": index,
                    "present": True,
                    "fields": _values(snapshot[agent_id]),
                })
            else:
                observations.append({"index": index, "present": False})
        trails.append({"agent_id": agent_id, "observations": observations})

    return {
        "inputs": list(paths),
        "compared_fields": [field for field, _, _ in FIELDS],
        "steps": steps,
        "trails": trails,
    }


def _error(message: str) -> None:
    text = f"error: {message}\n"
    encoding = getattr(sys.stderr, "encoding", None) or "utf-8"
    sys.stderr.write(text.encode(encoding, errors="backslashreplace").decode(encoding))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="status_timeline.py",
        usage="%(prog)s SNAPSHOT SNAPSHOT [SNAPSHOT ...]",
        description="Read-only timeline of locally saved AgentStatus schema v1 snapshots, in argument order.",
    )
    parser.add_argument("snapshots", nargs="*", metavar="SNAPSHOT", help="Snapshot JSON files in timeline order")
    args = parser.parse_args(argv)
    if len(args.snapshots) < 2:
        parser.error("at least two SNAPSHOT files are required")

    try:
        report = build_timeline(args.snapshots)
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
