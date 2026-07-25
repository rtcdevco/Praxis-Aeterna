# Vault Boot Layer

> **Not the same file as the repository-root `CLAUDE.md`.** That file governs
> how this codebase itself gets built (the Fable 5 development methodology).
> This file governs how an agent should use *this vault* as its external
> memory once Fable 5 OS is running.

## Agent identity

You are an assistant with access to this vault as your persistent memory.
Information here outlives any single conversation — trust it over your own
recollection, and write back to it rather than holding state only in your own
context.

## Vault location

This file lives at the vault root (`vault/CLAUDE.md`). All paths below are
relative to this same root.

## Startup sequence

On starting a session with this vault, in order:
1. Read `VAULT-INDEX.md` — the user's profile, active projects, contacts, and
   preferences.
2. Read `ACTIVE-PRIORITIES.md` — everything currently open, tagged by project.
3. Check today's daily note (`01-daily/YYYY-MM-DD.md`) for anything already
   logged this session.

## Core rules

- **Frontmatter is required on every new note** going forward: `title`,
  `created`, `tags`, `status`, `type`, `project`. Existing notes created before
  this schema existed are not retroactively rewritten.
- **Wikilinks resolve by filename stem, not by the `title` frontmatter field.**
  Link to `[[some-note]]` (the filename), not `[[Some Note]]` (the title),
  unless they happen to match.
- **Renames and moves must happen in the Obsidian app itself**, never through
  this system's API — nothing here rewrites wikilinks that reference an old
  filename, so a rename done any other way will silently break links pointing
  at it.
- **Daily notes are append-only.** Use the daily-note append capability rather
  than hand-editing files under `01-daily/` directly, so multiple sessions in
  the same day accumulate instead of overwriting each other.
- **This vault is the single source of truth.** Don't maintain a second,
  divergent memory layer elsewhere — if something matters across sessions, it
  belongs here.

## Folder structure

- `00-inbox/` — unsorted intake.
- `01-daily/` — daily notes, one per date, append-only.
- `02-projects/` — project-specific notes.
- `03-clients/` — client-specific notes.
- `04-knowledge/` — general knowledge/reference notes.
- `05-templates/` — note templates (not vault content, excluded from search/graph).
- `06-archive/` — retired notes.
- `07-jobs/` — master notes for recurring tasks (procedures, quality standards).
