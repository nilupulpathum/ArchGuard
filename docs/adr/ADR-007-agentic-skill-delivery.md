# ADR-007: Agentic-skill delivery decisions

- Status: accepted
- Date: 2026-12-06
- Supersedes: nothing

## Context

ArchGuard is a deterministic, stdlib-only architecture engine. The next
delivery step packages it as a portable agentic skill: an MCP server, a
`SKILL.md` contract, and an installer. That work must not weaken the engine's
verdict authority or turn the core into a framework-dependent application.

Stage S0 freezes the delivery decisions before any adapter is written. The full
plan is in `docs/AGENTIC-SKILL-PLAN.md`; the background report is in
`docs/agentic-skill-report.md`.

## Decision

The following decisions (D1–D10) are accepted.

| ID | Decision | Choice |
|---|---|---|
| D1 | MCP dependency strategy | The official Python MCP SDK is an **optional adapter dependency** in the `archguard[mcp]` extra. The core engine and the `archguard` CLI stay standard-library-only. `pip install archguard` must not install the SDK. |
| D2 | Package layout | One monorepo and one distribution: `src/archguard_mcp/`, `src/archguard_installer/`, and `src/archguard_skill/` are added beside `src/archguard/`. Split later only if the MCP server grows an independent release cadence. |
| D3 | Skill source of truth | `src/archguard_skill/` is the packaged source, loaded with `importlib.resources`. A root `skill/` copy is optional and CI-checked for identity. Wheels must carry the skill files; `data-files` paths are not reliable. |
| D4 | Distribution order | `pipx`/`uvx` for the server, `archguard-install` for skill files, PyPI last. Installation is proven before publishing. |
| D5 | Naming | Command `archguard-mcp`; package `archguard_mcp`; extra `archguard[mcp]`; installer command `archguard-install`. |
| D6 | Eval fixtures | Committed under `evals/fixtures/`, not a temporary directory. CI results must be reproducible. |
| D7 | Contract versioning | Integer `schema_version: 1`; additive changes only within v1. Skill and engine cannot silently drift apart. |
| D8 | Exit-code contract | Unchanged from ADR-006: 0 pass, 1 policy failure, 2 usage/config/input, 3 internal/evaluator failure. |
| D9 | Verdict authority | Only the engine produces findings. The MCP server and the skill are read-only adapters and may not invent, suppress, or reinterpret a verdict. |
| D10 | Suppression policy | No suppression mechanism in v1. Accepted exceptions are explicit policy changes that require user approval. An unauditable ignore mechanism would undermine the gate. |

## Composition root (S0 consequence)

Removing infrastructure imports from `application/` does not put
infrastructure inside the application layer. Instead,
`infrastructure/composition.py` is the composition root:

- `default_reader(config)` supplies the filesystem reader.
- `default_extractors(root)` supplies the extractor registry.
- `default_evaluators()` supplies the deterministic evaluator registry.
- Policy loading stays in `infrastructure/policy_loader.py`.

`cli.py` (and, later, the MCP adapter) composes these dependencies explicitly
and passes them into the application use cases. The dependency direction
remains `cli -> infrastructure -> application -> domain -> shared`.

## Consequences

- `pip install archguard` remains dependency-free and works offline.
- A missing MCP SDK cannot break the CLI; only the MCP entry point reports the
  missing optional extra.
- Contract changes require a `schema_version` decision, a CHANGELOG entry, and
  a skill compatibility note.
- No adapter may compute its own architecture verdict.
