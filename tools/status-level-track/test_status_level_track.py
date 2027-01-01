#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import status_level_track as plugin


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


A = sha(b"alpha")
B = sha(b"beta")
C = sha(b"gamma")


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.counter = 0

    def tearDown(self):
        self.tmp.cleanup()

    def unique(self) -> Path:
        self.counter += 1
        return self.base / f"item-{self.counter}"

    def raw(self, data: bytes) -> str:
        p = self.unique()
        p.write_bytes(data)
        return str(p)

    def write(self, obj) -> str:
        return self.raw(json.dumps(obj).encode("utf-8"))

    def run_cli(self, args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = plugin.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()

    def report(self, args, expected=0):
        code, out, err = self.run_cli(args)
        self.assertEqual(code, expected, err)
        data = json.loads(out)
        self.assertEqual(out, json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
        return data

    def complete(self, args):
        minimum = 1
        items = [str(a) for a in args]
        while len(items) < minimum:
            items.insert(0, self.valid())
        return items

    def fail(self, args):
        code, out, err = self.run_cli(args)
        self.assertEqual(code, 1, (args, out, err))
        self.assertEqual(out, "")
        self.assertNotEqual(err, "")

    def test_usage_errors(self):
        cases = [[], ["--unknown", self.valid()]]
        if 1 == 2:
            cases.append([self.valid()])
        for args in cases:
            with self.subTest(args=args):
                code, out, err = self.run_cli(args)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertNotEqual(err, "")

    def test_command_line_subprocess(self):
        args = self.complete([self.valid()])
        script = str(Path(plugin.__file__).resolve())
        ok = subprocess.run([sys.executable, "-B", script, *args], capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        json.loads(ok.stdout)
        bad = subprocess.run([sys.executable, "-B", script], capture_output=True, text=True)
        self.assertEqual(bad.returncode, 2)
        self.assertEqual(bad.stdout, "")


    def snap(self, level="low", agent="a", **extra):
        return self.write({"schema": 1, "agent_id": agent, "level": level, **extra})

    def valid(self):
        return self.snap()

    def test_three_shapes_and_empty_collections(self):
        one = self.snap("low")
        two = self.write([{"agent_id": "a", "level": "high"}])
        three = self.write({"agents": [{"agent_id": "a", "level": "high"}]})
        empty = self.write([])
        empty2 = self.write({"agents": []})
        r = self.report([one, two, three, empty, empty2])
        e = r["endpoints"][0]
        self.assertEqual(e["agent_id"], "a")
        self.assertEqual([x["index"] for x in e["appearances"]], [0, 1, 2])
        self.assertEqual(e["changes"], [{"from_index": 0, "to_index": 1, "before": "low", "after": "high"}])
        self.assertEqual(e["unknown_steps"], [])
        self.assertEqual(e["summary"]["unchanged_step_count"], 1)
        self.assertEqual(self.report([empty])["endpoints"], [])

    def test_unknown_steps_absences_and_gone(self):
        paths = [
            self.snap("low"),
            self.snap("other", agent="b"),
            self.snap("high", availability={"effective": "gone"}),
            self.snap(1),
            self.write({"agent_id": "a"}),
            self.snap("low"),
            self.snap(None),
            self.snap(""),
        ]
        r = self.report(paths)
        a, b = r["endpoints"]
        self.assertEqual(a["appearances"], [
            {"index": 0, "level": "low", "level_is_string": True},
            {"index": 2, "level": "high", "level_is_string": True},
            {"index": 3, "level": None, "level_is_string": False},
            {"index": 4, "level": None, "level_is_string": False},
            {"index": 5, "level": "low", "level_is_string": True},
            {"index": 6, "level": None, "level_is_string": False},
            {"index": 7, "level": "", "level_is_string": True},
        ])
        self.assertEqual(a["changes"], [{"from_index": 0, "to_index": 2, "before": "low", "after": "high"}])
        self.assertEqual(a["unknown_steps"], [
            {"from_index": 2, "to_index": 3, "reason": "current_level_not_string"},
            {"from_index": 3, "to_index": 4, "reason": "both_levels_not_string"},
            {"from_index": 4, "to_index": 5, "reason": "previous_level_not_string"},
            {"from_index": 5, "to_index": 6, "reason": "current_level_not_string"},
            {"from_index": 6, "to_index": 7, "reason": "previous_level_not_string"},
        ])
        self.assertEqual(b["summary"]["appearance_count"], 1)
        self.assertEqual(a["summary"], {
            "appearance_count": 7, "string_level_count": 4,
            "non_string_level_count": 3, "change_count": 1,
            "unknown_step_count": 5, "unchanged_step_count": 0,
        })
        self.assertEqual(r["summary"]["change_count"], 1)

    def test_repeated_paths_and_caller_order(self):
        z = self.snap("z", timestamp="2020-01-01")
        a = self.snap("a", timestamp="2030-01-01")
        r = self.report([z, z, a])
        self.assertEqual(r["inputs"], [z, z, a])
        self.assertEqual(r["snapshot_count"], 3)
        e = r["endpoints"][0]
        self.assertEqual(e["changes"], [{"from_index": 1, "to_index": 2, "before": "z", "after": "a"}])
        reverse = self.report([a, z])
        self.assertEqual(reverse["endpoints"][0]["changes"][0]["after"], "z")

    def test_invalid_snapshots(self):
        bad_objects = [
            1, None, "text", True, {}, [{}], {"agents": {}},
            {"agents": [], "extra": 1},
            {"level": "low"}, {"agent_id": ""}, {"agent_id": "  "},
            {"agent_id": 3},
            [{"agent_id": "a"}, {"agent_id": "a"}],
            {"agents": [{"agent_id": "a"}, {"agent_id": "a"}]},
        ]
        for schema in [True, False, "1", None, 1.0, 2, 0]:
            bad_objects.append({"agent_id": "a", "schema": schema})
        for obj in bad_objects:
            with self.subTest(obj=obj):
                self.fail([self.valid(), self.write(obj)])
        for data in [b"\xff", b"{", b""]:
            self.fail([self.valid(), self.raw(data)])
        self.fail([str(self.base / "missing")])
        self.fail([str(self.base)])

    def test_privacy_and_read_only(self):
        p = self.snap(
            "declared",
            sensitive={"token": "SECRET-SENSITIVE"},
            **{"sensitive.token": "SECRET-DOTTED"},
            runtime={"pid": 987654321, "started_at": "SECRET-STARTED"},
            progress={"phase": "SECRET-PHASE"},
            withheld=["SECRET-WITHHELD"],
        )
        q = self.write({"agent_id": "a", "level": {"nested": "SECRET-NONSTRING"},
                        "nested": {"level": "SECRET-NESTED"}})
        before = {x: x.read_bytes() for x in self.base.iterdir()}
        r = self.report([p, q])
        text = json.dumps(r)
        for value in ["SECRET", "987654321", "runtime", "started_at", "sensitive"]:
            self.assertNotIn(value, text)
        self.assertEqual(r["endpoints"][0]["appearances"][0]["level"], "declared")
        self.assertFalse(r["endpoints"][0]["appearances"][1]["level_is_string"])
        self.assertEqual(before, {x: x.read_bytes() for x in self.base.iterdir()})

    def test_single_object_with_agents_field(self):
        p = self.write({"agent_id": "a", "level": "x", "agents": [{"agent_id": "b"}]})
        self.assertEqual([e["agent_id"] for e in self.report([p])["endpoints"]], ["a"])


if __name__ == "__main__":
    unittest.main()
