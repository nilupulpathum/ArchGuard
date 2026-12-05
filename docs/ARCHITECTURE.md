# ArchGuard Architecture (Milestone 2)

## Layering

ArchGuard follows clean architecture. Dependencies point inward; outer layers
may use inner ones, never the reverse (this mirrors rule `ARCH-001`, which we
apply to ourselves).

```
CLI (cli.py, __main__.py)
  -> application (use cases: analyze, policy_service, check)
    -> domain (rules, repository, findings, code model, gate — pure,
       dependency-free)
    -> infrastructure (filesystem, rule_loader, builtin_rules, extractors,
       evaluators)
  -> config.py (cross-cutting: used by CLI and application)
```

- **domain/** has no imports from any other ArchGuard package. Rules are
  validated dataclasses; the repository model is a plain inventory; findings,
  the code model, and the policy gate are pure result models.
- **application/** orchestrates: `analyze_repository()` combines config, a
  reader, and a policy into an `AnalysisReport`; `check_repository()` runs the
  full check pipeline (inventory → extraction → code model → rule evaluation
  → policy gate) into a `CheckReport`. It depends on abstractions (concrete
  classes injected with stdlib-friendly defaults).
- **infrastructure/** adapts to the outside world: `os.walk` scanning, TOML
  parsing, the built-in policy, the Python import extractor (`ast`), and the
  rule evaluators (layering, cycles).
- **cli.py** is a thin adapter: parse args, call use cases, format output,
  and map results to exit codes.

## M2 additions

- **Finding / RuleOutcome** (`domain/findings.py`): structured deterministic
  results with rule id, severity, location, message, evidence, and
  recommendation. `RuleOutcome` enforces consistency invariants
  (violated ⇒ findings, passed/skipped/error ⇒ no findings).
- **CodeModel** (`domain/code_model.py`): modules, import edges, and helpers
  for resolved/unresolved dependencies. Kept separate from `RepositoryModel`.
- **Python import extractor** (`infrastructure/extractors/python_imports.py`):
  stdlib `ast`-based, conservative extraction with warnings for syntax errors
  and unreadable files.
- **Architecture layers** (`config.py`): additive `[architecture.layers]`
  section defining an outermost→innermost topology; validated for overlapping
  prefixes.
- **ARCH-001 / ARCH-002 evaluators** (`infrastructure/evaluators/`): layer
  dependency violations and circular module dependencies, registered in a
  simple explicit `EVALUATORS` map.
- **Policy gate** (`domain/gate.py`): pure `evaluate_gate(outcomes, fail_on)`
  with single severity ranking (info < warning < error < critical).
- **CLI `check`** (`cli.py`): text and JSON reports, `--fail-on`, and exit
  codes 0 (pass), 1 (policy failure), 2 (usage/config), 3 (internal/evaluator
  failure).

## Key decisions

1. **Python 3.11+, stdlib only** (see `adr/ADR-001`). `argparse`, `tomllib`,
   `unittest`, and `dataclasses` cover everything Milestone 2 needs.
2. **TOML for config and rule files** (see `adr/ADR-002`). One format, parsed
   by stdlib `tomllib`; the typed domain model is the source of truth and
   file loading is strict (unknown enums, bad types, and duplicates fail).
3. **EvaluationMode on every rule** (see `adr/ADR-003`). The
   deterministic-vs-LLM split is data, visible in `archguard rules` output
   from day one. No LLM code exists by design.
4. **`check` added in M2** (see `adr/ADR-004`). Milestone 2 proves inventory +
   policy + evaluation; `check` is no longer deferred.

## Extension points (for later milestones, not built yet)

- **Language analyzers**: additional extractors (e.g. symbols, call graphs)
  that enrich `CodeModel`. M2 only performs conservative Python import
  analysis.
- **More rules**: registered in the explicit `EVALUATORS` map when an actual
  requirement justifies them.
- **LLM reasoning layer**: consumes deterministic evidence + findings for
  `llm-assisted` rules only, behind an explicit interface (M5).
- **Tool runners**: deterministic security/static-analysis tools wrapped as
  subprocess adapters whose output becomes findings (M4).
