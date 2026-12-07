# ArchGuard

Use ArchGuard for architecture and dependency questions. The deterministic
engine produces every finding; do not infer one yourself.

## Commands

```powershell
python -m archguard analyze . --format json
python -m archguard rules --format json
python -m archguard check . --format json --fail-on error
python -m archguard explain . --rule RULE --path PATH --format json
```

Or, when the MCP server is connected, use `analyze_repository`, `list_rules`,
`check_repository`, and `explain_finding`.

## Rules

- Report only findings the tool returned, with the same rule id, path, line,
  and severity.
- Quote coverage before calling a repository clean. Name languages that were
  not analyzed.
- Distinguish exit 1 (code problem) from exit 3 (tool problem). Do not edit
  code in response to exit 3.
- Do not weaken policy, disable rules, widen excludes, or invent suppressions
  without explicit user approval.
