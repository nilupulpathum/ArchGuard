---
name: archguard
description: Deterministic architecture checks for a software repository. Use when asked to audit architecture, review dependency direction, check layering, find circular or cyclic imports, inspect module dependencies, or gate a change on architecture policy. Runs the local ArchGuard engine and reports only file/line evidence it returns, including language coverage. Not for general code review, style, tests, or non-architecture questions.
---

# ArchGuard

ArchGuard answers one question: does this repository's code obey its
architecture policy? A deterministic engine produces every finding. You relay
its output.

## Trust rule

The tool is the only source of findings.

- Never report a finding, rule id, path, line, or severity the tool did not
  return.
- Never infer a violation from reading code.
- Never call something clean unless the tool says the gate passed and coverage
  is complete.

## Before you start

Use the ArchGuard MCP tools when they are connected: `analyze_repository`,
`list_rules`, `check_repository`, `explain_finding`. If they are not
connected, fall back to the CLI:

```powershell
python -m archguard check <repo> --format json
python -m archguard explain <repo> --rule RULE --path PATH --format json
```

If neither the tools nor the CLI are available, say so and stop. Do not guess
at results.

## Workflow

1. `analyze_repository` — confirm the root, config, languages, and whether a
   layer topology exists.
2. `list_rules` — see which rules are enabled, skipped, or manual.
3. `check_repository` — get findings, gate result, exit code, and coverage.
4. Triage each finding with `explain_finding` for edges, layers, and cycle
   context.
5. Fix the code, not the policy.
6. Re-run the check after every change.
7. Report what ran and what it returned.

## Reading results

- `gate.result` is PASS or FAIL from findings only.
- `exit_code` 1 means findings crossed `fail_on`. 3 means an evaluator
  errored. 0 means the gate passed. 2 never appears in a completed report.
- `outcomes` shows each rule as `passed`, `violated`, `skipped`, or `error`.
  Skipped is not passed.
- `coverage.complete` false means at least one inventoried language was not
  analyzed or extraction warned.
- `coverage.not_analyzed` lists language file counts with no working
  extractor.
- `coverage.resolution_rate` below 1.0 means some imports did not resolve to
  local modules; those edges were not checked.
- `truncated: true` means more findings exist than were returned. Use
  `stats.finding_count` for the full count.

## Fixing

Change the smallest amount of code that removes the dependency the tool
reported.

Do not weaken the check to get a pass. That includes disabling a rule, widening
an exclude, lowering a severity, or editing the topology without approval. If a
change like that is genuinely needed, show the before and after diff and get
explicit user approval first.

ArchGuard has no suppression syntax. Do not invent one.

## Reporting

Use this shape:

```
ArchGuard: <PASS|FAIL> (exit <code>)
Rules: <evaluated> evaluated, <skipped> skipped, <errors> errored
Coverage: <complete|incomplete>; languages: <...>; not analyzed: <...>
Findings: <count>
- <rule_id> <path>:<line> <message>
Next: <fix or confirm>
```

If coverage is incomplete, name the languages that were not analyzed before
using the word clean.

## Version compatibility

Every payload has `schema_version`. This skill understands version 1. If a
payload reports a higher number, stop and ask the user to update the skill. Do
not guess at new fields.

## References

- `reference/workflows.md` — end-to-end runs with example output
- `reference/severity-and-exit-codes.md` — gate and exit semantics
- `reference/coverage.md` — coverage and resolution
- `reference/mcp-tools.md` — tool schemas, errors, CLI fallbacks
- `reference/troubleshooting.md` — common failures
