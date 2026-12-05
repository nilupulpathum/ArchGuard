# ArchGuard as a Portable Agentic Skill — Full Report

Status: planning document
Date: 2026-12-06
Scope: How to repackage ArchGuard (currently a Python CLI deterministic analyzer)
into an installable "agentic skill" usable from Claude Code, OpenCode,
DeepSeek-style harnesses, and any MCP-capable client.

---

## 1. Executive summary

ArchGuard today is a deterministic Python analysis engine with a CLI
(`analyze`, `check`, `rules`). Its philosophy is:

> LLMs provide reasoning. Deterministic tools provide evidence. Policy decides
> what is acceptable.

An **agentic skill** is the natural delivery form for this philosophy: a portable
package that tells an agent *when* to invoke ArchGuard, *how* to read its
deterministic evidence, and *how* to act on it — while the actual verdicts stay
in the deterministic engine, not in the model.

The recommended design is a **three-part portable package**:

1. **Deterministic core** — the existing zero-dependency Python engine + CLI.
   This is the evidence source and the only thing allowed to produce verdicts.
2. **Skill contract** — a `SKILL.md` (YAML frontmatter + instructions) that
   teaches any agent when and how to call the core, plus reference workflows.
3. **Universal execution surface** — an MCP server (`archguard-mcp`) exposing
   the core as tools, so any MCP-capable harness (Claude Code, OpenCode, Cursor,
   Codex, DeepSeek-style hosts, etc.) can call it without shell glue.

Harness-native skill folders (Claude Code skills, OpenCode skills) become thin
adapters over the same `SKILL.md`, and non-MCP harnesses fall back to an
`AGENTS.md` snippet plus the CLI. One source of truth, many installation shapes.

Key principle: **the skill must never let the model invent an architecture
verdict.** Every finding the agent reports must trace to a deterministic
`Finding` object produced by the engine, with file/line evidence.

---

## 2. What "agentic skill" means across harnesses

There is no single standard yet, but three surfaces cover ~all current harnesses:

| Surface | Examples | What it is | Portability |
|---|---|---|---|
| Skill folder (`SKILL.md`) | Claude Code, OpenCode, some forks | A directory with `SKILL.md` (YAML frontmatter: name, description) plus optional scripts/resources. Loaded on demand; progressive disclosure. | High for the two named harnesses; emerging spec elsewhere. |
| MCP server | Claude Code, OpenCode, Cursor, Codex, many IDEs/agents | A process exposing tools/resources over the Model Context Protocol. The harness discovers tools at runtime. | Highest — MCP is the de-facto universal tool bus. |
| Instruction file (`AGENTS.md`, `CLAUDE.md`) | Nearly all | Plain markdown the agent loads as standing context. No execution, just guidance. | Universal, but advisory only. |

### 2.1 Claude Code skills

- Live in `~/.claude/skills/<name>/SKILL.md` (personal) or
  `.claude/skills/<name>/SKILL.md` (project), or ship via a plugin/marketplace.
- `SKILL.md` frontmatter has `name` and `description`; the description is what
  the model matches against to decide whether to load the skill.
- Can bundle scripts and reference files; the agent reads them only when needed.
- Skills are instructions, not executables — execution happens through Bash,
  MCP tools, or bundled scripts the agent runs.

### 2.2 OpenCode skills

- Same `SKILL.md` convention, discoverable from `.opencode/skills/` or a global
  config directory; also supports MCP servers and plugins.
- Because the format matches Claude Code, a single `SKILL.md` can serve both.

### 2.3 DeepSeek-style / generic harnesses

- Most expose either MCP, a shell, or an `AGENTS.md`-style file.
- The safe universal contract is: **MCP tools for execution + a concise
  AGENTS.md/SKILL.md for policy guidance.**

### 2.4 The portability conclusion

Do not pick one harness as "the" target. Build:

- one **MCP server** (universal execution),
- one **`SKILL.md`** (Claude Code + OpenCode native),
- one **`AGENTS.md` snippet** (everything else),
- and a thin **installer** that places each artifact where a given harness expects it.

---

## 3. Target architecture

### 3.1 Layered view

```
┌──────────────────────────────────────────────────────────────┐
│                         Agent / LLM                          │
│   (Claude Code, OpenCode, Cursor, Codex, DeepSeek harness…)  │
└───────────────┬───────────────────────────────┬──────────────┘
                │ reads                          │ calls
                ▼                                ▼
     ┌────────────────────┐          ┌────────────────────────┐
     │  SKILL.md / AGENTS  │          │   archguard-mcp server  │
     │  (when & how to use)│          │   (tools over stdio)    │
     └─────────┬──────────┘          └───────────┬────────────┘
               │  references                       │ imports
               ▼                                   ▼
     ┌──────────────────────────────────────────────────────────┐
     │               Deterministic core (Python)                 │
     │  application.check / application.analyze / policy        │
     │  domain.CodeModel / domain.Finding / domain.gate         │
     │  infrastructure.extractors / infrastructure.evaluators   │
     └──────────────────────────────────────────────────────────┘
```

### 3.2 Boundaries and dependency direction

- The **core stays unchanged in philosophy**: CLI → application → domain, with
  infrastructure as adapters. M2 already enforces this and dogfoods ARCH-001.
- The **MCP server is a new adapter**, not a new core. It lives at the edge,
  imports `application.check_repository` / `application.analyze`, and does no
  analysis of its own.
- The **skill is documentation + glue**. It must not duplicate rule logic.
- **No LLM calls inside the core.** The MCP server may be wrapped by an agent
  that reasons, but the tools return facts only.

### 3.3 Why MCP is the pivot

- One server, N harnesses: write the tool once, every MCP client gets it.
- Structured I/O: tools return JSON the agent can reason over without parsing
  terminal text.
- Capability negotiation: harnesses can see tool schemas and call them safely.
- The CLI remains for humans and CI; MCP is for agents. Same engine underneath.

---

## 4. Package layout

Proposed repository structure (additive; existing `src/archguard` untouched):

```
archguard/
├─ src/archguard/                 # existing deterministic core (unchanged)
├─ mcp/
│  └─ archguard_mcp/
│     ├─ __init__.py
│     ├─ server.py                # MCP entrypoint (stdio)
│     ├─ tools.py                 # tool handlers -> application layer
│     └─ schemas.py               # JSON schemas for tool I/O
├─ skill/
│  ├─ SKILL.md                    # canonical skill contract
│  ├─ reference/
│  │  ├─ workflows.md             # check → triage → fix → re-check loop
│  │  ├─ severity.md              # how to read severities/exit codes
│  │  └─ troubleshooting.md
│  └─ scripts/
│     └─ bootstrap.sh             # optional: ensure core is installed
├─ adapters/
│  ├─ claude-code/                # plugin manifest / marketplace entry
│  ├─ opencode/                   # skill + mcp config snippet
│  └─ agents-md/AGENTS.snippet.md # for non-MCP harnesses
├─ installer/
│  ├─ install.py                  # detects harness, copies artifacts
│  └─ manifest.json               # artifact → destination mapping
└─ docs/
   └─ agentic-skill.md            # user-facing how-to (this report distilled)
```

Design rules for the layout:

- `skill/SKILL.md` is the **single source of truth** for agent instructions.
  Harness-specific copies are generated or symlinked by the installer.
- `mcp/` has **no rule logic**. If it grows logic, that logic belongs in
  `application/` or `domain/`.
- `installer/` is idempotent and reversible; it never deletes user files.

---

## 5. Skill design (`SKILL.md`)

### 5.1 Frontmatter

```yaml
---
name: archguard
description: Deterministic architecture checks for a repository — layering
  violations, circular module dependencies, and policy gating. Use when asked
  to audit architecture, review dependency direction, check layering, find
  import cycles, or gate changes on architecture policy. Runs a local Python
  engine; returns file/line evidence, never guesses.
---
```

The **description is the trigger**. It must contain the words an agent will see
in user requests: "architecture", "layering", "dependency", "circular",
"imports", "policy gate".

### 5.2 Body structure

The body should be short and procedural. Recommended sections:

1. **When to use** — positive triggers and explicit non-triggers.
2. **Preconditions** — Python 3.11+, repo has (or can get) `archguard.toml`.
3. **Core loop** — the exact tool sequence.
4. **Reading results** — severities, exit codes, what each field means.
5. **Fixing findings** — rules for the agent: minimal change, no blanket
   suppression, never edit policy to hide a real violation.
6. **Reporting** — how to summarize findings back to the user with evidence.

### 5.3 Canonical agent workflow

```
1. analyze_repository(root)            -> inventory, languages, config found?
2. list_rules()                        -> what can be checked, severities
3. check_repository(root, fail_on)     -> findings + gate + exit code
4. For each finding:
     - locate file:line
     - classify: real violation vs. false positive vs. accepted exception
     - if real: propose minimal fix, apply, re-run check
     - if exception: add a scoped, documented suppression (never global)
5. Repeat until gate passes or user accepts remaining findings with evidence.
6. Report: what passed, what failed, what changed, before/after evidence.
```

### 5.4 Hard rules written into the skill

- **Never invent a finding.** Only report `Finding` objects returned by tools.
- **Never downgrade policy silently.** Changing `fail_on` or deleting a rule is
  a user decision; surface it explicitly.
- **Never suppress broadly.** Suppressions must be file-scoped and justified.
- **Always show evidence.** Each reported issue includes path, line, rule id.
- **Distinguish exit 1 from exit 3.** 1 = codebase problem; 3 = tool/config
  problem. Do not "fix" code in response to a 3.

### 5.5 Progressive disclosure

Keep `SKILL.md` under ~150 lines. Push detail into `reference/` files the agent
reads only when needed:

- `reference/workflows.md` — the full fix loop with examples.
- `reference/severity.md` — severity ordering, `--fail-on` semantics, exit codes.
- `reference/troubleshooting.md` — unresolved imports, missing config, exit 3.

This matches how Claude Code and OpenCode load skills: frontmatter first, body
on trigger, resources on demand.

---

## 6. MCP server design

### 6.1 Tool surface (keep it small)

| Tool | Purpose | Returns |
|---|---|---|
| `analyze_repository` | Inventory a repo; detect languages, config, size. | `{root, files, languages, config_found, warnings}` |
| `list_rules` | List policy rules and default severities. | `[{id, title, category, severity, evaluation, enabled}]` |
| `check_repository` | Run the deterministic engine and gate. | `{stats, findings[], outcomes[], gate, extraction_warnings[]}` |
| `explain_finding` | Expand one finding with surrounding context. | `{rule_id, location, evidence, related_edges[]}` |

Deliberately **not** exposed as tools:

- No `fix_repository` (the agent edits code itself; the engine stays read-only).
- No `edit_policy` (policy changes are a human decision; expose docs instead).
- No LLM-backed tools (would violate the evidence-first contract).

### 6.2 Example tool schema

```json
{
  "name": "check_repository",
  "description": "Run ArchGuard deterministic checks on a local repository and return findings plus a policy gate result.",
  "inputSchema": {
    "type": "object",
    "properties": {
      "root": { "type": "string", "description": "Absolute path to the repository root." },
      "fail_on": {
        "type": "string",
        "enum": ["info", "warning", "error", "critical"],
        "default": "error"
      }
    },
    "required": ["root"]
  }
}
```

### 6.3 Server implementation notes

- Stdio transport (works with every MCP client); optional SSE/HTTP later.
- Stateless request handling; each call takes an explicit `root`.
- Path sandboxing: reject `root` outside a configured allowed root set unless
  the user opts in. Prevents an agent from scanning arbitrary filesystems.
- Return **structured JSON**, not preformatted text. Let the agent format.
- Include `exit_code` in the result so the agent can distinguish 0/1/2/3.
- Timeouts and size caps: refuse repos above a configurable file count by
  default, with an explicit override.

### 6.4 Mapping tools to the existing application layer

```
analyze_repository  ->  application.analyze.analyze_repository(root, config?)
list_rules          ->  application.policy_service / builtin_rules
check_repository    ->  application.check.check_repository(root, config?, ...)
explain_finding     ->  code_model helpers + finding location
```

No new analysis code. If a tool needs data the application layer doesn't expose
yet, extend the application layer (with tests), not the MCP layer.

---

## 7. Harness compatibility matrix

| Harness | Skill folder | MCP | Instruction file | Notes |
|---|---|---|---|---|
| Claude Code | ✅ native | ✅ native | `CLAUDE.md` | Install skill in `~/.claude/skills/archguard/` or via plugin. |
| OpenCode | ✅ native | ✅ native | `AGENTS.md` | Same `SKILL.md`; register MCP in config. |
| Cursor | ⚠ partial | ✅ | `.cursor/rules` | Rely on MCP + rules file. |
| Codex CLI | ⚠ evolving | ✅ | `AGENTS.md` | MCP + AGENTS.md is the reliable path. |
| DeepSeek-style harness | ⚠ varies | ✅ if MCP-capable | `AGENTS.md` | Fall back to CLI via shell if no MCP. |
| Aider / others | ❌ | ⚠ varies | `CONVENTIONS.md` | Shell + instruction file. |

### 7.1 Compatibility strategy

1. **MCP first** for every harness that supports it.
2. **`SKILL.md`** for Claude Code and OpenCode (native discovery).
3. **`AGENTS.md` snippet** for everything else; it tells the agent the CLI
   commands and the evidence rules.
4. **Installer detects** which of the three the environment supports and places
   the right artifacts, idempotently.

---

## 8. Distribution and installation

### 8.1 Distribution options

| Option | Best for | Pros | Cons |
|---|---|---|---|
| `pip install archguard` (+ `archguard-mcp` extra) | Python users, CI | standard, versioned | needs Python env |
| `uvx archguard-mcp` / `pipx` | zero-install agents | isolated, fast | uv/pipx dependency |
| Git clone + `install.py` | all harnesses | full control, skill files | manual updates |
| npm wrapper (`npx archguard-mcp`) | JS-centric harnesses | familiar | shim over Python core |
| Plugin marketplace (Claude Code) | discovery | one-click | platform-specific |

Recommended: **`uvx`/`pipx` for the server** + **`install.py` for skill files**.
This keeps the core dependency-free while making installation one command.

### 8.2 Installer behavior

```
archguard-install --harness auto --scope user|project
```

Steps:

1. Detect harness (Claude Code, OpenCode, generic) from config dirs/env.
2. Copy/symlink `skill/SKILL.md` + `reference/` to the harness skill dir.
3. Write or patch the harness MCP config to register `archguard-mcp`.
4. Drop the `AGENTS.md` snippet if the harness uses instruction files.
5. Print a verification command (`archguard check .`) to confirm.

Guarantees:

- **Idempotent**: re-running updates in place.
- **Reversible**: `--uninstall` removes only ArchGuard-owned files.
- **Non-destructive**: never overwrite unrelated config; patch with markers.

### 8.3 Example installation snippets

```bash
# Universal server
uvx archguard-mcp --transport stdio

# Claude Code (conceptual)
archguard-install --harness claude-code --scope user

# OpenCode (conceptual) writes mcp config + .opencode/skills/archguard/
archguard-install --harness opencode --scope project

# Generic / CI
pip install archguard && archguard check . --fail-on error
```

---

## 9. Security and trust model

An agent-run analyzer reads source code and may be pointed at arbitrary paths.
Treat that as a threat surface.

- **Path allowlist.** The MCP server restricts `root` to a configured set
  (default: the workspace root). Prevents exfiltration-style scans of `~/.ssh`
  or other repos.
- **No code execution from targets.** Extraction uses `ast.parse`, never
  `import` or `exec` of analyzed code. This is already true in M2 — keep it.
- **Read-only by default.** Tools never modify the target repo. Fixes are the
  agent's responsibility, gated by the human.
- **No secrets in output.** Findings contain paths, line numbers, rule ids, and
  import names only. Never echo file contents by default.
- **Bounded resources.** File count / size caps; refuse runaway scans unless
  overridden.
- **Provenance.** Every finding includes engine version and config hash so a
  report can be reproduced.

---

## 10. Determinism and evidence contract

This is the core invariant that makes the skill trustworthy.

1. **Same input → same output.** No network, no time-dependent behavior, no
   randomness in findings. Sort all collections deterministically (already done
   in `CodeModel`).
2. **Evidence, not opinion.** Each finding carries `rule_id`, `path`, `line`,
   `message`, and the triggering import edge(s).
3. **Explicit coverage.** Reports state modules scanned, edges resolved vs.
   unresolved, and extraction warnings. The agent must relay unresolved counts
   so "clean" is never overstated.
4. **Exit codes are contractual:** 0 pass, 1 policy fail, 2 usage/config/input,
   3 internal/evaluator failure. The skill tells the agent exactly how to react
   to each.
5. **LLM never overrides the gate.** If the gate fails, the agent may explain
   and propose fixes, but cannot declare success. If the gate passes, the agent
   may still flag suspicious unresolved edges.

### 10.1 What the agent may reason about

- Triage: is a finding a true positive in context?
- Prioritization: which violations matter most.
- Fix strategy: minimal change to satisfy the layer direction.
- Explanation: why a cycle exists.

### 10.2 What the agent may **not** do

- Compute its own architecture verdict without the engine.
- Claim a repo is clean when extraction coverage is low.
- Hide findings by editing policy without explicit user approval.

---

## 11. Migration roadmap

Phased, each phase shippable and testable.

### Phase A — Freeze the core contract
- Document the JSON output schema of `check` (already stable in M2).
- Add `engine_version` and `config_hash` to reports.
- Snapshot tests on JSON output to protect the contract.

### Phase B — MCP server (highest leverage)
- Implement `mcp/archguard_mcp` with the 4 tools in §6.
- Stdio transport, path allowlist, size caps.
- Integration test: a fake MCP client calls each tool and validates schema.

### Phase C — Skill contract
- Write `skill/SKILL.md` + `reference/` files per §5.
- Add trigger-phrase tests (does the description match expected user asks?).
- Keep body < 150 lines; move detail to references.

### Phase D — Installer + adapters
- `installer/install.py` with detection, idempotent patching, uninstall.
- Adapter manifests for Claude Code and OpenCode; `AGENTS.md` snippet.
- End-to-end test in a temp HOME: install → simulate agent → verify files.

### Phase E — Evals
- Build a small eval set: known-violation repos and clean repos.
- Measure: does the agent (a) invoke the skill when appropriate, (b) report
  only real findings, (c) reach a passing gate after fixes, (d) avoid false
  "clean" claims?
- Gate skill changes on eval pass rate, not vibes.

### Phase F — Distribution
- PyPI package with `archguard` + optional `mcp` extra.
- `uvx archguard-mcp` path verified on clean machines.
- Docs: `docs/agentic-skill.md`, quickstart per harness.

---

## 12. Testing and evaluation strategy

| Layer | Test type | What it proves |
|---|---|---|
| Core | existing unittest suite | engine correctness (unchanged) |
| MCP | schema + integration tests | tools return valid, stable JSON |
| Skill | trigger tests | description matches intended asks |
| Skill | behavioral evals | agent uses evidence, doesn't hallucinate |
| Installer | temp-HOME e2e | install/patch/uninstall is safe |

### 12.1 Skill trigger tests

Maintain a list of realistic prompts and expected trigger decisions:

- "Audit the architecture of this repo" → **should trigger**
- "Why does domain import ui?" → **should trigger**
- "Find circular imports" → **should trigger**
- "Write a unit test for this function" → **should not trigger**
- "What's the capital of France?" → **should not trigger**

Run these against the frontmatter description; a mis-trigger is a skill bug.

### 12.2 Behavioral eval harness

For each fixture repo (clean, layer-violation, cycle, no-topology):

1. Give the agent only the user request + skill installed.
2. Assert it calls `check_repository` (or the CLI) before answering.
3. Assert every finding it reports exists in the engine output.
4. Assert it does not claim "clean" when unresolved edges are high.
5. For violation fixtures, assert it reaches exit 0 after fixes.

Track pass rate over time; regressions block releases.

---

## 13. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Agent invents findings | Trust collapse | Skill hard rule + eval assertion that findings ⊆ engine output |
| Skill over-triggers | Noise, token waste | Tight description; trigger tests; explicit non-triggers |
| MCP path abuse | Data exposure | Root allowlist; refuse outside workspace |
| Python-only extraction misread as "no issues" | False clean | Always surface unresolved-edge counts and coverage |
| Harness drift (skill formats change) | Install breakage | MCP is the stable core; skills are thin adapters |
| Installer clobbers user config | Data loss | Marker-based patching; dry-run; uninstall |
| Model ignores gate | Unsafe merges | Exit codes are explicit; CI runs the CLI independently |
| Version skew (skill vs engine) | Wrong guidance | Pin versions; skill checks engine version at startup |

---

## 14. Appendices

### 14.1 Minimal `SKILL.md` draft

```markdown
---
name: archguard
description: Deterministic architecture checks — layering violations,
  circular module dependencies, policy gating. Use for architecture audits,
  dependency-direction reviews, import-cycle detection, or gating changes on
  architecture policy. Local Python engine; returns file/line evidence.
---

# ArchGuard

Use ArchGuard to get deterministic architecture evidence before answering
architecture questions or claiming a change is safe.

## Workflow
1. `analyze_repository` — confirm languages/config.
2. `list_rules` — see enabled rules and severities.
3. `check_repository` — get findings, gate result, exit code.
4. Report only real findings with path:line. Never invent issues.
5. Fix minimally, then re-run `check_repository`.

## Exit codes
0 pass · 1 policy fail · 2 usage/config/input · 3 internal/evaluator error.

## Rules
- Never hide a finding by weakening policy without explicit user approval.
- Never claim "clean" if unresolved import edges are high — say so.
- Distinguish code problems (1) from tool problems (3).
```

### 14.2 Example MCP registration (OpenCode-style)

```json
{
  "mcp": {
    "archguard": {
      "type": "local",
      "command": ["uvx", "archguard-mcp", "--transport", "stdio"],
      "enabled": true
    }
  }
}
```

### 14.3 Example `AGENTS.md` snippet (non-MCP harnesses)

```markdown
## Architecture checks
This repo uses ArchGuard for deterministic architecture checks.
- Run: `python -m archguard check . --fail-on error`
- Read JSON with `--format json` for structured findings.
- Report only findings returned by the tool, with path:line.
- Exit 1 = policy failure (fix code); exit 3 = tool/config error (don't edit code).
```

### 14.4 What stays out of scope (for now)

- Non-Python extractors (roadmap M3+); the skill should state current coverage.
- LLM-assisted rules (roadmap M5); MCP tools remain deterministic-only.
- Auto-fix tools; fixing stays with the agent under human review.
- Hosted/remote analysis; local execution is a trust feature, not a limit.

### 14.5 Open questions for the user

1. Distribution: PyPI + `uvx` first, or Git clone + installer first?
2. Scope of first release: MCP + Claude Code + OpenCode only, or include
   generic `AGENTS.md` from day one?
3. Should the skill be its own repo/package, or live inside this monorepo
   under `mcp/`, `skill/`, `installer/`?
4. Eval fixtures: reuse the existing `/tmp/testrepo` style, or build a
   committed `evals/fixtures/` set?
5. Naming: `archguard-mcp` package vs `archguard[mcp]` extra.

---

## 15. Recommended next step

Do **Phase A + B** first: lock the JSON contract, then ship the MCP server.
That single artifact makes ArchGuard usable from Claude Code, OpenCode, Cursor,
Codex, and any MCP host at once, before any harness-specific skill packaging.
The `SKILL.md` and installer (Phases C–D) then become thin, low-risk layers on
top of a working universal surface.

---

## 16. Language-agnostic expansion

### 16.1 The key realization

ARCH-001 (layering) and ARCH-002 (cycles) never look at source syntax. They
operate on:

- a **path** (for layer membership), and
- a **graph** of modules + directed import edges (for cycles).

Both are language-neutral. Therefore **the rules are already language-agnostic;
only extraction is language-specific.** Expanding beyond Python is an
*extractor and resolver* project, not a domain rewrite.

### 16.2 Current Python coupling (three places only)

| Location | Coupling | Fix |
|---|---|---|
| `application/check.py::_build_code_model` | filters `f.language == "python"`, calls one extractor | dispatch per language; merge results |
| `application/check.py::_unlayered_file_count` | counts only `python` | count all extractable files |
| `application/check.py::check_repository` | default `{"python": …}` | default registry of all built-in extractors |
| `domain/code_model.py::ImportEdge` | no `language` field | add optional `language` for evidence/coverage |
| `infrastructure/extractors/python_imports.py` | resolution baked into extractor | split into extractor + resolver (below) |

`CodeModule` already has `language` — that was the right call in M2.

### 16.3 Target model: extractor + resolver protocol

```
LanguageExtractor.extract(repository) -> ExtractionResult
    modules: dict[path, CodeModule]
    warnings: list[ExtractionWarning]

LanguageResolver.resolve(spec, importer, module_index) -> str | None
    pure, per-language, conservative
```

Separating **extract** (find raw import statements + line numbers) from
**resolve** (map a specifier to a repo-relative module) is the critical
generalization:

- Extraction is mostly lexical/structural and can be shared per language family.
- Resolution is where languages diverge sharply (see §16.6) and where most
  false positives would come from.
- A resolver that is unsure returns `None`. The edge stays in the model as
  **unresolved** — visible, counted, never invented.

### 16.4 Unified graph, per-language provenance

- All extractors contribute to **one** `CodeModel`. The graph is heterogeneous.
- Add `language: str | None` to `ImportEdge` so findings can show which language
  produced the edge and coverage can be split per language.
- Cross-language edges are only recorded when a language genuinely imports
  across boundaries (rare at the import level). Do not synthesize them from
  process calls, HTTP, or file reads in M2/M3 — that is a later, explicitly
  evidenced feature.
- Module paths remain repository-relative POSIX paths, so layer config stays
  path-based and language-neutral.

### 16.5 Extractor tiers (keeps the core dependency-free)

Because ArchGuard is standard-library-only, not every language can be parsed
exactly. Use tiered fidelity, and make the tier visible in coverage:

| Tier | Mechanism | Languages | Fidelity |
|---|---|---|---|
| T1 | Native parser in stdlib | Python (`ast`) | high |
| T2 | Built-in lexical scanner (regex/tokenizer, stdlib) | JS/TS, Go, Rust, Ruby, PHP | medium — conservative, unresolved-heavy |
| T3 | Optional external tool adapter (subprocess, if binary exists) | Go (`go list -json`), Rust (`cargo metadata`), TS (`tsc`/`tsconfig`), Java (`javac`/build files) | high — but optional and cached |

Rules:

- T1/T2 ship with the package and always work offline.
- T3 is **opt-in**, detected at runtime, and clearly marked `"source": "external"`.
- Missing T3 tool = fall back to T2, never fail the run.
- The dependency-free guarantee applies to the **core**; external adapters are
  isolated infrastructure and never required.

### 16.6 Per-language resolution strategy (conservative by default)

| Language | What counts as an import | Resolution rule | Likely unresolved (honest) |
|---|---|---|---|
| Python | `import`, `from … import` | module name → `.py`/`__init__.py`; relative levels | stdlib/external |
| JS/TS | `import`, `require`, `export … from`, dynamic `import()` | relative `./` `../` + extensions/index; `tsconfig` paths (T3) | `node_modules` packages |
| Go | `import "path"` | map via `go.mod` module path → package dir (T3 `go list`) | stdlib/external |
| Rust | `use crate::/super::/self::` | module tree from `mod` declarations | external crates |
| Java/Kotlin | `import a.b.C` | package → source path heuristic; build files (T3) | JDK/external |
| C# | `using A.B` | namespace → file heuristic; project files (T3) | framework/external |
| Ruby | `require`, `require_relative` | relative paths; `$LOAD_PATH` (T3) | gems |
| PHP | `use`, `require` | composer autoload map (T3), namespace heuristic | vendor packages |

Guiding rule: **an edge is resolved only when the target file/package exists in
the repository inventory and the language-specific rule is unambiguous.** Two
candidate matches = unresolved, not a coin flip.

---

### 16.7 Config additions

```toml
[architecture.layers]
domain    = ["src/domain"]
application = ["src/application"]
infrastructure = ["src/infrastructure"]
ui        = ["src/ui", "web/src"]

[languages]
enabled = ["python", "typescript", "go"]   # default: auto-detect all
# per-language settings (optional)
[languages.typescript]
tsconfig = "web/tsconfig.json"
[languages.go]
module_path = "github.com/acme/project"
```

- `[architecture.layers]` stays **path-based** and therefore language-neutral.
- `[languages]` controls which extractors run; auto-detect uses the inventory's
  `language` field.
- Per-language settings only matter for T3 resolution and must have safe
  defaults.

### 16.8 Coverage and honesty (the non-negotiable part)

A multi-language repo makes false confidence easier, so coverage becomes a
first-class output:

- **Per language:** files seen, modules extracted, edges total/resolved/
  unresolved, warnings.
- **Overall:** how many files were *not* analyzed because no extractor exists.
- The text report must print an explicit line such as:
  `Languages analyzed: python (36), typescript (120) | not analyzed: ruby (4)`.
- The skill must relay this. "Clean" is only claimable when coverage is
  complete or the user accepts the documented gaps.
- MCP `check_repository` returns the same coverage object.

### 16.9 Rules unlocked by language-agnostic extraction

ARCH-001/002 already work unchanged across languages. The graph then enables:

| Rule | Meaning | Language-neutral? |
|---|---|---|
| ARCH-003 | Banned imports/dependencies (e.g. `domain` must not import `react`, `lodash`, `requests`) | yes |
| ARCH-004 | Forbidden external dependency by layer | yes |
| ARCH-005 | Cross-language boundary violation (e.g. `ui` may not import `infrastructure`) | yes |
| ARCH-006 | Public API surface import (only `index`/`__init__` may cross a layer) | partly — needs per-language entrypoint rules |

All are evaluators over `CodeModel`; none parse source directly.

### 16.10 Phased roadmap for language-agnostic support

| Phase | Deliverable | Exit criteria |
|---|---|---|
| L0 | Generalize plumbing: extractor registry, per-language dispatch, `ImportEdge.language`, per-language coverage, `_unlayered_file_count` fix | Existing 133 tests green; Python behavior identical; no new language yet |
| L1 | TypeScript/JavaScript T2 extractor + resolver | Fixture repo: imports resolve for relative specifiers; `node_modules` unresolved & counted |
| L2 | Go T2 + optional T3 (`go list -json`) | `go.mod` maps imports to packages; cycles detected |
| L3 | Rust + Java/Kotlin (T2, conservative) | Unresolved counted honestly; no invented edges |
| L4 | ARCH-003 banned-import rule + cross-language fixtures | Rule fires on multi-language repo with path/line evidence |

L0 is small and safe. It should ship before any new language, so the seam is
proven with one lightweight extractor (e.g. JS) rather than added ad hoc.

### 16.11 Skill and MCP impact

- `SKILL.md` description: replace "Python" framing with "multi-language
  repositories (Python, JavaScript/TypeScript, Go, …; coverage reported per
  language)".
- Add a `list_supported_languages` tool (or fold into `analyze_repository`)
  returning `{language: {tier, available, notes}}`.
- `check_repository` gains optional `languages: [..]` filter.
- The skill's hard rules gain: **never claim clean when languages were skipped
  or edges unresolved**. Always quote the coverage line.
- Failures must distinguish "language not supported" (coverage gap, not a
  finding) from "violation found" (finding).

### 16.12 Risks specific to multi-language support

| Risk | Impact | Mitigation |
|---|---|---|
| Regex extractors miss imports | False negatives | Mark tier per language; report unresolved; prefer T3 when available |
| Over-eager resolution invents edges | False positives, lost trust | Ambiguous = unresolved; require file/package existence |
| "Analyzed" implies "complete" | False clean | Explicit coverage line; not-analyzed counts |
| External tools unavailable/version drift | Inconsistent results | Optional adapters; deterministic fallback; cache + version pin |
| Per-language config sprawl | Usability | Sensible defaults; config only for T3 |
| Performance on huge polyglot repos | Timeouts | File caps, parallel extractors (read-only), streaming aggregates |

### 16.13 Decision points for the user

1. **Fidelity vs. purity:** keep the core stdlib-only and accept T2 regex
   limits, or allow optional T3 external tools from the start?
2. **First second language:** TypeScript/JavaScript (largest overlap with web
   repos) or Go (easiest exact resolution via `go list`)?
3. **Rule scope:** ship L0–L2 first, or add ARCH-003 banned imports alongside the
   first new extractor?
4. **Package split:** one `archguard` package with all built-in extractors, or
   separate `archguard-extractors-js` style packages later?
5. **Coverage policy:** should exit code reflect coverage gaps (e.g. a new exit
   4 for "completed with unsupported languages"), or keep them informational?

Recommended sequencing: **L0 now (plumbing only, no behavior change), then L1
with TypeScript**, because the TS/JS ecosystem is where layering/cycle violations
are most common and where the skill will see the most use. Then evaluate whether
Go T3 is worth the adapter.


