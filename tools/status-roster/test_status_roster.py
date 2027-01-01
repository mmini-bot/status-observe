#!/usr/bin/env python3
"""Tests for status-roster."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent / "status_roster.py"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class StatusRosterTests(unittest.TestCase):
    def test_all_accepted_shapes_and_gone_and_no_sensitive_leak(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            s0 = Path(tmp) / "single.json"
            s1 = Path(tmp) / "array.json"
            s2 = Path(tmp) / "wrapped.json"
            s3 = Path(tmp) / "both_keys.json"

            c0 = json.dumps({
                "schema": 1,
                "agent_id": "alpha",
                "availability": {"effective": "gone"},
                "runtime": {"pid": 99999, "started_at": "2027-01-01T00:00:00Z"},
                "sensitive": {"secret_token": "DO_NOT_LEAK_TOKEN"},
            })
            s0.write_text(c0, encoding="utf-8")
            s1.write_text(json.dumps([
                {"agent_id": "beta"},
                {"schema": 1, "agent_id": "alpha"},
            ]), encoding="utf-8")
            s2.write_text(json.dumps({"agents": [{"agent_id": "gamma"}]}), encoding="utf-8")
            # Object with both agent_id and agents is a single snapshot
            s3.write_text(json.dumps({"agent_id": "delta", "agents": []}), encoding="utf-8")

            res = run_cli(str(s0), str(s1), str(s2), str(s3))
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertNotIn("DO_NOT_LEAK_TOKEN", res.stdout)
            self.assertNotIn("99999", res.stdout)
            self.assertNotIn("started_at", res.stdout)
            self.assertNotIn("gone", res.stdout)

            data = json.loads(res.stdout)
            self.assertEqual(data["snapshot_count"], 4)
            self.assertEqual(data["snapshots"][0]["agents"], ["alpha"])
            self.assertEqual(data["snapshots"][1]["agents"], ["alpha", "beta"])
            self.assertEqual(data["snapshots"][2]["agents"], ["gamma"])
            self.assertEqual(data["snapshots"][3]["agents"], ["delta"])
            by_id = {e["agent_id"]: e for e in data["endpoints"]}
            self.assertEqual(by_id["alpha"], {"agent_id": "alpha", "appearance_count": 2, "positions": [0, 1]})
            self.assertEqual(data["summary"], {
                "snapshot_count": 4,
                "distinct_agent_count": 4,
                "total_appearances": 5,
            })
            # Input file unchanged
            self.assertEqual(s0.read_text(encoding="utf-8"), c0)

    def test_empty_collections_allowed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            a = Path(tmp) / "empty_arr.json"
            b = Path(tmp) / "empty_wrap.json"
            a.write_text("[]", encoding="utf-8")
            b.write_text('{"agents": []}', encoding="utf-8")
            res = run_cli(str(a), str(b))
            self.assertEqual(res.returncode, 0, res.stderr)
            data = json.loads(res.stdout)
            self.assertEqual(data["endpoints"], [])
            self.assertEqual(data["snapshots"][0]["agent_count"], 0)
            self.assertEqual(data["snapshots"][1]["agent_count"], 0)

    def test_rejects_empty_object_and_bad_schema_and_blank_id(self) -> None:
        cases = [
            "{}",
            '{"agent_id": "a", "schema": 2}',
            '{"agent_id": "a", "schema": true}',
            '{"agent_id": "a", "schema": "1"}',
            '{"agent_id": "   "}',
            '{"schema": 1}',
            '{"agents": [], "extra": 1}',
            '{"agents": "not-a-list"}',
            "123",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for idx, payload in enumerate(cases):
                p = Path(tmp) / f"bad_{idx}.json"
                p.write_text(payload, encoding="utf-8")
                res = run_cli(str(p))
                self.assertEqual(res.returncode, 1, f"case {idx} ({payload}) should exit 1")
                self.assertEqual(res.stdout, "")

    def test_rejects_duplicate_agent_id_in_one_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "dup.json"
            p.write_text(json.dumps([{"agent_id": "a"}, {"agent_id": "a"}]), encoding="utf-8")
            res = run_cli(str(p))
            self.assertEqual(res.returncode, 1)
            self.assertEqual(res.stdout, "")

    def test_repeated_path_independent_positions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "s.json"
            p.write_text(json.dumps({"agent_id": "solo"}), encoding="utf-8")
            res = run_cli(str(p), str(p))
            self.assertEqual(res.returncode, 0)
            data = json.loads(res.stdout)
            self.assertEqual(data["endpoints"][0]["positions"], [0, 1])
            self.assertEqual(data["endpoints"][0]["appearance_count"], 2)

    def test_missing_or_non_utf8_exits_1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_bytes(b"\xff\xfe")
            for target in (str(bad), str(Path(tmp) / "missing.json")):
                res = run_cli(target)
                self.assertEqual(res.returncode, 1)
                self.assertEqual(res.stdout, "")

    def test_usage_error_zero_args(self) -> None:
        res = run_cli()
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")


if __name__ == "__main__":
    unittest.main()
