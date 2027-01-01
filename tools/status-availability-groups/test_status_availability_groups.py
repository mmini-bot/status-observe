#!/usr/bin/env python3
"""Tests for status-availability-groups."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent / "status_availability_groups.py"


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
FIELD = "effective"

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

    def test_groups_within_each_snapshot(self):
        f = "effective"
        a = self.snap([
            self.endpoint("z", "running"), self.endpoint("b", "gone"),
            self.endpoint("a", "running"), self.endpoint("c", ""),
        ])
        b = self.snap({"agents": [self.endpoint("a", "gone"), self.endpoint("d", "Gone")]})
        data = self.ok(a, b, a)
        self.assertEqual(data["snapshots"][0]["groups"], [
            {f: "", "endpoints": [{"agent_id": "c"}], "count": 1},
            {f: "gone", "endpoints": [{"agent_id": "b"}], "count": 1},
            {f: "running", "endpoints": [{"agent_id": "a"}, {"agent_id": "z"}], "count": 2},
        ])
        self.assertEqual([g[f] for g in data["snapshots"][1]["groups"]], ["Gone", "gone"])
        self.assertEqual(data["snapshots"][2]["groups"], data["snapshots"][0]["groups"])
        self.assertEqual(data["snapshots"][0]["non_string"], {"endpoints": [], "count": 0})
        self.assertEqual(data["summary"], {
            "snapshot_count": 3, "total_appearances": 10, "distinct_agent_count": 5,
            f"distinct_string_{f}_count": 4, "string_appearances": 10,
            "non_string_appearances": 0,
        })

    def test_missing_and_non_string_values(self):
        f = "effective"
        items = [{"agent_id": "missing"}, self.endpoint("empty", "")]
        values = [None, 0, 1, True, False, 1.5, [], ["hidden-array"], {"hidden": "hidden-object"}]
        for i, value in enumerate(values):
            items.append(self.endpoint(f"n{i}", value))
        data = self.ok(self.snap(items))
        snap = data["snapshots"][0]
        self.assertEqual(snap["groups"], [{f: "", "endpoints": [{"agent_id": "empty"}], "count": 1}])
        expected = sorted(["missing"] + [f"n{i}" for i in range(len(values))])
        self.assertEqual(snap["non_string"], {"endpoints": [{"agent_id": x} for x in expected], "count": len(expected)})
        self.assertEqual(data["summary"]["non_string_appearances"], len(expected))
        self.assertNotIn("hidden", json.dumps(data))

    def test_unicode_and_only_designated_field(self):
        f = "effective"
        values = ["中文", " info ", "non_string", "null"]
        items = [self.endpoint(f"端点{i}", v) for i, v in enumerate(values)]
        items.append({"agent_id": "top", f: "HIDDEN-TOP", "progress": {f: "HIDDEN-PROGRESS"}})
        for i, parent in enumerate([None, "text", 3, [], [{f: "hidden"}], {}]):
            items.append({"agent_id": f"p{i}", "availability": parent})
        mixed = self.endpoint("mixed", "中文")
        other = "process" if f == "effective" else "effective"
        mixed["availability"][other] = "HIDDEN-OTHER"
        mixed["availability"]["since"] = "HIDDEN-SINCE"
        mixed["availability"]["hang_suspected"] = True
        items.append(mixed)
        data = self.ok(self.snap(items))
        snap = data["snapshots"][0]
        self.assertEqual([g[f] for g in snap["groups"]], sorted(values))
        self.assertEqual(snap["non_string"]["count"], 7)
        text = json.dumps(data)
        self.assertNotIn("HIDDEN", text)
        self.assertNotIn(other, text)


if __name__ == "__main__":
    unittest.main()
