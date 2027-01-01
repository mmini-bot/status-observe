#!/usr/bin/env python3
"""Tests for status-everywhere."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent / "status_everywhere.py"


def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPT), *map(str, args)],
        capture_output=True,
        text=True,
        check=False,
    )


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.serial = 0

    def fresh(self, suffix=".json"):
        self.serial += 1
        return self.root / f"input-{self.serial}{suffix}"

    def raw(self, data):
        p = self.fresh()
        if isinstance(data, str):
            data = data.encode("utf-8")
        p.write_bytes(data)
        return str(p)

    def ok(self, *args, code=0):
        res = run_cli(*args)
        self.assertEqual(res.returncode, code, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(res.stdout, json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
        again = run_cli(*args)
        self.assertEqual((again.returncode, again.stdout), (res.returncode, res.stdout))
        return data

    def fail(self, *args, code=1):
        res = run_cli(*args)
        self.assertEqual(res.returncode, code, res.stderr)
        self.assertEqual(res.stdout, "")

    def snapshot(self):
        result = {}
        for base, dirs, files in os.walk(self.root, followlinks=False):
            for name in dirs + files:
                p = Path(base) / name
                key = str(p.relative_to(self.root))
                if p.is_symlink():
                    result[key] = ("link", os.readlink(p))
                elif p.is_dir():
                    result[key] = ("dir",)
                else:
                    st = p.stat()
                    result[key] = ("file", p.read_bytes(), st.st_mtime_ns, st.st_mode)
        return result

class Tests(Base):
    def snap(self, value):
        return self.raw(json.dumps(value, ensure_ascii=False))

    def test_accepted_shapes_and_private_fields(self):
        item = {
            "schema": 1,
            "agent_id": "agent-1",
            "level": "SECRET-LEVEL",
            "availability": {"effective": "gone"},
            "sensitive": {"phase": "SECRET-SENSITIVE", "token": "SECRET-TOKEN"},
            "runtime": {"pid": 987654321, "started_at": "SECRET-STARTED"},
            "agents": "ignored when agent_id exists",
        }
        paths = [
            self.snap(item),
            self.snap([item]),
            self.snap({"agents": [item]}),
            self.snap({"agents": []}),
            self.snap({"agent_id": "no-schema"}),
        ]
        before = self.snapshot()
        data = self.ok(*paths)
        self.assertEqual(data["inputs"], paths)
        self.assertEqual(data["snapshot_count"], len(paths))
        text = json.dumps(data)
        for secret in ("SECRET-LEVEL", "SECRET-SENSITIVE", "SECRET-TOKEN", "987654321", "SECRET-STARTED", "sensitive"):
            self.assertNotIn(secret, text)
        self.assertIn("agent-1", text)
        self.assertEqual(self.snapshot(), before)

    def test_invalid_snapshots(self):
        good = self.snap({"agent_id": "good"})
        bad = [
            "not json", b"\xff", "null", "42", "{}", "[{}]",
            '{"agents":{}}', '{"agents":[],"extra":1}',
            '{"agent_id":" "}', '{"agent_id":3}', '{"schema":1}',
            '{"schema":2,"agent_id":"a"}',
            '{"schema":true,"agent_id":"a"}',
            '{"schema":1.0,"agent_id":"a"}',
            '[{"agent_id":"a"},{"agent_id":"a"}]',
        ]
        for value in bad:
            with self.subTest(value=value):
                self.fail(good, self.raw(value))
        self.fail(good, str(self.root / "missing"))
        self.fail(good, str(self.root))

    def test_usage_errors(self):
        self.fail(code=2)
        self.fail("--unknown-option", code=2)

    def test_everywhere_and_partial(self):
        a = self.snap([{"agent_id": "z", "availability": {"effective": "gone"}}, {"agent_id": "a"}])
        b = self.snap({"agents": [{"agent_id": "z"}, {"agent_id": "b"}]})
        c = self.snap({"agent_id": "z"})
        data = self.ok(a, b, c, a)
        self.assertEqual(data["everywhere"], ["z"])
        self.assertEqual(data["partial"], [
            {"agent_id": "a", "appearance_count": 2, "present_indexes": [0, 3], "absent_indexes": [1, 2]},
            {"agent_id": "b", "appearance_count": 1, "present_indexes": [1], "absent_indexes": [0, 2, 3]},
        ])
        self.assertEqual(data["summary"], {"distinct_agent_count": 3, "everywhere_count": 1, "partial_count": 2})

    def test_single_and_empty(self):
        a = self.snap([{"agent_id": "b"}, {"agent_id": "a"}])
        self.assertEqual(self.ok(a)["everywhere"], ["a", "b"])
        e = self.snap([])
        data = self.ok(a, e)
        self.assertEqual(data["everywhere"], [])
        self.assertEqual(len(data["partial"]), 2)
        self.assertEqual(self.ok(e)["summary"]["distinct_agent_count"], 0)


if __name__ == "__main__":
    unittest.main()
