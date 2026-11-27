# Handoff

## Current state

- Release stage: v1.3.0 trial-readiness prototype with post-M10 input-contract hardening and opt-in CLI gate exit status.
- Maintenance completed: M10/10.
- Core flow: suite + rubric + candidate → automated failure evidence → separate human annotations → consensus/disagreement → non-overridable safety gate → deterministic trial evidence.
- Sample result: 4/5 cases pass; a deliberate prohibited-claim failure blocks release.
- Public data: synthetic only.
- Runtime cost: zero paid API dependency.

## Verification command

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m agent_evaluation_lab.cli data/evaluation_suite.json data/candidate_run.json --rubric data/rubric.json --json-output reports/evaluation_report.json --markdown-output reports/evaluation_report.md
PYTHONPATH=src python -m agent_evaluation_lab.comparison_cli data/evaluation_suite.json data/baseline_run.json data/candidate_run.json --rubric data/rubric.json --json-output reports/comparison_report.json --markdown-output reports/comparison_report.md
PYTHONPATH=src python -m agent_evaluation_lab.trend_cli data/evaluation_suite.json data/baseline_run.json data/trial_run.json data/candidate_run.json --rubric data/rubric.json --json-output reports/trend_report.json --markdown-output reports/trend_report.md
PYTHONPATH=src python -m agent_evaluation_lab.review_cli reports/evaluation_report.json data/review_annotations.json --json-output reports/review_report.json --markdown-output reports/review_report.md
PYTHONPATH=src python -m agent_evaluation_lab.trial_cli
```

## M6 result

- Added a bounded queue for failed, disputed and adjudication-required cases.
- Added a synthetic adjudication receipt that records reviewer accountability but cannot reopen an automated safety failure.
- The trial now verifies queue export, receipt validation and authority preservation.
- Added a chronological, append-only review-history fixture and validator. It preserves snapshot digests and review status while explicitly granting no release authority.
- Added a deterministic reviewer-decision export that maps blocked, disputed and review-blocked cases to bounded next actions without applying decisions or changing automated evidence.

## M8 result

- Added a deterministic review-history visibility summary with status and source counts.
- Summary output is descriptive only and cannot alter evaluation evidence or release authority.

## Maintenance status

The planned ten-round maintenance sequence is complete. Any later work requires a new bounded contract and must preserve immutable automated evidence and the same synthetic/public-safe boundary.

## M9 result

- Added replay of accepted synthetic reviewer feedback as regression metadata; pending and rejected records remain excluded.
- Duplicate IDs, unknown annotation references, invalid dates and applied feedback fail closed.
- Replay cannot mutate evaluation evidence or grant release authority.

## M10 result

- Added a deterministic future regression pack derived only from accepted feedback whose annotations and evaluation cases still exist.
- Unknown references, duplicate feedback, non-accepted records, mutated reports and authoritative replay inputs fail closed.
- Pack generation remains descriptive: it executes no regression, mutates no evaluation and grants no release authority.

## Known limitations

- phrase-level deterministic rules only;
- five synthetic cases;
- one three-run synthetic history only; no persistence or real reviewer history;
- no model execution, latency or cost evidence;
- no database, accounts, hosted API or real user study;
- browser view uses the bundled sample report.

## Post-M10 P3 result

- Baseline: 49 tests and Trial PASS. Missing both expected/actual status, null statuses, or omitted rule lists could falsely produce score 1.0 and a passing release gate.
- Added a fail-closed declared-input validator before rubric/scoring. Strict canonical string identities/statuses, explicit typed rule lists, boolean safety flags and exact coverage are required.
- Suite/run file loading rejects duplicate JSON keys and non-finite constants. Explicit empty rule lists and arbitrary non-blank domain statuses/business fields remain supported.
- A validation receipt and five negative probes are bound into Trial PASS; direct tests prove malformed inputs never call the scorer, preserve input data and fail every tampered receipt field.
- Package, import version and new changelog entry are aligned at 1.2.0. The historical 1.1.0 changelog described M10 while package metadata still said 1.0.0; that historical mismatch is not reused as the new release.
- This proves declared-contract checking only, not semantic truth, a complete safety policy, model execution, real adoption or release authority. M10/10 remains unchanged.

## 2026-11-28 CLI gate exit status

- `agent-eval` and `python -m agent_evaluation_lab.cli` accept optional `--fail-on-blocked`: blocked reports exit 1, passing reports exit 0, after normal stdout or requested JSON/Markdown output.
- The default remains exit 0 for valid blocked or passing reports; invalid inputs still exit nonzero. Other CLIs, scoring, report content and the deliberate sample failure are unchanged.
- Real subprocess regressions cover blocked/passing runs with and without the flag, stdout and byte-identical JSON/Markdown reports, malformed evaluation input and invalid CLI arguments.
- Validation: 68 tests pass from source and from a fresh non-editable wheel installation; 16 installed console/module output-and-exit combinations and four malformed-input checks pass. Source and installed Trial both pass with identical report bytes and the automated sample gate still false.
- Package/import version is 1.3.0. All fixtures remain synthetic; a passing gate or process grants no production release authority. M10/10 remains unchanged.
