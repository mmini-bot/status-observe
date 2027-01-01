#!/usr/bin/env python3
"""Tests for status-level-groups."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent / "status_level_groups.py"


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


FIELD = 'level'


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

    def test_groups_within_each_snapshot(self):
        a = self.snap([
            self.endpoint("z", "warn"),
            self.endpoint("b", "info"),
            self.endpoint("a", "warn"),
            self.endpoint("c", ""),
        ])
        b = self.snap({"agents": [self.endpoint("a", "info"), self.endpoint("d", "Info")]})
        data = self.ok(a, b, a)
        self.assertEqual(data["snapshots"][0]["groups"], [
            {FIELD: "", "endpoints": [{"agent_id": "c"}], "count": 1},
            {FIELD: "info", "endpoints": [{"agent_id": "b"}], "count": 1},
            {FIELD: "warn", "endpoints": [{"agent_id": "a"}, {"agent_id": "z"}], "count": 2},
        ])
        self.assertEqual([g[FIELD] for g in data["snapshots"][1]["groups"]], ["Info", "info"])
        self.assertEqual(data["snapshots"][0]["non_string"], {"endpoints": [], "count": 0})
        self.assertEqual(data["summary"], {
            "snapshot_count": 3,
            "total_appearances": 10,
            "distinct_agent_count": 5,
            f"distinct_string_{FIELD}_count": 4,
            "string_appearances": 10,
            "non_string_appearances": 0,
        })

    def test_missing_and_non_string_values(self):
        items = [{"agent_id": "missing"}, self.endpoint("empty", "")]
        values = [None, 0, 1, True, False, 1.5, [], ["hidden-array"], {"hidden": "hidden-object"}]
        for i, value in enumerate(values):
            items.append(self.endpoint(f"n{i}", value))
        data = self.ok(self.snap(items))
        snap = data["snapshots"][0]
        self.assertEqual(snap["groups"], [{FIELD: "", "endpoints": [{"agent_id": "empty"}], "count": 1}])
        expected = sorted(["missing"] + [f"n{i}" for i in range(len(values))])
        self.assertEqual(snap["non_string"], {
            "endpoints": [{"agent_id": x} for x in expected], "count": len(expected)
        })
        self.assertEqual(data["summary"][f"distinct_string_{FIELD}_count"], 1)
        self.assertEqual(data["summary"]["non_string_appearances"], len(expected))
        text = json.dumps(data)
        self.assertNotIn("hidden-array", text)
        self.assertNotIn("hidden-object", text)

    def test_empty_snapshots(self):
        data = self.ok(self.snap([]), self.snap({"agents": []}))
        for snap in data["snapshots"]:
            self.assertEqual(snap["groups"], [])
            self.assertEqual(snap["non_string"], {"endpoints": [], "count": 0})
        self.assertEqual(data["summary"]["total_appearances"], 0)
        self.assertEqual(data["summary"][f"distinct_string_{FIELD}_count"], 0)

    def test_unicode_and_literal_values_preserved(self):
        values = ["中文", " info ", "non_string", "null"]
        items = [self.endpoint(f"端点{i}", v) for i, v in enumerate(values)]
        items.append({"agent_id": "missing"})
        data = self.ok(self.snap(items))
        self.assertEqual([g[FIELD] for g in data["snapshots"][0]["groups"]], sorted(values))
        self.assertEqual(data["snapshots"][0]["non_string"]["count"], 1)
        self.assertEqual(data["summary"][f"distinct_string_{FIELD}_count"], 4)

    def test_only_designated_field_is_used(self):
        if FIELD == "level":
            item = {"agent_id": "a", "progress": {"phase": "other", "level": "nested"}}
        else:
            item = {"agent_id": "a", "phase": "top-level", "level": "other"}
        items = [item]
        if FIELD == "phase":
            for i, progress in enumerate([None, "text", 3, [], [{"phase": "hidden"}], {}, {"Phase": "x"}]):
                items.append({"agent_id": f"p{i}", "progress": progress})
        data = self.ok(self.snap(items))
        self.assertEqual(data["snapshots"][0]["groups"], [])
        self.assertEqual(data["snapshots"][0]["non_string"]["count"], len(items))
        self.assertEqual(data["summary"][f"distinct_string_{FIELD}_count"], 0)


if __name__ == "__main__":
    unittest.main()
