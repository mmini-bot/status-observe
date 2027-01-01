#!/usr/bin/env python3
from __future__ import annotations

import ast
import contextlib
import io
import itertools
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "status_presence.py"
SAMPLES = ROOT / "samples"
sys.path.insert(0, str(ROOT))
import status_presence


def agent(agent_id="a", **extra):
    return {"schema": 1, "agent_id": agent_id, **extra}


def run(start, end):
    return {"start_index": start, "end_index": end, "length": end - start + 1}


class StatusPresenceTests(unittest.TestCase):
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

    def pattern(self, *flags):
        present = self.write(agent())
        absent = self.write([])
        return self.ok(*[present if flag else absent for flag in flags])

    def assert_invalid(self, bad, position=1):
        good = self.write(agent())
        paths = [good, good, good]
        paths[position] = bad
        proc = self.run_cli(*paths)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertEqual(proc.stdout, "")
        self.assertIn(str(bad), proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_one_snapshot(self):
        path = self.write(agent())
        self.assertEqual(self.ok(path), {
            "inputs": [str(path)],
            "snapshot_count": 1,
            "endpoints": [{
                "agent_id": "a",
                "first_index": 0,
                "last_index": 0,
                "present_count": 1,
                "leading_absent": 0,
                "trailing_absent": 0,
                "span_count": 1,
                "gap_count": 0,
                "spans": [run(0, 0)],
                "gaps": [],
            }],
        })

    def test_continuous_presence(self):
        endpoint = self.pattern(1, 1, 1, 1)["endpoints"][0]
        self.assertEqual(endpoint["spans"], [run(0, 3)])
        self.assertEqual(endpoint["gaps"], [])
        self.assertEqual(endpoint["present_count"], 4)
        self.assertEqual(endpoint["span_count"], 1)
        self.assertEqual(endpoint["gap_count"], 0)

    def test_middle_gap(self):
        endpoint = self.pattern(1, 1, 0, 0, 1)["endpoints"][0]
        self.assertEqual(endpoint["spans"], [run(0, 1), run(4, 4)])
        self.assertEqual(endpoint["gaps"], [run(2, 3)])
        self.assertEqual(endpoint["span_count"], 2)
        self.assertEqual(endpoint["gap_count"], 1)
        self.assertEqual(endpoint["present_count"], 3)

    def test_multiple_gaps(self):
        endpoint = self.pattern(1, 0, 1, 0, 0, 1)["endpoints"][0]
        self.assertEqual(endpoint["spans"], [run(0, 0), run(2, 2), run(5, 5)])
        self.assertEqual(endpoint["gaps"], [run(1, 1), run(3, 4)])
        self.assertEqual(endpoint["gap_count"], 2)

    def test_leading_and_trailing_absence_are_not_gaps(self):
        endpoint = self.pattern(0, 0, 1, 0, 1, 0, 0, 0)["endpoints"][0]
        self.assertEqual(endpoint["first_index"], 2)
        self.assertEqual(endpoint["last_index"], 4)
        self.assertEqual(endpoint["leading_absent"], 2)
        self.assertEqual(endpoint["trailing_absent"], 3)
        self.assertEqual(endpoint["present_count"], 2)
        self.assertEqual(endpoint["spans"], [run(2, 2), run(4, 4)])
        self.assertEqual(endpoint["gaps"], [run(3, 3)])

        single = self.pattern(0, 1, 0)["endpoints"][0]
        self.assertEqual(single["spans"], [run(1, 1)])
        self.assertEqual(single["gaps"], [])
        self.assertEqual(single["leading_absent"], 1)
        self.assertEqual(single["trailing_absent"], 1)

    def test_gone_still_present(self):
        paths = [
            self.write(agent(availability={"effective": "busy"})),
            self.write(agent(availability={"effective": "gone"})),
            self.write(agent(availability={"effective": "busy"})),
        ]
        endpoint = self.ok(*paths)["endpoints"][0]
        self.assertEqual(endpoint["spans"], [run(0, 2)])
        self.assertEqual(endpoint["gaps"], [])

    def test_repeated_path_counts_each_occurrence(self):
        present = self.write(agent())
        absent = self.write({"agents": []})
        paths = [present, present, absent, present]
        report = self.ok(*paths)
        self.assertEqual(report["inputs"], [str(p) for p in paths])
        self.assertEqual(report["snapshot_count"], 4)
        endpoint = report["endpoints"][0]
        self.assertEqual(endpoint["present_count"], 3)
        self.assertEqual(endpoint["spans"], [run(0, 1), run(3, 3)])
        self.assertEqual(endpoint["gaps"], [run(2, 2)])

    def test_callers_order_ignores_timestamps_and_is_deterministic(self):
        a = self.dir / "z.json"
        b = self.dir / "a.json"
        c = self.dir / "m.json"
        a.write_text(json.dumps(agent(availability={"since": "2027-01-03T00:00:00Z"})), encoding="utf-8")
        b.write_text(json.dumps([]), encoding="utf-8")
        c.write_text(json.dumps(agent(availability={"since": "2027-01-01T00:00:00Z"})), encoding="utf-8")
        os.utime(a, (3000, 3000))
        os.utime(b, (1000, 1000))
        os.utime(c, (2000, 2000))

        forward = self.run_cli(a, b, c)
        self.assertEqual(forward.returncode, 0, forward.stderr)
        report = json.loads(forward.stdout)
        self.assertEqual(report["inputs"], [str(a), str(b), str(c)])
        self.assertEqual(report["endpoints"][0]["gaps"], [run(1, 1)])

        reverse = self.ok(b, c, a)
        self.assertEqual(reverse["inputs"], [str(b), str(c), str(a)])
        self.assertEqual(reverse["endpoints"][0]["leading_absent"], 1)
        self.assertEqual(reverse["endpoints"][0]["spans"], [run(1, 2)])
        self.assertEqual(reverse["endpoints"][0]["gaps"], [])

        again = self.run_cli(a, b, c)
        self.assertEqual(forward.stdout, again.stdout)
        self.assertEqual(
            forward.stdout,
            json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        )

    def test_no_files_and_unknown_options_exit_2(self):
        good = self.write(agent())
        for args in ([], ["--unknown"], [good, "--unknown"], ["--"]):
            with self.subTest(args=args):
                proc = self.run_cli(*args)
                self.assertEqual(proc.returncode, 2)
                self.assertEqual(proc.stdout, "")
                self.assertTrue(proc.stderr)

    def test_invalid_content_exit_1_empty_stdout(self):
        bad_values = [
            b"{", b"", b"\xff\xfe", b"null", b"42", b'"text"', b"true",
            {}, [{}], [None], {"agents": "bad"}, {"agents": [], "extra": 1},
            {"schema": 1}, {"agent_id": ""}, {"agent_id": "   "},
            {"agent_id": 3}, {"agent_id": None}, {"agent_id": []},
            {"agents": [{}]},
        ]
        for schema in (None, True, False, "1", 1.0, 0, 2):
            bad_values.append({"schema": schema, "agent_id": "a"})
        for value in bad_values:
            for position in (0, 2):
                with self.subTest(value=value, position=position):
                    self.assert_invalid(self.write(value), position)

    def test_single_invalid_file_reports_reason(self):
        path = self.write(b"{")
        proc = self.run_cli(path)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stdout, "")
        self.assertIn(str(path), proc.stderr)
        self.assertIn("invalid JSON", proc.stderr)

    def test_duplicate_agent_id_in_one_file_rejected(self):
        for data in (
            [agent(), agent()],
            {"agents": [agent(), agent("b"), agent(availability={"effective": "gone"})]},
        ):
            with self.subTest(data=data):
                bad = self.write(data)
                self.assert_invalid(bad)
                proc = self.run_cli(bad)
                self.assertIn("duplicate agent_id", proc.stderr)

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

    def test_permission_error_is_reported(self):
        path = self.write(agent())
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(Path, "read_bytes", side_effect=PermissionError(13, "Permission denied")):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = status_presence.main([str(path)])
        self.assertEqual(code, 1)
        self.assertEqual(out.getvalue(), "")
        self.assertIn(str(path), err.getvalue())
        self.assertIn("Permission denied", err.getvalue())

    def test_supported_shapes_and_optional_schema(self):
        single = self.write(agent())
        array = self.write([agent()])
        wrapper = self.write({"agents": [agent()]})
        no_schema = self.write({"agent_id": "a"})
        both = self.write({"agent_id": "a", "agents": [agent("ignored")]})
        nested_ignored = self.write({"agent_id": "a", "agents": "not a list"})
        report = self.ok(single, array, wrapper, no_schema, both, nested_ignored)
        self.assertEqual([e["agent_id"] for e in report["endpoints"]], ["a"])
        self.assertEqual(report["endpoints"][0]["spans"], [run(0, 5)])

    def test_empty_snapshots(self):
        empty = self.write([])
        wrapped = self.write({"agents": []})
        self.assertEqual(self.ok(empty, wrapped), {
            "inputs": [str(empty), str(wrapped)],
            "snapshot_count": 2,
            "endpoints": [],
        })
        present = self.write(agent())
        endpoint = self.ok(present, empty, wrapped, present)["endpoints"][0]
        self.assertEqual(endpoint["gaps"], [run(1, 2)])

    def test_endpoints_sorted_and_agent_ids_exact(self):
        first = self.write([agent("z"), agent("A"), agent("a"), agent(" a"), agent("中文")])
        second = self.write([agent("b"), agent("a")])
        report = self.ok(first, second)
        self.assertEqual(
            [e["agent_id"] for e in report["endpoints"]],
            sorted(["z", "A", "a", " a", "b", "中文"]),
        )
        by_id = {e["agent_id"]: e for e in report["endpoints"]}
        self.assertEqual(by_id["a"]["present_count"], 2)
        self.assertEqual(by_id["b"]["leading_absent"], 1)
        self.assertEqual(by_id["z"]["trailing_absent"], 1)

    def test_status_and_sensitive_fields_ignored(self):
        first = self.write(agent(
            availability={"effective": "busy", "since": "first-marker"},
            progress={"phase": "phase-marker"},
            sensitive={"conversation_summary": "secret-marker"},
            runtime={"pid": 987654, "started_at": "runtime-marker"},
        ))
        second = self.write(agent(availability=None, progress="invalid"))
        empty = self.write([])
        proc = self.run_cli(first, empty, second)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for marker in (
            "availability", "progress", "sensitive", "runtime", "pid",
            "started_at", "secret-marker", "987654", "runtime-marker",
            "first-marker", "phase-marker", "anomaly", "failure", "restart",
        ):
            self.assertNotIn(marker, proc.stdout)
        report = json.loads(proc.stdout)
        self.assertEqual(set(report), {"inputs", "snapshot_count", "endpoints"})
        self.assertEqual(set(report["endpoints"][0]), {
            "agent_id", "first_index", "last_index", "present_count",
            "leading_absent", "trailing_absent", "span_count", "gap_count",
            "spans", "gaps",
        })
        self.assertEqual(status_presence.load_snapshots(str(first)), {"a"})

    def test_exhaustive_short_patterns(self):
        paths = {True: self.write(agent()), False: self.write([])}
        counts = 0
        for length in range(1, 7):
            for flags in itertools.product((False, True), repeat=length):
                counts += 1
                report = status_presence.build_presence([str(paths[f]) for f in flags])
                if not any(flags):
                    self.assertEqual(report["endpoints"], [])
                    continue
                with self.subTest(flags=flags):
                    endpoint = report["endpoints"][0]
                    indices = [i for i, flag in enumerate(flags) if flag]
                    first, last = indices[0], indices[-1]
                    self.assertEqual(endpoint["first_index"], first)
                    self.assertEqual(endpoint["last_index"], last)
                    self.assertEqual(endpoint["present_count"], len(indices))
                    self.assertEqual(
                        sum(r["length"] for r in endpoint["spans"])
                        + sum(r["length"] for r in endpoint["gaps"])
                        + endpoint["leading_absent"] + endpoint["trailing_absent"],
                        length,
                    )
                    covered = {}
                    for kind, expected in (("spans", True), ("gaps", False)):
                        for r in endpoint[kind]:
                            s, e = r["start_index"], r["end_index"]
                            self.assertLessEqual(first, s)
                            self.assertLessEqual(s, e)
                            self.assertLessEqual(e, last)
                            self.assertEqual(r["length"], e - s + 1)
                            for i in range(s, e + 1):
                                self.assertNotIn(i, covered)
                                covered[i] = expected
                                self.assertEqual(flags[i], expected)
                            if s > 0:
                                self.assertNotEqual(flags[s - 1], expected)
                            if e + 1 < length:
                                self.assertNotEqual(flags[e + 1], expected)
                    self.assertEqual(set(covered), set(range(first, last + 1)))
                    self.assertEqual(endpoint["span_count"], len(endpoint["spans"]))
                    self.assertEqual(endpoint["gap_count"], len(endpoint["gaps"]))
        self.assertEqual(counts, 126)

    def test_no_stdout_until_all_inputs_read(self):
        first = self.write(agent())
        second = self.write(agent())
        out, err = io.StringIO(), io.StringIO()
        original = status_presence.load_snapshots
        observed = []

        def check(path):
            observed.append(out.getvalue())
            return original(path)

        with mock.patch.object(status_presence, "load_snapshots", side_effect=check):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = status_presence.main([str(first), str(second)])
        self.assertEqual(code, 0)
        self.assertEqual(observed, ["", ""])
        self.assertEqual(json.loads(out.getvalue())["snapshot_count"], 2)

    def test_input_files_not_modified(self):
        present = self.write(agent())
        absent = self.write([])
        bad = self.write(b"{")
        paths = [present, absent, bad]
        present.chmod(0o444)
        absent.chmod(0o444)

        def state():
            return {
                p.name: (p.read_bytes(), p.stat().st_mtime_ns, p.stat().st_mode)
                for p in self.dir.iterdir()
            }

        before = state()
        self.ok(present, absent, present)
        proc = self.run_cli(present, bad)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stdout, "")
        self.assertEqual(before, state())

    def test_standalone_copy(self):
        standalone = self.dir / "standalone"
        standalone.mkdir()
        copied = standalone / "status_presence.py"
        shutil.copyfile(SCRIPT, copied)
        path = self.write(agent())
        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(copied), str(path)],
            capture_output=True, text=True, encoding="utf-8", cwd=self.dir,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["endpoints"][0]["agent_id"], "a")
        tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
        self.assertTrue(imported <= sys.stdlib_module_names, imported)

    def test_sample_three_file_series(self):
        paths = [
            SAMPLES / "snapshot-level-4.json",
            SAMPLES / "snapshot-gone-level-4.json",
            SAMPLES / "snapshot-level-2.json",
        ]
        report = self.ok(*paths)
        self.assertEqual(len(report["endpoints"]), 1)
        endpoint = report["endpoints"][0]
        self.assertEqual(endpoint["agent_id"], "agent-7f3a")
        self.assertEqual(endpoint["present_count"], 3)
        self.assertEqual(endpoint["spans"], [run(0, 2)])
        self.assertEqual(endpoint["gaps"], [])


if __name__ == "__main__":
    unittest.main()
