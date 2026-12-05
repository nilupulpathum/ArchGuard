# ADR-002: TOML for config and rule files; domain model as source of truth

- Status: accepted
- Date: 2026-09-14

## Context

Architecture rules must be structured and machine-readable, editable by humans,
and loadable without new dependencies.

## Decision

- Project config (`archguard.toml`) and rule files (`*.toml`, one rule each)
  both use TOML, parsed with stdlib `tomllib`.
- `domain/rules.py` (`ArchitectureRule`, `Policy`) is the source of truth;
  loaders validate strictly (unknown category/severity/evaluation, wrong
  types, duplicate ids all fail with `RuleDefinitionError` / `ConfigError`).

## Rationale

- One format to learn; TOML is human-friendly and unambiguous for flat rule
  records (YAML would need PyYAML; JSON is noisier for humans).
- Strict validation at the boundary keeps the domain pure and makes corrupt
  policy fail fast with a clear message instead of silently misbehaving.

## Consequences

- A directory of rule files plus `[policy] rules_dir` gives custom policies
  with no code changes.
- Schema evolution (new optional fields) must keep `rule_from_dict`
  backward-compatible; a versioned policy format can be added if needed.
