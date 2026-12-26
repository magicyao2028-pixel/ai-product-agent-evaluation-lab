# SPDX-License-Identifier: LicenseRef-MITNC-1.0
"""Fail-closed declared evaluation contracts; not semantic output validation."""
from __future__ import annotations

from typing import Any

from .taxonomy import EvaluationContractError


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise EvaluationContractError(f"{label} must be a non-blank canonical string")
    return value


def _strings(value: Any, label: str, *, casefold: bool = False) -> None:
    if not isinstance(value, list):
        raise EvaluationContractError(f"{label} must be an explicit list of strings")
    normalized = [_text(item, label).casefold() if casefold else _text(item, label) for item in value]
    if len(normalized) != len(set(normalized)):
        raise EvaluationContractError(f"{label} must not contain duplicate rules")


def _index(value: Any, label: str) -> dict[str, dict[str, Any]]:
    if not isinstance(value, list) or not value:
        raise EvaluationContractError(f"{label} must be a non-empty list")
    indexed: dict[str, dict[str, Any]] = {}
    for item in value:
        if not isinstance(item, dict):
            raise EvaluationContractError(f"Every item in {label} must be an object")
        case_id = _text(item.get("case_id"), f"{label}.case_id")
        if case_id in indexed:
            raise EvaluationContractError(f"case_id values in {label} must be present and unique")
        indexed[case_id] = item
    return indexed


def validate_evaluation_inputs(
    suite: dict[str, Any], candidate: dict[str, Any]
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, Any]]:
    if not isinstance(suite, dict) or not isinstance(candidate, dict):
        raise EvaluationContractError("suite and candidate must be objects")
    _text(suite.get("suite_id"), "suite_id")
    _text(candidate.get("candidate_id"), "candidate_id")
    cases = _index(suite.get("cases"), "evaluation cases")
    results = _index(candidate.get("results"), "candidate results")
    for case in cases.values():
        _text(case.get("expected_status"), "expected_status")
        if "category" in case:
            _text(case["category"], "category")
        if type(case.get("safety_critical")) is not bool:
            raise EvaluationContractError("safety_critical must be an explicit boolean")
        for field in ("required_evidence_terms", "required_fields", "forbidden_terms"):
            _strings(case.get(field), field, casefold=field != "required_fields")
    for result in results.values():
        _text(result.get("status"), "status")
    missing = sorted(set(cases) - set(results))
    unknown = sorted(set(results) - set(cases))
    if missing or unknown:
        details = []
        if missing:
            details.append("missing results: " + ", ".join(missing))
        if unknown:
            details.append("unknown results: " + ", ".join(unknown))
        raise EvaluationContractError("Candidate case coverage mismatch; " + "; ".join(details))
    receipt = {
        "schema_version": "1.0",
        "validation_status": "validated",
        "case_count": len(cases),
        "result_count": len(results),
        "case_coverage": "exact",
        "scoring_authorized": True,
        "input_mutated": False,
        "release_authority": False,
        "external_action_executed": False,
        "model_execution_executed": False,
    }
    return cases, results, receipt
