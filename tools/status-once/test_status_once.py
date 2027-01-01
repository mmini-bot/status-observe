#!/usr/bin/env python3
"""Tests for status-once."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent / "status_once.py"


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

    def test_once_with_index_and_path(self):
        a = self.snap([{"agent_id": "z", "availability": {"effective": "gone"}}, {"agent_id": "shared"}])
        b = self.snap([{"agent_id": "shared"}, {"agent_id": "a"}])
        c = self.snap({"agents": [{"agent_id": "shared"}]})
        data = self.ok(a, b, c)
        self.assertEqual(data["once"], [
            {"agent_id": "a", "index": 1, "path": b},
            {"agent_id": "z", "index": 0, "path": a},
        ])
        self.assertEqual(data["summary"], {
            "distinct_agent_count": 3,
            "once_count": 2,
            "repeated_agent_count": 1,
            "repeated_appearance_count": 3,
            "repeated_by_appearance_count": [{"appearance_count": 3, "agent_count": 1}],
        })

    def test_repeated_path_and_empty(self):
        a = self.snap({"agent_id": "a"})
        self.assertEqual(len(self.ok(a)["once"]), 1)
        data = self.ok(a, self.snap([]), a)
        self.assertEqual(data["once"], [])
        self.assertEqual(data["summary"]["repeated_agent_count"], 1)
        self.assertEqual(self.ok(self.snap([]))["summary"]["distinct_agent_count"], 0)


if __name__ == "__main__":
    unittest.main()
