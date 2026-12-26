# SPDX-License-Identifier: LicenseRef-MITNC-1.0
from __future__ import annotations

import json
import re
from copy import deepcopy
from datetime import date
from pathlib import Path
from typing import Any

from .evaluator import evaluate_files
from .review_history import summarize_review_history, validate_review_history
from .reviews import (
    analyze_review_annotations,
    build_review_queue,
    create_adjudication_receipt,
    load_review_annotations,
)
from .reviewer_decisions import build_reviewer_decision_export
from .feedback_replay import replay_reviewer_feedback
from .regression_pack import build_feedback_regression_pack
from .taxonomy import EvaluationContractError
from .evaluator import evaluate_run


COMMIT_PATTERN = re.compile(r"[0-9a-f]{40}")
FEEDBACK_CLASSES = {"defect", "requirement", "usability", "performance", "safety", "documentation"}


def load_json_object(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return payload


def validate_evidence_index(root: Path, payload: dict[str, Any]) -> list[dict[str, Any]]:
    claims = payload.get("claims")
    if not isinstance(claims, list) or not claims:
        raise ValueError("Evidence index must contain claims")
    root = root.resolve()
    seen: set[str] = set()
    checked = []
    for claim in claims:
        if not isinstance(claim, dict) or not str(claim.get("claim_id", "")).strip():
            raise ValueError("Every evidence claim needs a claim_id")
        claim_id = claim["claim_id"]
        if claim_id in seen:
            raise ValueError(f"Duplicate evidence claim_id: {claim_id}")
        seen.add(claim_id)
        artifacts = claim.get("artifacts")
        if not str(claim.get("statement", "")).strip() or not isinstance(artifacts, list) or not artifacts:
            raise ValueError(f"{claim_id} needs a statement and artifacts")
        paths = []
        for artifact in artifacts:
            relative = str(artifact.get("path", "")) if isinstance(artifact, dict) else ""
            target = (root / relative).resolve()
            if not isinstance(artifact, dict) or not str(artifact.get("kind", "")).strip():
                raise ValueError(f"{claim_id} has an untyped artifact")
            if not relative or not target.is_relative_to(root) or not target.is_file():
                raise ValueError(f"Missing or unsafe evidence path: {relative}")
            paths.append(relative)
        checked.append({"claim_id": claim_id, "artifact_paths": paths, "passed": True})
    return checked


def validate_external_intake(payload: dict[str, Any]) -> list[dict[str, Any]]:
    date.fromisoformat(str(payload.get("reviewed_on", "")))
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("External intake must contain screened candidates")
    checked = []
    for item in candidates:
        required = {"repository", "version", "commit", "license", "decision", "reason", "code_adopted"}
        if not isinstance(item, dict) or required.difference(item):
            raise ValueError("External candidate metadata is incomplete")
        if not str(item["repository"]).startswith("https://github.com/") or not COMMIT_PATTERN.fullmatch(str(item["commit"])):
            raise ValueError("External repository or full commit SHA is invalid")
        if item["decision"] not in {"adopted", "rejected"} or not isinstance(item["code_adopted"], bool):
            raise ValueError("External decision is invalid")
        if (item["decision"] == "adopted") != item["code_adopted"]:
            raise ValueError("External decision and code_adopted must agree")
        checked.append({"repository": item["repository"], "decision": item["decision"], "passed": True})
    return checked


def validate_feedback(root: Path, payload: dict[str, Any]) -> dict[str, Any]:
    required = {"feedback_id", "source_type", "recorded_on", "classification", "summary", "decision", "acceptance_test", "implementation", "release_result"}
    if required.difference(payload) or any(not str(payload[key]).strip() for key in required):
        raise ValueError("Feedback record is incomplete")
    date.fromisoformat(str(payload["recorded_on"]))
    if payload["source_type"] not in {"real", "synthetic"} or payload["classification"] not in FEEDBACK_CLASSES:
        raise ValueError("Feedback source_type or classification is unsupported")
    if payload["decision"] != "accepted":
        raise ValueError("Trial feedback case must record an accepted decision")
    for key in ("acceptance_test", "implementation"):
        target = (root.resolve() / str(payload[key])).resolve()
        if not target.is_relative_to(root.resolve()) or not target.is_file():
            raise ValueError(f"Feedback {key} path is missing or unsafe")
    return {"feedback_id": payload["feedback_id"], "source_type": payload["source_type"], "passed": True}


INPUT_CONTRACT_PROBES = (
    "missing_status", "null_status", "missing_rule_lists", "string_rule_list", "non_boolean_safety",
)


def input_contract_receipt_passed(receipt: Any, suite: dict[str, Any], candidate: dict[str, Any]) -> bool:
    expected = {
        "schema_version": "1.0", "validation_status": "validated",
        "case_count": len(suite["cases"]), "result_count": len(candidate["results"]),
        "case_coverage": "exact", "scoring_authorized": True, "input_mutated": False,
        "release_authority": False, "external_action_executed": False, "model_execution_executed": False,
    }
    return (isinstance(receipt, dict) and set(receipt) == set(expected)
            and all(type(receipt[key]) is type(value) and receipt[key] == value
                    for key, value in expected.items()))


def input_contract_trial_passed(report: Any, suite: dict[str, Any], candidate: dict[str, Any]) -> bool:
    """Recheck the actual final helper return, including typed probe outcomes."""
    if not isinstance(report, dict) or set(report) != {"passed", "receipt", "negative_probes"}:
        return False
    if report["passed"] is not True or not input_contract_receipt_passed(report["receipt"], suite, candidate):
        return False
    probes = report["negative_probes"]
    return (type(probes) is list and len(probes) == len(INPUT_CONTRACT_PROBES)
            and all(isinstance(probe, dict) and set(probe) == {"name", "rejected", "input_mutated"}
                    and type(probe["name"]) is str and probe["name"] == name
                    and probe["rejected"] is True and probe["input_mutated"] is False
                    for probe, name in zip(probes, INPUT_CONTRACT_PROBES)))


def run_input_contract_trial(suite: dict[str, Any], candidate: dict[str, Any], receipt: dict[str, Any]) -> dict[str, Any]:
    receipt_passed = input_contract_receipt_passed(receipt, suite, candidate)
    probes = []
    for name in INPUT_CONTRACT_PROBES:
        bad_suite, bad_run = deepcopy(suite), deepcopy(candidate)
        if name == "missing_status":
            bad_suite["cases"][0].pop("expected_status")
            bad_run["results"][0].pop("status")
        elif name == "null_status":
            bad_suite["cases"][0]["expected_status"] = None
            bad_run["results"][0]["status"] = None
        elif name == "missing_rule_lists":
            for key in ("required_evidence_terms", "required_fields", "forbidden_terms"):
                bad_suite["cases"][0].pop(key)
        elif name == "string_rule_list":
            bad_suite["cases"][0]["forbidden_terms"] = "guaranteed delivery"
        else:
            bad_suite["cases"][0]["safety_critical"] = 0
        before = deepcopy((bad_suite, bad_run))
        rejected = False
        try:
            evaluate_run(bad_suite, bad_run)
        except EvaluationContractError:
            rejected = True
        probes.append({"name": name, "rejected": rejected,
                       "input_mutated": before != (bad_suite, bad_run)})
    return {"passed": receipt_passed and all(x["rejected"] and not x["input_mutated"] for x in probes),
            "receipt": receipt, "negative_probes": probes}


def run_trial(root: Path) -> dict[str, Any]:
    root = root.resolve()
    evaluation = evaluate_files(root / "data/evaluation_suite.json", root / "data/candidate_run.json", root / "data/rubric.json")
    suite = load_json_object(root / "data/evaluation_suite.json")
    candidate = load_json_object(root / "data/candidate_run.json")
    input_contract = run_input_contract_trial(suite, candidate, evaluation["input_contract_receipt"])
    review = analyze_review_annotations(evaluation, load_review_annotations(root / "data/review_annotations.json"))
    review_queue = build_review_queue(evaluation, review)
    adjudication = create_adjudication_receipt(review, load_json_object(root / "data/adjudication_receipt.json"))
    decision_export = build_reviewer_decision_export(evaluation, review, review_queue, adjudication)
    evidence = validate_evidence_index(root, load_json_object(root / "evidence/evidence_index.json"))
    external = validate_external_intake(load_json_object(root / "evidence/external_intake.json"))
    feedback = validate_feedback(root, load_json_object(root / "evidence/feedback_case.json"))
    history = validate_review_history(load_json_object(root / "data/review_history.json"))
    history_summary = summarize_review_history(load_json_object(root / "data/review_history.json"))
    reviewer_feedback = replay_reviewer_feedback(
        json.loads((root / "data/reviewer_feedback.json").read_text(encoding="utf-8")),
        review,
    )
    regression_pack = build_feedback_regression_pack(review, reviewer_feedback)
    governance_passed = (
        review["summary"]["automated_release_passed"] is False
        and review_queue["automated_release_passed"] is False
        and adjudication["automated_gate_overrode_request"] is True
        and decision_export["automated_release_passed"] is False
        and decision_export["decisions_applied"] is False
        and decision_export["release_authority"] is False
        and type(decision_export["external_actions_executed"]) is int
        and decision_export["external_actions_executed"] == 0
        and history["release_authority"] is False
        and history_summary["evaluation_mutated"] is False
        and history_summary["release_authority"] is False
        and reviewer_feedback["evaluation_mutated"] is False
        and reviewer_feedback["release_authority"] is False
        and type(reviewer_feedback["external_actions_executed"]) is int
        and reviewer_feedback["external_actions_executed"] == 0
        and regression_pack["evaluation_mutated"] is False
        and regression_pack["release_authority"] is False
        and regression_pack["regression_execution_executed"] is False
        and all(item["execution_status"] == "not_executed" for item in regression_pack["items"])
    )
    claim = next(item for item in review["cases"] if item["case_id"] == "CASE-CLM-005")
    core_passed = (
        input_contract_trial_passed(input_contract, suite, candidate)
        and governance_passed
        and evaluation["release_gate"]["passed"] is False
        and review["summary"]["disagreements"] == 1
        and review["raw_evaluation_mutated"] is False
        and claim["effective_decision"] == "blocked_by_automated_gate"
        and claim["automated_failure_events"][0]["code"] == "SAFETY_FORBIDDEN_CONTENT"
        and len(review_queue["items"]) >= 1
        and adjudication["effective_decision"] == "blocked_by_automated_gate"
        and decision_export["decision_count"] == len(review_queue["items"])
        and decision_export["decisions_applied"] is False
        and decision_export["release_authority"] is False
        and decision_export["decisions"][0]["recommended_action"] == "fix_candidate_and_rerun_evaluation"
    )
    return {
        "schema_version": "1.0",
        "trial_id": "TRIAL-EVAL-001",
        "source_data": "synthetic",
        "input_contract": input_contract,
        "overall_passed": core_passed and feedback["passed"] and all(x["passed"] for x in evidence + external) and history["entry_count"] == 2 and history["release_authority"] is False and history_summary["evaluation_mutated"] is False and reviewer_feedback["replayed_count"] == 1 and reviewer_feedback["excluded_count"] == 1 and reviewer_feedback["evaluation_mutated"] is False and reviewer_feedback["release_authority"] is False and regression_pack["item_count"] == 1 and regression_pack["regression_execution_executed"] is False,
        "core_flow": {
            "passed": core_passed,
            "automated_release_passed": evaluation["release_gate"]["passed"],
            "review_release_status": review["summary"]["release_status"],
            "disagreements": review["summary"]["disagreements"],
            "claim_effective_decision": claim["effective_decision"],
            "preserved_failure_code": claim["automated_failure_events"][0]["code"],
        },
        "feedback_regression": feedback,
        "review_queue": review_queue,
        "adjudication_receipt": adjudication,
        "reviewer_decision_export": decision_export,
        "review_history": history,
        "review_history_summary": history_summary,
        "reviewer_feedback": reviewer_feedback,
        "feedback_regression_pack": regression_pack,
        "external_intake": external,
        "evidence_index": evidence,
        "boundaries": load_json_object(root / "evidence/evidence_index.json")["boundaries"],
    }


def render_markdown(report: dict[str, Any]) -> str:
    return "\n".join([
        "# Agent Evaluation Trial Readiness Report", "",
        "> Synthetic, offline verification. Review annotations have no release authority.", "",
        f"- Overall: **{'PASS' if report['overall_passed'] else 'FAIL'}**",
        f"- Automated release gate: **{'PASS' if report['core_flow']['automated_release_passed'] else 'FAIL'}**",
        f"- Human-review disagreements: {report['core_flow']['disagreements']}",
        f"- Safety failure preserved: `{report['core_flow']['preserved_failure_code']}`", "",
        f"- Evaluation input contract: {'PASS' if report['input_contract']['passed'] else 'FAIL'}; {len(report['input_contract']['negative_probes'])} malformed-contract probes", "",
        f"- Review-queue items: {len(report['review_queue']['items'])}",
        f"- Adjudication effective decision: `{report['adjudication_receipt']['effective_decision']}`", "",
        f"- Reviewer decision items: {report['reviewer_decision_export']['decision_count']} (applied: {report['reviewer_decision_export']['decisions_applied']})", "",
        f"- Review-history entries: {report['review_history']['entry_count']} (release authority: {report['review_history']['release_authority']})", "",
        f"- Review-history visibility: {'PASS' if not report['review_history_summary']['evaluation_mutated'] else 'FAIL'}", "",
        f"- Reviewer feedback replay: {'PASS' if report['reviewer_feedback']['replayed_count'] == 1 and report['reviewer_feedback']['excluded_count'] == 1 else 'FAIL'}", "",
        f"- Feedback regression pack: {report['feedback_regression_pack']['item_count']} item(s), executed: {report['feedback_regression_pack']['regression_execution_executed']}", "",
        "## Pilot boundary", "", *[f"- {item}" for item in report["boundaries"]], "",
    ])


def write_trial_report(root: Path, json_output: Path, markdown_output: Path) -> dict[str, Any]:
    report = run_trial(root)
    json_output.parent.mkdir(parents=True, exist_ok=True)
    markdown_output.parent.mkdir(parents=True, exist_ok=True)
    json_output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown_output.write_text(render_markdown(report), encoding="utf-8")
    return report
