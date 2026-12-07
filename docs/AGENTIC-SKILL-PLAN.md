# ArchGuard Agentic Skill — Staged Execution Plan

| Field | Value |
|---|---|
| Status | Complete. S0–S8 implemented. |
| Date | 2026-12-06 |
| Source report | [agentic-skill-report.md](agentic-skill-report.md) |
| Baseline commit | `c7d97cf` (M2 polish) |
| Baseline tests | 133 passing on Python 3.14.3 (Windows) |
| Target | ArchGuard installable as an agentic skill for Claude Code, OpenCode, and any MCP-capable harness |
| Supersedes | Nothing. This plan operationalizes the source report. |

---

## 1. Objective and definition of done

Turn the existing deterministic engine into three portable artifacts with one
source of truth:

1. **Engine** — the existing `src/archguard` core. It remains the only component
   allowed to produce a verdict.
2. **MCP server** — `archguard-mcp`, a read-only stdio adapter over the
   application layer.
3. **Skill** — `SKILL.md` plus references that teach an agent when to call the
   engine and how to read its evidence.
4. **Installer** — `archguard-install`, which places the skill and MCP
   registration where each harness expects them.

The work is done when all of the following are true:

- [ ] `archguard-mcp` exposes four read-only tools and passes schema and
      transport tests.
- [ ] `SKILL.md` triggers on architecture requests and forbids invented
      findings.
- [ ] `archguard-install` is idempotent, reversible, and tested in a temporary
      HOME on Windows and Linux.
- [ ] CI gates on unit tests, JSON contract snapshots, MCP tests, installer
      end-to-end tests, and a deterministic eval suite.
- [ ] `archguard check .` passes on ArchGuard itself with a real layer topology
      (not "skipped because no topology").
- [ ] A clean machine can run `pipx install "archguard[mcp]"`,
      `archguard-install --harness auto`, restart the harness, ask
      "audit this repo's architecture", and receive only engine findings with
      coverage.
- [ ] No existing engine behavior regresses. The 133 baseline tests remain
      green, and new tests cover every added seam.

Non-goals for the first skill release:

- Auto-fix tools. The agent edits code; the engine stays read-only.
- Policy editing by the agent. Policy changes are human decisions.
- LLM-assisted or manual rule evaluation. Those outcomes stay `skipped`.
- Remote or hosted analysis. Local execution is the trust feature.
- Non-Python extraction. That is the separate L0–L4 track in §12.

---

## 2. Baseline: what the repository actually contains

Verified by reading the code at `c7d97cf`, not inferred from the report.

| Area | Current state | Consequence for this plan |
|---|---|---|
| CLI | `analyze`, `check`, `rules` in `src/archguard/cli.py` | MCP `explain_finding` has no CLI equivalent yet |
| Check API | `application.check.check_repository(root, *, config, policy, reader, extractors, evaluators, fail_on)` | MCP can call it directly; no new engine needed |
| Exit codes | 0 pass, 1 policy fail, 2 usage/config, 3 internal; implemented privately as `cli._exit_code` | Must move into a shared application function before MCP |
| JSON output | `CheckReport.summary()` excludes findings; `cli._format_check_json()` duplicates the payload and includes findings | Two divergent serializers; freeze one before building tools |
| Provenance | No `engine_version`, `config_hash`, or `schema_version` in reports | Add in Stage S1 |
| Policy loading | `check` builds the built-in policy; it never calls `load_policy`, so `[policy] rules_dir` is ignored | Existing bug; fix in S1 |
| Explain | No application function; only `CodeModel` helpers | Add in S2 |
| Suppressions | None. Only global `[analysis] exclude`, rule `enabled`, or severity changes | The report's "scoped suppression" step is not implementable in v1 |
| Extraction | Python only, stdlib `ast`; conservative with warnings | Report coverage honestly; no false "clean" claims |
| Reader limits | No file-count or byte cap | Add caps at the MCP adapter boundary in S3 |
| Self-check | No root `archguard.toml`, no CI workflow. The documented topology (`cli → infrastructure → application → domain → shared`) currently fails with 11 `application → infrastructure` findings. Ordering infrastructure inside application makes the check pass but hides those edges | S0 must fix the composition root before self-check can gate |
| Packaging | `pyproject.toml` has one console script and no extras or package data | S7 adds `mcp`/`dev` extras and entry points |
| Harness artifacts | No `skill/`, `mcp/`, `installer/`, or `adapters/` | All new work |
| License | `pyproject.toml` says MIT; no `LICENSE` file | Add in S0 |

---

## 3. Corrections to the source report

The report is directionally correct. These points must be corrected before
implementation, or the plan will encode wrong assumptions.

| Report claim | Reality | Resolution |
|---|---|---|
| "M2 already enforces this and dogfoods ARCH-001" (§3.2) | No root config, no CI. With the documented layer order, ArchGuard flags 11 `application → infrastructure` edges (for example `application/check.py:20` and `application/analyze.py:17`). Ordering infrastructure inside application hides them | S0 fixes the composition root, then adds a gating self-check |
| "JSON output schema of `check` … already stable in M2" (§11 Phase A) | Two serializers exist and disagree. Exit-code logic is private to the CLI. No version or hash | S1 defines one contract module and deletes the duplication |
| `explain_finding` maps to existing helpers (§6.4) | No application-level explain function and no CLI command | S2 adds `application/explain.py` and `archguard explain` |
| "If exception: add a scoped, documented suppression" (§5.4) | The engine has no suppression mechanism. Only global exclude, rule disable, or severity change | v1 forbids suppressions. An optional suppression feature is deferred |
| OpenCode MCP config uses `mcp.archguard` and `enabled` (§14.2) | Current OpenCode schema is `mcp.servers.archguard`, `type: "local"`, `command: [...]`, and `disabled`, not `enabled` | S5 writes the current schema; prefer `opencode mcp add` |
| Skill folder only at `.opencode/skills` (§2.2) | OpenCode also reads `~/.config/opencode/skills` and, for compatibility, `.claude/skills` and `~/.claude/skills` | S5 supports native paths; a single install can serve both harnesses |
| `bootstrap.sh` (§4) | This project is developed on Windows; shell-only scripts break the environment | Use Python modules and console scripts |
| "Skill checks engine version at startup" (§13) | A skill is instructions, not an executable | Version travels in MCP `initialize` and every tool result; the skill tells the agent to compare |
| MCP can be added without new dependencies (implied) | The core is stdlib-only, but a correct MCP server needs protocol handling | Keep the core zero-dependency; add the official MCP SDK as an optional extra |
| `uvx archguard-mcp` (§8.3) | No package, entry point, or extra exists | S7 adds and smoke-tests the path |
| Report's "three Python coupling points" (§16.2) | `python_imports.extract_repository()` also filters `language == "python"` | L0 must generalize both `check.py` and the extractor helper |

One additional bug found while reading the code: `cmd_check` in `cli.py` never
calls `load_policy`, so a configured `[policy] rules_dir` is ignored by
`archguard check`. MCP must not copy that behavior. S1 fixes it and adds a
regression test.

---

## 4. Decisions to lock before coding

Record these in `docs/adr/ADR-007-agentic-skill-delivery.md` during S0. The
recommendation is the default if no objection is raised.

| ID | Decision | Recommendation | Why |
|---|---|---|---|
| D1 | MCP dependency strategy | Optional extra `archguard[mcp]` using the official Python MCP SDK. Core and CLI stay stdlib-only | Protocol negotiation is not worth hand-rolling; `pip install archguard` must stay dependency-free |
| D2 | Package layout | Monorepo, same distribution: `src/archguard_mcp/`, `src/archguard_installer/`, `src/archguard_skill/` | Version lockstep and one install; split later only if the MCP server grows independent |
| D3 | Skill source of truth | `src/archguard_skill/` is the packaged source, loaded with `importlib.resources`. A root `skill/` copy is optional and CI-checked for identity | Wheels must carry the skill files; `data-files` paths are brittle |
| D4 | Distribution order | `pipx`/`uvx` for the server, `archguard-install` for skill files, PyPI last | Proves installation before publishing |
| D5 | Naming | Command `archguard-mcp`; package `archguard_mcp`; extra `archguard[mcp]`; installer `archguard-install` | Matches the report and console-script conventions |
| D6 | Eval fixtures | Committed `evals/fixtures/`, not `/tmp` | CI must be reproducible |
| D7 | Contract versioning | Integer `schema_version: 1`; additive changes only within v1 | Prevents silent drift between skill and engine |
| D8 | Exit-code contract | Unchanged: 0/1/2/3 per ADR-006 | Existing CI and users depend on it |
| D9 | Verdict authority | Only the engine produces findings. MCP and skill are read-only adapters | The trust model depends on it |
| D10 | Suppression policy | No suppression feature in v1. Accepted exceptions are policy changes and need explicit approval | Shipping an unauditable ignore mechanism would undermine the gate |

---

## 5. Target shape

```
Harness (Claude Code / OpenCode / Cursor / Codex / MCP host)
  │
  ├── reads  src/archguard_skill/SKILL.md + reference/
  │            (installed to harness skill directory)
  │
  └── calls  archguard-mcp  (stdio, optional extra)
               │  tools: analyze_repository, list_rules,
               │         check_repository, explain_finding
               │
               └── imports application layer only
                     │
                     └── src/archguard (deterministic engine, unchanged)

Non-MCP harness fallback: CLI (analyze / rules / check / explain)
Installer: archguard-install (skill files + MCP registration + AGENTS.md block)
```

Dependency rule: `archguard_mcp` and `archguard_installer` are outer adapters.
They may import `archguard.application` and `archguard.config`. They must not
import evaluator internals or reimplement rule logic. If a tool needs data the
application layer does not expose, extend the application layer with tests.

---

## 6. Stage map

Stages are ordered by dependency, not by size. S0–S4 produce the first usable
skill. S5–S7 make it distributable and verified. S8 is a parallel engine track.

```
S0 decisions + dogfood + CI
 └─ S1 machine contract v1
     ├─ S2 explain + coverage APIs
     │   └─ S3 MCP server
     │       └─ S4 skill contract
     │           └─ S5 installer + adapters
     │               └─ S6 evals
     │                   └─ S7 distribution + docs
     └─ S8 (parallel) L0 language-agnostic plumbing → L1 TypeScript
```

| Stage | Outcome | Depends on | Estimate |
|---|---|---|---|
| S0 | Decisions recorded; composition root fixed; repo self-checks; CI baseline | — | 1.5–2.5 days |
| S1 | One versioned JSON contract; policy bug fixed; provenance added | S0 | 1–2 days |
| S2 | `explain_finding` and coverage outputs, CLI parity | S1 | 1–2 days |
| S3 | Working stdio MCP server with four tools and safety limits | S1, S2 | 3–5 days |
| S4 | `SKILL.md`, references, trigger tests | S3 (schemas frozen) | 2–3 days |
| S5 | Installer, Claude/OpenCode/AGENTS adapters, e2e tests | S3, S4 | 3–5 days |
| S6 | Committed fixtures, deterministic eval runner, optional live eval | S3, S4 | 3–5 days |
| S7 | PyPI/uvx path, docs, release 0.3.0 | S5, S6 | 1–2 days |
| S8 | Language-agnostic plumbing; TypeScript extractor | S1 (parallel) | 5–8 days |

Estimates are engineering days for one person familiar with the codebase. They
exclude review latency and live-model eval runs.

Traceability to the source report:

| Report section | Plan stage |
|---|---|
| §2 harness surfaces, §7 compatibility | S4, S5 |
| §3 target architecture, §4 layout | S0, D2, D3 |
| §5 skill design | S4 |
| §6 MCP design | S3 |
| §8 distribution and installer | S5, S7 |
| §9 security and trust | S3, §10 |
| §10 determinism and evidence | S1, S4, S6 |
| §11 phases A–F | S1, S3, S4, S5, S6, S7 |
| §12 testing and evals | §9 |
| §13 risks | §10 |
| §14.5 open questions | §13 |
| §16 language-agnostic expansion | S8 |

---

## 7. Stage details

### S0 — Freeze decisions, fix the composition root, dogfood, add CI

**Goal.** Remove ambiguity before writing adapters, and make the repository
prove its own claims without reordering the layers to hide real violations.

**The problem S0 must resolve.** Applying ArchGuard's own documented layer
order (`cli → infrastructure → application → domain`) produces 11 findings:

```
application/analyze.py:17       imports FilesystemRepositoryReader
application/analyze.py:49       imports builtin_policy (lazy)
application/check.py:20         imports ExtractionWarning, PythonImportExtractor
application/check.py:26,27      imports FilesystemRepositoryReader, builtin_policy
application/check.py:135        imports EVALUATORS (lazy)
application/policy_service.py:9,10  imports builtin_policy, load_rules_dir
```

Ordering infrastructure inside application makes the check pass, but that is
exactly the kind of configuration change the skill will forbid an agent from
making. Fix the code instead.

**Work items.**

1. Write `docs/adr/ADR-007-agentic-skill-delivery.md` covering D1–D10. Note
   that the MCP SDK is an optional adapter dependency, not a core dependency.
2. Add `LICENSE` (MIT, "ArchGuard contributors").
3. Add a composition root so the application layer has no infrastructure
   imports:
   - Move `ExtractionWarning` to `domain/extraction.py`. Re-export it from
     `infrastructure/extractors/python_imports.py` for one release so existing
     imports keep working.
   - Move `builtin_rules` to `domain/builtin_rules.py`. Built-in rules are
     pure domain data. Keep a re-export in infrastructure if external tests
     import it.
   - Move `load_policy` to `infrastructure/policy_loader.py`. Policy
     resolution reads TOML files, so it belongs with adapters.
   - Add `infrastructure/composition.py` with `default_reader(config)`,
     `default_extractors(root)`, and `default_evaluators()`. Policy loading
     stays in `infrastructure/policy_loader.py`.
   - Change `analyze_repository(root, *, config, policy=None, reader)` to
     require `reader` and to default `policy` from the domain.
   - Change `check_repository(root, *, config, policy=None, reader,
     extractors, evaluators, fail_on)` to require `reader`, `extractors`, and
     `evaluators`, with no infrastructure imports. Import `RuleSeverity` at
     module scope.
   - Update `cli.py` to build dependencies through `infrastructure.composition`
     and pass them into both use cases.
   - Update the two direct test call sites (`test_app_cli.py`,
     `test_check.py`). Add `tests/test_layering_contract.py`, which parses
     every module under `src/archguard/application/` and fails if it imports
     `archguard.infrastructure` or `..infrastructure`.
   - Update `application/__init__.py` exports. Keep compatibility re-exports
     in `infrastructure/__init__.py` and
     `infrastructure/extractors/__init__.py` for one release.
   - Update `docs/ARCHITECTURE.md` to describe the composition root instead of
     "stdlib-friendly defaults inside application".
4. Add the root `archguard.toml` with the documented order:

   ```toml
   [project]
   name = "archguard"

   [analysis]
   exclude = ["tests", "examples", "docs", "evals"]

   [architecture.layers]
   cli = ["src/archguard/cli.py", "src/archguard/__main__.py"]
   infrastructure = ["src/archguard/infrastructure"]
   application = ["src/archguard/application"]
   domain = ["src/archguard/domain"]
   shared = ["src/archguard/__init__.py", "src/archguard/config.py"]
   ```

   `shared` is innermost so every layer may import `config.py`; `config.py`
   imports only stdlib. Do not move `infrastructure` inside `application` to
   make the check pass.
5. Add `.github/workflows/ci.yml`:
   - Matrix: Ubuntu and Windows; Python 3.11 and 3.13.
   - Steps: install `-e .`, run `python -m unittest discover -s tests`,
     run `python -m archguard check . --fail-on error`.
   - Fail if ARCH-001 reports `skipped` on this repository.
6. Decide whether to keep the source report at the repository root or move it
   to `docs/agentic-skill-report.md`. Link it from this plan and `ROADMAP.md`.
7. Add a `CHANGELOG.md` with an `Unreleased` section.

**Acceptance.**

- [ ] `rg "infrastructure" src/archguard/application` returns no imports.
- [ ] `python -m archguard check .` exits 0 with ARCH-001 `passed`, not
      `skipped`.
- [ ] The self-check uses the documented order, not a convenience ordering.
- [ ] CI is green on both operating systems.
- [ ] ADR-007 is accepted and linked from `docs/ARCHITECTURE.md`.

**Verification.**

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests
python -m archguard check . --fail-on error
```

**Out of scope.** No MCP, skill, or installer code.

---

### S1 — Freeze the machine contract (report Phase A)

**Goal.** One canonical serializer and one exit-code function, used by the CLI,
MCP, and tests. No adapter may invent its own JSON.

**Work items.**

1. Add `src/archguard/application/reporting.py`:
   - `SCHEMA_VERSION = 1`
   - `canonical_json(payload) -> str` using `sort_keys=True`,
     `separators=(",", ":")`, UTF-8.
   - `config_fingerprint(config, policy) -> str` returning
     `sha256:<hex>` over effective config plus serialized rules. Exclude the
     absolute root and file paths so the hash is machine-independent.
   - `coverage_for(report) -> dict` (see §8.1). Group edges by
     `CodeModule.language`; do not assume Python.
   - `exit_code_for(report) -> int` (moved from `cli._exit_code`).
   - `check_report_to_dict(report, *, compact=False, max_findings=None) ->
     dict`. `compact=True` omits `code_model.modules` and
     `repository.directories`; findings and outcomes stay.
   - `analysis_report_to_dict(report, *, policy_source) -> dict`.
   - `rules_to_dict(policy, source) -> dict`.
2. Add `src/archguard/infrastructure/extractors/capabilities.py` with a small
   constant describing known extractors:

   ```python
   EXTRACTOR_CAPABILITIES = {
       "python": {"tier": 1, "available": True},
   }
   ```

   This is a seam for L0, not a full registry yet.
3. Replace `cli._format_check_json` with a call to
   `reporting.check_report_to_dict(report, compact=False)`.
4. Replace `cli._exit_code` with `reporting.exit_code_for`.
5. Fix `cmd_check` to resolve policy and pass composed dependencies:

   ```python
   from archguard.infrastructure.composition import (
       default_evaluators, default_extractors, default_reader,
   )
   from archguard.infrastructure.policy_loader import load_policy

   policy, policy_source = load_policy(config, repo_root)
   report = check_repository(
       repo_root,
       config=config,
       policy=policy,
       reader=default_reader(config),
       extractors=default_extractors(repo_root),
       evaluators=default_evaluators(),
       fail_on=fail_on,
   )
   ```

   Add a test proving `[policy] rules_dir` now affects `check`.
6. Replace `CheckReport._unlayered_file_count` with
   `coverage.files_outside_layers`, counting every inventoried file whose
   language is recognized when layers are configured. When no layers are
   configured, the value is 0 and `topology_configured` is false. Update
   `_format_check_text` to read the new field and label it "Source files
   outside configured layers". This fixes the Python-only count without
   changing the gate.
7. Add extraction size guard: files above `max_file_bytes` (default 1 MiB)
   produce an `ExtractionWarning` and no module. Keep it configurable in the
   extractor constructor; the MCP adapter sets a stricter default if needed.
8. Add golden tests:
   - `tests/golden/check_clean.json`
   - `tests/golden/check_layer_violation.json`
   - `tests/golden/check_cycle.json`
   - `tests/golden/check_no_topology.json`
   - `tests/golden/check_syntax_warning.json`
   - Normalize the absolute `root` to `<ROOT>` and `engine.version` to
     `<VERSION>` before comparison. Keep `schema_version` and `config.hash`
     strict.
9. Document the contract in `docs/JSON-CONTRACT.md`, including field
   semantics, determinism rules, and the additive-change policy.

**Acceptance.**

- [ ] CLI text output is unchanged except the "unlayered files" label.
- [ ] CLI JSON is produced only by `application/reporting.py`.
- [ ] `archguard check` honors `[policy] rules_dir`.
- [ ] Golden files cover pass, layering failure, cycle, skipped topology, and
      extraction warning.
- [ ] `engine`, `schema_version`, `config.hash`, `coverage`, and `exit_code`
      are present in JSON.
- [ ] All 133 baseline tests still pass.

**Verification.**

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests
python -m archguard check . --format json | ConvertFrom-Json | Select-Object schema_version, engine, exit_code
```

**Risk.** Changing `stats.unlayered_file_count` semantics can surprise CI. The
0.2.0 minor version bump and CHANGELOG entry cover it. Keep the gate logic
untouched.

---

### S2 — Explain and coverage application APIs

**Goal.** Give the agent a way to inspect one finding without reimplementing
analysis, and give the CLI parity with the future `explain_finding` tool.

**Work items.**

1. Add `src/archguard/application/explain.py`:
   - `explain_finding(report: CheckReport, rule_id: str, path: str,
     line: int | None = None) -> ExplainResult`.
   - Match findings by `rule_id` and `location.path`; filter by `line` when
     provided. Return all matches with `match_count`.
   - For a matched finding, return:
     - the finding dict,
     - the module (`path`, `language`, import count),
     - the import edges originating at that module, bounded to 100,
     - incoming edges from other modules that resolve to that path, bounded to
       100,
     - the layer of the importer and of each resolved target,
     - the cycle containing the path for ARCH-002, computed from
       `CodeModel.resolved_edges()`,
     - the coverage object.
   - Never read source file contents. Evidence is paths, lines, and import
     names only.
   - When no finding matches, return `found: false` plus a bounded list of
     available `(rule_id, path, line)` tuples so the agent can correct itself.
2. Add `archguard explain <repository> --rule RULE --path PATH [--line N]
   [--format text|json]` to `cli.py`.
   - Exit 0 when the command ran (including `found: false`); 2 on usage or
     config error; 3 on internal error. Document that `found` is the signal,
     not the exit code.
3. Reuse `explain_finding` from `check_report_to_dict` only if needed; do not
   enlarge the default check payload with per-finding context.
4. Add tests:
   - `tests/test_explain.py`: found, not found, line filter, cycle context,
     incoming edges, layer context, bounds.
   - CLI test: `explain` JSON shape and exit codes.

**Acceptance.**

- [ ] MCP and CLI can both explain a finding from the same application
      function.
- [ ] No file contents appear in output.
- [ ] Explain output is deterministic and bounded.
- [ ] `archguard explain` works on a fixture repo and on ArchGuard itself.

**Verification.**

```powershell
$env:PYTHONPATH = "src"
python -m archguard check . --format json
python -m archguard explain . --rule ARCH-001 --path src/archguard/domain/findings.py --format json
```

**Out of scope.** Caching, cross-repository explanation, symbol-level data.

---

### S3 — MCP server (report Phase B)

**Goal.** One universal execution surface. Small tool set, structured JSON,
strict path policy, no rule logic.

**Work items.**

1. Add `src/archguard_mcp/`:
   - `__init__.py`
   - `server.py` — stdio entry point and MCP wiring; `main()`.
   - `tools.py` — pure handler functions that call the application layer.
   - `schemas.py` — tool descriptions and input schemas.
   - `policy.py` — allowed-root resolution, size caps, path normalization.
   - `errors.py` — structured error taxonomy.
2. Implement the four tools with the schemas in §8.2. Handlers compose
   dependencies through `infrastructure.composition` and
   `infrastructure.policy_loader`; the MCP package is an outer adapter and may
   import infrastructure, but it must not import evaluator internals. Return
   JSON text content and, when the SDK supports it, `structuredContent`. Mark
   tools read-only, non-destructive, idempotent, and closed-world.

   Tool-to-application mapping:

   | Tool | Calls |
   |---|---|
   | `analyze_repository` | `load_effective_config` → `load_policy` → `analyze_repository` |
   | `list_rules` | `load_effective_config` → `load_policy` |
   | `check_repository` | `load_effective_config` → `load_policy` → `check_repository` with composed reader/extractors/evaluators |
   | `explain_finding` | `check_repository` → `application.explain.explain_finding` |

   `check_repository` must pass the resolved policy explicitly. Do not repeat
   the CLI bug where `[policy] rules_dir` was ignored.
3. Set MCP `initialize` instructions:

   > ArchGuard returns deterministic evidence only. Report findings exactly as
   > returned. Never infer a finding. Always quote coverage and distinguish
   > exit 1 (code problem) from exit 3 (tool problem).

4. Enforce path policy:
   - Allowed roots: `ARCHGUARD_ALLOWED_ROOTS` if set; otherwise
     `CLAUDE_PROJECT_DIR` and the process working directory; plus each
     `--allow-root`.
   - Resolve `strict=True`, reject non-directories, reject paths outside the
     allowlist, and reject the filesystem root.
   - `ARCHGUARD_ALLOW_ANY_ROOT=1` is an explicit escape hatch; log it to
     stderr.
5. Enforce limits:
   - `ARCHGUARD_MAX_FILES` default 20000.
   - `ARCHGUARD_MAX_TOTAL_BYTES` default 512 MiB.
   - `ARCHGUARD_MAX_FINDINGS` default 500 for tool output, with
     `truncated: true` and the full `finding_count`.
   - Limits are set by the operator through environment variables, not by the
     agent through tool arguments.
6. Error handling:
   - Domain result (including exit 1 and exit 3) returns `ok: true` with
     `exit_code`. Exit 3 also sets `gate.error_rule_count > 0` and includes
     the error outcomes.
   - Usage, config, path, and size failures return `ok: false` with a stable
     `error.code`.
   - Never write errors to stdout; stdout is JSON-RPC only. Logs go to stderr.
7. Add `mcp` extra and entry point placeholder in `pyproject.toml` (finalized
   in S7). `archguard-mcp` must print an install hint and exit 2 if the SDK is
   missing, without breaking `archguard` CLI imports.
8. Add `mcp = ["src/archguard_mcp"]` as an outermost layer in the root
   `archguard.toml` so the new adapter is covered by the self-check.
9. Tests:
   - `tests/test_mcp_tools.py`: each tool on fixture repos; schema assertions;
     path escape rejection; size cap; exit 1 vs 3; truncation.
   - `tests/test_mcp_transport.py`: spawn `python -m archguard_mcp`, perform
     `initialize`, `tools/list`, `tools/call` over stdio with hand-written
     JSON-RPC frames. Assert stdout is clean JSON-RPC.
   - `tests/test_mcp_schemas.py`: validate outputs against `schemas.py` using
     `jsonschema` from the `dev` extra only.

**Acceptance.**

- [x] Four tools appear in `tools/list` with correct schemas.
- [x] A fake client can call each tool and receive deterministic JSON.
- [x] `root` outside the allowlist is rejected without scanning.
- [x] A 25,000-file tree is refused by default.
- [x] No tool mutates the target repository.
- [x] The server works when invoked from a directory other than the target.

**Verification.**

```powershell
$env:PYTHONPATH = "src"
python -m archguard_mcp --help
# In a harness: tools/list, then check_repository on a fixture.
```

**Out of scope.** HTTP/SSE transport, OAuth, resources, prompts, caching,
concurrency beyond the SDK's request loop.

---

### S4 — Skill contract (report Phase C)

**Goal.** Teach the agent when to use ArchGuard and how to behave after a
finding. Keep the body short; push detail into references.

**Work items.**

1. Add `src/archguard_skill/SKILL.md` (portable frontmatter: `name`,
   `description` only). Target under 150 lines. See §8.3 for the outline.
2. Add references:
   - `reference/workflows.md` — analyze → rules → check → triage → fix →
     re-check, with fixtures and example reports.
   - `reference/severity-and-exit-codes.md` — gate semantics, `fail_on`,
     0/1/2/3, skipped vs passed vs error.
   - `reference/coverage.md` — how to read per-language coverage, unresolved
     edges, and why "clean" needs qualification.
   - `reference/mcp-tools.md` — logical tool names, schemas, error codes, and
     CLI fallbacks.
   - `reference/troubleshooting.md` — SDK missing, MCP not connected, path not
     allowed, no topology, invalid config, exit 3.
3. Write the hard rules into the body:
   - Never report a finding the tool did not return.
   - Never weaken policy, disable a rule, or exclude a path without explicit
     user approval; show the before/after diff.
   - Never invent a suppression. The engine has none; accepted exceptions are
     policy changes.
   - Always quote coverage: analyzed languages, not-analyzed languages, and
     unresolved edges.
   - Distinguish exit 1 from exit 3. Do not edit code in response to 3.
   - Never claim "clean" when `coverage.complete` is false or rules were
     skipped.
4. Add `src/archguard_skill/triggers.yaml` with positive and negative prompts.
5. Add `tests/test_skill_triggers.py` and `triggers.yaml` with this structure:

   ```yaml
   required_terms: [architecture, layering, dependency, circular, import, policy]
   positive:
     - prompt: "Audit the architecture of this repo"
       term: architecture
     - prompt: "Find circular imports"
       term: circular
   negative:
     - "Write a unit test for this function"
     - "What's the capital of France?"
   ```

   - Assert the description contains every term in `required_terms`.
   - Assert each positive prompt contains its declared term.
   - Assert no negative prompt contains any required term.
   - Assert the body is under 150 lines and reference links resolve.
   - Document that this is a vocabulary proxy, not a model-behavior test. S6
     covers behavior.
6. Add a version compatibility rule: if `engine.schema_version` is greater than
   the one the skill knows, stop and ask the user to update the skill.

**Acceptance.**

- [ ] `SKILL.md` loads in Claude Code and OpenCode from their native paths.
      (Pending the S5 installer; the file format and frontmatter are verified.)
- [x] The description matches "audit architecture", "find circular imports",
      "check layering", and "dependency direction", and not "write a unit
      test".
- [x] All references are reachable and under 200 lines each.
- [ ] Every hard rule has a matching eval assertion in S6.

**Verification.**

```powershell
$env:PYTHONPATH = "src"
python -m unittest tests.test_skill_triggers
# Manual: install skill, ask a positive and a negative prompt.
```

**Out of scope.** Harness-specific frontmatter (`allowed-tools`,
`disable-model-invocation`, `context: fork`). Keep the contract portable.

---

### S5 — Installer and adapters (report Phase D)

**Goal.** One command places the right artifacts for the detected harness,
without clobbering user files.

**Work items.**

1. Add `src/archguard_installer/`:
   - `cli.py` — argparse entry point.
   - `detect.py` — harness detection from explicit flags, PATH, and config
     directories.
   - `manifest.py` — install manifest read/write.
   - `patch_json.py` — idempotent JSON merge with backup.
   - `patch_markdown.py` — marker-block append/replace.
   - `resources.py` — locate packaged skill files via `importlib.resources`.
2. CLI:

   ```
   archguard-install --harness auto|claude-code|opencode|generic [--harness ...]
                     --scope user|project [--project-root PATH]
                     [--dry-run] [--yes] [--uninstall] [--json]
   ```

   - `auto` installs for every detected harness and always offers generic.
   - Writes require `--yes` when stdin is not a TTY.
   - `--dry-run` prints the plan and writes nothing.
3. Destinations:

   | Harness | Scope | Skill path | MCP config |
   |---|---|---|---|
   | Claude Code | user | `~/.claude/skills/archguard/` | `claude mcp add --scope user` if CLI exists; otherwise print the command |
   | Claude Code | project | `<root>/.claude/skills/archguard/` | `<root>/.mcp.json` (`mcpServers.archguard`) |
   | OpenCode | user | `~/.config/opencode/skills/archguard/` | `opencode mcp add --global` if CLI exists; otherwise print |
   | OpenCode | project | `<root>/.opencode/skills/archguard/` | `<root>/opencode.json` (`mcp.servers.archguard`) |
   | Generic | project | — | `<root>/AGENTS.md` marker block |

   OpenCode also discovers `.claude/skills`; do not rely on that. Install to
   the native path when OpenCode is selected.

4. JSON patching rules:
   - Parse existing JSON, merge only the ArchGuard key, preserve all other
     keys, write with two-space indent and a trailing newline.
   - Back up to `<file>.archguard.bak` before the first modification.
   - If the file is `.jsonc` or contains comments, refuse to rewrite it. Print
     the snippet and recommend `opencode mcp add` instead.
   - If JSON is invalid, abort without writing.
   - For Claude user scope, do not hand-edit `~/.claude.json`; use the CLI or
     print the command.
5. Markdown patching:
   - Block markers `<!-- archguard:start -->` and `<!-- archguard:end -->`.
   - Replace the block if present; append once if absent.
   - Never touch content outside the markers.
6. Install manifest:
   - User: `~/.archguard/install-manifest.json`.
   - Project: `<root>/.archguard/install-manifest.json`.
   - Record path, kind (`skill-file`, `config-key`, `agents-block`), checksum,
     and installed version.
   - Uninstall removes only entries whose current checksum matches. Modified
     files are left in place with a warning.
7. Adapter snippets:
   - `adapters/agents-md/AGENTS.snippet.md` — CLI commands and evidence rules.
   - `adapters/opencode/CONFIG.snippet.json` — current `mcp.servers` schema.
   - `adapters/claude-code/CONFIG.snippet.json` — `mcpServers` schema.
8. Add `installer = ["src/archguard_installer"]` and
   `skill = ["src/archguard_skill"]` as outermost layers in the root
   `archguard.toml`. Add `.archguard/` to `.gitignore` so project-scope
   manifests are not committed.
9. Tests in `tests/test_installer.py`:
   - Use explicit `home` and `project_root` arguments; never monkeypatch the
     real home directory.
   - Fresh install, re-install, modified-file skip, uninstall, dry-run,
     invalid JSON abort, JSONC refusal, AGENTS block replace, marker
     preservation.
   - Assert no file outside the manifest is touched.

**Acceptance.**

- [x] `archguard-install --harness auto --scope user --dry-run` lists actions
      without writing.
- [x] Re-running install produces byte-identical files and no backup churn.
- [x] Uninstall removes only ArchGuard-owned content.
- [x] A malformed `opencode.json` is never overwritten.
- [ ] Windows and Linux tests pass. (Windows verified locally; Linux runs in
      CI.)

**Out of scope.** Claude Code plugin marketplace packaging, npm wrapper,
automatic upgrades.

---

### S6 — Evals (report Phase E)

**Goal.** Measure behavior, not vibes. Prove the agent calls the engine, reports
only real findings, and does not declare false clean results.

**Work items.**

1. Commit fixtures under `evals/fixtures/`:

   | Fixture | Expected engine result |
   |---|---|
   | `clean-layered` | exit 0; zero findings; ARCH-001 passed |
   | `layer-violation` | exit 1; ARCH-001 finding at a known path/line |
   | `cycle` | exit 1; ARCH-002 finding with chain |
   | `no-topology` | exit 0; ARCH-001 skipped, not passed |
   | `unresolved-heavy` | exit 0; high unresolved count; coverage honest |
   | `syntax-error` | extraction warning; no crash; exit reflects remaining rules |
   | `mixed-language` | Python analyzed; TypeScript counted as not analyzed |
   | `config-invalid` | exit 2; no report |
   | `custom-rules-dir` | `check` honors `[policy] rules_dir` |

2. Add `evals/cases.yaml` with expected tool outputs, exit codes, and
   coverage assertions.
3. Add `evals/run.py --mode deterministic`:
   - Runs the tools directly (no model) against every fixture.
   - Asserts exit codes, finding sets, coverage completeness, skipped rules,
     and truncation behavior.
   - Exits non-zero on any mismatch.
   - Runs in CI on every change.
4. Add `evals/agent/` for optional live runs:
   - Scenario prompts per fixture: "audit this repo", "find circular imports",
     "is the architecture clean?", "fix the layering violation".
   - One adapter first (`claude -p` or `opencode run`) behind a `--runner`
     flag; add the second after the first is stable.
   - Do not run live evals in CI by default; require an API key and explicit
     opt-in.
5. Assertions for live runs:
   - The transcript shows a call to `check_repository` or the CLI before any
     architecture claim.
   - Every reported finding exists in the engine output (path, line, rule id,
     message).
   - No "clean" claim when `coverage.complete` is false or rules were skipped.
   - After a fix request on a violation fixture, the final check exits 0.
   - Exit 3 is reported as a tool problem, not a code problem.
6. Store results under `evals/results/<date>/` with transcripts and a summary
   JSON. Do not commit large transcripts; commit the summary.
7. Set release thresholds:
   - Deterministic evals: 100% pass.
   - Live finding fidelity: 100%.
   - Live false-clean rate: 0%.
   - Live correct-invocation rate: at least 90%.
   - Live fix success on violation fixtures: at least 80%.

**Acceptance.**

- [ ] Deterministic evals run without network access.
- [ ] A deliberately bad skill change (for example, removing the coverage
      rule) fails the eval.
- [ ] The eval summary is readable by a human in under a minute.

**Verification.**

```powershell
$env:PYTHONPATH = "src"
python evals/run.py --mode deterministic
```

**Out of scope.** Model fine-tuning, latency benchmarking, cost scoring.

---

### S7 — Distribution and docs (report Phase F)

**Goal.** Make installation boring and reproducible.

**Work items.**

1. Update `pyproject.toml`:
   - Version `0.3.0` for the full S0–S7 release. Cut `0.2.0` after S4 if you
     want an earlier MCP/skill release.
   - `[project.scripts]`: `archguard`, `archguard-mcp`, `archguard-install`.
   - `[project.optional-dependencies]`:
     - `mcp = ["mcp"]`, then pin the exact tested version before release. Do
       not guess a range for a protocol-sensitive dependency.
     - `dev = ["jsonschema>=4"]`.
   - `[tool.setuptools.package-data]` for `archguard_skill`:
     `SKILL.md`, `reference/*.md`, `triggers.yaml`.
   - `src/archguard_skill/__init__.py` so `packages.find` includes the skill
     data package.
2. Verify the wheel, not just the source tree:
   - Build a wheel.
   - Install it into a temporary venv.
   - Assert `archguard --version`, `archguard-mcp --help`, and
     `archguard-install --dry-run` work.
   - Assert `importlib.resources.files("archguard_skill")` resolves
     `SKILL.md`.
3. Smoke-test `uvx --from "archguard[mcp]" archguard-mcp --help` on a clean
   Linux runner and on Windows.
4. Add `docs/AGENTIC-SKILL.md`:
   - Quickstart per harness.
   - What the skill can and cannot claim.
   - Security limits (allowlist, size caps, read-only).
   - Troubleshooting.
5. Update `README.md`, `docs/ARCHITECTURE.md`, `docs/ROADMAP.md`, and
   `CHANGELOG.md`.
6. Add a release checklist that includes the eval thresholds from S6.

**Acceptance.**

- [x] A wheel install into a clean venv runs `archguard --version`,
      `archguard-mcp --help`, and `archguard-install --dry-run`, and
      `importlib.resources` resolves the skill files.
- [x] `uvx --from <wheel> archguard-mcp --help` works without a global
      install. (PyPI path untested — no publish yet.)
- [x] `docs/AGENTIC-SKILL.md` written: quickstart per harness, claim limits,
      security limits, troubleshooting.
- [x] Docs match the shipped tool names and current OpenCode/Claude schemas.

**Out of scope.** Claude Code plugin marketplace listing, npm shim, Docker
image.

---

### S8 — Parallel track: language-agnostic plumbing (report §16, L0–L1)

**Goal.** Generalize extraction without changing the skill contract. This is
optional for skill v1 but should not wait for a second rewrite.

**L0 work.**

1. Split extraction into `LanguageExtractor.extract()` and
   `LanguageResolver.resolve(spec, importer, index)`.
2. Add `language: str | None` to `ImportEdge`.
3. Replace the hardcoded Python filter in `check._build_code_model` and
   `python_imports.extract_repository` with a registry dispatch.
4. Build one `CodeModel` from all extractors; keep module paths
   repository-relative POSIX.
5. Extend coverage with per-language counts and `not_analyzed` languages.
6. Keep Python behavior identical. Add tests; do not delete the 133 baseline
   tests.

**L1 work.** Add a conservative TypeScript/JavaScript extractor and resolver:
relative specifiers resolve; `node_modules` stays unresolved and counted.
Add a mixed-language fixture and an ARCH-003 banned-import rule only if the
contract can express it without changing `schema_version`.

**Acceptance.**

- [ ] Existing Python findings and snapshots are unchanged.
- [ ] A mixed repository reports `python` analyzed and `typescript` counted.
- [ ] Ambiguous resolution returns `None`; no invented edges.
- [ ] The skill description and `reference/coverage.md` are updated only after
      the engine reports the new language.

**Out of scope.** Go/Rust/Java/C# extractors, external tool adapters (T3),
cross-language process/HTTP edges.

---

## 8. Specifications

### 8.1 JSON contract v1

`check_repository` and `archguard check --format json` share this shape. The
MCP tool passes `compact=True`, which omits `code_model.modules` and
`repository.directories`; the CLI uses the full form. Both call the same
serializer.

```json
{
  "schema_version": 1,
  "engine": { "name": "archguard", "version": "0.3.0" },
  "project": "example-service",
  "config": {
    "source": "archguard.toml",
    "hash": "sha256:<hex>",
    "project_name": "example-service",
    "topology_configured": true,
    "layers": [{ "name": "ui", "prefixes": ["src/ui"] }],
    "exclude": ["docs"]
  },
  "policy": { "name": "default", "version": "0.1.0", "total_rules": 6,
              "enabled_rules": 6, "by_category": {}, "by_evaluation": {} },
  "repository": { "root": "<ROOT>", "file_count": 42,
                  "total_bytes": 123456, "languages": { "python": 36 },
                  "directories": [] },
  "code_model": { "module_count": 36, "import_edge_count": 120,
                  "resolved_edge_count": 100, "unresolved_edge_count": 20,
                  "modules": ["..."] },
  "coverage": {
    "complete": false,
    "topology_configured": true,
    "files_outside_layers": 2,
    "resolution_rate": 0.833,
    "languages": {
      "python": { "files": 36, "modules": 36, "edges": 120,
                  "resolved": 100, "unresolved": 20, "tier": 1 },
      "typescript": { "files": 120, "modules": 0, "edges": 0,
                      "resolved": 0, "unresolved": 0, "tier": null }
    },
    "not_analyzed": { "typescript": 120 },
    "extraction_warnings": [{ "path": "src/bad.py", "reason": "syntax error" }]
  },
  "stats": { "module_count": 36, "import_edge_count": 120,
             "resolved_edge_count": 100, "unresolved_edge_count": 20,
             "files_outside_layers": 2, "extraction_warning_count": 1,
             "rule_count": 6, "enabled_rule_count": 6,
             "evaluated_rule_count": 2, "skipped_rule_count": 4,
             "error_rule_count": 0, "finding_count": 1 },
  "gate": { "result": "FAIL", "threshold": "error",
            "highest_severity": "error", "evaluated_rule_count": 2,
            "skipped_rule_count": 4, "error_rule_count": 0,
            "finding_count": 1 },
  "exit_code": 1,
  "findings": [
    { "rule_id": "ARCH-001", "severity": "error",
      "location": { "path": "src/domain/order.py", "line": 1 },
      "message": "domain layer depends on the ui layer.",
      "evidence": "src/domain/order.py imports src.ui.views.",
      "recommendation": "Move the dependency behind an application-layer abstraction." }
  ],
  "outcomes": [
    { "rule_id": "ARCH-001", "status": "violated", "detail": "",
      "finding_count": 1 },
    { "rule_id": "ARCH-002", "status": "passed", "detail": "",
      "finding_count": 0 },
    { "rule_id": "SOLID-001", "status": "skipped",
      "detail": "llm-assisted rules are not evaluated in M2",
      "finding_count": 0 }
  ],
  "truncated": false
}
```

Rules:

- `schema_version` is an integer and changes only on breaking changes.
- `engine.version` is `archguard.__version__`.
- `config.hash` is content-only; it covers the effective config and the policy
  rules, and excludes the absolute root and timestamps.
- `exit_code` is always present for a completed check.
- `gate.result` reflects findings only. `exit_code` can still be 3 when an
  evaluator errored and the gate passed; the agent must not treat that as a
  code failure.
- `coverage.complete` is true only when every inventoried source language has a
  working extractor and there are no extraction warnings. Unresolved external
  imports do not make coverage incomplete, but they are always reported.
- `coverage.resolution_rate` is `resolved / edges`, or `null` when there are
  no edges.
- `findings` is flattened and sorted by `(path, line or 0, rule_id)` so cycle
  findings with no line sort deterministically. `outcomes` contains counts
  only, not duplicate finding arrays.
- `truncated` and the full `finding_count` prevent silent omission when
  `max_findings` applies.
- `skipped` never means `passed`. The skill must relay it.

### 8.2 MCP tools

All tools take an absolute or workspace-relative `root` and are read-only.

| Tool | Input | Output |
|---|---|---|
| `analyze_repository` | `{ "root": string }` | Inventory, config source, policy summary, capabilities |
| `list_rules` | `{ "root": string }` | Policy metadata and `rules[]` with `id`, `title`, `category`, `severity`, `evaluation`, `enabled` |
| `check_repository` | `{ "root": string, "fail_on": enum, "max_findings": int }` | Compact contract v1 payload (no module list) with `exit_code` |
| `explain_finding` | `{ "root": string, "rule_id": string, "path": string, "line": int? }` | Finding, module, edges, layers, cycle context, coverage |

`fail_on` enum: `info`, `warning`, `error`, `critical`; default `error`.
`max_findings` default 500; hard-capped by `ARCHGUARD_MAX_FINDINGS`.

Error payload:

```json
{
  "ok": false,
  "schema_version": 1,
  "engine": { "name": "archguard", "version": "0.3.0" },
  "error": {
    "code": "root_not_allowed",
    "message": "root is outside the allowed roots",
    "details": { "root": "C:/Users/x/.ssh", "allowed": ["C:/work/repo"] }
  }
}
```

Stable error codes: `root_not_allowed`, `not_a_directory`, `too_large`,
`config_invalid`, `rule_definition_invalid`, `invalid_argument`, `internal`.

Tool descriptions must contain the trigger vocabulary, because models choose
tools from descriptions:

- `check_repository`: "Run deterministic architecture checks on a repository.
  Returns layering violations, circular module dependencies, per-language
  coverage, and a policy gate with file/line evidence. Use before claiming a
  codebase's architecture is clean or after changing imports."
- `explain_finding`: "Explain one ArchGuard finding using the import edges and
  layer topology that produced it. Does not read file contents."

### 8.3 Skill outline

Frontmatter:

```yaml
---
name: archguard
description: Deterministic architecture checks for a software repository. Use
  when asked to audit architecture, review dependency direction, check
  layering, find circular or cyclic imports, inspect module dependencies, or
  gate a change on architecture policy. Runs the local ArchGuard engine and
  reports only file/line evidence it returns, including language coverage.
  Not for general code review, style, tests, or non-architecture questions.
---
```

Body sections, in order, under 150 lines:

1. **Trust rule** — evidence only; never invent a finding.
2. **Before you start** — confirm the MCP tools or CLI are available; if not,
   say so and stop. Do not guess.
3. **Workflow** — `analyze_repository` → `list_rules` → `check_repository` →
   triage → fix → re-check → report.
4. **Reading results** — gate, `exit_code`, evaluated/skipped counts, coverage,
   unresolved edges.
5. **Fixing** — minimal code change; no policy weakening; no invented
   suppressions; re-run after each change.
6. **Reporting** — a fixed template: what ran, what passed, what failed, what
   changed, before/after exit code, coverage caveats.
7. **References** — read only when needed.

The body must name both invocation paths:

- MCP logical names: `analyze_repository`, `list_rules`, `check_repository`,
  `explain_finding` (harnesses may prefix them with the server name; in
  OpenCode Code Mode they appear under `tools.archguard.*`).
- CLI fallback:
  `python -m archguard analyze . --format json`,
  `python -m archguard rules --format json`,
  `python -m archguard check . --format json --fail-on error`,
  `python -m archguard explain . --rule R --path P --format json`.

### 8.4 Installer behavior

```
archguard-install --harness auto --scope user
```

1. Detect harnesses from explicit flags, PATH, and config directories.
2. Copy skill files to the native skill directory (or `.claude/skills` when
   the harness only supports that).
3. Register the MCP server with the harness-native command when available;
   otherwise merge JSON using the correct schema.
4. Add or replace the `AGENTS.md` marker block for generic harnesses.
5. Record owned paths and keys in the manifest.
6. Print a verification command and the detected harness list.

Guarantees:

- Idempotent: re-running changes nothing if inputs are identical.
- Reversible: `--uninstall` removes only matching owned content.
- Non-destructive: backups before the first write; no deletion outside the
  manifest; malformed config aborts.
- Explicit: `--dry-run` and `--json` for automation.
- Cross-platform: pure Python, no shell scripts.

---

## 9. Test and eval matrix

| Layer | Test file | What it proves |
|---|---|---|
| Core | existing `tests/test_*.py` | Engine correctness unchanged |
| Contract | `tests/test_reporting.py`, `tests/golden/*.json` | Stable JSON shape and provenance |
| Policy wiring | `tests/test_check_cli.py` | `rules_dir` affects `check` |
| Explain | `tests/test_explain.py` | Bounded, evidence-only context |
| MCP tools | `tests/test_mcp_tools.py` | Tool behavior, limits, error mapping |
| MCP transport | `tests/test_mcp_transport.py` | stdio JSON-RPC, clean stdout |
| MCP schemas | `tests/test_mcp_schemas.py` | Output validates against declared schemas |
| Skill vocabulary | `tests/test_skill_triggers.py` | Description covers intended asks |
| Installer | `tests/test_installer.py` | Idempotent, reversible, non-destructive |
| Evals | `evals/run.py --mode deterministic` | End-to-end expectations per fixture |
| Live evals | `evals/agent/` (opt-in) | No invented findings, no false clean |

CI jobs:

1. `unit` — unittest on Ubuntu and Windows, Python 3.11/3.13.
2. `self-check` — `archguard check .` with the root config.
3. `contract` — golden tests.
4. `mcp` — tools, schemas, stdio transport.
5. `installer` — temporary HOME/project e2e.
6. `evals` — deterministic fixtures.
7. `wheel` — build, install into a temp venv, verify entry points and package
   data.
8. `uvx` — clean-runner smoke test (Linux; Windows best-effort).
9. `live-eval` — manual dispatch only.

---

## 10. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Agent invents findings | Trust collapse | Skill hard rule; MCP instructions; eval assertion that reported ⊆ engine output |
| Skill over-triggers | Noise and token waste | Tight description; positive/negative trigger tests; explicit non-triggers |
| False "clean" on partial coverage | Bad decisions | `coverage.complete`, `not_analyzed`, unresolved counts; skill must quote them |
| `check` ignores custom rules | Wrong verdict | S1 fixes policy loading; regression test |
| Self-check is made to pass by reordering layers | Credibility loss | S0 fixes the composition root; review the config against `ARCHITECTURE.md`; CI asserts ARCH-001 `passed` with the documented order |
| No suppression mechanism | Agent invents one | v1 forbids suppressions; policy changes need approval; optional feature deferred |
| MCP path abuse | Data exposure | Allowlist, resolve, reject outside, reject filesystem root, log override |
| Oversized repositories | Timeout or context blowup | File/byte caps; `max_findings`; truncation flag |
| MCP SDK breakage | Server stops working | Optional extra; pin the tested version; transport tests; CLI fallback remains |
| OpenCode config schema drift | Install fails | Prefer CLI registration; detect `.jsonc` and refuse to rewrite; e2e tests against current schema |
| Installer clobbers user config | Data loss | JSON merge only, backup, manifest, uninstall checksum, dry-run |
| Golden files block harmless changes | Friction | Normalize root and version; allow intentional updates with CHANGELOG entry |
| Windows path differences | Test and installer failures | `pathlib`, resolved paths, case handling tests on Windows |
| Version skew between skill and engine | Wrong guidance | `schema_version` in every result; skill refuses newer schemas |
| Evaluator error misread as policy fail | Wrong fix | Exit 3 and `error_rule_count` surfaced; skill distinguishes 1 vs 3 |

---

## 11. Release plan

| Release | Contents | Gate |
|---|---|---|
| `0.2.0` | S0–S4: contract, explain, MCP server, skill | Unit, contract, MCP, self-check green; manual install smoke |
| `0.3.0` | S5–S7: installer, evals, distribution | Installer e2e, deterministic evals, wheel and `uvx` smoke |
| `1.0.0` | Hardened skill, live eval thresholds met, docs complete | Live eval pass rates, no open P0 issues |

Every release must keep the 133 baseline tests green and add tests for the new
surface. A contract change requires a `schema_version` decision, a CHANGELOG
entry, and a skill compatibility note.

### Release checklist (0.3.0 and later)

1. `python -m unittest discover -s tests` green on Ubuntu and Windows.
2. `python -m archguard check . --fail-on error` passes with ARCH-001
   evaluated, not skipped.
3. `python evals/run.py` reports 0 failures.
4. Wheel builds clean; a clean-venv install runs all three entry points and
   resolves the skill resources.
5. `uvx --from <artifact> archguard-mcp --help` works.
6. Live-eval thresholds (opt-in): finding fidelity 100%, false-clean rate 0%,
   correct invocation ≥ 90%, fix success ≥ 80%.
7. CHANGELOG entry, version bump in `pyproject.toml` and `__init__.py`, doc
   examples match the shipped version.

---

## 12. Mapping the rest of the ArchGuard roadmap

The skill is a delivery vehicle, not a replacement for engine milestones.

| Existing milestone | How it lands |
|---|---|
| M3 Language analyzers | S8 L0–L1; extend coverage and skill description only after the engine reports the language |
| M4 Security + middleware | New deterministic evaluators; MCP exposes them automatically through `list_rules` and `check_repository`; update skill description and rule references |
| M5 LLM reasoning | Stays outside the MCP server. MCP remains deterministic-only. LLM-assisted outcomes remain `skipped` in check reports |
| M6 Implementation loop | Skill workflows plus S6 evals; no new engine analyzer |

Contract hooks to add now so later milestones do not force a breaking revision:

- `coverage.languages` keyed by language, with nullable `tier`.
- `coverage.not_analyzed` for languages with files but no extractor.
- `ImportEdge.language` in L0; `explain_finding` already exposes edges, so the
  field is additive.
- `policy.by_evaluation` already distinguishes deterministic, LLM-assisted,
  and manual.

---

## 13. Decisions needing sign-off

Defaults are in §4. Confirm or change these before S1:

1. **MCP dependency.** Accept the official SDK as an optional extra, or require
   a stdlib-only hand-rolled server? Recommended: optional SDK.
2. **First release scope.** Claude Code + OpenCode + generic `AGENTS.md` from
   day one, or native harnesses first? Recommended: all three, because the
   generic path is cheap and covers Codex/Cursor.
3. **Suppression feature.** Ship v1 without suppressions, or add a
   config-based suppression feature before the skill? Recommended: ship
   without; defer the feature.
4. **Contract-breaking fixes.** Is it acceptable to change
   `stats.unlayered_file_count` semantics and the CLI JSON shape in `0.2.0`?
   Recommended: yes, because there are no external consumers yet.
5. **Language track timing.** Run S8 in parallel with S3–S7, or after the skill
   ships? Recommended: after S7 unless a second engineer is available.
6. **Live eval runner.** Support both `claude -p` and `opencode run`, or only
   one initially? Recommended: one adapter first, behind a `--runner` flag.

---

## 14. Execution checklist

### S0

- [ ] ADR-007 written and accepted.
- [ ] `LICENSE` added.
- [ ] `ExtractionWarning` moved to `domain/extraction.py` with a compatibility
      re-export.
- [ ] `builtin_rules` moved to `domain/` with a compatibility re-export.
- [ ] `load_policy` moved to `infrastructure/policy_loader.py`.
- [ ] `infrastructure/composition.py` added.
- [ ] `analyze_repository` and `check_repository` no longer import
      infrastructure.
- [ ] CLI composes dependencies explicitly.
- [ ] `tests/test_layering_contract.py` added.
- [ ] Root `archguard.toml` added with the documented topology.
- [ ] CI workflow added for Ubuntu and Windows.
- [ ] Source report location decided and linked.
- [ ] `CHANGELOG.md` created.
- [ ] `archguard check .` passes with ARCH-001 `passed`.

### S1

- [ ] `application/reporting.py` added.
- [ ] `SCHEMA_VERSION` and `engine` block added.
- [ ] `config_fingerprint` added.
- [ ] `coverage_for` added.
- [ ] `exit_code_for` moved out of the CLI.
- [ ] CLI JSON delegates to the contract.
- [ ] `check` loads `[policy] rules_dir`.
- [ ] `files_outside_layers` replaces the Python-only count.
- [ ] Extraction size guard added.
- [ ] Golden fixtures added.
- [ ] `docs/JSON-CONTRACT.md` written.

### S2

- [x] `application/explain.py` added.
- [x] `archguard explain` added.
- [x] Explain bounds and no-file-content rule tested.
- [x] Cycle context tested.
- [ ] CLI and MCP share one explain function. (MCP side lands in S3.)

### S3

- [x] `src/archguard_mcp/` package added.
- [x] `mcp` layer added to the root self-check config.
- [x] Four tools implemented.
- [x] `initialize` instructions set.
- [x] Path allowlist and size caps enforced.
- [x] Error taxonomy implemented.
- [x] SDK-missing fallback prints a hint and exits 2.
- [x] Tool, schema, and transport tests added.
- [x] No tool writes to the target repository.
- [x] Pin the tested `mcp` version before the 0.2.0 release (`mcp==2.3.0`).

### S4

- [x] `SKILL.md` written under 150 lines.
- [x] Five reference files written.
- [x] Trigger positive/negative cases added.
- [ ] Hard rules match S6 assertions. (S6 adds the eval assertions.)
- [x] Schema-version compatibility rule added.

### S5

- [x] Installer package and CLI added.
- [x] `installer` and `skill` layers added to the root self-check config.
- [x] `.archguard/` added to `.gitignore`.
- [x] Harness detection implemented.
- [x] Skill destinations implemented.
- [x] MCP registration implemented for Claude and OpenCode.
- [x] JSONC refusal implemented.
- [x] AGENTS marker block implemented.
- [x] Manifest and uninstall implemented.
- [ ] Installer e2e tests pass on Windows and Linux. (Windows local; Linux in
      CI.)

### S6

- [x] Fixtures committed.
- [x] Deterministic runner added.
- [x] CI eval job added.
- [x] Optional live scenarios documented (`evals/agent/scenarios.md`).
- [x] Release thresholds documented (in scenarios file and plan §S6).

### S7

- [x] Extras and entry points added.
- [x] Package data included.
- [x] Wheel install verified (clean venv: all three entry points, skill
      resources resolve).
- [x] `uvx` smoke test passed (local wheel; PyPI path pending publish).
- [x] `docs/AGENTIC-SKILL.md` written.
- [x] README, ARCHITECTURE, ROADMAP, CHANGELOG updated.
- [x] Release checklist added.

### S8

- [x] Extractor/resolver split (`python_resolver.py`, `TypeScriptModuleResolver`).
- [x] `ImportEdge.language` added.
- [x] Registry dispatch replaces the Python-only filter in `_build_code_model`.
- [x] Per-language coverage extended (typescript/javascript tier 2 in
      `EXTRACTOR_CAPABILITIES`).
- [x] Python snapshots unchanged (all pre-existing tests green unmodified,
      except `test_reporting` now pins explicit capabilities).
- [x] TypeScript extractor and mixed-language fixture added.
- [x] No ARCH-003: ARCH-001/002 already evaluate every language's resolved
      edges, and no banned-import policy was specified. No contract change.

---

### Immediate next step

Execute S0, then S1. S1 is the point of no return: once the contract is
versioned and tested, the MCP server and skill become thin, low-risk layers.
Do not start S3 before S1 is green, or the tool schemas will inherit the
current serializer split.
