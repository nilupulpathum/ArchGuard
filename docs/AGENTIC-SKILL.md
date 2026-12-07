# ArchGuard as an agent skill

ArchGuard is a deterministic architecture checker packaged as a portable
agent skill. The engine produces every finding; the agent relays them.

## Install

```powershell
pip install "archguard[mcp]"
archguard-install --harness auto --scope user --dry-run   # preview
archguard-install --harness auto --scope user --yes       # write
```

For one project instead of your whole account:

```powershell
archguard-install --harness auto --scope project --project-root <repo> --yes
```

Without the installer, copy `src/archguard_skill/` to the harness skill
directory and point the MCP client at `archguard-mcp`.

## Per harness

| Harness | Skill directory | MCP registration |
|---|---|---|
| Claude Code (user) | `~/.claude/skills/archguard/` | `claude mcp add --scope user archguard -- archguard-mcp` |
| Claude Code (project) | `<root>/.claude/skills/archguard/` | `<root>/.mcp.json` (`mcpServers.archguard`) |
| OpenCode (user) | `~/.config/opencode/skills/archguard/` | `opencode mcp add --global archguard -- archguard-mcp` |
| OpenCode (project) | `<root>/.opencode/skills/archguard/` | `<root>/opencode.json` (`mcp.servers.archguard`) |
| Anything else | reference the `src/archguard_skill/` files | use the CLI fallbacks below |

The installer handles all of this, including backups (`.archguard.bak`),
JSONC refusal, and uninstall that only removes ArchGuard-owned content
(tracked in `.archguard/install-manifest.json`).

## MCP tools

- `analyze_repository` — inventory, config source, policy, capabilities
- `list_rules` — rules with category, severity, evaluation, enabled state
- `check_repository` — findings, gate, coverage, exit code (compact payload)
- `explain_finding` — one finding with edges, layers, cycle context

Every tool takes `root`. Results carry `schema_version: 1`. A completed check
is `ok: true` even for exit codes 1 and 3; only tool failures return
`ok: false` with a stable `error.code`.

## CLI fallbacks

```powershell
python -m archguard analyze <repo> --format json
python -m archguard rules --format json
python -m archguard check <repo> --format json --fail-on error
python -m archguard explain <repo> --rule RULE --path PATH --format json
```

## What the skill can and cannot claim

Can claim: the gate result, the findings with file/line evidence, per-language
coverage, which rules were skipped or errored, the exit code meaning.

Cannot claim: a clean bill for languages listed under `coverage.not_analyzed`;
a passed ARCH-001 when no topology is configured (it is skipped, not passed);
anything about exit 3 beyond "the tool failed" (quote the errored rule's
detail instead); any finding the tool did not return.

Always quote coverage before using the word clean: analyzed languages,
not-analyzed languages, unresolved edge counts, extraction warnings.

## Security limits

- The server only analyzes roots the operator allows (`ARCHGUARD_ALLOWED_ROOTS`,
  `CLAUDE_PROJECT_DIR`, the working directory, `--allow-root` flags). The
  filesystem root is never allowed.
- Size caps (`ARCHGUARD_MAX_FILES`, `ARCHGUARD_MAX_TOTAL_BYTES`,
  `ARCHGUARD_MAX_FINDINGS`) are set by the operator through the environment,
  never by the agent.
- All tools are read-only. No tool writes to the target repository.
- Never weaken policy, disable a rule, widen an exclude, or invent a
  suppression without explicit user approval. The engine has no suppression
  syntax.

## Troubleshooting

Start with `archguard-mcp --help`. If it prints an install hint, install the
`mcp` extra. If tools are missing after that, restart the client — MCP config
changes need a restart.

`root_not_allowed` means the path is outside the allowlist: start the server
with `--allow-root <path>` or narrow the root. `too_large` means the repo
exceeds the operator caps.

Full reference: `src/archguard_skill/reference/` (workflows, severity and
exit codes, coverage, MCP tools, troubleshooting).
