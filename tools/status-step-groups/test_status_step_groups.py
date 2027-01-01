#!/usr/bin/env python3
"""Tests for status-step-groups."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent / "status_step_groups.py"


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

    def endpoint(self, agent_id, value=1, **extra):
        return {"schema": 1, "agent_id": agent_id, "progress": {"step": value}, **extra}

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

    def test_gone_endpoints_are_present(self):
        a = self.snap([
            self.endpoint("gone-agent", availability={"effective": "gone"}),
            self.endpoint("live-agent"),
        ])
        data = self.ok(a)
        self.assertEqual(data["snapshots"][0]["agent_count"], 2)
        ids = [e["agent_id"] for g in data["snapshots"][0]["groups"] for e in g["endpoints"]]
        self.assertEqual(ids, ["gone-agent", "live-agent"])

    def test_fifo_rejected(self):
        fifo = self.root / "fifo"
        os.mkfifo(fifo)
        res = subprocess.run([sys.executable, "-B", str(SCRIPT), str(fifo)],
                             capture_output=True, text=True, check=False, timeout=10)
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assertEqual(res.stdout, "")

    def test_numeric_groups_within_each_snapshot(self):
        a = self.snap([
            self.endpoint("z", 10),
            self.endpoint("b", 2),
            self.endpoint("a", 10),
            self.endpoint("c", -1),
            self.endpoint("zero", 0),
            self.endpoint("negative", -10),
        ])
        b = self.snap({"agents": [self.endpoint("a", 2), self.endpoint("d", 100)]})
        data = self.ok(a, b, a)
        self.assertEqual(data["snapshots"][0]["groups"], [
            {"step": -10, "endpoints": [{"agent_id": "negative"}], "count": 1},
            {"step": -1, "endpoints": [{"agent_id": "c"}], "count": 1},
            {"step": 0, "endpoints": [{"agent_id": "zero"}], "count": 1},
            {"step": 2, "endpoints": [{"agent_id": "b"}], "count": 1},
            {"step": 10, "endpoints": [{"agent_id": "a"}, {"agent_id": "z"}], "count": 2},
        ])
        self.assertEqual([g["step"] for g in data["snapshots"][1]["groups"]], [2, 100])
        self.assertEqual(data["snapshots"][2]["groups"], data["snapshots"][0]["groups"])
        self.assertEqual(data["snapshots"][0]["non_integer"], {"endpoints": [], "count": 0})
        self.assertEqual(data["summary"], {
            "snapshot_count": 3,
            "total_appearances": 14,
            "distinct_agent_count": 7,
            "distinct_integer_step_count": 6,
            "integer_appearances": 14,
            "non_integer_appearances": 0,
        })

    def test_missing_and_non_integer_values(self):
        items = [{"agent_id": "missing"}]
        values = [None, True, False, "1", "", 1.0, 0.0, -1.5, [], ["hidden-array"], {"hidden": "hidden-object"}]
        for i, value in enumerate(values):
            items.append(self.endpoint(f"n{i:02d}", value))
        for i, progress in enumerate([None, "text", 3, [], [{"step": 1}], {}, {"Step": 1}, {"phase": "1"}]):
            items.append({"agent_id": f"p{i}", "step": 5, "progress": progress})
        items.append({"agent_id": "top", "step": 5})
        data = self.ok(self.snap(list(reversed(items))))
        snap = data["snapshots"][0]
        self.assertEqual(snap["groups"], [])
        expected = sorted(item["agent_id"] for item in items)
        self.assertEqual(snap["non_integer"], {
            "endpoints": [{"agent_id": x} for x in expected], "count": len(expected)
        })
        self.assertEqual(data["summary"]["distinct_integer_step_count"], 0)
        self.assertEqual(data["summary"]["non_integer_appearances"], len(expected))
        text = json.dumps(data)
        self.assertNotIn("hidden-array", text)
        self.assertNotIn("hidden-object", text)

    def test_exact_large_integers_and_numeric_literals(self):
        raw = ('[{"agent_id":"a","progress":{"step":9007199254740993}},'
               '{"agent_id":"b","progress":{"step":9007199254740992}},'
               '{"agent_id":"c","progress":{"step":-0}},'
               '{"agent_id":"d","progress":{"step":0}},'
               '{"agent_id":"e","progress":{"step":1e0}},'
               '{"agent_id":"f","progress":{"step":1E2}},'
               '{"agent_id":"g","progress":{"step":NaN}},'
               '{"agent_id":"h","progress":{"step":Infinity}}]')
        snap = self.ok(self.raw(raw))["snapshots"][0]
        self.assertEqual([(g["step"], [e["agent_id"] for e in g["endpoints"]]) for g in snap["groups"]],
                         [(0, ["c", "d"]), (9007199254740992, ["b"]), (9007199254740993, ["a"])])
        self.assertEqual(snap["non_integer"]["endpoints"], [{"agent_id": x} for x in "efgh"])

    def test_empty_snapshots(self):
        data = self.ok(self.snap([]), self.snap({"agents": []}))
        for snap in data["snapshots"]:
            self.assertEqual(snap["groups"], [])
            self.assertEqual(snap["non_integer"], {"endpoints": [], "count": 0})
        self.assertEqual(data["summary"]["total_appearances"], 0)
        self.assertEqual(data["summary"]["integer_appearances"], 0)

    def test_private_values_in_progress_not_output(self):
        items = [
            {"agent_id": "a", "progress": {"step": {"sensitive": "SECRET-A"}}},
            {"agent_id": "b", "progress": {"step": "SECRET-B"},
             "sensitive": {"x": "SECRET-C"}, "runtime": {"pid": 123456789, "started_at": "SECRET-D"}},
        ]
        good = self.ok(self.snap(items))
        self.assertNotIn("SECRET", json.dumps(good))
        bad = self.snap(items + [{"sensitive": "SECRET-E"}])
        res = run_cli(self.snap(items), bad)
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout, "")
        for secret in ("SECRET", "123456789", "sensitive", "started_at"):
            self.assertNotIn(secret, res.stderr)


if __name__ == "__main__":
    unittest.main()
