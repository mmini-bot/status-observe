#!/usr/bin/env python3
"""Unit and CLI tests for status_diff.py."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT_PATH = Path(__file__).resolve().parent / "status_diff.py"
SAMPLES_DIR = Path(__file__).resolve().parent / "samples"


def make_snapshot(
    agent_id: str = "agent-1",
    *,
    schema: object = 1,
    level: str = "progress",
    effective: str = "busy",
    since: str = "2026-12-27T10:14:03Z",
    process: str | None = "running",
    hang_suspected: bool | None = False,
    heartbeat_age_ms: int | None = 1200,
    phase: str | None = "testing",
    step: int | None = 3,
    steps_total: int | None = 10,
    last_progress_age_ms: int | None = 4500,
    include_progress_block: bool = True,
    runtime: dict[str, object] | None = None,
    sensitive: dict[str, object] | None = None,
) -> dict[str, object]:
    avail: dict[str, object] = {
        "effective": effective,
        "since": since,
    }
    if process is not None:
        avail["process"] = process
    if hang_suspected is not None:
        avail["hang_suspected"] = hang_suspected
    if heartbeat_age_ms is not None:
        avail["heartbeat_age_ms"] = heartbeat_age_ms

    snap: dict[str, object] = {
        "agent_id": agent_id,
        "availability": avail,
        "level": level,
        "withheld": [],
    }
    if schema is not None:
        snap["schema"] = schema

    if include_progress_block:
        progress: dict[str, object] = {}
        if phase is not None:
            progress["phase"] = phase
        if step is not None:
            progress["step"] = step
        if steps_total is not None:
            progress["steps_total"] = steps_total
        if last_progress_age_ms is not None:
            progress["last_progress_age_ms"] = last_progress_age_ms
        snap["progress"] = progress

    if runtime is not None:
        snap["runtime"] = runtime
    if sensitive is not None:
        snap["sensitive"] = sensitive

    return snap


class StatusDiffCLITests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write_json(self, name: str, data: object) -> Path:
        path = self.tmp_dir / name
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return path

    def run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT_PATH), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_identical_snapshots(self) -> None:
        snap = make_snapshot("agent-a")
        p1 = self.write_json("earlier.json", snap)
        p2 = self.write_json("later.json", snap)

        res = self.run_cli(str(p1), str(p2))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stderr, "")
        report = json.loads(res.stdout)
        self.assertEqual(report["appeared"], [])
        self.assertEqual(report["disappeared"], [])
        self.assertEqual(report["changed"], [])
        self.assertEqual(report["unchanged"], ["agent-a"])
        self.assertEqual(report["not_comparable"], [])

    def test_effective_change_exits_zero(self) -> None:
        s1 = make_snapshot("agent-a", effective="busy", since="2026-12-27T10:00:00Z")
        s2 = make_snapshot("agent-a", effective="stalled", since="2026-12-27T10:05:00Z")
        p1 = self.write_json("earlier.json", s1)
        p2 = self.write_json("later.json", s2)

        res = self.run_cli(str(p1), str(p2))
        self.assertEqual(res.returncode, 0, res.stderr)
        report = json.loads(res.stdout)
        self.assertEqual(report["unchanged"], [])
        self.assertEqual(report["not_comparable"], [])
        self.assertEqual(
            report["changed"],
            [
                {
                    "agent_id": "agent-a",
                    "changes": [
                        {
                            "field": "availability.effective",
                            "before": "busy",
                            "after": "stalled",
                        },
                        {
                            "field": "availability.since",
                            "before": "2026-12-27T10:00:00Z",
                            "after": "2026-12-27T10:05:00Z",
                        },
                    ],
                }
            ],
        )

    def test_appeared_and_disappeared_sorted(self) -> None:
        earlier = [
            make_snapshot("agent-z"),
            make_snapshot("agent-b"),
            make_snapshot("agent-m"),
        ]
        later = [
            make_snapshot("agent-y"),
            make_snapshot("agent-m"),
            make_snapshot("agent-a"),
        ]
        p1 = self.write_json("earlier.json", earlier)
        p2 = self.write_json("later.json", later)

        res = self.run_cli(str(p1), str(p2))
        self.assertEqual(res.returncode, 0, res.stderr)
        report = json.loads(res.stdout)
        self.assertEqual(report["appeared"], ["agent-a", "agent-y"])
        self.assertEqual(report["disappeared"], ["agent-b", "agent-z"])
        self.assertEqual(report["unchanged"], ["agent-m"])
        self.assertEqual(report["changed"], [])
        self.assertEqual(report["not_comparable"], [])

    def test_array_and_agents_wrapper_inputs(self) -> None:
        s1_a = make_snapshot("agent-1", effective="available")
        s1_b = make_snapshot("agent-2", step=1, steps_total=5)
        s2_a = make_snapshot("agent-1", effective="available")
        s2_b = make_snapshot("agent-2", step=2, steps_total=5)

        p1 = self.write_json("earlier.json", [s1_b, s1_a])
        p2 = self.write_json("later.json", {"agents": [s2_b, s2_a]})

        res = self.run_cli(str(p1), str(p2))
        self.assertEqual(res.returncode, 0, res.stderr)
        report = json.loads(res.stdout)
        self.assertEqual(report["unchanged"], ["agent-1"])
        self.assertEqual(
            report["changed"],
            [
                {
                    "agent_id": "agent-2",
                    "changes": [
                        {"field": "progress.step", "before": 1, "after": 2},
                    ],
                }
            ],
        )

    def test_lower_permission_omitting_progress_is_not_comparable_not_changed(self) -> None:
        level1 = make_snapshot(
            "agent-7f3a",
            level="presence",
            effective="busy",
            since="2026-12-27T10:14:03Z",
            process=None,
            hang_suspected=None,
            heartbeat_age_ms=None,
            include_progress_block=False,
        )
        level2 = make_snapshot(
            "agent-7f3a",
            level="progress",
            effective="busy",
            since="2026-12-27T10:14:03Z",
            process="running",
            hang_suspected=False,
            phase="testing",
            step=14,
            steps_total=20,
        )
        p1 = self.write_json("earlier.json", level1)
        p2 = self.write_json("later.json", level2)

        res = self.run_cli(str(p1), str(p2))
        self.assertEqual(res.returncode, 0, res.stderr)
        report = json.loads(res.stdout)
        self.assertEqual(report["changed"], [])
        self.assertEqual(report["unchanged"], [])
        self.assertEqual(len(report["not_comparable"]), 1)
        nc = report["not_comparable"][0]
        self.assertEqual(nc["agent_id"], "agent-7f3a")
        self.assertEqual(nc["reason"], "field_omitted_on_one_side")
        omitted_fields = [f["field"] for f in nc["fields"]]
        self.assertEqual(
            omitted_fields,
            [
                "availability.hang_suspected",
                "availability.process",
                "progress.phase",
                "progress.step",
                "progress.steps_total",
            ],
        )
        for item in nc["fields"]:
            self.assertEqual(item["omitted_in"], "earlier")
            self.assertEqual(item["present_in"], "later")

    def test_volatile_only_difference_is_unchanged(self) -> None:
        s1 = make_snapshot(
            "agent-v",
            level="runtime",
            heartbeat_age_ms=100,
            last_progress_age_ms=500,
            runtime={"rss_bytes": 100_000_000, "pid": 1111, "host": "node-1"},
        )
        s2 = make_snapshot(
            "agent-v",
            level="runtime",
            heartbeat_age_ms=99999,
            last_progress_age_ms=88888,
            runtime={"rss_bytes": 999_000_000, "pid": 2222, "host": "node-2"},
        )
        p1 = self.write_json("earlier.json", s1)
        p2 = self.write_json("later.json", s2)

        res = self.run_cli(str(p1), str(p2))
        self.assertEqual(res.returncode, 0, res.stderr)
        report = json.loads(res.stdout)
        self.assertEqual(report["unchanged"], ["agent-v"])
        self.assertEqual(report["changed"], [])
        self.assertEqual(report["not_comparable"], [])

    def test_sensitive_fields_never_leaked(self) -> None:
        secret_a = "TOP_SECRET_SUMMARY_ALPHA"
        secret_b = "TOP_SECRET_SUMMARY_BETA"
        secret_op = "SECRET_OPERATOR_NAME"
        secret_item = "PRIVATE-TICKET-999"

        s1 = make_snapshot(
            "agent-s",
            level="holder",
            effective="busy",
            sensitive={
                "conversation_summary": secret_a,
                "operator": secret_op,
                "work_items": [secret_item],
            },
        )
        s2 = make_snapshot(
            "agent-s",
            level="holder",
            effective="available",
            sensitive={
                "conversation_summary": secret_b,
                "operator": "ANOTHER_SECRET_OP",
                "work_items": ["PRIVATE-TICKET-1000"],
            },
        )
        p1 = self.write_json("earlier.json", s1)
        p2 = self.write_json("later.json", s2)

        res = self.run_cli(str(p1), str(p2))
        self.assertEqual(res.returncode, 0, res.stderr)
        for token in (
            secret_a,
            secret_b,
            secret_op,
            secret_item,
            "ANOTHER_SECRET_OP",
            "PRIVATE-TICKET-1000",
            "conversation_summary",
            "work_items",
            "sensitive",
        ):
            self.assertNotIn(token, res.stdout)

    def test_duplicate_agent_id_fails_exit_1(self) -> None:
        dup = [make_snapshot("agent-dup"), make_snapshot("agent-dup")]
        p1 = self.write_json("earlier.json", dup)
        p2 = self.write_json("later.json", make_snapshot("agent-dup"))

        res = self.run_cli(str(p1), str(p2))
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout, "")
        self.assertIn("duplicate agent_id", res.stderr)

    def test_schema_not_one_fails_exit_1(self) -> None:
        for bad_schema in (2, 0, "1", True, None):
            with self.subTest(bad_schema=bad_schema):
                s1 = make_snapshot("agent-1")
                s1["schema"] = bad_schema
                s2 = make_snapshot("agent-1")
                p1 = self.write_json("earlier.json", s1)
                p2 = self.write_json("later.json", s2)

                res = self.run_cli(str(p1), str(p2))
                self.assertEqual(res.returncode, 1)
                self.assertEqual(res.stdout, "")
                self.assertIn("schema", res.stderr)

    def test_empty_object_level_0_fails_exit_1(self) -> None:
        p1 = self.write_json("earlier.json", {})
        p2 = self.write_json("later.json", make_snapshot("agent-1"))

        res = self.run_cli(str(p1), str(p2))
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout, "")
        self.assertIn("empty object", res.stderr)

        # Also reject {} inside an array
        p1_arr = self.write_json("earlier_arr.json", [{}])
        res2 = self.run_cli(str(p1_arr), str(p2))
        self.assertEqual(res2.returncode, 1)
        self.assertEqual(res2.stdout, "")
        self.assertIn("empty object", res2.stderr)

    def test_missing_agent_id_fails_exit_1(self) -> None:
        bad = make_snapshot("agent-1")
        del bad["agent_id"]
        p1 = self.write_json("earlier.json", bad)
        p2 = self.write_json("later.json", make_snapshot("agent-1"))

        res = self.run_cli(str(p1), str(p2))
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout, "")
        self.assertIn("agent_id", res.stderr)

    def test_invalid_json_fails_exit_1(self) -> None:
        p1 = self.tmp_dir / "broken.json"
        p1.write_text("{not valid json", encoding="utf-8")
        p2 = self.write_json("later.json", make_snapshot("agent-1"))

        res = self.run_cli(str(p1), str(p2))
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout, "")
        self.assertIn("invalid JSON", res.stderr)

    def test_invalid_top_level_shape_fails_exit_1(self) -> None:
        p1 = self.write_json("bad_shape.json", {"agents": "not-a-list"})
        p2 = self.write_json("later.json", make_snapshot("agent-1"))

        res = self.run_cli(str(p1), str(p2))
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout, "")
        self.assertNotEqual(res.stderr.strip(), "")

    def test_usage_error_exits_2(self) -> None:
        res = self.run_cli()
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")

    def test_inputs_unchanged_after_run(self) -> None:
        p1 = self.write_json("earlier.json", make_snapshot("agent-1", effective="busy"))
        p2 = self.write_json("later.json", make_snapshot("agent-1", effective="available"))
        before_bytes_1 = p1.read_bytes()
        before_bytes_2 = p2.read_bytes()

        res = self.run_cli(str(p1), str(p2))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(p1.read_bytes(), before_bytes_1)
        self.assertEqual(p2.read_bytes(), before_bytes_2)

    def test_golden_samples_if_present(self) -> None:
        l1 = SAMPLES_DIR / "snapshot-level-1.json"
        l2 = SAMPLES_DIR / "snapshot-level-2.json"
        l4 = SAMPLES_DIR / "snapshot-level-4.json"
        gone = SAMPLES_DIR / "snapshot-gone-level-4.json"
        self.assertTrue(l1.is_file() and l2.is_file() and l4.is_file() and gone.is_file())

        # Level 1 vs Level 2 -> not_comparable, not changed
        res1 = self.run_cli(str(l1), str(l2))
        self.assertEqual(res1.returncode, 0, res1.stderr)
        rep1 = json.loads(res1.stdout)
        self.assertEqual(rep1["changed"], [])
        self.assertEqual(rep1["unchanged"], [])
        self.assertEqual(len(rep1["not_comparable"]), 1)

        # Level 4 busy vs Level 4 gone -> changed (effective + process), no sensitive leaked
        res2 = self.run_cli(str(l4), str(gone))
        self.assertEqual(res2.returncode, 0, res2.stderr)
        rep2 = json.loads(res2.stdout)
        self.assertEqual(
            rep2["changed"],
            [
                {
                    "agent_id": "agent-7f3a",
                    "changes": [
                        {"field": "availability.effective", "before": "busy", "after": "gone"},
                        {"field": "availability.process", "before": "running", "after": "gone"},
                    ],
                }
            ],
        )
        self.assertNotIn("Refactoring the parser module", res2.stdout)
        self.assertNotIn("on-call operator name", res2.stdout)
        self.assertNotIn("issue#123", res2.stdout)


if __name__ == "__main__":
    unittest.main()
