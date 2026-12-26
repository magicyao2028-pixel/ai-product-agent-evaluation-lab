# SPDX-License-Identifier: LicenseRef-MITNC-1.0
"""Deterministic release-gate evaluation for AI products and Agents."""

from .comparison import compare_files, compare_runs, write_comparison
from .evaluator import evaluate_files, evaluate_run, write_report
from .rubric import RubricConfig, default_rubric, load_rubric
from .reviews import analyze_review_annotations, analyze_review_files, write_review_report
from .reviewer_decisions import build_reviewer_decision_export
from .review_history import summarize_review_history, validate_review_history
from .feedback_replay import replay_reviewer_feedback
from .regression_pack import build_feedback_regression_pack
from .trend import analyze_files, analyze_runs, write_trend
from .taxonomy import EvaluationContractError

__all__ = [
    "compare_files",
    "compare_runs",
    "evaluate_files",
    "evaluate_run",
    "RubricConfig",
    "EvaluationContractError",
    "analyze_files",
    "analyze_runs",
    "analyze_review_annotations",
    "analyze_review_files",
    "default_rubric",
    "load_rubric",
    "write_comparison",
    "write_report",
    "write_review_report",
    "build_reviewer_decision_export",
    "validate_review_history",
    "summarize_review_history",
    "replay_reviewer_feedback",
    "build_feedback_regression_pack",
    "write_trend",
]
__version__ = "1.3.0"
