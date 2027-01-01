#!/usr/bin/env python3
"""status-stable: standalone read-only local plugin. Python 3 standard library only."""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from typing import Any

CHUNK_SIZE = 1024 * 1024
COMPARABLE_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("availability.effective", "availability", "effective"),
    ("availability.hang_suspected", "availability", "hang_suspected"),
    ("availability.process", "availability", "process"),
    ("availability.since", "availability", "since"),
    ("progress.phase", "progress", "phase"),
    ("progress.step", "progress", "step"),
    ("progress.steps_total", "progress", "steps_total"),
)


class InputError(ValueError):
    """An input cannot be read or does not have a usable snapshot shape."""


def _read_regular_file(path: str) -> bytes:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY)
    except FileNotFoundError:
        raise InputError(f"{path}: file not found") from None
    except OSError as exc:
        raise InputError(f"{path}: cannot open file: {exc.strerror}") from None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise InputError(f"{path}: not a regular file")
        chunks: list[bytes] = []
        while True:
            chunk = os.read(fd, CHUNK_SIZE)
            if not chunk:
                break
            chunks.append(chunk)
    except OSError as exc:
        raise InputError(f"{path}: cannot read file: {exc.strerror}") from None
    finally:
        os.close(fd)
    return b"".join(chunks)


def _extract_agent_id(item: Any, location: str) -> str:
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
    return agent_id


def load_snapshot_values(source: str) -> dict[str, Any]:
    raw = _read_regular_file(source)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputError(f"{source}: invalid UTF-8: {exc}") from None

    try:
        data = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise InputError(f"{source}: invalid JSON: {exc}") from None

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

    seen: set[str] = set()
    result: dict[str, Any] = {}
    for index, item in enumerate(items):
        location = f"{source}[{index}]" if collection else source
        agent_id = _extract_agent_id(item, location)
        if agent_id in seen:
            raise InputError(f"{source}: duplicate agent_id {agent_id!r}")
        seen.add(agent_id)
        fields: dict[str, Any] = {}
        for field_path, block_name, key_name in COMPARABLE_FIELDS:
            block = item.get(block_name)
            if isinstance(block, dict) and key_name in block:
                fields[field_path] = block[key_name]
        result[agent_id] = fields
    return result


def _meta(paths: list[str], loaded: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"index": index, "path": path, "agent_count": len(values)}
        for index, (path, values) in enumerate(zip(paths, loaded))
    ]


def _present(loaded: list[dict[str, Any]]) -> dict[str, list[int]]:
    positions: dict[str, list[int]] = {}
    for index, values in enumerate(loaded):
        for agent_id in values:
            positions.setdefault(agent_id, []).append(index)
    return positions


def _strict_equal(left: Any, right: Any) -> bool:
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_strict_equal(left[k], right[k]) for k in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(_strict_equal(a, b) for a, b in zip(left, right))
    return bool(left == right)


def build(paths: list[str]) -> dict[str, Any]:
    if not paths:
        raise ValueError("at least one snapshot file is required")
    loaded = [load_snapshot_values(path) for path in paths]
    positions = _present(loaded)
    groups: dict[str, list[dict[str, Any]]] = {"stable": [], "changed": [], "insufficient": []}
    for agent_id in sorted(positions):
        indexes = positions[agent_id]
        changed_fields: set[str] = set()
        changes: list[dict[str, Any]] = []
        not_comparable: list[dict[str, Any]] = []
        compared_count = 0
        for before_index, after_index in zip(indexes, indexes[1:]):
            before = loaded[before_index][agent_id]
            after = loaded[after_index][agent_id]
            for field_path, _, _ in COMPARABLE_FIELDS:
                in_before = field_path in before
                in_after = field_path in after
                detail: dict[str, Any] = {
                    "field": field_path,
                    "from_index": before_index,
                    "to_index": after_index,
                }
                if in_before and in_after:
                    compared_count += 1
                    if not _strict_equal(before[field_path], after[field_path]):
                        changed_fields.add(field_path)
                        changes.append(detail)
                elif in_before or in_after:
                    detail["reason"] = "omitted_in_later" if in_before else "omitted_in_earlier"
                    not_comparable.append(detail)
        entry: dict[str, Any] = {
            "agent_id": agent_id,
            "present_indexes": indexes,
            "appearance_count": len(indexes),
            "compared_field_count": compared_count,
            "not_comparable": not_comparable,
        }
        if len(indexes) == 1:
            groups["insufficient"].append(entry)
        elif changed_fields:
            entry["changed_fields"] = sorted(changed_fields)
            entry["changes"] = changes
            groups["changed"].append(entry)
        else:
            groups["stable"].append(entry)
    return {
        "inputs": list(paths),
        "snapshots": _meta(paths, loaded),
        "compared_fields": [item[0] for item in COMPARABLE_FIELDS],
        **groups,
        "summary": {
            "snapshot_count": len(paths),
            "distinct_agent_count": len(positions),
            "stable_count": len(groups["stable"]),
            "changed_count": len(groups["changed"]),
            "insufficient_count": len(groups["insufficient"]),
        },
    }


def _error(message: str) -> None:
    text = f"error: {message}\n"
    encoding = getattr(sys.stderr, "encoding", None) or "utf-8"
    sys.stderr.write(text.encode(encoding, errors="backslashreplace").decode(encoding))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="status_stable.py",
        usage="%(prog)s SNAPSHOT [SNAPSHOT ...]",
        description="status-stable read-only local report.",
    )
    parser.add_argument("paths", nargs="*", metavar="SNAPSHOT")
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
    except (OSError, ValueError, RecursionError) as exc:
        _error(str(exc))
        return 1

    sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
