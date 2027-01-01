#!/usr/bin/env python3
"""Tests for status-count."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent / "status_count.py"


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


FIELD = None


class Tests(Base):
    def snap(self, value):
        return self.raw(json.dumps(value, ensure_ascii=False))

    def endpoint(self, agent_id, value="info", **extra):
        item = {"schema": 1, "agent_id": agent_id, **extra}
        if FIELD == "level":
            item["level"] = value
        elif FIELD == "phase":
            item["progress"] = {"phase": value}
        return item

    def test_accepted_shapes_and_order(self):
        a = self.snap({"agent_id": "a"})
        b = self.snap({"agents": [self.endpoint("b"), self.endpoint("c")]})
        c = self.snap([self.endpoint("d")])
        d = self.snap({"agent_id": "e", "agents": "ignored"})
        data = self.ok(c, b, a, c, d)
        self.assertEqual(data["inputs"], [c, b, a, c, d])
        self.assertEqual([s["index"] for s in data["snapshots"]], [0, 1, 2, 3, 4])
        self.assertEqual([s["path"] for s in data["snapshots"]], [c, b, a, c, d])
        self.assertEqual([s["agent_count"] for s in data["snapshots"]], [1, 2, 1, 1, 1])

    def test_usage_errors(self):
        self.fail(code=2)
        self.fail("--unknown", code=2)

    def test_invalid_input_clears_output(self):
        good = self.snap([self.endpoint("a")])
        invalid = [
            b"", b"\xff", "not json", "{}", "null", "42", '"text"',
            {"agents": {}}, {"agents": [], "other": 1},
            [{}], [1], [{"agent_id": ""}], [{"agent_id": "  "}],
            [{"agent_id": 3}], [{"level": "info"}],
            [{"agent_id": "a", "schema": 2}],
            [{"agent_id": "a", "schema": True}],
            [{"agent_id": "a", "schema": 1.0}],
            [{"agent_id": "a", "schema": "1"}],
            [{"agent_id": "a"}, {"agent_id": "a"}],
        ]
        self.fail(good, str(self.root / "missing"))
        self.fail(good, str(self.root))
        for value in invalid:
            with self.subTest(value=value):
                p = self.raw(value) if isinstance(value, (str, bytes)) else self.snap(value)
                self.fail(good, p)

    def test_private_fields_not_output_and_read_only(self):
        item = self.endpoint(
            "private-agent-id",
            sensitive={"token": "SECRET-TOKEN", "level": "SECRET-LEVEL"},
            runtime={"pid": 987654321, "started_at": "SECRET-START"},
            unrelated="SECRET-OTHER",
        )
        if FIELD == "phase":
            item["progress"]["detail"] = "SECRET-PROGRESS"
        a = self.snap(item)
        before = self.snapshot()
        work = self.root / "work"
        work.mkdir()
        res = subprocess.run([sys.executable, "-B", str(SCRIPT), a], cwd=work,
                             capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(list(work.iterdir()), [])
        work.rmdir()
        self.assertEqual(before, self.snapshot())
        for secret in ("SECRET", "987654321", "sensitive", "runtime", "started_at"):
            self.assertNotIn(secret, res.stdout + res.stderr)
        if FIELD is None:
            self.assertNotIn("private-agent-id", res.stdout)
            self.assertNotIn("agent_id", res.stdout)

    def test_gone_endpoints_are_present(self):
        a = self.snap([
            self.endpoint("gone-agent", availability={"effective": "gone"}),
            self.endpoint("live-agent"),
        ])
        data = self.ok(a)
        self.assertEqual(data["snapshots"][0]["agent_count"], 2)
        if FIELD is None:
            self.assertEqual(data["summary"]["total_appearances"], 2)
        else:
            ids = [e["agent_id"] for g in data["snapshots"][0]["groups"] for e in g["endpoints"]]
            self.assertEqual(ids, ["gone-agent", "live-agent"])

    def test_fifo_rejected(self):
        fifo = self.root / "fifo"
        os.mkfifo(fifo)
        res = subprocess.run([sys.executable, "-B", str(SCRIPT), str(fifo)],
                             capture_output=True, text=True, check=False, timeout=10)
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assertEqual(res.stdout, "")

    def test_counts_and_summary(self):
        a = self.snap([{"agent_id": "a"}, {"agent_id": "b"}, {"agent_id": "c"}])
        b = self.snap({"agents": [{"agent_id": "b"}, {"agent_id": "d"}]})
        c = self.snap([])
        data = self.ok(b, a, c, b)
        self.assertEqual(data["snapshots"], [
            {"index": 0, "path": b, "agent_count": 2},
            {"index": 1, "path": a, "agent_count": 3},
            {"index": 2, "path": c, "agent_count": 0},
            {"index": 3, "path": b, "agent_count": 2},
        ])
        self.assertEqual(data["summary"], {
            "snapshot_count": 4,
            "total_appearances": 7,
            "distinct_agent_count": 4,
            "min_agent_count": 0,
            "max_agent_count": 3,
            "empty_snapshot_count": 1,
        })

    def test_empty_snapshots(self):
        data = self.ok(self.snap([]), self.snap({"agents": []}))
        self.assertEqual(data["summary"], {
            "snapshot_count": 2,
            "total_appearances": 0,
            "distinct_agent_count": 0,
            "min_agent_count": 0,
            "max_agent_count": 0,
            "empty_snapshot_count": 2,
        })

    def test_single_snapshot(self):
        data = self.ok(self.snap({"agent_id": "a"}))
        self.assertEqual(data["summary"]["min_agent_count"], 1)
        self.assertEqual(data["summary"]["max_agent_count"], 1)
        self.assertEqual(data["summary"]["empty_snapshot_count"], 0)
        self.assertEqual(set(data), {"inputs", "snapshots", "summary"})

    def test_ids_are_exact(self):
        a = self.snap([{"agent_id": "A"}, {"agent_id": "a"}, {"agent_id": " a"}])
        data = self.ok(a)
        self.assertEqual(data["summary"]["distinct_agent_count"], 3)
        self.assertEqual(set(data["snapshots"][0]), {"index", "path", "agent_count"})


if __name__ == "__main__":
    unittest.main()
