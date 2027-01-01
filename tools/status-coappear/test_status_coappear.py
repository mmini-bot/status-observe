#!/usr/bin/env python3
"""Unit tests for status_coappear."""

from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import status_coappear


class StatusCoappearTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _run(self, argv: list[str]) -> tuple[int, str, str]:
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = status_coappear.main(argv)
        return code, out.getvalue(), err.getvalue()

    def _write(self, name: str, payload: object) -> Path:
        p = self.base / name
        p.write_text(json.dumps(payload), encoding="utf-8")
        return p

    def test_coappearance_pairs_solo_gone_and_sensitive_excluded(self) -> None:
        s0 = self._write("s0.json", {
            "agents": [
                {
                    "schema": 1,
                    "agent_id": "agent-b",
                    "availability": {"effective": "gone"},
                    "runtime": {"pid": 99999, "started_at": "2027-01-01T00:00:00Z"},
                    "sensitive": {"secret_note": "DO_NOT_LEAK_TOKEN"},
                },
                {"schema": 1, "agent_id": "agent-a"},
            ]
        })
        s1 = self._write("s1.json", [
            {"agent_id": "agent-a"},
            {"agent_id": "agent-b"},
            {"agent_id": "agent-c"},
        ])
        s2 = self._write("s2.json", {"schema": 1, "agent_id": "agent-solo"})
        s3 = self._write("s3.json", [])

        code, out, err = self._run([str(s0), str(s1), str(s2), str(s3), str(s2)])
        self.assertEqual(code, 0, err)
        self.assertEqual(err, "")
        self.assertNotIn("DO_NOT_LEAK_TOKEN", out)
        self.assertNotIn("99999", out)
        self.assertNotIn("2027-01-01T00:00:00Z", out)

        report = json.loads(out)
        self.assertEqual(report["snapshot_count"], 5)
        self.assertEqual(report["positions"][0]["agent_ids"], ["agent-a", "agent-b"])
        self.assertEqual(report["positions"][1]["agent_ids"], ["agent-a", "agent-b", "agent-c"])
        self.assertEqual(report["positions"][2]["agent_ids"], ["agent-solo"])
        self.assertEqual(report["positions"][3]["agent_ids"], [])
        self.assertEqual(report["positions"][4]["agent_ids"], ["agent-solo"])

        self.assertEqual(report["pairs"], [
            {"agents": ["agent-a", "agent-b"], "positions": [0, 1], "count": 2},
            {"agents": ["agent-a", "agent-c"], "positions": [1], "count": 1},
            {"agents": ["agent-b", "agent-c"], "positions": [1], "count": 1},
        ])
        self.assertEqual(report["solo_only"], ["agent-solo"])

    def test_single_snapshot_solo_only(self) -> None:
        s0 = self._write("one.json", {"schema": 1, "agent_id": "only-one"})
        code, out, err = self._run([str(s0)])
        self.assertEqual(code, 0, err)
        report = json.loads(out)
        self.assertEqual(report["pairs"], [])
        self.assertEqual(report["solo_only"], ["only-one"])

    def test_invalid_inputs_exit_1(self) -> None:
        bad_cases = [
            ("empty.json", {}),
            ("bad_schema.json", {"schema": "1", "agent_id": "a"}),
            ("bool_schema.json", {"schema": True, "agent_id": "a"}),
            ("missing_id.json", {"schema": 1}),
            ("blank_id.json", {"schema": 1, "agent_id": "   "}),
            ("dup_id.json", [{"agent_id": "a"}, {"agent_id": "a"}]),
            ("bad_wrapper.json", {"agents": [], "extra": 1}),
        ]
        for fname, payload in bad_cases:
            p = self._write(fname, payload)
            code, out, err = self._run([str(p)])
            self.assertEqual(code, 1, fname)
            self.assertEqual(out, "")
            self.assertNotEqual(err, "")

        code, out, err = self._run([str(self.base / "missing.json")])
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertNotEqual(err, "")

    def test_usage_errors_exit_2(self) -> None:
        for argv in [[], ["--unknown"]]:
            code, out, err = self._run(argv)
            self.assertEqual(code, 2, f"argv={argv}")
            self.assertEqual(out, "")
            self.assertNotEqual(err, "")


if __name__ == "__main__":
    unittest.main()
