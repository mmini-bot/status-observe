#!/usr/bin/env python3
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "status_timeline.py"
SAMPLES = ROOT / "samples"


def agent(agent_id="a", **availability):
    if not availability:
        availability = {"effective": "busy"}
    return {"schema": 1, "agent_id": agent_id, "availability": availability}


class StatusTimelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.counter = 0

    def write(self, data):
        self.counter += 1
        path = self.dir / f"input-{self.counter}.json"
        if isinstance(data, bytes):
            path.write_bytes(data)
        else:
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def run_cli(self, *paths):
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT), *map(str, paths)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=self.dir,
        )

    def ok(self, *paths):
        proc = self.run_cli(*paths)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, "")
        return json.loads(proc.stdout)

    def assert_invalid(self, bad, position=1):
        good = self.write(agent())
        paths = [good, good, good]
        paths[position] = bad
        proc = self.run_cli(*paths)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertEqual(proc.stdout, "")
        self.assertIn(str(bad), proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_two_file_series_pairwise_categories(self):
        before = [
            agent("same"),
            agent("edit", effective="busy"),
            agent("gone"),
            agent("limited", effective="busy"),
            agent("mixed", effective="busy"),
        ]
        after = [
            agent("same"),
            agent("edit", effective="available"),
            agent("new"),
            agent("limited", effective="busy", process="running"),
            agent("mixed", effective="stalled", process="running"),
        ]
        a, b = self.write(before), self.write(after)
        report = self.ok(a, b)
        self.assertEqual(report["inputs"], [str(a), str(b)])
        self.assertEqual(len(report["steps"]), 1)
        self.assertEqual(report["steps"][0], {
            "from_index": 0,
            "to_index": 1,
            "from_path": str(a),
            "to_path": str(b),
            "appeared": ["new"],
            "disappeared": ["gone"],
            "changed": [
                {"agent_id": "edit", "changes": [
                    {"field": "availability.effective", "before": "busy", "after": "available"}
                ]},
                {"agent_id": "mixed", "changes": [
                    {"field": "availability.effective", "before": "busy", "after": "stalled"}
                ]},
            ],
            "unchanged": ["same"],
            "not_comparable": [
                {"agent_id": name, "reason": "field_omitted_on_one_side", "fields": [
                    {"field": "availability.process", "present_in": "later", "omitted_in": "earlier"}
                ]}
                for name in ("limited", "mixed")
            ],
        })

    def test_three_file_series_and_trails(self):
        paths = [
            self.write([agent("z"), agent("a")]),
            self.write({"agents": [agent("a", effective="stalled")]}),
            self.write([agent("a", effective="stalled"), agent("z")]),
        ]
        report = self.ok(*paths)
        steps = report["steps"]
        self.assertEqual(len(steps), 2)
        self.assertEqual(
            [(s["from_index"], s["to_index"], s["from_path"], s["to_path"]) for s in steps],
            [(0, 1, str(paths[0]), str(paths[1])), (1, 2, str(paths[1]), str(paths[2]))],
        )
        self.assertEqual(steps[0]["disappeared"], ["z"])
        self.assertEqual(steps[0]["changed"][0]["agent_id"], "a")
        self.assertEqual(steps[1]["appeared"], ["z"])
        self.assertEqual(steps[1]["unchanged"], ["a"])
        self.assertEqual(report["trails"], [
            {"agent_id": "a", "observations": [
                {"index": 0, "present": True, "fields": {"availability.effective": "busy"}},
                {"index": 1, "present": True, "fields": {"availability.effective": "stalled"}},
                {"index": 2, "present": True, "fields": {"availability.effective": "stalled"}},
            ]},
            {"agent_id": "z", "observations": [
                {"index": 0, "present": True, "fields": {"availability.effective": "busy"}},
                {"index": 1, "present": False},
                {"index": 2, "present": True, "fields": {"availability.effective": "busy"}},
            ]},
        ])

    def test_callers_order_ignores_timestamps_and_is_deterministic(self):
        later = self.write(agent("a", effective="busy", since="2027-01-02T00:00:00Z"))
        earlier = self.write(agent("a", effective="gone", since="2020-01-01T00:00:00Z"))
        report = self.ok(later, earlier, later)
        self.assertEqual(report["inputs"], [str(later), str(earlier), str(later)])
        self.assertEqual(report["trails"][0]["observations"][0]["fields"]["availability.effective"], "busy")
        self.assertEqual(len(report["steps"]), 2)
        first = self.run_cli(later, earlier, later)
        second = self.run_cli(later, earlier, later)
        self.assertEqual(first.stdout, second.stdout)

    def test_fewer_than_two_files_exit_2(self):
        good = self.write(agent())
        for args in ([], [good], [self.dir / "missing.json"]):
            with self.subTest(args=args):
                proc = self.run_cli(*args)
                self.assertEqual(proc.returncode, 2)
                self.assertEqual(proc.stdout, "")
                self.assertTrue(proc.stderr)

    def test_invalid_content_exit_1_empty_stdout(self):
        bad_values = [
            b"{", b"", b"\xff\xfe", b"null", b"42", b'"text"',
            {}, [{}], [None], {"agents": "bad"}, {"agents": [], "extra": 1},
            {"schema": 1}, {"agent_id": ""}, {"agent_id": "   "},
            {"agent_id": 3}, {"agent_id": None},
            [agent(), agent()], {"agents": [agent(), agent()]},
        ]
        for schema in (None, True, False, "1", 1.0, 0, 2):
            bad_values.append({"schema": schema, "agent_id": "a"})
        for value in bad_values:
            for position in (0, 2):
                with self.subTest(value=value, position=position):
                    self.assert_invalid(self.write(value), position)

    def test_missing_and_unreadable_files(self):
        self.assert_invalid(self.dir / "missing.json", 2)
        self.assert_invalid(self.dir, 0)
        path = self.write(agent())
        path.chmod(0)
        try:
            if os.access(path, os.R_OK):
                self.skipTest("current user can read files without read permission")
            self.assert_invalid(path, 1)
        finally:
            path.chmod(0o600)

    def test_supported_shapes_and_optional_schema(self):
        single = self.write(agent())
        array = self.write([agent()])
        wrapper = self.write({"agents": [agent()]})
        no_schema = self.write({"agent_id": "a", "availability": {"effective": "busy"}})
        report = self.ok(single, array, wrapper, no_schema)
        for step in report["steps"]:
            self.assertEqual(step["unchanged"], ["a"])
        empty = self.write([])
        wrapped_empty = self.write({"agents": []})
        report = self.ok(empty, single, wrapped_empty)
        self.assertEqual(report["steps"][0]["appeared"], ["a"])
        self.assertEqual(report["steps"][1]["disappeared"], ["a"])

    def test_permission_level_omission_is_not_comparable(self):
        report = self.ok(
            SAMPLES / "snapshot-level-1.json",
            SAMPLES / "snapshot-level-2.json",
            SAMPLES / "snapshot-level-1.json",
        )
        expected = [
            "availability.hang_suspected", "availability.process",
            "progress.phase", "progress.step", "progress.steps_total",
        ]
        for index, step in enumerate(report["steps"]):
            self.assertEqual(step["changed"], [])
            self.assertEqual(step["unchanged"], [])
            entry = step["not_comparable"][0]
            self.assertEqual([f["field"] for f in entry["fields"]], expected)
            for field in entry["fields"]:
                self.assertEqual(field["present_in"], "later" if index == 0 else "earlier")
        trail = report["trails"][0]["observations"]
        self.assertEqual(set(trail[0]["fields"]), {"availability.effective", "availability.since"})
        self.assertEqual(len(trail[1]["fields"]), 7)

    def test_strict_types_null_and_unusable_structures(self):
        pairs = [
            (agent(hang_suspected=False), agent(hang_suspected=0), "changed"),
            (agent(hang_suspected=True), agent(hang_suspected=1), "changed"),
            (agent(effective=1), agent(effective=1.0), "changed"),
        ]
        for left, right, category in pairs:
            with self.subTest(left=left, right=right):
                step = self.ok(self.write(left), self.write(right))["steps"][0]
                self.assertEqual(step[category][0]["agent_id"], "a")
                self.assertEqual(step["unchanged"], [])

        unusable = [
            {"agent_id": "a"},
            {"agent_id": "a", "availability": []},
            {"agent_id": "a", "availability": {}},
        ]
        for item in unusable:
            with self.subTest(item=item):
                p = self.write(item)
                step = self.ok(p, p)["steps"][0]
                self.assertEqual(step["not_comparable"][0]["reason"], "unusable_snapshot")
                self.assertEqual(step["changed"], [])

        p = self.write(agent(effective=None, process="running"))
        report = self.ok(p, p)
        step = report["steps"][0]
        self.assertEqual(step["changed"], [])
        self.assertEqual(step["not_comparable"][0]["fields"], [
            {"field": "availability.effective", "reason": "null_value"}
        ])
        self.assertIsNone(report["trails"][0]["observations"][0]["fields"]["availability.effective"])

        invalid_progress = agent()
        invalid_progress["progress"] = None
        p = self.write(invalid_progress)
        step = self.ok(p, p)["steps"][0]
        self.assertEqual(step["not_comparable"][0]["reason"], "unusable_snapshot")

    def test_volatile_and_identity_metadata_ignored(self):
        first = agent()
        first["availability"]["heartbeat_age_ms"] = 1
        first["progress"] = {"last_progress_age_ms": 1}
        first["runtime"] = {"rss_bytes": 1, "pid": 10, "started_at": "start-one"}
        second = copy.deepcopy(first)
        second["availability"]["heartbeat_age_ms"] = 99
        second["progress"]["last_progress_age_ms"] = 99
        second["runtime"] = {"rss_bytes": 99, "pid": 20, "started_at": "start-two"}
        report = self.ok(self.write(first), self.write(second))
        self.assertEqual(report["steps"][0]["unchanged"], ["a"])
        self.assertEqual(len(report["trails"]), 1)
        text = json.dumps(report)
        for word in ("heartbeat_age_ms", "rss_bytes", "pid", "started_at"):
            self.assertNotIn(word, text)

    def test_sensitive_fields_never_appear(self):
        first = agent("private")
        first["sensitive"] = {"conversation_summary": "SECRET-ONE", "operator": "SECRET-OPERATOR"}
        second = copy.deepcopy(first)
        second["sensitive"] = {"work_items": ["SECRET-TWO"]}
        third = copy.deepcopy(second)
        third["availability"]["effective"] = "gone"
        paths = [self.write(x) for x in (first, second, third)]
        proc = self.run_cli(*paths, SAMPLES / "snapshot-level-4.json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        combined = proc.stdout + proc.stderr
        for secret in ("sensitive", "SECRET-ONE", "SECRET-TWO", "SECRET-OPERATOR",
                       "conversation_summary", "Refactoring the parser", "on-call operator name"):
            self.assertNotIn(secret, combined)
        self.assertEqual(json.loads(proc.stdout)["steps"][0]["unchanged"], ["private"])

        invalid = self.write({"schema": 2, "agent_id": "private", "sensitive": "SECRET-ERROR"})
        failed = self.run_cli(paths[0], invalid)
        self.assertEqual(failed.returncode, 1)
        self.assertEqual(failed.stdout, "")
        self.assertNotIn("SECRET-ERROR", failed.stderr)

    def test_lists_sorted(self):
        before = [agent(x) for x in ("b-gone", "a-gone", "b-same", "a-same")]
        before += [agent("b-change"), agent("a-change"), agent("b-nc"), agent("a-nc")]
        after = [agent(x) for x in ("b-new", "a-new", "b-same", "a-same")]
        after += [agent("b-change", effective="gone"), agent("a-change", effective="gone")]
        after += [agent("b-nc", effective="busy", process="running"),
                  agent("a-nc", effective="busy", process="running")]
        report = self.ok(self.write(before), self.write(after))
        step = report["steps"][0]
        for category in ("appeared", "disappeared", "changed", "unchanged", "not_comparable"):
            ids = [x["agent_id"] if isinstance(x, dict) else x for x in step[category]]
            self.assertEqual(len(ids), 2)
            self.assertEqual(ids, sorted(ids))
        trail_ids = [t["agent_id"] for t in report["trails"]]
        self.assertEqual(trail_ids, sorted(trail_ids))

    def test_input_files_not_modified(self):
        local = self.write(agent())
        paths = [local, *sorted(SAMPLES.glob("*.json"))]
        def capture():
            return [(p.read_bytes(), p.stat().st_mode, p.stat().st_mtime_ns) for p in paths]
        before = capture()
        listing = sorted(p.name for p in self.dir.iterdir())
        self.ok(*paths)
        failed = self.run_cli(*paths, self.dir / "missing.json")
        self.assertEqual(failed.returncode, 1)
        self.assertEqual(capture(), before)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), listing)

    def test_sample_three_file_series(self):
        report = self.ok(
            SAMPLES / "snapshot-level-4.json",
            SAMPLES / "snapshot-gone-level-4.json",
            SAMPLES / "snapshot-level-2.json",
        )
        first, second = report["steps"]
        self.assertEqual(
            [c["field"] for c in first["changed"][0]["changes"]],
            ["availability.effective", "availability.process"],
        )
        self.assertEqual(first["changed"][0]["changes"][0]["before"], "busy")
        self.assertEqual(first["changed"][0]["changes"][0]["after"], "gone")
        self.assertEqual(second["changed"][0]["changes"][0]["after"], "busy")
        self.assertEqual(len(report["trails"]), 1)
        self.assertEqual(len(report["trails"][0]["observations"]), 3)


if __name__ == "__main__":
    unittest.main()
