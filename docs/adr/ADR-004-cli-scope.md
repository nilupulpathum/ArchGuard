# ADR-004: Milestone 1 ships `analyze` + `rules`; `check` waits for M2

- Status: accepted
- Date: 2026-09-14

## Context

The target CLI is `analyze`, `check`, `rules`. Building evaluation now would
couple the foundation to an unevaluated engine design.

## Decision

- M1 implements `analyze` (deterministic inventory + policy resolution) and
  `rules` (policy listing). There is no `check` subcommand, no stub, no
  half-engine.
- `AnalysisReport` explicitly notes that evaluation is not implemented yet.

## Rationale

- Inventory + policy plumbing is independently useful (and testable) and is
  the exact input the M2 engine needs — so M1 ends at a real seam, not an
  arbitrary cut.
- A stub `check` would fake capability; omitting it keeps `--help` honest.

## Consequences

- M2 adds the `Finding` model, deterministic evaluators, and the `check`
  subcommand without changing M1's public behavior.
