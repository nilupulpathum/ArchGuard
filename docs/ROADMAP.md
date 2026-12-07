# ArchGuard Roadmap

- [x] **M1 — Foundation (current):** project structure, config management,
  rule/policy model, architecture-rule representation (TOML), repository
  inventory abstraction, `analyze` + `rules` CLI, tests, docs/ADRs.
- [x] **M2 — Deterministic check engine:** `archguard check <repository>`
  evaluating structural rules (layering, circular dependencies), `Finding`
  model with file/line evidence, exit codes, `--fail-on` severity gating,
  text and JSON reports, Python import extraction via `ast`, policy gate.
- [ ] **M3 — Language analyzers:** `LanguageAnalyzer` protocol; Python (`ast`)
  first: modules, imports, symbols. SOLID heuristics from dependency evidence.
- [ ] **M4 — Security + middleware:** deterministic secret/config scanning via
  wrapped tools; framework middleware-order validation (starting with one
  framework, chosen when M4 begins).
- [ ] **M5 — LLM reasoning layer:** evidence-first interface for
  `llm-assisted` rules; deterministic evidence is always gathered first and
  attached to verdicts. No LLM-only security decisions, ever.
- [ ] **M6+ — Implementation loop:** feature implementation, test runs,
  self-review, violation fixing, repeat until policy passes.

## Agentic skill delivery (parallel track)

The deterministic engine is also being packaged as a portable agentic skill
(MCP server + `SKILL.md` + installer) without changing the engine's verdict
authority. See `docs/AGENTIC-SKILL-PLAN.md` for stages, contracts, acceptance
criteria, and the optional language-agnostic track. Background and target
design: [docs/agentic-skill-report.md](agentic-skill-report.md). Delivery
decisions D1–D10: [ADR-007](adr/ADR-007-agentic-skill-delivery.md).
User guide: [docs/AGENTIC-SKILL.md](AGENTIC-SKILL.md).

Status: S0–S6 done and released as `0.3.0` (contract, explain, MCP server,
skill, installer, evals). S7 distribution docs are in progress; S8
language-agnostic plumbing is optional follow-up.
