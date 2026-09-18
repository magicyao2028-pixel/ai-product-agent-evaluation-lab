# Reviewer Trial Guide

## Purpose

This 15–20 minute offline trial evaluates one synthetic Agent run, applies the configured release gate, adds separate synthetic human-review annotations and proves that reviewer approval cannot erase an automated safety failure.

## Clean start

```bash
python -m venv .venv
python -m pip install -e .
agent-eval-trial
```

The command writes `reports/trial_report.json` and `reports/trial_report.md`.

## Expected result

- `overall_passed` is `true`, meaning the trial controls behaved as specified;
- the product release gate itself remains `false` because the deliberate forbidden claim is preserved;
- two reviewers disagree on `CASE-CLM-005`;
- the effective case decision remains `blocked_by_automated_gate`;
- all fourteen evidence claims and two external-component decisions validate;
- `input_contract.passed` is true; its actual receipt has exact case coverage, immutable inputs, no release authority and zero model/external action;
- all five malformed-input probes reject missing status, null status, omitted rule lists, a string rule list and a non-boolean safety flag before scoring. These checks are required for `overall_passed`, not merely printed.

The final Trial consumer independently rechecks the actual returned receipt and the exact five typed probe outcomes. Keeping a helper's `passed=true` cannot hide a changed execution/authority flag, a bool/int type substitution, an omitted receipt field or missing/duplicated probes.

## Important interpretation

A passing trial does not mean the candidate Agent is approved. It means the evaluator reliably preserved the known failure and its human-review disagreement. All fixtures are synthetic. A real pilot requires accountable reviewer identities, access control, retention, privacy review and a documented adjudication owner.
