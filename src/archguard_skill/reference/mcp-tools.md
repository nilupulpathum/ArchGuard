# MCP tools

The server is `archguard-mcp` over stdio. It exposes four read-only tools. All
of them take `root`, an absolute or workspace-relative repository path.

## `analyze_repository`

Input: `{ "root": string }`

Output: inventory, config source, policy summary, extractor capabilities, and
coverage-relevant counts. Use it first to confirm the root and the language
mix.

## `list_rules`

Input: `{ "root": string }`

Output: `source`, `policy`, and `rules[]` with `id`, `title`, `category`,
`severity`, `evaluation`, `enabled`.

Use it to see whether a rule is disabled or manual before interpreting a
missing finding.

## `check_repository`

Input:

```json
{
  "root": "string",
  "fail_on": "info | warning | error | critical",
  "max_findings": 500
}
```

Output: the compact contract v1 payload with `ok: true`. It omits the module
path list and directory list. It includes `findings`, `outcomes`, `gate`,
`coverage`, `stats`, `exit_code`, and `truncated`.

`max_findings` is clamped by the operator's `ARCHGUARD_MAX_FINDINGS`. A
requested value above the cap is reduced, not rejected.

## `explain_finding`

Input:

```json
{
  "root": "string",
  "rule_id": "ARCH-001",
  "path": "src/domain/order.py",
  "line": 1
}
```

Output: `found`, `match_count`, `matches[]`, `available[]`, and `coverage`.
Each match contains the finding, rule metadata, module, outgoing and incoming
edges, layers, and cycle context.

`found: false` is not an error. The call succeeded and the finding does not
exist. `available` lists up to 20 real findings to correct the query.

## Errors

Failures return `ok: false`:

```json
{
  "ok": false,
  "schema_version": 1,
  "engine": { "name": "archguard", "version": "0.2.0" },
  "error": {
    "code": "root_not_allowed",
    "message": "root is outside the allowed roots",
    "details": { "root": "...", "allowed": ["..."] }
  }
}
```

| Code | Meaning |
|---|---|
| `root_not_allowed` | Path outside the operator allowlist or the filesystem root |
| `not_a_directory` | Missing path or a file instead of a directory |
| `too_large` | File or byte count above the operator limit |
| `config_invalid` | Invalid `archguard.toml` |
| `rule_definition_invalid` | Invalid custom rule file |
| `invalid_argument` | Unknown tool, unknown argument, or bad value |
| `internal` | Unexpected failure; quote the message, do not retry blindly |

A completed check is always `ok: true`, including exit codes 1 and 3.

## Path policy

Allowed roots come from, in order:

1. `ARCHGUARD_ALLOWED_ROOTS` (path-separator list), when set
2. `CLAUDE_PROJECT_DIR`
3. The server's working directory
4. Each `--allow-root` passed at startup

`ARCHGUARD_ALLOW_ANY_ROOT=1` disables the allowlist and logs a warning to
stderr. Treat that as a deliberate operator choice.

## Limits

| Variable | Default |
|---|---|
| `ARCHGUARD_MAX_FILES` | 20000 |
| `ARCHGUARD_MAX_TOTAL_BYTES` | 512 MiB |
| `ARCHGUARD_MAX_FINDINGS` | 500 |

Limits are set by the operator through the environment, never by the agent
through tool arguments.

## CLI fallbacks

When MCP is not available:

```powershell
python -m archguard analyze <repo> --format json
python -m archguard rules --format json
python -m archguard check <repo> --format json --fail-on error
python -m archguard explain <repo> --rule RULE --path PATH --format json
```

The CLI payload is the full contract; the MCP check payload is the compact
form. Otherwise the shapes match.

## Annotations

All tools are marked read-only, non-destructive, idempotent, and closed-world.
No tool writes to the target repository.
