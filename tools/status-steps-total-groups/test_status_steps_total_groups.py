#!/usr/bin/env python3
"""Tests for status-steps-total-groups."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent / "status_steps_total_groups.py"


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

    def appearances(self, data):
        if "endpoints" in data:
            return [a["index"] for e in data["endpoints"] for a in e["appearances"]]
        return [s["index"] for s in data["snapshots"] for _ in range(s["agent_count"])]

    def test_accepted_shapes_and_order(self):
        a = self.snap({"agent_id": "a"})
        b = self.snap({"agents": [self.endpoint("b"), self.endpoint("c")]})
        c = self.snap([self.endpoint("d")])
        d = self.snap({"agent_id": "e", "agents": "ignored"})
        data = self.ok(c, b, a, c, d)
        self.assertEqual(data["inputs"], [c, b, a, c, d])
        self.assertEqual(sorted(self.appearances(data)), [0, 1, 1, 2, 3, 4])
        reverse = self.ok(b, c)
        self.assertEqual(sorted(self.appearances(reverse)), [0, 0, 1])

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
        a, b = self.snap([]), self.snap({"agents": []})
        data = self.ok(a, b)
        self.assertEqual(data["inputs"], [a, b])
        self.assertEqual(self.appearances(data), [])

    def test_groups_by_steps_total(self):
        items = [
            {"agent_id": "z", "progress": {"steps_total": 4, "step": 1}},
            {"agent_id": "a", "progress": {"steps_total": 4, "step": 2}},
            {"agent_id": "zero", "progress": {"steps_total": 0}},
            {"agent_id": "neg", "progress": {"steps_total": -2}},
        ]
        invalid = [True, False, 1.0, "4", None, [], {}]
        for i, value in enumerate(invalid):
            items.append({"agent_id": f"bad{i}", "progress": {"steps_total": value, "step": 4}})
        items += [{"agent_id": "missing"}, {"agent_id": "parent", "progress": []},
                  {"agent_id": "top", "steps_total": 4}]
        exp = self.raw('[{"agent_id":"exp","progress":{"steps_total":1e0}}]')
        a = self.snap(items)
        data = self.ok(a, exp, a)
        s = data["snapshots"][0]
        self.assertEqual(s["groups"], [
            {"steps_total": -2, "endpoints": [{"agent_id": "neg"}], "count": 1},
            {"steps_total": 0, "endpoints": [{"agent_id": "zero"}], "count": 1},
            {"steps_total": 4, "endpoints": [{"agent_id": "a"}, {"agent_id": "z"}], "count": 2},
        ])
        unknown = sorted([f"bad{i}" for i in range(len(invalid))] + ["missing", "parent", "top"])
        self.assertEqual(s["unknown"], {"endpoints": [{"agent_id": x} for x in unknown],
                                        "count": len(unknown)})
        self.assertEqual(data["snapshots"][1]["groups"], [])
        self.assertEqual(data["snapshots"][1]["unknown"]["endpoints"], [{"agent_id": "exp"}])
        self.assertEqual(data["summary"], {
            "snapshot_count": 3, "total_appearances": 2 * len(items) + 1,
            "distinct_agent_count": len(items) + 1, "distinct_integer_steps_total_count": 3,
            "integer_appearances": 8, "unknown_appearances": 2 * len(unknown) + 1,
        })

    def test_independent_snapshots(self):
        a = self.snap({"agent_id": "a", "progress": {"steps_total": 2}})
        b = self.snap({"agent_id": "a", "progress": {"steps_total": 7}})
        data = self.ok(b, a)
        self.assertEqual([s["groups"][0]["steps_total"] for s in data["snapshots"]], [7, 2])
        self.assertEqual(data["snapshots"][0]["unknown"], {"endpoints": [], "count": 0})


if __name__ == "__main__":
    unittest.main()
