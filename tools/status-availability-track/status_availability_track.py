#!/usr/bin/env python3
"""status-availability-track: standalone read-only local plugin. Python 3 standard library only."""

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


def load_snapshot_availability(source: str) -> dict[str, str | None]:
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

    result: dict[str, str | None] = {}
    for index, item in enumerate(items):
        location = f"{source}[{index}]" if collection else source
        agent_id = _endpoint(item, location)
        if agent_id in result:
            raise InputError(f"{source}: duplicate agent_id {agent_id!r}")
        availability = item.get("availability")
        raw_effective = availability.get("effective") if isinstance(availability, dict) else None
        result[agent_id] = raw_effective if isinstance(raw_effective, str) else None
    return result


def build(paths: list[str]) -> dict[str, Any]:
    if not paths:
        raise ValueError("at least one snapshot file is required")
    tracks: dict[str, list[dict[str, Any]]] = {}
    for index, path in enumerate(paths):
        for agent_id, effective in load_snapshot_availability(path).items():
            tracks.setdefault(agent_id, []).append({
                "index": index,
                "effective": effective,
                "effective_is_string": isinstance(effective, str),
            })

    endpoints: list[dict[str, Any]] = []
    for agent_id in sorted(tracks):
        appearances = tracks[agent_id]
        changes: list[dict[str, Any]] = []
        unknown: list[dict[str, Any]] = []
        unchanged = 0
        for previous, current in zip(appearances, appearances[1:]):
            if not previous["effective_is_string"] or not current["effective_is_string"]:
                if not previous["effective_is_string"] and not current["effective_is_string"]:
                    reason = "both_effectives_not_string"
                elif not previous["effective_is_string"]:
                    reason = "previous_effective_not_string"
                else:
                    reason = "current_effective_not_string"
                unknown.append({
                    "from_index": previous["index"],
                    "to_index": current["index"],
                    "reason": reason,
                })
            elif previous["effective"] != current["effective"]:
                changes.append({
                    "from_index": previous["index"],
                    "to_index": current["index"],
                    "before": previous["effective"],
                    "after": current["effective"],
                })
            else:
                unchanged += 1
        string_count = sum(1 for a in appearances if a["effective_is_string"])
        endpoints.append({
            "agent_id": agent_id,
            "appearances": appearances,
            "changes": changes,
            "unknown_steps": unknown,
            "summary": {
                "appearance_count": len(appearances),
                "string_effective_count": string_count,
                "non_string_effective_count": len(appearances) - string_count,
                "change_count": len(changes),
                "unknown_step_count": len(unknown),
                "unchanged_step_count": unchanged,
            },
        })
    keys = (
        "appearance_count",
        "string_effective_count",
        "non_string_effective_count",
        "change_count",
        "unknown_step_count",
        "unchanged_step_count",
    )
    return {
        "inputs": list(paths),
        "snapshot_count": len(paths),
        "endpoints": endpoints,
        "summary": {
            "distinct_agent_count": len(endpoints),
            **{key: sum(e["summary"][key] for e in endpoints) for key in keys},
        },
    }


def _error(message: str) -> None:
    text = f"error: {message}\n"
    encoding = getattr(sys.stderr, "encoding", None) or "utf-8"
    sys.stderr.write(text.encode(encoding, errors="backslashreplace").decode(encoding))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog='status_availability_track.py',
        usage="%(prog)s " + 'SNAPSHOT [SNAPSHOT ...]',
        description='status-availability-track read-only local report.',
    )
    parser.add_argument("paths", nargs="*", metavar='SNAPSHOT')
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 0 if exc.code in (0, None) else 2
    if len(args.paths) < 1:
        _error("at least 1 input argument(s) required")
        return 2
    try:
        report = build(args.paths)
        output = json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        try:
            output.encode(encoding)
        except UnicodeEncodeError:
            output = json.dumps(report, indent=2, ensure_ascii=True, sort_keys=True) + "\n"
    except (InputError, OSError, ValueError, RecursionError) as exc:
        _error(str(exc))
        return 1

    sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
