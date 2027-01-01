#!/usr/bin/env python3
"""Read-only comparison of two locally saved AgentStatus (schema v1) snapshots.

This tool reports objective differences between two local snapshot files.
It makes no judgement that a difference is an exception, a failure of duty,
or grounds to reassign work. Seeing a state is not authority to reassign.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

# Strictly the 7 comparable non-volatile fields from AgentStatus schema v1.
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
    """Raised when an input file cannot be read or fails schema/shape validation."""


def _is_int_one(value: Any) -> bool:
    """Return True iff value is the integer 1 (rejects bool, float, str, None)."""
    return type(value) is int and value == 1


def _strict_equal(left: Any, right: Any) -> bool:
    """Compare JSON values with strict type equality (e.g. False != 0, True != 1)."""
    return type(left) is type(right) and left == right


def _validate_snapshot(item: Any, source: str, index: int | None = None) -> tuple[str, dict[str, Any]]:
    loc = f"{source}" if index is None else f"{source}[{index}]"
    if not isinstance(item, dict):
        raise InputError(f"{loc}: snapshot must be a JSON object")
    if len(item) == 0:
        raise InputError(f"{loc}: empty object {{}} (level 0 projection) is not a usable snapshot")

    if "schema" in item and not _is_int_one(item["schema"]):
        raise InputError(
            f"{loc}: unsupported schema value {item['schema']!r} (expected integer 1)"
        )

    if "agent_id" not in item:
        raise InputError(f"{loc}: missing required field 'agent_id'")
    agent_id = item["agent_id"]
    if not isinstance(agent_id, str) or agent_id.strip() == "":
        raise InputError(f"{loc}: 'agent_id' must be a non-empty string")

    return agent_id, item


def load_snapshots(path: Path) -> dict[str, dict[str, Any]]:
    """Load and validate snapshots from a local JSON file, keyed by agent_id."""
    source = str(path)
    try:
        raw_text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise InputError(f"{source}: failed to read file: {exc}") from exc

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise InputError(f"{source}: invalid JSON: {exc}") from exc

    items: list[Any]
    is_collection = False

    if isinstance(data, list):
        items = data
        is_collection = True
    elif isinstance(data, dict):
        if len(data) == 0:
            raise InputError(f"{source}: empty object {{}} (level 0 projection) is not a usable snapshot")
        if set(data.keys()) == {"agents"}:
            agents_val = data["agents"]
            if not isinstance(agents_val, list):
                raise InputError(f"{source}: 'agents' must be a JSON array of snapshot objects")
            items = agents_val
            is_collection = True
        elif "agents" in data and "agent_id" not in data:
            raise InputError(
                f"{source}: unsupported wrapper object shape; expected a snapshot object, "
                'a JSON array of snapshots, or {"agents": [...]}'
            )
        else:
            items = [data]
            is_collection = False
    else:
        raise InputError(
            f"{source}: unsupported top-level JSON shape; expected a snapshot object, "
            'a JSON array of snapshots, or {"agents": [...]}'
        )

    by_id: dict[str, dict[str, Any]] = {}
    for idx, item in enumerate(items):
        agent_id, snap = _validate_snapshot(item, source, idx if is_collection else None)
        if agent_id in by_id:
            raise InputError(f"{source}: duplicate agent_id {agent_id!r}")
        by_id[agent_id] = snap

    return by_id


def compare_snapshots(
    earlier: dict[str, dict[str, Any]],
    later: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Compare two validated maps of {agent_id: snapshot} and return a sorted report."""
    earlier_ids = set(earlier.keys())
    later_ids = set(later.keys())

    appeared = sorted(later_ids - earlier_ids)
    disappeared = sorted(earlier_ids - later_ids)
    common_ids = sorted(earlier_ids & later_ids)

    changed: list[dict[str, Any]] = []
    unchanged: list[str] = []
    not_comparable: list[dict[str, Any]] = []

    for agent_id in common_ids:
        snap_before = earlier[agent_id]
        snap_after = later[agent_id]

        unusable_details: list[str] = []
        avail_before = snap_before.get("availability")
        avail_after = snap_after.get("availability")
        if not isinstance(avail_before, dict):
            unusable_details.append("earlier snapshot missing or invalid 'availability' object")
        if not isinstance(avail_after, dict):
            unusable_details.append("later snapshot missing or invalid 'availability' object")

        if "progress" in snap_before and not isinstance(snap_before.get("progress"), dict):
            unusable_details.append("earlier snapshot has invalid 'progress' object")
        if "progress" in snap_after and not isinstance(snap_after.get("progress"), dict):
            unusable_details.append("later snapshot has invalid 'progress' object")

        field_changes: list[dict[str, Any]] = []
        uncomparable_fields: list[dict[str, Any]] = []
        compared_count = 0

        for field_path, block_name, key_name in COMPARABLE_FIELDS:
            block_before = snap_before.get(block_name)
            block_after = snap_after.get(block_name)
            before_dict = block_before if isinstance(block_before, dict) else None
            after_dict = block_after if isinstance(block_after, dict) else None

            in_before = before_dict is not None and key_name in before_dict
            in_after = after_dict is not None and key_name in after_dict

            if in_before and in_after:
                val_before = before_dict[key_name]  # type: ignore[index]
                val_after = after_dict[key_name]  # type: ignore[index]
                if val_before is None or val_after is None:
                    uncomparable_fields.append(
                        {
                            "field": field_path,
                            "reason": "null_value",
                        }
                    )
                else:
                    compared_count += 1
                    if not _strict_equal(val_before, val_after):
                        field_changes.append(
                            {
                                "field": field_path,
                                "before": val_before,
                                "after": val_after,
                            }
                        )
            elif in_before and not in_after:
                uncomparable_fields.append(
                    {
                        "field": field_path,
                        "present_in": "earlier",
                        "omitted_in": "later",
                    }
                )
            elif in_after and not in_before:
                uncomparable_fields.append(
                    {
                        "field": field_path,
                        "present_in": "later",
                        "omitted_in": "earlier",
                    }
                )

        if field_changes:
            changed.append(
                {
                    "agent_id": agent_id,
                    "changes": field_changes,
                }
            )

        if unusable_details or uncomparable_fields or compared_count == 0:
            entry: dict[str, Any] = {"agent_id": agent_id}
            if unusable_details or (compared_count == 0 and not uncomparable_fields):
                entry["reason"] = "unusable_snapshot"
                entry["details"] = (
                    unusable_details
                    if unusable_details
                    else ["no comparable fields present in either snapshot"]
                )
            else:
                entry["reason"] = "field_omitted_on_one_side"
            if uncomparable_fields:
                entry["fields"] = uncomparable_fields
            not_comparable.append(entry)
        elif not field_changes:
            unchanged.append(agent_id)

    return {
        "compared_fields": [item[0] for item in COMPARABLE_FIELDS],
        "appeared": appeared,
        "disappeared": disappeared,
        "changed": changed,
        "unchanged": unchanged,
        "not_comparable": not_comparable,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="status_diff.py",
        description=(
            "Read-only comparison of two locally saved AgentStatus (schema v1) "
            "snapshot files. Reports differences without making operational judgements."
        ),
    )
    parser.add_argument("earlier", help="Path to the earlier snapshot JSON file")
    parser.add_argument("later", help="Path to the later snapshot JSON file")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        earlier = load_snapshots(Path(args.earlier))
        later = load_snapshots(Path(args.later))
    except InputError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 1

    report = compare_snapshots(earlier, later)
    sys.stdout.write(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
