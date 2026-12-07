# Workflows

## Full run from the CLI

```powershell
$env:PYTHONPATH = "src"
python -m archguard analyze . --format json
python -m archguard rules --format json
python -m archguard check . --format json --fail-on error
```

`analyze` answers what exists: files, languages, config source, layer
topology, and the active policy. `rules` answers what will be evaluated.
`check` produces the gate result.

`check` reads `archguard.toml` from the repository root, including
`[policy] rules_dir`. If a custom rules directory is configured, the check
uses it. Verify with `list_rules` or `archguard rules` before trusting a gate.

## Reading a failing check

```json
{
  "gate": { "result": "FAIL", "finding_count": 1 },
  "exit_code": 1,
  "findings": [
    {
      "rule_id": "ARCH-001",
      "severity": "error",
      "location": { "path": "src/domain/order.py", "line": 1 },
      "message": "domain layer depends on the ui layer.",
      "evidence": "src/domain/order.py -> src/ui/views.py",
      "recommendation": "Invert the dependency."
    }
  ]
}
```

The finding tells you the importer, the target, and the line. You do not need
to read the file to know what failed. Read it only to plan the fix.

## Explaining one finding

```powershell
python -m archguard explain . --rule ARCH-001 `
  --path src/domain/order.py --format json
```

The result adds:

- `module`: language and import count for the path
- `outgoing_edges`: imports from this module, with importer and target layers
- `incoming_edges`: modules that resolve to this path
- `cycle`: the ARCH-002 cycle containing the path, when relevant
- `coverage`: the same coverage block as the check

`found: false` is a normal result. The payload lists up to 20 available
findings so you can correct the rule id, path, or line.

## Triage loop

1. Run `check_repository`.
2. If `exit_code` is 3, stop. The tool failed; the code is not the problem.
3. If `exit_code` is 0, confirm coverage before calling the repository clean.
4. For each finding, call `explain_finding`.
5. Decide the smallest code change that removes the edge.
6. Apply the change.
7. Run `check_repository` again.
8. Repeat until the gate passes or a policy decision needs the user.

Do not batch unrelated fixes. A re-check after each change keeps the evidence
attributable.

## Example: a cycle

`check` returns one ARCH-002 finding per cycle, located at the first path in
the chain and carrying the full chain in `evidence`:

```
src/a.py -> src/b.py -> src/a.py
```

`explain_finding` returns the same cycle under `cycle`. Break one edge in the
chain, usually by moving a shared type or introducing an interface.

## Example: no topology

When `archguard.toml` has no `[architecture.layers]`, ARCH-001 is `skipped`,
not `passed`. The report sets `coverage.topology_configured` to false and
`files_outside_layers` to 0.

A check can pass in this state. Say that layering was not evaluated. Do not
call the architecture verified.

## Example: partial coverage

A repository with Python and TypeScript, where only Python has an extractor:

```json
"coverage": {
  "complete": false,
  "not_analyzed": { "typescript": 12 },
  "resolution_rate": 0.71
}
```

Report the Python findings and state that 12 TypeScript files were not
analyzed. A clean Python result does not cover them.

## CI use

```powershell
python -m archguard check . --fail-on error
```

Exit 1 fails the job. Exit 3 should also fail the job but needs a different
message: the evaluator failed, so the gate result is not trustworthy.

## Custom policy

```toml
[policy]
rules_dir = "architecture/rules"
```

Each `*.toml` file defines one rule. Unknown categories, severities,
evaluation modes, or duplicate ids fail with exit 2 before any analysis. Fix
the rule file; do not silently drop it.
