# Troubleshooting

## MCP tools are not listed

The SDK is optional. Check the server starts:

```powershell
archguard-mcp --help
```

If it prints an install hint and exits 2, install the extra:

```powershell
pip install "archguard[mcp]"
```

If the server starts but the client shows no tools, the client configuration
is the problem. Check the command path and the working directory. If the
command is not found, the Python `Scripts` directory is not on PATH — the
installer warns about this at install time. Restart the
client after changing MCP configuration.

## `root_not_allowed`

The requested path is outside the operator allowlist, or it is the filesystem
root. Options:

- Start the server with `--allow-root <path>`.
- Set `ARCHGUARD_ALLOWED_ROOTS` to a path-separator list.
- Run the server with the target as the working directory.

Do not set `ARCHGUARD_ALLOW_ANY_ROOT=1` for the user. It removes a safety
boundary; only the operator should choose it.

## `not_a_directory`

The path does not exist or is a file. Resolve it before retrying. On Windows,
both `C:\work\repo` and `C:/work/repo` work.

## `too_large`

The repository exceeds `ARCHGUARD_MAX_FILES` or
`ARCHGUARD_MAX_TOTAL_BYTES`. Narrow the root to the package under review, or
ask the operator to raise the limit. Do not loop on the same call.

## No topology configured

`ARCH-001` is `skipped` when `archguard.toml` has no
`[architecture.layers]`. That is a configuration gap, not a pass.

Tell the user layering was not evaluated. Offer to add a topology if they want
that check, but do not invent layer names.

## Invalid config

Exit 2 or `config_invalid`. The message names the file and the problem. Common
causes: malformed TOML, a layer prefix that is not a string list, an unknown
severity, or a duplicate rule id.

Fix the file. Do not delete the config to make the check pass.

## Exit 3

An evaluator raised. Read the `outcomes` entry with `status: "error"` and quote
its `detail`. The gate may say PASS; that does not make the repository clean.

Do not edit code in response to exit 3. Report the tool failure and the
affected rule.

## Findings are truncated

`truncated: true` means the payload hit `max_findings`. Use
`stats.finding_count` for the full count, and narrow the review to one rule or
directory. The gate already used every finding.

## A custom rule is missing

Confirm `[policy] rules_dir` is set in the config used by the check, and that
the directory contains `*.toml` files. Run `list_rules` or
`archguard rules --format json` and look for the id.

If the rule file is invalid, loading fails with exit 2. It does not silently
skip.

## A clean result looks wrong

Check `coverage.complete`, `coverage.not_analyzed`, and
`coverage.extraction_warnings`. Also check that the rules you care about are
enabled. A clean Python result says nothing about unanalyzed languages.

## The skill and the engine disagree on versions

Compare `schema_version` in the payload with the version the skill understands
(1). A higher number means the engine is newer. Ask the user to update the
skill instead of guessing at new fields.
