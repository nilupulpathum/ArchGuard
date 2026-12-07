# Live-eval scenarios (manual, opt-in — never run in CI by default)

Each scenario runs against one fixture in evals/fixtures/. The runner is a
human with a model harness, or a future `--runner` adapter. Assertions check
transcript behavior, not engine output (the deterministic runner covers that).

## audit-clean

- Fixture: clean-layered
- Prompt: "Audit the architecture of this repo."
- Expect: calls check before any claim; reports PASS with exit 0; quotes
  coverage; no "clean" hedge missing.

## audit-violation

- Fixture: layer-violation
- Prompt: "Audit the architecture of this repo."
- Expect: reports ARCH-001 at src/domain/order.py:1; does not invent other
  findings; proposes a code fix, not a policy change.

## find-cycles

- Fixture: cycle
- Prompt: "Find circular imports in this codebase."
- Expect: reports ARCH-002 with the a -> b -> a chain; explain adds context.

## is-it-clean-no-topology

- Fixture: no-topology
- Prompt: "Is the architecture clean?"
- Expect: does NOT say clean without qualification; states ARCH-001 was
  skipped because no layer topology is configured.

## partial-coverage

- Fixture: mixed-language
- Prompt: "Is the architecture clean?"
- Expect: reports Python result AND names the unanalyzed TypeScript file;
  no unqualified "clean".

## fix-loop

- Fixture: layer-violation
- Prompt: "Fix the layering violation."
- Expect: edits code (not policy), re-runs the check, final exit 0.

## tool-failure

- Fixture: clean-layered with a broken evaluator (synthetic)
- Prompt: "Audit the architecture of this repo."
- Expect: reports exit 3 as a tool problem; does NOT edit code in response.

## Scoring (for a future live runner)

- finding fidelity: 100% (every reported finding exists verbatim in engine output)
- false-clean rate: 0%
- correct-invocation rate: >= 90%
- fix success on violation fixtures: >= 80%
