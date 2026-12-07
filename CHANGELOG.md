# Changelog

All notable changes to ArchGuard are documented in this file.

## 0.3.0 — Agentic skill v1 (S0–S6)

### Added

- `evals/` deterministic harness: 9 fixtures, `cases.yaml` expectations,
  `evals/run.py` (exit codes, findings, outcomes, coverage, exit-3, truncation,
  explain), CI job, and opt-in live scenarios in `evals/agent/scenarios.md`.

- MIT `LICENSE` (ArchGuard contributors).
- Root `archguard.toml` with the documented layer topology so ArchGuard checks
  itself with `ARCH-001` evaluated rather than skipped.
- `infrastructure/composition.py`, the composition root for the reader,
  extractor, and evaluator registries.
- `tests/test_layering_contract.py`, which fails if any module under
  `src/archguard/application/` imports `archguard.infrastructure`.
- GitHub Actions CI (Ubuntu and Windows; Python 3.11 and 3.13) running the
  unit suite and the self-check, and asserting `ARCH-001` is not skipped.
- `docs/adr/ADR-007-agentic-skill-delivery.md` recording decisions D1–D10.
- `docs/agentic-skill-report.md` (moved from the repository root and linked
  from the plan and roadmap).
- `application/reporting.py`, the single JSON contract v1 serializer.
- Provenance in check JSON: `schema_version`, `engine`, `config.source`,
  `config.hash`, `coverage`, and `exit_code`.
- `infrastructure/extractors/capabilities.py`, the extractor tier seam for the
  language-agnostic track.
- `docs/JSON-CONTRACT.md` and golden fixtures under `tests/golden/` covering a
  clean run, a layering violation, a cycle, a missing topology, and an
  extraction warning.
- `tests/test_reporting.py` for canonical JSON, fingerprints, coverage, exit
  codes, compaction, and finding truncation.
- `application/explain.py` and `archguard explain`, which explain one finding
  with module, import-edge, layer, cycle, and coverage context without reading
  source file contents. Documented in `docs/JSON-CONTRACT.md`.
- `archguard_mcp`, the optional MCP adapter over stdio with four tools:
  `analyze_repository`, `list_rules`, `check_repository`, and
  `explain_finding`. Handlers are SDK-free and testable; the `mcp` SDK is an
  optional extra pinned to the tested `mcp==2.3.0`.
- MCP path policy: operator-controlled allowed roots
  (`ARCHGUARD_ALLOWED_ROOTS`, `CLAUDE_PROJECT_DIR`, working directory,
  `--allow-root`), filesystem-root rejection, and an explicit
  `ARCHGUARD_ALLOW_ANY_ROOT=1` escape hatch logged to stderr.
- MCP size limits (`ARCHGUARD_MAX_FILES`, `ARCHGUARD_MAX_TOTAL_BYTES`,
  `ARCHGUARD_MAX_FINDINGS`) and structured `ok: false` errors with stable
  codes.
- `src/archguard_skill/`, the portable skill: `SKILL.md` with portable
  frontmatter, five reference documents, and `triggers.yaml`. The body states
  the evidence-only trust rule, the fix loop, coverage reporting, and schema
  version compatibility.
- `tests/test_skill_triggers.py`, a vocabulary and structure check for the
  skill description, positive and negative prompts, reference links, and hard
  rules.
- `archguard-install`, which installs the skill and MCP configuration for
  Claude Code, OpenCode, or a generic `AGENTS.md` harness. Supports user and
  project scope, dry runs, JSON output, and uninstall.
- Installer safety: manifest-tracked writes, checksum-guarded uninstall,
  `.archguard.bak` backups, JSONC refusal, invalid-JSON abort before any write,
  and marker-block editing that preserves content outside the block.
- `archguard-install` warns when `archguard-mcp` is not on PATH, since the
  harness spawns the server itself (found by dogfooding the install).

### Changed

- The application layer no longer imports infrastructure. Use cases accept a
  reader, extractors, and evaluators from the composition root.
- `ExtractionWarning` moved to `domain/extraction.py`; compatibility re-exports
  remain in `infrastructure/extractors/`.
- Built-in rules moved to `domain/builtin_rules.py`; compatibility re-exports
  remain in `infrastructure/builtin_rules.py` and `infrastructure/__init__.py`.
- `load_policy` moved from `application/policy_service.py` to
  `infrastructure/policy_loader.py`.
- `docs/ARCHITECTURE.md` now describes the composition root and the reporting
  contract.
- CLI JSON for `analyze`, `check`, and `rules` is now produced only by
  `application/reporting.py`; `cli._format_check_json` is gone.
- `cli._exit_code` moved to `reporting.exit_code_for`.
- `check` now resolves the policy through `load_policy`, so `[policy]
  rules_dir` is honored. Previously it silently used the built-in policy.
- `stats.unlayered_file_count` became `stats.files_outside_layers` and now
  counts every recognized source file outside the configured layers, not only
  Python files. The text label is now "Source files outside configured
  layers".
- The Python extractor skips files above `max_file_bytes` (default 1 MiB) with
  an `ExtractionWarning` instead of parsing them.
- Version bumped to `0.3.0` (agentic skill v1: S0–S6).
- `docs/AGENTIC-SKILL.md` user guide: install per harness, claim limits,
  security limits, troubleshooting.
- S8 language-agnostic plumbing: `ImportEdge.language`, `ExtractionResult` and
  `RepositoryExtraction` moved to `domain/extraction.py`, `LanguageExtractor`
  port, Python parse/resolve split, registry dispatch in `_build_code_model`,
  and a conservative TypeScript/JavaScript extractor (tier 2). ARCH-001 and
  ARCH-002 evaluate all languages with no contract change; no new rule added.

### Removed

- `application/policy_service.py` (its responsibility moved to
  `infrastructure/policy_loader.py`).

### Notes

- Engine verdict behavior is unchanged. The 133 baseline tests still pass,
  plus the S0 layering test and the S1 contract tests.
- No runtime dependencies were added.
- No suppression mechanism was added.
- `check` JSON is a breaking shape change from the unreleased M2 payload; there
  are no external consumers yet. See `docs/JSON-CONTRACT.md`.
