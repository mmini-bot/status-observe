#!/usr/bin/env python3
from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import status_availability_track as plugin


def snap(agent_id, effective="idle", **extra):
    obj = {"schema": 1, "agent_id": agent_id, "availability": {"effective": effective, "since": "2026-12-27T10:14:03Z"}}
    obj.update(extra)
    return obj


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.counter = 0

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, obj) -> str:
        self.counter += 1
        p = self.base / f"snap-{self.counter}.json"
        p.write_text(json.dumps(obj), encoding="utf-8")
        return str(p)

    def run_cli(self, args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = plugin.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()

    def report(self, args):
        code, out, err = self.run_cli(args)
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(out, json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
        return data

    def test_usage(self):
        code, out, err = self.run_cli([])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")

    def test_change_and_unchanged(self):
        a = self.write(snap("alpha", "idle"))
        b = self.write(snap("alpha", "busy"))
        c = self.write(snap("alpha", "busy"))
        data = self.report([a, b, c])
        ep = data["endpoints"][0]
        self.assertEqual(ep["agent_id"], "alpha")
        self.assertEqual([x["effective"] for x in ep["appearances"]], ["idle", "busy", "busy"])
        self.assertEqual(ep["changes"], [{"from_index": 0, "to_index": 1, "before": "idle", "after": "busy"}])
        self.assertEqual(ep["summary"]["unchanged_step_count"], 1)
        self.assertEqual(ep["summary"]["change_count"], 1)

    def test_gone_still_appears(self):
        a = self.write(snap("alpha", "busy"))
        b = self.write(snap("alpha", "gone"))
        data = self.report([a, b])
        ep = data["endpoints"][0]
        self.assertEqual(ep["summary"]["appearance_count"], 2)
        self.assertEqual(ep["changes"][0]["after"], "gone")

    def test_absence_compares_previous_appearance(self):
        a = self.write(snap("alpha", "idle"))
        b = self.write(snap("beta", "idle"))
        c = self.write(snap("alpha", "busy"))
        data = self.report([a, b, c])
        alpha = next(e for e in data["endpoints"] if e["agent_id"] == "alpha")
        self.assertEqual(alpha["changes"], [{"from_index": 0, "to_index": 2, "before": "idle", "after": "busy"}])

    def test_missing_effective_is_unknown_step(self):
        a = self.write(snap("alpha", "idle"))
        b = self.write({"schema": 1, "agent_id": "alpha", "availability": {"since": "secret-time"}})
        c = self.write(snap("alpha", "busy"))
        data = self.report([a, b, c])
        ep = data["endpoints"][0]
        self.assertEqual(ep["appearances"][1]["effective"], None)
        self.assertFalse(ep["appearances"][1]["effective_is_string"])
        self.assertEqual(ep["summary"]["unknown_step_count"], 2)
        self.assertEqual(ep["changes"], [])
        self.assertNotIn("secret-time", json.dumps(data))

    def test_array_and_wrapper_shapes(self):
        a = self.write([snap("alpha", "idle"), snap("beta", "busy")])
        b = self.write({"agents": [snap("alpha", "busy")]})
        data = self.report([a, b])
        self.assertEqual(data["summary"]["distinct_agent_count"], 2)
        alpha = next(e for e in data["endpoints"] if e["agent_id"] == "alpha")
        self.assertEqual(alpha["summary"]["change_count"], 1)

    def test_rejects_bad_snapshot(self):
        bad = self.write({})
        code, out, err = self.run_cli([bad])
        self.assertEqual(code, 1)
        self.assertEqual(out, "")

    def test_does_not_emit_sensitive_or_runtime(self):
        a = self.write(snap("alpha", "idle", sensitive={"conversation_summary": "hidden"}, runtime={"pid": 99, "started_at": "then"}))
        data = self.report([a])
        text = json.dumps(data)
        self.assertNotIn("hidden", text)
        self.assertNotIn("started_at", text)
        self.assertNotIn('"pid"', text)

    def test_input_unchanged(self):
        a = self.write(snap("alpha", "idle"))
        before = Path(a).read_bytes()
        self.report([a])
        self.assertEqual(Path(a).read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
