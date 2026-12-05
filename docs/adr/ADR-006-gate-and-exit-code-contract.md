# ADR-006: Policy gate and exit-code contract

- Status: accepted
- Date: 2026-12-05

## Context

Milestone 2 needs a pure policy gate that decides PASS/FAIL from evaluated
findings, and a clear exit-code contract distinguishing policy failure from
tool failure.

## Decision

- `RuleSeverity` is extended with `critical`, giving the ordering
  `info < warning < error < critical`. A single `severity_rank()` function in
  `domain/findings.py` is the only place severities are compared; no scattered
  raw severity comparisons.
- `domain/gate.py` defines a pure `evaluate_gate(outcomes, fail_on)` returning
  a `GateReport` (result, threshold, highest severity, evaluated/skipped/error
  counts, finding count). A finding fails the gate when its severity is equal
  to or higher than `fail_on`. Skipped rules never fail the gate.
- Rule errors are not policy findings. They are counted in
  `GateReport.error_rule_count` and reflected in the overall tool result and
  exit code. One broken evaluator never silently produces a PASS.
- Exit-code contract:

  | Code | Meaning |
  |------|---------|
  | 0 | Analysis completed and policy gate passed |
  | 1 | Analysis completed and policy gate failed |
  | 2 | Usage, configuration, or input errors |
  | 3 | Internal ArchGuard errors, including evaluator failures |

  Tool failure (rule error) takes precedence over policy failure: if any rule
  evaluator errored, exit code is 3 even if the gate would otherwise pass.
  A skipped rule is not automatically an error; a repository with no
  configured topology may still complete successfully (exit 0) with ARCH-001
  reported as skipped.

## Consequences

- Callers must distinguish policy failure (exit 1, fix the codebase) from
  tool failure (exit 3, fix ArchGuard or its configuration).
- The gate default `--fail-on` is `error`, configurable via
  `--fail-on info|warning|error|critical`.
