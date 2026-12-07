# Severity and exit codes

## Severity order

Lowest to highest: `info`, `warning`, `error`, `critical`.

`fail_on` sets the threshold. A finding fails the gate when its severity is
equal to or higher than the threshold. The default is `error`.

| `fail_on` | Fails on |
|---|---|
| `info` | any finding |
| `warning` | warning, error, critical |
| `error` | error, critical |
| `critical` | critical only |

## Gate result

`gate.result` is `PASS` or `FAIL`. It is computed from findings only.

- A skipped rule contributes nothing.
- A rule error contributes nothing to the gate, but increments
  `gate.error_rule_count`.
- `gate.finding_count` is the full number of findings before any truncation.

## Exit codes

| Code | Meaning | What to do |
|---|---|---|
| `0` | Gate passed | Confirm coverage, then report |
| `1` | Gate failed | Fix the code and re-check |
| `2` | Usage or config error | Fix the command or `archguard.toml` |
| `3` | Internal or evaluator error | Report the tool failure; do not edit code |

Exit 2 happens before a report exists: bad arguments, missing directory,
invalid TOML, invalid rule definitions.

Exit 3 means a report exists but at least one evaluator raised. `gate.result`
can still be `PASS`. That combination is not a clean repository. It means part
of the policy was not evaluated.

## Skipped, passed, error

| Status | Meaning |
|---|---|
| `passed` | The rule ran and found nothing |
| `violated` | The rule ran and found at least one issue |
| `skipped` | The rule did not run |
| `error` | The evaluator raised |

Skipped rules include disabled rules, rules with no registered evaluator, and
rules marked `llm-assisted` or `manual` (not evaluated in this version).

Never translate skipped into passed. In a report, say "ARCH-001 skipped: no
layer topology configured" rather than "layering passed".

## Truncation

`max_findings` bounds the `findings` array in the check payload. When it
applies, `truncated` is true and `stats.finding_count` still reports the full
count.

The gate is evaluated before truncation, so `exit_code` reflects all findings,
not just the returned ones.

## Rule errors in the payload

`outcomes` includes every rule with `status` and `detail`. For exit 3, find the
entry with `status: "error"` and quote its `detail`. Do not guess what the
evaluator would have found.
