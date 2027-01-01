#!/usr/bin/env python3
"""Tests for status-stable."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent / "status_stable.py"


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


MINIMUM = 1
FIELD = None

class Tests(Base):
    def snap(self, value):
        return self.raw(json.dumps(value, ensure_ascii=False))

    def padded(self, *args):
        args = list(args)
        while len(args) < MINIMUM:
            args.append(self.snap([]))
        return tuple(args)

    def endpoint(self, agent_id, value="info", **extra):
        item = {"schema": 1, "agent_id": agent_id, **extra}
        if FIELD:
            item["availability"] = {FIELD: value}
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
        self.assertEqual(data["summary"]["snapshot_count"], 5)

    def test_usage_errors(self):
        self.fail(code=2)
        self.fail("--unknown", code=2)
        if MINIMUM == 2:
            self.fail(self.snap([]), code=2)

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
            [{"agent_id": "a", "schema": None}],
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
            "agent-private-check",
            sensitive={"token": "SECRET-TOKEN"},
            runtime={"pid": 987654321, "started_at": "SECRET-START"},
            unrelated="SECRET-OTHER",
        )
        a = self.snap(item)
        before = self.snapshot()
        work = self.root / "work"
        work.mkdir()
        res = subprocess.run([sys.executable, "-B", str(SCRIPT), a, a], cwd=work,
                             capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(list(work.iterdir()), [])
        work.rmdir()
        self.assertEqual(before, self.snapshot())
        for secret in ("SECRET", "987654321", "sensitive", "runtime", "started_at"):
            self.assertNotIn(secret, res.stdout + res.stderr)

    def test_gone_endpoints_are_present(self):
        a = self.snap([
            self.endpoint("gone-agent", "gone") if FIELD else {"agent_id": "gone-agent", "availability": {"effective": "gone"}},
            self.endpoint("live-agent"),
        ])
        data = self.ok(*self.padded(a))
        self.assertEqual(data["snapshots"][0]["agent_count"], 2)
        text = json.dumps(data)
        self.assertIn("gone-agent", text)
        self.assertIn("live-agent", text)

    def test_fifo_rejected(self):
        fifo = self.root / "fifo"
        os.mkfifo(fifo)
        extra = [self.snap([])] if MINIMUM == 2 else []
        res = subprocess.run([sys.executable, "-B", str(SCRIPT), str(fifo), *extra],
                             capture_output=True, text=True, check=False, timeout=10)
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assertEqual(res.stdout, "")

    def test_empty_snapshots(self):
        data = self.ok(self.snap([]), self.snap({"agents": []}))
        self.assertEqual([s["agent_count"] for s in data["snapshots"]], [0, 0])
        self.assertEqual(data["summary"]["snapshot_count"], 2)

    def test_classify_three_groups(self):
        a = self.snap([
            {"agent_id": "stable", "progress": {"phase": "x"}},
            {"agent_id": "changed", "progress": {"phase": "x"}},
            {"agent_id": "once"},
        ])
        b = self.snap([])
        c = self.snap([
            {"agent_id": "stable", "progress": {"phase": "x"}, "runtime": {"rss_bytes": 1}},
            {"agent_id": "changed", "progress": {"phase": "y"}},
        ])
        d = self.snap([{"agent_id": "changed", "progress": {"phase": "x"}}])
        data = self.ok(a, b, c, d)
        self.assertEqual([e["agent_id"] for e in data["stable"]], ["stable"])
        self.assertEqual(data["stable"][0]["present_indexes"], [0, 2])
        self.assertEqual([e["agent_id"] for e in data["insufficient"]], ["once"])
        changed = data["changed"][0]
        self.assertEqual(changed["agent_id"], "changed")
        self.assertEqual(changed["changed_fields"], ["progress.phase"])
        self.assertEqual(changed["changes"], [
            {"field": "progress.phase", "from_index": 0, "to_index": 2},
            {"field": "progress.phase", "from_index": 2, "to_index": 3},
        ])
        self.assertEqual(data["summary"], {
            "snapshot_count": 4, "distinct_agent_count": 3,
            "stable_count": 1, "changed_count": 1, "insufficient_count": 1,
        })
        single = self.ok(a)
        self.assertEqual([e["agent_id"] for e in single["insufficient"]], ["changed", "once", "stable"])
        self.assertEqual(single["stable"], [])

    def test_each_comparable_field(self):
        fields = [
            ("availability", "effective"), ("availability", "since"),
            ("availability", "process"), ("availability", "hang_suspected"),
            ("progress", "phase"), ("progress", "step"), ("progress", "steps_total"),
        ]
        a = self.snap([{"agent_id": key, block: {key: "BEFORE-VALUE"}} for block, key in fields])
        b = self.snap([{"agent_id": key, block: {key: "AFTER-VALUE"}} for block, key in fields])
        data = self.ok(a, b)
        self.assertEqual({e["agent_id"]: e["changed_fields"] for e in data["changed"]},
                         {key: [block + "." + key] for block, key in fields})
        self.assertEqual(sorted(data["compared_fields"]), sorted(block + "." + key for block, key in fields))
        self.assertNotIn("BEFORE-VALUE", json.dumps(data))
        self.assertNotIn("AFTER-VALUE", json.dumps(data))

    def test_omissions_and_types(self):
        a = self.snap({"agent_id": "a", "availability": {"effective": "busy"}, "progress": {"step": 1}})
        b = self.snap({"agent_id": "a", "availability": "invalid", "progress": {"step": 1}})
        c = self.snap({"agent_id": "a", "availability": {"effective": "gone"}, "progress": {"step": 1}})
        data = self.ok(a, b, c)
        self.assertEqual(data["changed"], [])
        self.assertEqual(data["stable"][0]["not_comparable"], [
            {"field": "availability.effective", "from_index": 0, "to_index": 1, "reason": "omitted_in_later"},
            {"field": "availability.effective", "from_index": 1, "to_index": 2, "reason": "omitted_in_earlier"},
        ])
        x = self.snap([{"agent_id": "a", "availability": {"hang_suspected": False}},
                       {"agent_id": "b", "progress": {"step": None}},
                       {"agent_id": "c", "progress": {"phase": [True]}}])
        y = self.snap([{"agent_id": "a", "availability": {"hang_suspected": 0}},
                       {"agent_id": "b", "progress": {"step": None}},
                       {"agent_id": "c", "progress": {"phase": [1]}}])
        typed = self.ok(x, y)
        self.assertEqual([e["agent_id"] for e in typed["changed"]], ["a", "c"])
        self.assertEqual([e["agent_id"] for e in typed["stable"]], ["b"])

    def test_ignored_fields_and_repeated_paths(self):
        a = self.snap({"agent_id": "a", "level": "info", "runtime": {"pid": 1},
                       "sensitive": {"x": 1}, "availability": {"heartbeat_age_ms": 1}})
        b = self.snap({"agent_id": "a", "level": "holder", "runtime": {"pid": 2},
                       "sensitive": {"x": 2}, "availability": {"heartbeat_age_ms": 2}})
        data = self.ok(a, b)
        self.assertEqual([e["agent_id"] for e in data["stable"]], ["a"])
        self.assertEqual(data["stable"][0]["compared_field_count"], 0)
        repeated = self.ok(a, a)
        self.assertEqual(repeated["stable"][0]["present_indexes"], [0, 1])


if __name__ == "__main__":
    unittest.main()
