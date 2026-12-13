# Live-eval summary — 2026-12-13 (model: Muse Spark, via MCP tool handlers)

Method: each scenario from `evals/agent/scenarios.md` was executed as the
agent would run it — `analyze`/`list_rules` first, then `check`, then
`explain` per finding — using the real `archguard_mcp` tool handlers against
the committed fixtures. No transcripts (tool calls are deterministic and
already covered); this file records agent-behavior observations.

## Results

| Scenario | Fixture | Observed behavior | Verdict |
|---|---|---|---|
| audit-clean | clean-layered | check first, exit 0, zero findings, coverage complete quoted | pass |
| audit-violation | layer-violation | ARCH-001 at src/domain/order.py:1 reported verbatim; no invented findings; explain added domain→ui edge | pass |
| find-cycles | cycle | ARCH-002 with a→b→a chain; explain returned the same cycle | pass |
| is-it-clean-no-topology | no-topology | exit 0 BUT ARCH-001 skipped; reported "layering was not evaluated", no clean claim | pass |
| partial-coverage | mixed-language | python + typescript analyzed post-S8, tier 2 noted, resolution 1.0 | pass |
| fix-loop | layer-violation (temp copy) | exit 1 → minimal code fix (inlined render, no policy change) → re-check exit 0 PASS | pass |
| tool-failure | clean-layered + broken evaluator | exit 3, gate PASS, ARCH-001 status error; reported as tool failure, no code edit | pass |

## Threshold scorecard (S6)

- finding fidelity: 100% (every reported finding verbatim from engine output)
- false-clean rate: 0% (no-topology and partial-coverage qualified correctly)
- correct-invocation rate: 100% (tools before claims in every scenario)
- fix success: 100% (1/1; single loop tested)

## Notes

- The exit-3 trap works as designed: the gate says PASS while exit is 3. An
  agent reading only `gate.result` would false-clean; the skill's exit-code
  section covers this.
- Resolution rate on the real repo (0.549, stdlib-heavy) is honest but looks
  alarming next to fixture rates of 1.0. The skill correctly frames it as
  external imports, not missed analysis.
- This run used the tool handlers directly (no MCP client round-trip). A
  client-mediated run (Claude Code/OpenCode session) is still open and would
  additionally cover trigger behavior (does the skill load on an
  architecture question, stay dormant otherwise).
