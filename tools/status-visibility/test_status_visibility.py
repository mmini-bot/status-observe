import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "status_visibility.py"
SAMPLES = ROOT / "samples"

ALL_SEVEN = (
    "availability.effective",
    "availability.since",
    "availability.process",
    "availability.hang_suspected",
    "progress.phase",
    "progress.step",
    "progress.steps_total",
)


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPT), *args],
        capture_output=True,
        text=True,
    )


class StatusVisibilityTests(unittest.TestCase):
    def test_level_4_sample_exposes_progress_and_hides_sensitive_and_runtime(self) -> None:
        sample = SAMPLES / "snapshot-level-4.json"
        res = run_cli(str(sample))
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["snapshot_count"], 1)
        ep = data["snapshots"][0]["endpoints"][0]
        self.assertEqual(ep["agent_id"], "agent-7f3a")
        self.assertEqual(ep["level"], "holder")
        self.assertEqual(ep["withheld"], [])
        for field in ALL_SEVEN:
            self.assertEqual(ep["fields"][field], "present", field)

        # Sensitive values, runtime.pid, runtime.started_at, and field values must not appear.
        for forbidden in (
            "Refactoring the parser",
            "on-call operator name",
            "issue#123",
            "41822",
            "2026-12-27T09:02:11Z",
            "testing",
            "busy",
        ):
            self.assertNotIn(forbidden, res.stdout)

    def test_level_1_sample_omits_progress_fields(self) -> None:
        sample = SAMPLES / "snapshot-level-1.json"
        res = run_cli(str(sample))
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        ep = data["snapshots"][0]["endpoints"][0]
        self.assertEqual(ep["agent_id"], "agent-7f3a")
        self.assertEqual(ep["level"], "presence")
        self.assertEqual(ep["fields"]["availability.effective"], "present")
        self.assertEqual(ep["fields"]["availability.since"], "present")
        for field in (
            "availability.process",
            "availability.hang_suspected",
            "progress.phase",
            "progress.step",
            "progress.steps_total",
        ):
            self.assertEqual(ep["fields"][field], "omitted", field)

    def test_gone_sample_filters_sensitive_withheld(self) -> None:
        sample = SAMPLES / "snapshot-gone-level-4.json"
        res = run_cli(str(sample))
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        ep = data["snapshots"][0]["endpoints"][0]
        self.assertEqual(ep["agent_id"], "agent-7f3a")
        self.assertEqual(ep["level"], "holder")
        self.assertEqual(ep["withheld"], [])
        for field in ALL_SEVEN:
            self.assertEqual(ep["fields"][field], "present")
        self.assertNotIn("gone", json.dumps(ep))
        self.assertNotIn("agent_gone", res.stdout)

    def test_multiple_files_preserve_caller_order_and_summarize(self) -> None:
        s4 = str(SAMPLES / "snapshot-level-4.json")
        s1 = str(SAMPLES / "snapshot-level-1.json")
        s2 = str(SAMPLES / "snapshot-level-2.json")
        res = run_cli(s4, s1, s2, s1)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["inputs"], [s4, s1, s2, s1])
        self.assertEqual(data["snapshot_count"], 4)
        self.assertEqual(
            [snap["endpoints"][0]["level"] for snap in data["snapshots"]],
            ["holder", "presence", "progress", "presence"],
        )
        summary = data["endpoints"][0]
        self.assertEqual(summary["agent_id"], "agent-7f3a")
        self.assertEqual(summary["positions"], [0, 1, 2, 3])
        self.assertEqual(summary["observation_count"], 4)
        self.assertEqual(summary["fields"]["availability.effective"], {"present": 4, "omitted": 0})
        self.assertEqual(summary["fields"]["progress.phase"], {"present": 2, "omitted": 2})

    def test_array_and_wrapper_shapes_and_empty_snapshots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p_empty_arr = Path(tmp) / "empty_arr.json"
            p_empty_wrap = Path(tmp) / "empty_wrap.json"
            p_multi = Path(tmp) / "multi.json"
            p_empty_arr.write_text("[]", encoding="utf-8")
            p_empty_wrap.write_text(json.dumps({"agents": []}), encoding="utf-8")
            p_multi.write_text(
                json.dumps(
                    {
                        "agents": [
                            {
                                "agent_id": "agent-b",
                                "schema": 1,
                                "level": 4,
                                "availability": {"effective": None, "hang_suspected": False},
                                "progress": {"step": 0},
                                "withheld": [
                                    "progress.phase",
                                    "sensitive",
                                    "sensitive.operator",
                                    "nested.sensitive.token",
                                    123,
                                    None,
                                    "availability.process",
                                ],
                            },
                            {
                                "agent_id": "agent-a",
                                "withheld": "not-a-list",
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            res = run_cli(str(p_empty_arr), str(p_multi), str(p_empty_wrap))
            self.assertEqual(res.returncode, 0, res.stderr)
            data = json.loads(res.stdout)
            self.assertEqual(data["snapshots"][0]["endpoints"], [])
            self.assertEqual(data["snapshots"][2]["endpoints"], [])
            eps = data["snapshots"][1]["endpoints"]
            self.assertEqual([e["agent_id"] for e in eps], ["agent-a", "agent-b"])
            # Non-string level -> null
            self.assertIsNone(eps[0]["level"])
            self.assertIsNone(eps[1]["level"])
            # Non-list withheld -> []
            self.assertEqual(eps[0]["withheld"], [])
            # Filtered withheld preserves order of non-sensitive strings
            self.assertEqual(eps[1]["withheld"], ["progress.phase", "availability.process"])
            # Keys with null/false/0 values count as present
            self.assertEqual(eps[1]["fields"]["availability.effective"], "present")
            self.assertEqual(eps[1]["fields"]["availability.hang_suspected"], "present")
            self.assertEqual(eps[1]["fields"]["progress.step"], "present")
            self.assertEqual(eps[1]["fields"]["progress.phase"], "omitted")

    def test_sensitive_values_never_leak_to_stdout(self) -> None:
        secret = "TOP_SECRET_MARKER_XYZ_999"
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "snap.json"
            p.write_text(
                json.dumps(
                    {
                        "agent_id": "agent-sec",
                        "schema": 1,
                        "level": "holder",
                        "runtime": {"pid": 987654, "started_at": "2026-01-01T00:00:00Z"},
                        "sensitive": {"note": secret, "nested": {"k": secret}},
                        "withheld": ["sensitive", f"sensitive.{secret}", "custom.sensitive.x", "progress"],
                    }
                ),
                encoding="utf-8",
            )
            res = run_cli(str(p))
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertNotIn(secret, res.stdout)
            self.assertNotIn("987654", res.stdout)
            self.assertNotIn("2026-01-01T00:00:00Z", res.stdout)
            data = json.loads(res.stdout)
            self.assertEqual(data["snapshots"][0]["endpoints"][0]["withheld"], ["progress"])

    def test_invalid_inputs_exit_1_with_empty_stdout(self) -> None:
        cases = [
            ("empty_obj.json", "{}"),
            ("empty_in_arr.json", "[{}]"),
            ("missing_id.json", '{"schema": 1}'),
            ("blank_id.json", '{"agent_id": "   ", "schema": 1}'),
            ("bad_schema_str.json", '{"agent_id": "a", "schema": "1"}'),
            ("bad_schema_bool.json", '{"agent_id": "a", "schema": true}'),
            ("bad_schema_int.json", '{"agent_id": "a", "schema": 2}'),
            ("bad_schema_float.json", '{"agent_id": "a", "schema": 1.0}'),
            ("dup_id.json", '[{"agent_id": "a"}, {"agent_id": "a"}]'),
            ("bad_wrapper.json", '{"agents": [], "extra": 1}'),
            ("bad_agents_type.json", '{"agents": {}}'),
            ("bad_json.json", "{not json"),
            ("top_primitive.json", "42"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for name, content in cases:
                with self.subTest(case=name):
                    p = Path(tmp) / name
                    p.write_text(content, encoding="utf-8")
                    res = run_cli(str(p))
                    self.assertEqual(res.returncode, 1)
                    self.assertEqual(res.stdout, "")
                    self.assertTrue(res.stderr.strip())

            missing = Path(tmp) / "does-not-exist.json"
            res = run_cli(str(missing))
            self.assertEqual(res.returncode, 1)
            self.assertEqual(res.stdout, "")
            self.assertTrue(res.stderr.strip())

    def test_usage_errors_exit_2_with_empty_stdout(self) -> None:
        res_no_args = run_cli()
        self.assertEqual(res_no_args.returncode, 2)
        self.assertEqual(res_no_args.stdout, "")

        res_bad_flag = run_cli("--unknown-option", str(SAMPLES / "snapshot-level-1.json"))
        self.assertEqual(res_bad_flag.returncode, 2)
        self.assertEqual(res_bad_flag.stdout, "")

    def test_input_files_not_modified(self) -> None:
        sample = SAMPLES / "snapshot-level-4.json"
        before = hashlib.sha256(sample.read_bytes()).hexdigest()
        res = run_cli(str(sample))
        self.assertEqual(res.returncode, 0, res.stderr)
        after = hashlib.sha256(sample.read_bytes()).hexdigest()
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
