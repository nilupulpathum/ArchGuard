# ADR-001: Python with stdlib-only tooling for Milestone 1

- Status: accepted
- Date: 2026-09-14

## Context

ArchGuard needs config parsing, a CLI, file scanning, and tests, and must stay
extensible toward static analysis and LLM integration.

## Decision

Implement Milestone 1 in Python 3.11+ using only the standard library
(`argparse`, `tomllib`, `dataclasses`, `unittest`).

## Rationale

- Python has the strongest ecosystem for the project's future (AST parsing,
  security scanners, LLM SDKs), so no later rewrite is needed.
- The stdlib already covers every M1 requirement; addingrafter pytest, Typer,
  or Pydantic now would be framework-before-need.
- `src/` layout with clean-architecture packages keeps multi-language support
  open (analyzers are future plug-in modules).

## Consequences

- Zero-install onboarding (`PYTHONPATH=src` or `pip install -e .`).
- Revisit test runner (pytest) only when fixtures/parametrization pain appears.
