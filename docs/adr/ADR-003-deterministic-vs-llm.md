# ADR-003: Every rule declares its evaluation mode; security is deterministic

- Status: accepted
- Date: 2026-09-14

## Context

The system must distinguish deterministic analysis from LLM-based reasoning,
and security-critical checks must not rely solely on an LLM.

## Decision

- Every `ArchitectureRule` carries `EvaluationMode`: `deterministic`,
  `llm-assisted`, or `manual`.
- Security-category rules are `deterministic` by policy; `llm-assisted`
  means "deterministic evidence first, LLM judgment second" — never LLM-only.
- No LLM code exists in Milestone 1; the mode field makes the future split
  visible in `archguard rules` output from the start.

## Rationale

- Encoding the split as data (not documentation) forces every future rule and
  every future engine component to state its trust basis explicitly.
- Keeps the deterministic engine independently testable and auditable.

## Consequences

- M2's check engine only implements `deterministic` rules; `llm-assisted`
  rules report "not evaluated" with their evidence until M5.
- Adding a security rule with a non-deterministic mode must be rejected by
  policy review (future: enforced in `rule_from_dict` or a policy linter).
