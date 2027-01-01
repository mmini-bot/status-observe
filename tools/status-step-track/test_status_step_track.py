#!/usr/bin/env python3
"""Tests for status-step-track."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent / "status_step_track.py"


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
        self.assertEqual([e["agent_id"] for e in data["endpoints"]], ["gone-agent", "live-agent"])
        self.assertEqual(sorted(self.appearances(data)), [0, 0])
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

    def item(self, agent, value):
        return {"agent_id": agent, "progress": {"step": value}}

    def test_integer_changes_and_reverse_order(self):
        a = self.snap([self.item("z", -1), self.item("a", 0)])
        b = self.snap([self.item("z", -1), self.item("a", 2)])
        c = self.snap([self.item("z", 3)])
        data = self.ok(a, b, c, a)
        self.assertEqual([e["agent_id"] for e in data["endpoints"]], ["a", "z"])
        first, second = data["endpoints"]
        self.assertEqual([x["status"] for x in second["steps"]], ["unchanged", "changed", "changed"])
        self.assertEqual(second["changes"], [
            {"from_index": 1, "to_index": 2, "before": -1, "after": 3},
            {"from_index": 2, "to_index": 3, "before": 3, "after": -1},
        ])
        self.assertEqual([x["index"] for x in first["appearances"]], [0, 1, 3])
        self.assertEqual(first["changes"][-1], {"from_index": 1, "to_index": 3, "before": 2, "after": 0})
        reverse = self.ok(c, b)
        z = [e for e in reverse["endpoints"] if e["agent_id"] == "z"][0]
        self.assertEqual([x["step"] for x in z["appearances"]], [3, -1])

    def test_missing_boolean_and_noninteger(self):
        values = [True, False, 1.0, "1", None, [], {}, {"secret": "HIDDEN"}]
        files = [self.snap([self.item("a", 1)]), self.snap({"agent_id": "a"})]
        for value in values:
            files.extend([self.snap([self.item("a", 1)]), self.snap([self.item("a", value)])])
        files.append(self.snap({"agent_id": "a", "progress": [], "sensitive": {"progress": {"step": 5}}}))
        data = self.ok(*files)
        e = data["endpoints"][0]
        self.assertEqual(e["appearances"][1],
                         {"index": 1, "step": None, "step_is_integer": False, "state": "missing"})
        for i in range(len(values)):
            app = e["appearances"][3 + 2 * i]
            self.assertEqual(app["state"], "non_integer")
            self.assertIsNone(app["step"])
            self.assertFalse(app["step_is_integer"])
        self.assertEqual(e["appearances"][-1]["state"], "missing")
        self.assertTrue(all(s["status"] == "unknown" for s in e["steps"]))
        self.assertEqual(e["changes"], [])
        self.assertNotIn("HIDDEN", json.dumps(data))

    def test_unknown_does_not_bridge_and_repeats(self):
        a = self.snap(self.item("a", 1))
        u = self.snap({"agent_id": "a", "progress": {"step": True}})
        b = self.snap(self.item("a", 2))
        data = self.ok(a, a, u, u, b)
        e = data["endpoints"][0]
        self.assertEqual([s["status"] for s in e["steps"]],
                         ["unchanged", "unknown", "unknown", "unknown"])
        self.assertEqual([s["reason"] for s in e["unknown_steps"]],
                         ["current_unknown", "previous_and_current_unknown", "previous_unknown"])


if __name__ == "__main__":
    unittest.main()
