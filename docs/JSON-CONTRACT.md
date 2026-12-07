# ArchGuard JSON Contract v1

- Status: frozen for `schema_version: 1`
- Date: 2026-12-06
- Implementation: `src/archguard/application/reporting.py`
- Golden fixtures: `tests/golden/*.json`

Every adapter builds JSON through `application/reporting.py`. The CLI does
today; the MCP server must do the same later. No adapter may invent its own
payload shape, reorder findings, or compute its own exit code.

## Versioning

`schema_version` is an integer. It changes only when an existing consumer would
break: removing a field, renaming a field, changing a type, or changing a
field's meaning.

Within v1, changes must be additive. Adding a new field, a new language entry,
or a new rule outcome is allowed. Consumers must ignore fields they do not
know. `findings` remains the only source of truth for violations; `outcomes`
contains counts, not duplicate finding arrays.

The engine version is separate from the schema version. `engine.version` is
`archguard.__version__`; a skill must refuse a `schema_version` newer than the
one it knows even when the engine version looks compatible.

## Determinism rules

- `canonical_json()` uses sorted keys, compact separators, and UTF-8.
- The repository root is the only absolute path in the payload. All finding,
  module, and edge paths are repository-relative POSIX paths.
- `config.hash` hashes content only. It excludes the absolute root, the config
  file path, timestamps, and filesystem metadata.
- `findings` is flattened and sorted by `(path, line or 0, rule_id)`. Cycle
  findings have no line and therefore sort with line 0.
- `outcomes` keeps policy order; each entry carries counts only.
- Golden comparisons normalize `repository.root` to `<ROOT>` and
  `engine.version` to `<VERSION>`. `schema_version` and `config.hash` remain
  strict.

## `archguard check --format json`

```json
{
  "schema_version": 1,
  "engine": { "name": "archguard", "version": "0.2.0" },
  "project": "example-service",
  "config": {
    "source": "archguard.toml",
    "hash": "sha256:<64 hex characters>",
    "project_name": "example-service",
    "topology_configured": true,
    "layers": [{ "name": "domain", "prefixes": ["src/domain"] }],
    "exclude": ["docs"]
  },
  "policy": {
    "name": "default",
    "version": "0.1.0",
    "total_rules": 6,
    "enabled_rules": 6,
    "by_category": {},
    "by_evaluation": {}
  },
  "repository": {
    "root": "<absolute path>",
    "file_count": 42,
    "total_bytes": 123456,
    "languages": { "python": 36 },
    "directories": ["src"]
  },
  "code_model": {
    "module_count": 36,
    "import_edge_count": 120,
    "resolved_edge_count": 100,
    "unresolved_edge_count": 20,
    "modules": ["src/app/main.py"]
  },
  "coverage": {
    "complete": false,
    "topology_configured": true,
    "files_outside_layers": 2,
    "resolution_rate": 0.833,
    "languages": {
      "python": {
        "files": 36,
        "modules": 36,
        "edges": 120,
        "resolved": 100,
        "unresolved": 20,
        "tier": 1
      },
      "typescript": {
        "files": 120,
        "modules": 0,
        "edges": 0,
        "resolved": 0,
        "unresolved": 0,
        "tier": null
      }
    },
    "not_analyzed": { "typescript": 120 },
    "extraction_warnings": [
      { "path": "src/bad.py", "reason": "syntax error" }
    ]
  },
  "stats": {
    "module_count": 36,
    "import_edge_count": 120,
    "resolved_edge_count": 100,
    "unresolved_edge_count": 20,
    "files_outside_layers": 2,
    "extraction_warning_count": 1,
    "rule_count": 6,
    "enabled_rule_count": 6,
    "evaluated_rule_count": 2,
    "skipped_rule_count": 4,
    "error_rule_count": 0,
    "finding_count": 1
  },
  "gate": {
    "result": "FAIL",
    "threshold": "error",
    "highest_severity": "error",
    "evaluated_rule_count": 2,
    "skipped_rule_count": 4,
    "error_rule_count": 0,
    "finding_count": 1
  },
  "exit_code": 1,
  "findings": [
    {
      "rule_id": "ARCH-001",
      "severity": "error",
      "location": { "path": "src/domain/order.py", "line": 1 },
      "message": "domain layer depends on the ui layer.",
      "evidence": "src/domain/order.py imports src.ui.views.",
      "recommendation": "Move the dependency behind an application-layer abstraction."
    }
  ],
  "outcomes": [
    {
      "rule_id": "ARCH-001",
      "status": "violated",
      "detail": "",
      "finding_count": 1
    },
    {
      "rule_id": "ARCH-002",
      "status": "passed",
      "detail": "",
      "finding_count": 0
    }
  ],
  "truncated": false
}
```

### Field semantics

- `config.source` is the config file name, or `null` when defaults were used.
- `config.hash` is `sha256:<hex>` over the effective config and the serialized
  policy rules. Two machines with the same content produce the same hash.
- `config.topology_configured` is `true` only when `[architecture.layers]` is
  non-empty.
- `coverage.complete` is `true` only when every inventoried source language has
  a working extractor and there are no extraction warnings. Unresolved external
  imports do not make coverage incomplete, but they are always reported.
- `coverage.not_analyzed` maps each source language with files but no working
  extractor to its file count. `unknown` files (for example Markdown or TOML)
  are not source languages and are excluded.
- `coverage.languages` is grouped by `CodeModule.language`, not by a Python
  assumption. A language entry has `tier: null` when no extractor exists.
- `coverage.files_outside_layers` counts recognized source files that no
  configured layer claims. It is 0 when no topology is configured.
- `coverage.resolution_rate` is `resolved / edges`, rounded to three decimals,
  or `null` when there are no edges.
- `gate.result` reflects findings only. `exit_code` can still be 3 when an
  evaluator errored and the gate passed.
- `stats.files_outside_layers` has the same value as
  `coverage.files_outside_layers`.
- `skipped` never means `passed`. An agent must relay skipped rules.
- `truncated` is `true` when `max_findings` removed findings from the payload.
  `gate.finding_count` and `stats.finding_count` always keep the full count.

### Compact form

The MCP `check_repository` tool uses `compact=True`. That form omits exactly two
unbounded fields:

- `code_model.modules`
- `repository.directories`

Findings and outcomes are never omitted. `max_findings` is applied after the
flatten-and-sort step.

## `archguard analyze --format json`

```json
{
  "schema_version": 1,
  "engine": { "name": "archguard", "version": "0.2.0" },
  "project": "example-service",
  "repository": {
    "root": "<absolute path>",
    "file_count": 42,
    "total_bytes": 123456,
    "languages": { "python": 36 },
    "directories": ["src"]
  },
  "policy": { "name": "default", "version": "0.1.0" },
  "note": "Rule evaluation is available via 'archguard check'.",
  "policy_source": "builtin:default"
}
```

`analyze` performs inventory only. It never evaluates a rule and never reports
a finding.

## `archguard rules --format json`

```json
{
  "schema_version": 1,
  "engine": { "name": "archguard", "version": "0.2.0" },
  "source": "builtin:default",
  "policy": { "name": "default", "version": "0.1.0" },
  "rules": [
    {
      "id": "ARCH-001",
      "title": "Layered dependencies flow inward",
      "description": "...",
      "category": "architecture",
      "severity": "error",
      "evaluation": "deterministic",
      "enabled": true
    }
  ]
}
```

## `archguard explain --format json`

Explains findings the engine already reported. `found` is the signal, not the
exit code: a lookup that ran successfully but matched nothing still exits `0`.

```json
{
  "schema_version": 1,
  "engine": { "name": "archguard", "version": "0.2.0" },
  "project": "example-service",
  "rule_id": "ARCH-001",
  "found": true,
  "match_count": 1,
  "matches": [
    {
      "finding": { "rule_id": "ARCH-001", "location": { "path": "src/domain/order.py", "line": 1 }, "...": "..." },
      "rule": { "id": "ARCH-001", "title": "...", "category": "architecture", "severity": "error", "evaluation": "deterministic" },
      "module": { "path": "src/domain/order.py", "language": "python", "import_count": 1 },
      "outgoing_edges": [
        { "importer": "src/domain/order.py", "importer_layer": "domain",
          "target": "src.ui.views", "resolved": "src/ui/views.py",
          "target_layer": "ui", "line": 1 }
      ],
      "incoming_edges": [],
      "cycle": null,
      "coverage": { "...": "..." }
    }
  ],
  "available": [],
  "coverage": { "...": "..." },
  "truncated": false
}
```

- `matches` are all findings for the rule at the requested path (and line, when
  given). Outgoing and incoming edges are bounded to 100 each.
- `available` lists up to 20 `(rule_id, path, line)` tuples when nothing
  matched, so the caller can correct the query.
- `cycle` is present only for `ARCH-002` findings and is the cycle containing
  the requested path.
- No source file contents are read. Evidence is paths, lines, import names,
  and configured layers only.

## MCP adapter

`archguard_mcp` exposes four tools over stdio: `analyze_repository`,
`list_rules`, `check_repository`, and `explain_finding`. Successful results
reuse the payloads above (`check_repository` uses the compact form) with an
added `"ok": true`. Failures return:

```json
{
  "ok": false,
  "schema_version": 1,
  "engine": { "name": "archguard", "version": "0.2.0" },
  "error": {
    "code": "root_not_allowed",
    "message": "root is outside the allowed roots",
    "details": { "root": "...", "allowed": ["..."] }
  }
}
```

Stable error codes: `root_not_allowed`, `not_a_directory`, `too_large`,
`config_invalid`, `rule_definition_invalid`, `invalid_argument`, `internal`.
A completed check is always `ok: true`, including exit codes `1` and `3`.

## Exit codes

The exit-code contract is unchanged from ADR-006:

| Code | Meaning |
|---|---|
| `0` | Gate passed. |
| `1` | Gate failed on at least one finding at or above `--fail-on`. |
| `2` | Usage, configuration, input, or rules-directory error; no report. |
| `3` | Internal or evaluator failure; a report may still be present. |

`exit_code` is present only for a completed check. `archguard analyze` and
`archguard rules` return 0 when they run. Exit 3 takes precedence over exit 1.

## Policy resolution

`archguard check` resolves the policy through
`infrastructure.policy_loader.load_policy`, exactly like `analyze`. When
`[policy] rules_dir` is set, the rule files in that repo-relative directory
replace the built-in policy. This is covered by
`tests/test_check_cli.py::test_check_honors_policy_rules_dir`.

## Extraction limits

A Python file larger than the extractor's `max_file_bytes` (default 1 MiB) is
not parsed. It produces an `ExtractionWarning` with reason
`file too large: N bytes (limit M)` and no module. The MCP adapter may use a
stricter limit at its boundary.

## Changing this document

1. Decide whether the change is additive within v1 or breaking.
2. For breaking changes, increment `SCHEMA_VERSION`, update this document, and
   add a CHANGELOG entry.
3. Regenerate the golden files with
   `python -c "from tests.golden_support import generate_goldens; generate_goldens()"`
   and review the diff.
4. Keep the 133 baseline tests green and add a test for every new field.
