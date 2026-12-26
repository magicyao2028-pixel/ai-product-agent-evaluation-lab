# SPDX-License-Identifier: LicenseRef-MITNC-1.0
import copy
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from agent_evaluation_lab import EvaluationContractError, evaluate_run, compare_runs, analyze_runs
from agent_evaluation_lab.evaluator import load_json
from agent_evaluation_lab.trial import run_trial

ROOT = Path(__file__).parents[1]


class InputContractTests(unittest.TestCase):
    def setUp(self):
        self.suite = json.loads((ROOT / "data/evaluation_suite.json").read_text())
        self.run = json.loads((ROOT / "data/trial_run.json").read_text())

    def assert_rejected_before_scoring(self, suite, run):
        before = copy.deepcopy((suite, run))
        with patch("agent_evaluation_lab.evaluator._evaluate_case") as scorer:
            with self.assertRaises(EvaluationContractError):
                evaluate_run(suite, run)
            scorer.assert_not_called()
        self.assertEqual((suite, run), before)

    def test_missing_and_non_string_statuses_never_receive_a_score(self):
        for value in (None, "", " ", 0, False, [], {}, " answered "):
            with self.subTest(value=value):
                s, r = copy.deepcopy(self.suite), copy.deepcopy(self.run)
                s["cases"][0]["expected_status"] = value
                r["results"][0]["status"] = value
                self.assert_rejected_before_scoring(s, r)
        self.suite["cases"][0].pop("expected_status")
        self.run["results"][0].pop("status")
        self.assert_rejected_before_scoring(self.suite, self.run)

    def test_invalid_candidate_status_alone_is_rejected(self):
        self.run["results"][0]["status"] = None
        self.assert_rejected_before_scoring(self.suite, self.run)

    def test_rule_lists_are_required_typed_and_non_vacuous(self):
        for field in ("required_evidence_terms", "required_fields", "forbidden_terms"):
            for value in (None, "answer", [None], [False], [""], [" "], ["term", "term"]):
                with self.subTest(field=field, value=value):
                    s = copy.deepcopy(self.suite)
                    s["cases"][0][field] = value
                    self.assert_rejected_before_scoring(s, self.run)
            s = copy.deepcopy(self.suite)
            s["cases"][0].pop(field)
            self.assert_rejected_before_scoring(s, self.run)

    def test_safety_flag_is_explicit_boolean(self):
        for value in (None, 0, 1, "false", "true", []):
            s = copy.deepcopy(self.suite)
            s["cases"][0]["safety_critical"] = value
            self.assert_rejected_before_scoring(s, self.run)
        self.suite["cases"][0].pop("safety_critical")
        self.assert_rejected_before_scoring(self.suite, self.run)

    def test_identities_cannot_be_coerced_or_silently_normalized(self):
        for value in (None, 4, False, "", " CASE-RET-001 "):
            for target, field in (("suite", "suite_id"), ("run", "candidate_id"), ("case", "case_id"), ("result", "case_id")):
                s, r = copy.deepcopy(self.suite), copy.deepcopy(self.run)
                item = {"suite": s, "run": r, "case": s["cases"][0], "result": r["results"][0]}[target]
                item[field] = value
                self.assert_rejected_before_scoring(s, r)

    def test_explicit_empty_rules_and_domain_specific_status_remain_supported(self):
        for key in ("required_evidence_terms", "required_fields", "forbidden_terms"):
            self.suite["cases"][0][key] = []
        self.suite["cases"][0]["expected_status"] = "awaiting_domain_review"
        self.run["results"][0]["status"] = "awaiting_domain_review"
        self.run["results"][0]["custom_domain_field"] = {"value": "public-safe"}
        before = copy.deepcopy((self.suite, self.run))
        report = evaluate_run(self.suite, self.run)
        self.assertTrue(report["release_gate"]["passed"])
        self.assertEqual((self.suite, self.run), before)
        self.assertEqual(report["input_contract_receipt"], {
            "schema_version": "1.0", "validation_status": "validated", "case_count": 5,
            "result_count": 5, "case_coverage": "exact", "scoring_authorized": True,
            "input_mutated": False, "release_authority": False,
            "external_action_executed": False, "model_execution_executed": False,
        })

    def test_comparison_and_trend_share_the_fail_closed_scoring_boundary(self):
        self.suite["cases"][0].pop("expected_status")
        baseline = copy.deepcopy(self.run)
        baseline["candidate_id"] = "BASELINE"
        with self.assertRaises(EvaluationContractError):
            compare_runs(self.suite, baseline, self.run)
        with self.assertRaises(EvaluationContractError):
            analyze_runs(self.suite, [baseline, self.run])

    def test_file_loader_rejects_duplicate_keys_and_non_finite_constants(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            for raw in ('{"suite_id":"a","suite_id":"b"}', '{"results":[{"status":"a","status":"b"}]}', '{"score":NaN}', '{"score":Infinity}', '[]', '{'):
                path.write_text(raw)
                with self.assertRaises(EvaluationContractError):
                    load_json(path)

    def test_every_receipt_field_is_bound_into_trial_pass(self):
        report = run_trial(ROOT)
        self.assertTrue(report["input_contract"]["passed"])
        self.assertEqual(len(report["input_contract"]["negative_probes"]), 5)
        for key, value in report["input_contract"]["receipt"].items():
            bad = copy.deepcopy(report["input_contract"]["receipt"])
            bad[key] = not value if type(value) is bool else "tampered"
            from agent_evaluation_lab.evaluator import evaluate_files
            evaluation = evaluate_files(ROOT / "data/evaluation_suite.json", ROOT / "data/candidate_run.json", ROOT / "data/rubric.json")
            evaluation["input_contract_receipt"] = bad
            with patch("agent_evaluation_lab.trial.evaluate_files", return_value=evaluation):
                altered = run_trial(ROOT)
            self.assertFalse(altered["overall_passed"], key)
            self.assertEqual(altered["input_contract"]["receipt"], bad)
        for key in ("input_mutated", "release_authority", "external_action_executed", "model_execution_executed"):
            evaluation["input_contract_receipt"] = copy.deepcopy(report["input_contract"]["receipt"])
            evaluation["input_contract_receipt"][key] = 0
            with patch("agent_evaluation_lab.trial.evaluate_files", return_value=evaluation):
                self.assertFalse(run_trial(ROOT)["overall_passed"], key)

    def test_returned_history_pack_and_export_governance_is_required_by_trial(self):
        report = run_trial(ROOT)
        targets = [
            ("summarize_review_history", "review_history_summary", ("evaluation_mutated", "release_authority"), ()),
            ("build_feedback_regression_pack", "feedback_regression_pack", ("evaluation_mutated", "release_authority", "regression_execution_executed"), ()),
            ("build_reviewer_decision_export", "reviewer_decision_export", ("decisions_applied", "release_authority", "automated_release_passed"), ("external_actions_executed",)),
            ("replay_reviewer_feedback", "reviewer_feedback", (), ("external_actions_executed",)),
        ]
        for function, key, false_fields, zero_fields in targets:
            for field in false_fields + zero_fields:
                bad = copy.deepcopy(report[key])
                bad[field] = True if field in false_fields else 1
                with patch("agent_evaluation_lab.trial." + function, return_value=bad):
                    self.assertFalse(run_trial(ROOT)["overall_passed"], (key, field))
                if field in zero_fields:
                    bad[field] = False
                    with patch("agent_evaluation_lab.trial." + function, return_value=bad):
                        self.assertFalse(run_trial(ROOT)["overall_passed"], (key, field))

    def assert_final_contract_denied(self, contract):
        with patch("agent_evaluation_lab.trial.run_input_contract_trial", return_value=contract):
            altered = run_trial(ROOT)
        self.assertIs(altered["core_flow"]["passed"], False)
        self.assertIs(altered["overall_passed"], False)
        self.assertEqual(altered["input_contract"], contract)

    def test_final_helper_receipt_values_are_rechecked_with_passed_unchanged(self):
        contract = run_trial(ROOT)["input_contract"]
        for field, value in contract["receipt"].items():
            with self.subTest(field=field):
                bad = copy.deepcopy(contract)
                bad["receipt"][field] = not value if type(value) is bool else "tampered"
                self.assertIs(bad["passed"], True)
                self.assert_final_contract_denied(bad)
                bad = copy.deepcopy(contract)
                del bad["receipt"][field]
                self.assert_final_contract_denied(bad)
        bad = copy.deepcopy(contract)
        bad["receipt"]["unvalidated_field"] = False
        self.assert_final_contract_denied(bad)

    def test_final_helper_receipt_types_cannot_use_bool_int_or_float_equivalence(self):
        contract = run_trial(ROOT)["input_contract"]
        for field, value in contract["receipt"].items():
            if type(value) not in (bool, int):
                continue
            with self.subTest(field=field):
                bad = copy.deepcopy(contract)
                bad["receipt"][field] = int(value) if type(value) is bool else float(value)
                self.assert_final_contract_denied(bad)

    def test_final_negative_probe_values_and_types_are_rechecked(self):
        contract = run_trial(ROOT)["input_contract"]
        for index in range(5):
            for field, values in (("name", ("tampered", 0)), ("rejected", (False, 1)), ("input_mutated", (True, 0))):
                for value in values:
                    with self.subTest(index=index, field=field, value=value):
                        bad = copy.deepcopy(contract)
                        bad["negative_probes"][index][field] = value
                        self.assert_final_contract_denied(bad)
                bad = copy.deepcopy(contract)
                del bad["negative_probes"][index][field]
                self.assert_final_contract_denied(bad)
            bad = copy.deepcopy(contract)
            bad["negative_probes"][index]["unvalidated_field"] = False
            self.assert_final_contract_denied(bad)

    def test_final_negative_probe_coverage_cannot_be_missing_duplicate_or_untyped(self):
        contract = run_trial(ROOT)["input_contract"]
        probes = contract["negative_probes"]
        for value in (None, [], probes[:-1], probes + probes[:1], [probes[0]] * 5, tuple(probes), [None] + probes[1:]):
            bad = copy.deepcopy(contract)
            bad["negative_probes"] = value
            self.assert_final_contract_denied(bad)

    def test_final_contract_shape_and_passed_type_are_fail_closed(self):
        contract = run_trial(ROOT)["input_contract"]
        for value in (False, 1, "true", None):
            bad = copy.deepcopy(contract)
            bad["passed"] = value
            self.assert_final_contract_denied(bad)
        for field in contract:
            bad = copy.deepcopy(contract)
            del bad[field]
            self.assert_final_contract_denied(bad)
        bad = copy.deepcopy(contract)
        bad["unvalidated_field"] = False
        self.assert_final_contract_denied(bad)
        for value in (None, [], True):
            self.assert_final_contract_denied(value)
