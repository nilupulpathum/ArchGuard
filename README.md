# ArchGuard

AI-assisted software development and architecture enforcement agent.

ArchGuard will understand a repository, detect its architecture, and enforce
engineering policies: architecture rules, SOLID principles, clean-code
practices, middleware ordering, and security checks. Deterministic
static analysis decides what it can; an LLM reasons only over gathered
evidence where deterministic analysis is insufficient. Security-critical
checks are never left to an LLM alone.

> **Status: Milestone 2 (deterministic check engine).** Repository inventory,
> configuration, a structured rule/policy model, the `analyze` and `rules`
> CLI commands, plus `archguard check <repository>` evaluating architecture
> rules (layering, circular dependencies) with structured findings, a policy
> gate, JSON/text reports, and exit codes. See `docs/ROADMAP.md`.

## Principles

- Build incrementally; no frameworks or infrastructure before they are needed.
- Deterministic analysis and LLM reasoning are strictly separated
  (every rule declares its `EvaluationMode`).
- Architecture rules are structured, machine-readable data (TOML + validated
  domain model), never prose.
- ArchGuard itself follows clean architecture and SOLID; every meaningful
  component has tests; major decisions are recorded as ADRs in
  `docs/adr/`.

## Quickstart

Requires Python 3.11+. The core CLI is stdlib-only; the optional MCP adapter
needs the `mcp` extra.

```powershell
# Run without installing (from the repo root)
$env:PYTHONPATH = "src"
python -m archguard analyze <repository>
python -m archguard analyze <repository> --format json
python -m archguard rules
python -m archguard rules --rules-dir examples/rules
# Milestone 2: deterministic architecture check
python -m archguard check <repository>
python -m archguard check <repository> --format json --fail-on error
python -m archguard explain <repository> --rule ARCH-001 --path src/domain/order.py

# Or install once (no dependencies) and use the `archguard` command
pip install -e .
archguard analyze <repository>
archguard check <repository>

# MCP adapter (optional SDK) for Claude Code, OpenCode, and other clients
pip install -e ".[mcp]"
archguard-mcp --allow-root <repository>

# Install the skill and MCP config for a detected harness
archguard-install --harness auto --scope project --project-root <repository>

# Run the test suite (stdlib unittest)
$env:PYTHONPATH = "src"
python -m unittest discover -s tests
```

Optional project configuration: copy `examples/archguard.toml` into a
repository root as `archguard.toml` to set the project name, exclude paths,
and point at a directory of custom `*.toml` rules.

## Project structure

```
src/archguard/          # implementation (clean-architecture layers)
  domain/               # pure models: rules, repository, findings, code model,
                        # policy gate (no deps)
  application/          # use cases: analyze, policy resolution, check
  infrastructure/       # adapters: filesystem reader, rule loading, builtins,
                        # Python import extractor, rule evaluators
  config.py             # archguard.toml management (stdlib tomllib)
  cli.py                # argparse CLI: analyze, check, rules
tests/                  # stdlib unittest suite, one file per area
examples/               # sample archguard.toml + file-based rule
docs/                   # ARCHITECTURE.md, ROADMAP.md, adr/
```

See `docs/ARCHITECTURE.md` for the full picture and the rationale behind it.
