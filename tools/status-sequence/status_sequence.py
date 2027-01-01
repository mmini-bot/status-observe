#!/usr/bin/env python3
"""status-sequence: standalone read-only local plugin. Python 3 standard library only."""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from typing import Any

CHUNK_SIZE = 1024 * 1024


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
        result[agent_id] = None
    return result


def _meta(paths: list[str], loaded: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"index": index, "path": path, "agent_count": len(values)}
        for index, (path, values) in enumerate(zip(paths, loaded))
    ]


def build(paths: list[str]) -> dict[str, Any]:
    if len(paths) < 2:
        raise ValueError("at least two snapshot files are required")
    loaded = [load_snapshot_values(path) for path in paths]
    pairs: list[dict[str, Any]] = []
    totals = {"retained": 0, "appeared": 0, "disappeared": 0}
    different = 0
    for index in range(len(paths) - 1):
        earlier = set(loaded[index])
        later = set(loaded[index + 1])
        lists = {
            "retained": sorted(earlier & later),
            "appeared": sorted(later - earlier),
            "disappeared": sorted(earlier - later),
        }
        counts = {key: len(value) for key, value in lists.items()}
        for key in totals:
            totals[key] += counts[key]
        if lists["appeared"] or lists["disappeared"]:
            different += 1
        pairs.append({
            "earlier_index": index,
            "later_index": index + 1,
            "earlier_path": paths[index],
            "later_path": paths[index + 1],
            **lists,
            "counts": counts,
        })
    return {
        "inputs": list(paths),
        "snapshots": _meta(paths, loaded),
        "pairs": pairs,
        "summary": {
            "snapshot_count": len(paths),
            "pair_count": len(pairs),
            "retained_count": totals["retained"],
            "appeared_count": totals["appeared"],
            "disappeared_count": totals["disappeared"],
            "different_pair_count": different,
        },
    }


def _error(message: str) -> None:
    text = f"error: {message}\n"
    encoding = getattr(sys.stderr, "encoding", None) or "utf-8"
    sys.stderr.write(text.encode(encoding, errors="backslashreplace").decode(encoding))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="status_sequence.py",
        usage="%(prog)s SNAPSHOT SNAPSHOT [SNAPSHOT ...]",
        description="status-sequence read-only local report.",
    )
    parser.add_argument("paths", nargs="*", metavar="SNAPSHOT")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 0 if exc.code in (0, None) else 2
    if len(args.paths) < 2:
        _error("at least 2 input argument(s) required")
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
