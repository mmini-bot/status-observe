#!/usr/bin/env python3
"""Tests for status-withheld."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent / "status_withheld.py"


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

    def test_filter_grouping_and_empty_counts(self):
        items = [
            {"agent_id": "z", "withheld": ["progress.step", 1, None, {}, "sensitive",
               "sensitive.token", "sensitive_extra", "x.sensitive.token", "availability.process"],
             "sensitive": {"withheld": ["SECRET-SENSITIVE"]}},
            {"agent_id": "a", "withheld": ["progress.step", "availability.process"]},
            {"agent_id": "b", "withheld": ["sensitive.token", "SECRET", 3]},
            {"agent_id": "c"},
            {"agent_id": "d", "withheld": "progress.step"},
            {"agent_id": "e", "withheld": [], "nested": {"withheld": ["hidden"]}},
            {"agent_id": "f", "sensitive": {"token": "SECRET-SENSITIVE"}, "withheld": ["sensitive"]},
        ]
        items[2]["withheld"].remove("SECRET")
        a = self.snap(items)
        b = self.snap({"agents": [{"agent_id": "a", "withheld": []}]})
        data = self.ok(a, b, a)
        kept = ["progress.step", "availability.process"]
        s = data["snapshots"][0]
        self.assertEqual(s["groups"], [
            {"withheld": [], "endpoints": [{"agent_id": x} for x in ["b", "c", "d", "e", "f"]], "count": 5},
            {"withheld": kept, "endpoints": [{"agent_id": "a"}, {"agent_id": "z"}], "count": 2},
        ])
        self.assertEqual(s["empty_count"], 5)
        self.assertEqual(s["endpoints"][-1], {"agent_id": "z", "withheld": kept})
        self.assertEqual(data["summary"], {
            "snapshot_count": 3, "total_appearances": 15, "empty_count": 11,
            "nonempty_count": 4, "group_count": 2,
        })
        self.assertEqual(data["groups"][1]["appearances"], [
            {"index": 0, "agent_id": "a"}, {"index": 0, "agent_id": "z"},
            {"index": 2, "agent_id": "a"}, {"index": 2, "agent_id": "z"},
        ])
        for secret in ["SECRET", "sensitive", "hidden"]:
            self.assertNotIn(secret, json.dumps(data))

    def test_preserves_order_duplicates_and_case(self):
        a = self.snap([
            {"agent_id": "a", "withheld": ["b", "a", "a", "", "Sensitive"]},
            {"agent_id": "b", "withheld": ["a", "b"]},
        ])
        data = self.ok(a)
        self.assertEqual(data["snapshots"][0]["endpoints"][0]["withheld"],
                         ["b", "a", "a", "", "Sensitive"])
        self.assertEqual(len(data["groups"]), 2)
        self.assertEqual(data["summary"]["empty_count"], 0)

    def test_does_not_access_sensitive_fields(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("withheld_plugin", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        class Guard(dict):
            def get(self, key, default=None):
                if isinstance(key, str) and key.startswith("sensitive"):
                    raise AssertionError("sensitive field accessed")
                return super().get(key, default)

            def __getitem__(self, key):
                if isinstance(key, str) and key.startswith("sensitive"):
                    raise AssertionError("sensitive field accessed")
                return super().__getitem__(key)

        original_loads = module.json.loads
        def guarded(*args, **kwargs):
            value = original_loads(*args, **kwargs)
            return Guard(value) if isinstance(value, dict) else value
        p = self.snap({"agent_id": "a", "sensitive": {"x": 1}, "sensitive.x": 2,
                       "withheld": ["progress.step"]})
        module.json.loads = guarded
        try:
            self.assertEqual(module.load_snapshot_values(p), {"a": ["progress.step"]})
        finally:
            module.json.loads = original_loads


if __name__ == "__main__":
    unittest.main()
