# Coverage

Coverage answers a different question from the gate: what did the engine
actually inspect? A passing gate over half the repository is a weak result.

## The coverage block

```json
{
  "complete": false,
  "topology_configured": true,
  "files_outside_layers": 2,
  "resolution_rate": 0.68,
  "languages": {
    "python": {
      "files": 36,
      "modules": 36,
      "edges": 120,
      "resolved": 82,
      "unresolved": 38,
      "tier": 1
    }
  },
  "not_analyzed": { "typescript": 14 },
  "extraction_warnings": []
}
```

## `complete`

True only when both conditions hold:

1. Every inventoried source language has a working extractor.
2. There are no extraction warnings.

Python is tier 1 (full AST extraction). TypeScript and JavaScript are tier 2
(conservative regex extraction): relative specifiers resolve, bare and
external specifiers are counted as unresolved. A tier 2 language still counts
as analyzed — `complete` can be true with tier 2 languages present.

Unresolved external imports do not make coverage incomplete. Importing
`requests` or `pathlib` is normal. Those edges are reported, not analyzed as
local dependencies.

`unknown` files (Markdown, TOML, images) are not source files and do not count
as missing coverage.

## `not_analyzed`

A map of language to file count for inventoried source files with no working
extractor. If it is non-empty, the gate result does not cover those files.

Say: "Python passed; 14 TypeScript files were not analyzed." Do not say: "The
repository is clean."

## `resolution_rate`

`resolved / edges`, rounded to three decimals. `null` when there are no edges.

A low rate is not automatically a bug. It means many imports point outside the
repository or could not be matched to local modules. The layering rule only
judges edges that resolved to a local module. TypeScript reports more
unresolved edges than Python by design: every bare specifier (`react`,
`node:path`) is an external import, not a missed dependency.

Report the number when it is low enough to matter. A rate of 0.98 and a rate of
0.4 support different levels of confidence.

## `files_outside_layers`

Source files that no configured layer claims. Zero when no topology is
configured; check `topology_configured` before reading this number.

A positive count does not fail the gate by itself. It means part of the
repository is outside the architecture model, so layering findings may be
incomplete.

## `extraction_warnings`

Each entry has `path` and `reason`, for example a syntax error or a file over
the size limit. A warning makes `complete` false.

Do not treat a file with a warning as analyzed. The engine did not build a
module for it.

## Reporting rule

Quote these fields before any claim about the architecture:

- analyzed languages
- not-analyzed languages
- unresolved edge count or resolution rate
- extraction warning count

If all four are clean, "clean" is defensible. Otherwise qualify it.
