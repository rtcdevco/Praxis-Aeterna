# Build Plan — AI Memory Vault Alignment (Step 03)

Reference: [nvxcii/ai-memory-vault](https://github.com/nvxcii/ai-memory-vault/blob/main/ai-memory-vault.md),
a spec for using an Obsidian-compatible vault as an AI agent's persistent
external memory. Comparing it against the existing `vault_connector/` +
`face/routes/vault.py` (plain Markdown + wikilinks, `save_note()`/
`scan_vault()`/`search_vault()`, one `POST /api/vault/note` and one
`GET /api/vault/search` endpoint) surfaced seven spec components not yet
covered. No Linear tickets this pass — same paper-trail-instead-of-tickets
posture as the Observability and Voice/Handoff passes.

This slice of the pass is docs/structure/config only: `vault/CLAUDE.md`,
`.gitignore`, `vault/07-jobs/.gitkeep`, `README.md`, and this file. The actual
frontmatter schema, daily-append endpoint, `VAULT-INDEX.md`/
`ACTIVE-PRIORITIES.md` generation, and folder-index endpoint are separate
agents' work on separate branches, per the fan-out split below.

## The gap, and what closed it

| Spec component | What existed before this pass | What this pass adds |
|---|---|---|
| Frontmatter schema (`status`, `project`, `type`) | `title`, `created`, `tags` only (`build_frontmatter()`) | Schema extended, additive/defaulted — existing notes and old callers unaffected (code-side, other branch) |
| Boot-layer file for the agent | Didn't exist | `vault/CLAUDE.md` — startup sequence, core rules, folder map |
| `VAULT-INDEX.md` (profile/projects/contacts) | Didn't exist | Documented as a vault-root file, gitignored (other branch generates/maintains it) |
| `ACTIVE-PRIORITIES.md` (open items by project) | Didn't exist | Documented as a vault-root file, gitignored (other branch generates/maintains it) |
| Append-only daily notes | `get_daily_note()` is create-if-missing only, no append | `POST /api/vault/daily/append` (other branch) |
| `07-jobs/` (recurring-task master notes) | Didn't exist as a numbered folder | `vault/07-jobs/.gitkeep` added, mirroring the other six folders; gitignored the same way |
| Folder indexes (maps of content) | Didn't exist | `GET /api/vault/folder-index/{folder}`, on-demand (other branch) |

## Adaptations from the literal spec

Same posture as the three earlier passes this session (Voice/Handoff,
Observability, Voice Pipeline/Sessions/Skills): ground the spec in what's
actually real and verifiable here, and say so explicitly where it diverges.

- **Frontmatter is additive, not hard-required.** The spec implies every note
  carries the full schema; this codebase has existing notes (and existing
  test fixtures) with only `title`/`created`/`tags`. Making the new fields
  required would break `scan_vault()` on every pre-existing file. Instead the
  new fields default when absent, and the rule that *new* notes should carry
  them lives in `vault/CLAUDE.md` as agent guidance, not as a parser
  constraint.
- **`VAULT-INDEX.md`/`ACTIVE-PRIORITIES.md` are vault-root meta files, not
  notes.** They're gitignored for the same reason every other vault content
  file is (personal data, not tracked) and excluded from `scan_vault()`'s note
  index the same way `05-templates/` already is — they describe the vault,
  they aren't content in it, so counting them as notes or surfacing them in
  search/graph would misrepresent both.
- **Jobs needed zero new connector code.** `07-jobs/` is a plain numbered
  vault folder like the other six; `save_note(content, folder="07-jobs",
  title=...)` already works against it with no schema or code change,
  matching the pattern of "add a folder, not a feature" the other six
  folders already establish.
- **Folder indexes are on-demand, not persisted.** Generating and writing an
  index file per folder would mean the connector starts producing content
  instead of only reading/writing what's asked for, and would need its own
  staleness/invalidation logic layered on top of the mtime-based staleness
  `scan_vault()` already has. Computing it at request time from the existing
  index keeps `scan_vault()` a pure read path with one cache-invalidation
  mechanism, not two.
- **By-file, not by-feature, slicing for this `/fable5-deploy` fan-out.** The
  four workstreams (frontmatter schema, daily append, index files, docs/
  structure) touch almost entirely disjoint files (`frontmatter.py` +
  `connector.py` for schema; `connector.py` + `routes/vault.py` for append;
  `routes/vault.py` for folder-index; this docs/config slice). Slicing by
  file rather than by feature let four agents run on four branches with zero
  merge contention, at the cost of no single agent owning "frontmatter" or
  "daily notes" end-to-end — an acceptable trade given how small and
  mechanical each file-level change is.

## Explicit non-goal

**Obsidian-native rename/move is not implemented as an API.** The spec's own
rule is that renames should happen in the Obsidian app itself, since nothing
external to Obsidian rewrites the `[[wikilinks]]` that reference the old
filename — that's a user-behavior rule the spec itself states, not a gap in
this connector's coverage. It's recorded as a rule in `vault/CLAUDE.md`
("Renames and moves must happen in the Obsidian app itself... a rename done
any other way will silently break links pointing at it"), not built as an
endpoint. Nothing in `vault_connector/` renames or moves files, before or
after this pass.

## File structure (additions/changes only)

```
vault/
├── CLAUDE.md              # new: boot-layer file for an agent using the vault as memory
└── 07-jobs/
    └── .gitkeep           # new: mirrors 00-inbox/, 01-daily/, etc.

.gitignore                 # edited: + vault/07-jobs/*, vault/VAULT-INDEX.md,
                            #   vault/ACTIVE-PRIORITIES.md (existing vault
                            #   content-gitignore block, otherwise untouched)

README.md                  # edited: + "AI Memory Vault extension" section
                            #   after Observability

docs/fable5/
└── build-plan-ai-memory-vault.md   # new: this file
```

## Verification

This slice owns no code or test files (`vault_connector/*.py`,
`face/routes/*.py`, and tests are separate agents' branches), so there's
nothing to run through `pytest`. Checked instead:

- `.gitignore`'s vault block reads correctly: the five pre-existing
  content-ignore lines are unchanged, and the three new lines
  (`vault/07-jobs/*`, `vault/VAULT-INDEX.md`, `vault/ACTIVE-PRIORITIES.md`)
  sit above the existing `!vault/**/.gitkeep` / `!vault/05-templates/`
  negations, so `.gitkeep` and the templates folder stay tracked.
- `vault/07-jobs/.gitkeep` exists on disk.

## Not covered here

- The actual frontmatter schema change, daily-append endpoint, and
  folder-index endpoint — separate agents' branches, per the gap table above.
- Generating real content for `VAULT-INDEX.md`/`ACTIVE-PRIORITIES.md` — this
  pass only documents their existence and gitignore status; populating them
  is runtime behavior for whichever branch owns the connector/route changes.
