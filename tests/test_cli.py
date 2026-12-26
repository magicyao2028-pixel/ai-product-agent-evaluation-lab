# SPDX-License-Identifier: LicenseRef-MITNC-1.0
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import agent_evaluation_lab
from agent_evaluation_lab import evaluate_files, write_report


ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "data/evaluation_suite.json"
RUBRIC = ROOT / "data/rubric.json"


class EvaluationCliTests(unittest.TestCase):
    def run_cli(self, directory, candidate, *options):
        env = os.environ.copy()
        # Keep the child on the tested package even with relative PYTHONPATH=src.
        env["PYTHONPATH"] = str(Path(agent_evaluation_lab.__file__).resolve().parents[1])
        return subprocess.run(
            [sys.executable, "-B", "-m", "agent_evaluation_lab.cli",
             str(SUITE), str(candidate), "--rubric", str(RUBRIC), *options],
            cwd=directory, env=env, capture_output=True, text=True, encoding="utf-8",
        )

    def test_stdout_gate_exit_codes_and_report_parity(self):
        for candidate_name, passed in (("candidate_run.json", False), ("trial_run.json", True)):
            candidate = ROOT / "data" / candidate_name
            expected = evaluate_files(SUITE, candidate, RUBRIC)
            for fail_on_blocked in (False, True):
                with self.subTest(candidate=candidate_name, flag=fail_on_blocked), TemporaryDirectory() as directory:
                    options = ("--fail-on-blocked",) if fail_on_blocked else ()
                    result = self.run_cli(directory, candidate, *options)
                    self.assertEqual(result.returncode, int(fail_on_blocked and not passed), result.stderr)
                    self.assertEqual(result.stderr, "")
                    self.assertEqual(json.loads(result.stdout), expected)
                    self.assertEqual(json.loads(result.stdout)["release_gate"]["passed"], passed)

    def test_requested_reports_exist_before_gate_exit_and_are_unchanged(self):
        for candidate_name, passed in (("candidate_run.json", False), ("trial_run.json", True)):
            candidate = ROOT / "data" / candidate_name
            expected = evaluate_files(SUITE, candidate, RUBRIC)
            for fail_on_blocked in (False, True):
                with self.subTest(candidate=candidate_name, flag=fail_on_blocked), TemporaryDirectory() as directory:
                    directory = Path(directory)
                    json_path, markdown_path = directory / "actual.json", directory / "actual.md"
                    expected_json, expected_markdown = directory / "expected.json", directory / "expected.md"
                    write_report(expected, expected_json, expected_markdown)
                    options = ("--fail-on-blocked",) if fail_on_blocked else ()
                    result = self.run_cli(directory, candidate, "--json-output", str(json_path),
                                          "--markdown-output", str(markdown_path), *options)
                    self.assertEqual(result.returncode, int(fail_on_blocked and not passed), result.stderr)
                    self.assertEqual(result.stderr, "")
                    self.assertEqual(result.stdout.strip(), f"Report written to {json_path} and {markdown_path}")
                    self.assertEqual(json_path.read_bytes(), expected_json.read_bytes())
                    self.assertEqual(markdown_path.read_bytes(), expected_markdown.read_bytes())

    def test_invalid_evaluation_input_remains_nonzero_with_or_without_flag(self):
        with TemporaryDirectory() as directory:
            candidate = Path(directory) / "invalid.json"
            payload = json.loads((ROOT / "data/candidate_run.json").read_text(encoding="utf-8"))
            payload["results"][0].pop("status")
            candidate.write_text(json.dumps(payload), encoding="utf-8")
            for options in ((), ("--fail-on-blocked",)):
                with self.subTest(options=options):
                    result = self.run_cli(directory, candidate, *options)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("EvaluationContractError", result.stderr)
                    self.assertEqual(result.stdout, "")

    def test_invalid_cli_input_remains_nonzero(self):
        with TemporaryDirectory() as directory:
            result = self.run_cli(directory, ROOT / "data/candidate_run.json", "--unknown-option")
            self.assertEqual(result.returncode, 2)
            self.assertIn("unrecognized arguments", result.stderr)


if __name__ == "__main__":
    unittest.main()
