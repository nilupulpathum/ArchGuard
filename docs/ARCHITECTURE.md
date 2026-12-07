# ArchGuard Architecture (Milestone 2)

## Layering

ArchGuard follows clean architecture. Dependencies point inward; outer layers
may use inner ones, never the reverse (this mirrors rule `ARCH-001`, which we
apply to ourselves).

```
CLI (cli.py, __main__.py)   MCP adapter (archguard_mcp/)
  -> infrastructure (adapters + composition root)
    -> application (use cases: analyze, check, explain)
      -> domain (rules, repository, findings, code model, gate, built-in rules,
         extraction warnings, graph — pure, dependency-free)
      -> shared (config.py, __init__.py — stdlib only, innermost)
```

- **domain/** has no imports from any other ArchGuard package. Rules are
  validated dataclasses; the repository model is a plain inventory; findings,
  the code model, the policy gate, built-in rules (`domain/builtin_rules.py`),
  and extraction warnings (`domain/extraction.py`) are pure data and result
  models.
- **application/** orchestrates: `analyze_repository()` combines config, an
  injected reader, and a policy into an `AnalysisReport`; `check_repository()`
  runs the full check pipeline (inventory → extraction → code model → rule
  evaluation → policy gate) into a `CheckReport`. It accepts the reader,
  extractors, and evaluators as injected collaborators and imports no
  infrastructure. Policy defaults come from `domain/builtin_rules.py`.
  `reporting.py` is the single JSON serializer for every adapter; it implements
  the versioned contract documented in `docs/JSON-CONTRACT.md`.
  `explain.py` gives one reported finding its import-edge, layer, cycle, and
  coverage context (paths and line numbers only; file contents are never
  read), and both the CLI and the future MCP tool call it.
- **infrastructure/** adapts to the outside world: `os.walk` scanning, TOML
  parsing, policy loading (`policy_loader.py`), the Python import extractor
  (`ast`), and the rule evaluators (layering, cycles).
  `infrastructure/composition.py` is the composition root
  (`default_reader`, `default_extractors`, `default_evaluators`); it is the
  single place that knows which concrete adapters satisfy the use cases.
- **cli.py** is a thin adapter: parse args, compose dependencies through the
  composition root, call use cases, format output, and map results to exit
  codes.
- **archguard_mcp/** is the MCP adapter: it exposes the same use cases as the
  CLI over stdio, adds a path allowlist and operator size limits, and contains
  no rule logic. The official `mcp` SDK is an optional dependency
  (`archguard[mcp]`); importing the package does not require it. Tool handlers
  live in `tools.py` and are testable without the SDK.

Moving a helper into the domain or infrastructure does not mean moving a layer.
`application/` stays between `infrastructure/` and `domain/`; it receives
adapters from outside instead of importing them. Compatibility re-exports for
the moved `ExtractionWarning` and built-in rules remain in `infrastructure/`
for one release.

## M2 additions

- **Finding / RuleOutcome** (`domain/findings.py`): structured deterministic
  results with rule id, severity, location, message, evidence, and
  recommendation. `RuleOutcome` enforces consistency invariants
  (violated ⇒ findings, passed/skipped/error ⇒ no findings).
- **CodeModel** (`domain/code_model.py`): modules, import edges, and helpers
  for resolved/unresolved dependencies. Kept separate from `RepositoryModel`.
- **Python import extractor** (`infrastructure/extractors/python_imports.py`):
  stdlib `ast`-based, conservative extraction with warnings for syntax errors
  and unreadable files. `ExtractionWarning` itself is a domain result type
  (`domain/extraction.py`), re-exported by the extractor for compatibility.
  Parsing and path resolution are split: `python_resolver.py` owns the
  repository-layout knowledge.
- **TypeScript/JavaScript extractor**
  (`infrastructure/extractors/typescript_imports.py`): conservative regex
  extraction (no parser dependency). Relative specifiers resolve with
  extension and index probing; bare specifiers stay unresolved. Both languages
  feed the same rules through the extractor registry; `ImportEdge.language`
  records which extractor produced each edge.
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
- **JSON contract v1** (`application/reporting.py`): one serializer for
  `analyze`, `check`, and `rules`, with `schema_version`, `engine`,
  `config.hash`, per-language `coverage`, flattened/sorted findings, and
  `exit_code`. `check_report_to_dict(compact=True)` omits the unbounded module
  and directory lists for adapter use. See `docs/JSON-CONTRACT.md`.
- **Coverage** (`application/reporting.py`): groups files, modules, and edges
  by `CodeModule.language`, reports `not_analyzed` languages, and distinguishes
  "no findings" from "not analyzed". `files_outside_layers` counts every
  recognized source file outside the configured topology.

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
5. **Composition root** (see `adr/ADR-007`). Concrete adapters are wired in
   `infrastructure/composition.py`; the application layer depends on the
   reader/extractor/evaluator protocols and imports no infrastructure. The
   built-in policy lives in the domain because it is pure data.
6. **Agentic-skill delivery** (see `adr/ADR-007`). The MCP SDK is an optional
   adapter dependency (`archguard[mcp]`), never a core dependency. The engine
   remains the only verdict authority.
7. **Versioned machine contract** (see `docs/JSON-CONTRACT.md`). All adapters
   serialize through `application/reporting.py`. `schema_version` changes only
   on breaking changes; additive changes are allowed within v1. The contract
   carries provenance (`engine`, `config.hash`, `coverage`) so a skill can
   detect drift and qualify a clean result.

## Extension points (for later milestones, not built yet)

- **Language analyzers**: additional extractors (e.g. symbols, call graphs)
  that enrich `CodeModel`. Python has full `ast` extraction (tier 1);
  TypeScript/JavaScript has conservative regex extraction (tier 2). Both feed
  the same rules through the extractor registry.
- **More rules**: registered in the explicit `EVALUATORS` map when an actual
  requirement justifies them.
- **LLM reasoning layer**: consumes deterministic evidence + findings for
  `llm-assisted` rules only, behind an explicit interface (M5).
- **Tool runners**: deterministic security/static-analysis tools wrapped as
  subprocess adapters whose output becomes findings (M4).
