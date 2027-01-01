#!/usr/bin/env python3
"""status-progress-track: standalone read-only local plugin. Python 3 standard library only."""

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


def load_snapshot_progress(source: str) -> dict[str, str | None]:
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
    result: dict[str, str | None] = {}
    for index, item in enumerate(items):
        location = f"{source}[{index}]" if collection else source
        agent_id = _extract_agent_id(item, location)
        if agent_id in seen:
            raise InputError(f"{source}: duplicate agent_id {agent_id!r}")
        seen.add(agent_id)
        progress = item.get("progress")
        phase = progress.get("phase") if isinstance(progress, dict) else None
        result[agent_id] = phase if isinstance(phase, str) else None
    return result


def build(paths: list[str]) -> dict[str, Any]:
    if not paths:
        raise ValueError("at least one snapshot file is required")
    tracks: dict[str, list[dict[str, Any]]] = {}
    for index, path in enumerate(paths):
        for agent_id, phase in load_snapshot_progress(path).items():
            tracks.setdefault(agent_id, []).append({
                "index": index,
                "phase": phase,
                "phase_is_string": isinstance(phase, str),
            })

    endpoints: list[dict[str, Any]] = []
    for agent_id in sorted(tracks):
        appearances = tracks[agent_id]
        steps = [
            {
                "from_index": previous["index"],
                "to_index": current["index"],
                "status": (
                    "unknown" if not previous["phase_is_string"] or not current["phase_is_string"]
                    else "changed" if previous["phase"] != current["phase"]
                    else "unchanged"
                ),
            }
            for previous, current in zip(appearances, appearances[1:])
        ]
        changes: list[dict[str, Any]] = []
        unknown: list[dict[str, Any]] = []
        unchanged = 0
        for previous, current in zip(appearances, appearances[1:]):
            if not previous["phase_is_string"] or not current["phase_is_string"]:
                if not previous["phase_is_string"] and not current["phase_is_string"]:
                    reason = "both_phases_not_string"
                elif not previous["phase_is_string"]:
                    reason = "previous_phase_not_string"
                else:
                    reason = "current_phase_not_string"
                unknown.append({
                    "from_index": previous["index"],
                    "to_index": current["index"],
                    "reason": reason,
                })
            elif previous["phase"] != current["phase"]:
                changes.append({
                    "from_index": previous["index"],
                    "to_index": current["index"],
                    "before": previous["phase"],
                    "after": current["phase"],
                })
            else:
                unchanged += 1
        string_count = sum(1 for a in appearances if a["phase_is_string"])
        endpoints.append({
            "agent_id": agent_id,
            "appearances": appearances,
                "steps": steps,
            "changes": changes,
            "unknown_steps": unknown,
            "summary": {
                "appearance_count": len(appearances),
                "string_phase_count": string_count,
                "non_string_phase_count": len(appearances) - string_count,
                "change_count": len(changes),
                "unknown_step_count": len(unknown),
                "unchanged_step_count": unchanged,
            },
        })
    keys = (
        "appearance_count",
        "string_phase_count",
        "non_string_phase_count",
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
        prog="status_progress_track.py",
        usage="%(prog)s SNAPSHOT [SNAPSHOT ...]",
        description="status-progress-track read-only local report.",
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
