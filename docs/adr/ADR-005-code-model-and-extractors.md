# ADR-005: Code model, import extractors, and rule evaluators

- Status: accepted
- Date: 2026-12-05

## Context

Milestone 2 needs to extract code relationships (Python imports), represent
them in a common model, and evaluate architecture rules against them. The
repository inventory (`RepositoryModel`) must stay separate from code-level
relationships (`CodeModel`), per the approved architecture.

## Decision

- `RepositoryModel` (files, languages, directories) and `CodeModel`
  (modules, import edges) remain separate domain models. `CodeModel` holds
  only what extractors have determined — no classes, functions, symbols, or
  call graphs in M2.
- A new `domain/code_model.py` defines `ImportEdge`, `CodeModule`, and
  `CodeModel` as immutable dataclasses with deterministic, sorted helpers
  (`resolved_edges`, `unresolved_edges`, `imports_for`, `summary`).
- A new `infrastructure/extractors/python_imports.py` provides a stdlib
  `ast`-based Python import extractor. It is conservative by design:
  resolves only local modules/packages with sufficient evidence, marks
  external/ambiguous/unresolved imports as `resolved=None`, never guesses
  dynamic imports, and never invents dependencies by filename similarity.
  Syntax errors and unreadable files become `ExtractionWarning` records with
  file and reason; they never crash the repository analysis and never silently
  become a successful analysis.
- Extraction results expose enough information to show how much of the
  repository was actually analyzed (module count, resolved/unresolved edge
  counts, warnings).
- Rule evaluation uses an explicit evaluator registry
  (`EVALUATORS = {"ARCH-001": ..., "ARCH-002": ...}`) in the infrastructure
  layer, with a `RuleEvaluator` protocol defined in the application layer. No
  plugin discovery, DI container, or factory hierarchy.
- ARCH-001 (layer dependency violations) and ARCH-002 (circular module
  dependencies) are registered built-in deterministic rules. Cycle detection
  uses an iterative graph traversal to avoid recursion-depth problems and
  reports one finding per cycle with the complete dependency chain.

## Consequences

- Import resolution is intentionally limited for M2: `src/` layouts and
  imports without an explicit path prefix may stay unresolved. This is visible
  in reports as unresolved edges, not silently dropped.
- `archguard check` now exists and returns exit codes per ADR-006.
