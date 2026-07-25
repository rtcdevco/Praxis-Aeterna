"""VaultConnector — the Memory pillar's API between the app and the vault.

The vault is plain Markdown + [[wikilinks]] on disk (Obsidian-compatible), so
there's no database: `scan_vault()` is the index, rebuilt from the filesystem
whenever it goes stale.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from . import wikilinks
from .frontmatter import build_frontmatter, read_note, write_note
from .templates import render_template

TITLE_MATCH_SCORE = 10
TAG_MATCH_SCORE = 5
BODY_MATCH_SCORE = 1
BODY_MATCH_CAP = 5

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slugify(title: str) -> str:
    return _SLUG_RE.sub("-", title.lower()).strip("-") or "untitled"


VAULT_INDEX_FILENAME = "VAULT-INDEX.md"
ACTIVE_PRIORITIES_FILENAME = "ACTIVE-PRIORITIES.md"
# Root-level files excluded from the note index by name, not by folder rule —
# pre-existing tests (and real usage) treat an arbitrary root-level .md file
# as a valid content note, so "any root-level file" can't be excluded
# wholesale. This denylist has to be kept in sync by hand whenever a new
# vault-root meta file is added (see the vault/CLAUDE.md incident this
# fixed) — a real, acknowledged limitation, not an oversight.
_VAULT_META_FILENAMES = frozenset({VAULT_INDEX_FILENAME, ACTIVE_PRIORITIES_FILENAME, "CLAUDE.md"})

_VAULT_INDEX_DEFAULT = """# Vault Index

## Profile
-

## Active Projects
-

## Contacts
-

## Preferences
-

## Rules
- Frontmatter (title/created/tags/status/type/project) is required on every new note going forward.
- Wikilinks resolve by filename stem, not frontmatter title.
- Renames/moves must happen via the Obsidian app itself, not this API.
- Daily notes are append-only; use append_to_daily_note() rather than editing
  01-daily/ files directly.
"""

_ACTIVE_PRIORITIES_DEFAULT = "# Active Priorities\n"

_PRIORITY_LINE_RE = re.compile(r"^- \[(?P<project>[^\]]*)\]\s*(?P<text>.*)$")


@dataclass
class Priority:
    project: str
    text: str


@dataclass
class NoteRecord:
    path: str  # vault-relative, e.g. "04-knowledge/some-note.md"
    title: str
    tags: list[str]
    content: str  # body only, frontmatter stripped
    mtime: float
    status: str = "active"
    type: str = "note"
    project: str | None = None


@dataclass
class VaultIndex:
    notes: dict[str, NoteRecord] = field(default_factory=dict)

    @property
    def node_count(self) -> int:
        return len(self.notes)


@dataclass
class SearchResult:
    path: str
    title: str
    score: int


class VaultConnector:
    def __init__(self, vault_root: Path):
        self.vault_root = vault_root
        self._index: VaultIndex | None = None
        self._mtimes: dict[str, float] = {}
        # Guards read-modify-write against vault-root meta files
        # (VAULT-INDEX.md, ACTIVE-PRIORITIES.md, daily notes) — FastAPI runs
        # sync routes in a threadpool, so these are genuinely concurrent.
        self._write_lock = threading.Lock()

    def scan_vault(self, force_rescan: bool = False) -> VaultIndex:
        if self._index is not None and not force_rescan and not self._is_stale():
            return self._index

        notes: dict[str, NoteRecord] = {}
        mtimes: dict[str, float] = {}
        for md_path in sorted(self._iter_note_paths()):
            rel = str(md_path.relative_to(self.vault_root))
            post = read_note(md_path)
            mtime = md_path.stat().st_mtime
            notes[rel] = NoteRecord(
                path=rel,
                title=post.metadata.get("title") or md_path.stem,
                tags=list(post.metadata.get("tags") or []),
                content=post.content,
                mtime=mtime,
                status=post.metadata.get("status") or "active",
                type=post.metadata.get("type") or "note",
                project=post.metadata.get("project"),
            )
            mtimes[rel] = mtime

        self._index = VaultIndex(notes=notes)
        self._mtimes = mtimes
        return self._index

    def _iter_note_paths(self):
        # 05-templates holds templates, not notes — they're scaffolding for
        # get_daily_note()/save_note(), not vault content, so they're excluded
        # from the note count / graph rather than permanently inflating both.
        #
        # Dot-prefixed directories (.obsidian/, .trash/, .git/) are excluded
        # as a rule: a real Obsidian vault has both, and neither is ever vault
        # content — .trash/ in particular holds notes the user *deleted*,
        # which must not resurface in search/vault_nodes.
        for path in self.vault_root.glob("**/*.md"):
            rel_parts = path.relative_to(self.vault_root).parts
            if any(part.startswith(".") for part in rel_parts):
                continue
            if "05-templates" in rel_parts:
                continue
            if len(rel_parts) == 1 and rel_parts[0] in _VAULT_META_FILENAMES:
                continue
            yield path

    def _is_stale(self) -> bool:
        current = {
            str(p.relative_to(self.vault_root)): p.stat().st_mtime for p in self._iter_note_paths()
        }
        return current != self._mtimes

    def save_note(
        self,
        content: str,
        folder: str,
        title: str,
        *,
        tags: list[str] | None = None,
        status: str = "active",
        type: str = "note",
        project: str | None = None,
        frontmatter_extra: dict | None = None,
    ) -> Path:
        metadata = build_frontmatter(
            title=title,
            tags=tags,
            status=status,
            type=type,
            project=project,
            extra=frontmatter_extra,
        )
        target = (self.vault_root / folder / f"{_slugify(title)}.md").resolve()
        vault_root_resolved = self.vault_root.resolve()
        if vault_root_resolved not in target.parents:
            raise ValueError(f"folder must stay inside the vault: {folder!r}")
        write_note(target, content, metadata)
        self.scan_vault(force_rescan=True)
        return target

    def search_vault(self, query: str, tags: list[str] | None = None) -> list[SearchResult]:
        index = self.scan_vault()
        query_lower = query.lower()
        tag_filter = {t.lower() for t in tags} if tags else None

        results = []
        for record in index.notes.values():
            if tag_filter and not tag_filter & {t.lower() for t in record.tags}:
                continue

            score = 0
            if query_lower and query_lower in record.title.lower():
                score += TITLE_MATCH_SCORE
            if query_lower and any(query_lower in t.lower() for t in record.tags):
                score += TAG_MATCH_SCORE
            if query_lower:
                body_hits = record.content.lower().count(query_lower)
                score += min(body_hits, BODY_MATCH_CAP) * BODY_MATCH_SCORE

            if score > 0:
                results.append(SearchResult(path=record.path, title=record.title, score=score))

        results.sort(key=lambda r: (-r.score, r.path))
        return results

    def get_graph_data(self) -> dict:
        index = self.scan_vault()
        notes = {path: record.content for path, record in index.notes.items()}
        return wikilinks.build_graph(notes)

    def get_daily_note(self, for_date: date | None = None) -> Path:
        for_date = for_date or date.today()
        target = self.vault_root / "01-daily" / f"{for_date.isoformat()}.md"
        if target.is_file():
            return target

        template_path = self.vault_root / "05-templates" / "daily.md"
        template_text = (
            template_path.read_text(encoding="utf-8") if template_path.is_file() else "# {{date}}\n"
        )
        body = render_template(template_text, date=for_date.isoformat())

        metadata = build_frontmatter(title=for_date.isoformat(), tags=["daily"], type="daily")
        write_note(target, body, metadata)
        self.scan_vault(force_rescan=True)
        return target

    def append_to_daily_note(
        self,
        text: str,
        heading: str = "Log",
        for_date: date | None = None,
    ) -> Path:
        # Collapsed to a single line: both become one Markdown list item, and
        # an embedded newline would otherwise either fail to match an
        # existing "## heading" line (creating a duplicate section on every
        # call) or inject a fake heading/list item into the note.
        heading = " ".join(heading.split())
        text = " ".join(text.split())
        heading_line = f"## {heading}"
        entry = f"- {text}"

        with self._write_lock:
            target = self.get_daily_note(for_date=for_date)
            post = read_note(target)
            lines = post.content.splitlines()

            # Compare stripped: a heading with trailing whitespace (a common,
            # valid Markdown line) must still match, or every call opens a
            # second copy of the same section at end of file.
            match_idx = next(
                (i for i, line in enumerate(lines) if line.strip() == heading_line), None
            )

            if match_idx is None:
                if lines and lines[-1].strip() != "":
                    lines.append("")
                lines.append(heading_line)
                lines.append(entry)
            else:
                insert_at = match_idx + 1
                while insert_at < len(lines) and not lines[insert_at].startswith("## "):
                    insert_at += 1
                while insert_at > match_idx + 1 and lines[insert_at - 1].strip() == "":
                    insert_at -= 1
                lines.insert(insert_at, entry)

            new_content = "\n".join(lines) + "\n"
            write_note(target, new_content, post.metadata)
            self.scan_vault(force_rescan=True)
            return target

    def get_vault_index(self) -> str:
        target = self.vault_root / VAULT_INDEX_FILENAME
        with self._write_lock:
            target.parent.mkdir(parents=True, exist_ok=True)
            # Exclusive create, not is_file()-then-write: the latter is a
            # check-then-act race under FastAPI's threadpooled sync routes —
            # a concurrent GET could otherwise clobber a just-written PUT
            # back to the default template.
            try:
                with target.open("x", encoding="utf-8") as f:
                    f.write(_VAULT_INDEX_DEFAULT)
            except FileExistsError:
                pass
            return target.read_text(encoding="utf-8")

    def update_vault_index(self, content: str) -> Path:
        target = self.vault_root / VAULT_INDEX_FILENAME
        with self._write_lock:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        return target

    def get_active_priorities(self) -> list["Priority"]:
        target = self.vault_root / ACTIVE_PRIORITIES_FILENAME
        with self._write_lock:
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                with target.open("x", encoding="utf-8") as f:
                    f.write(_ACTIVE_PRIORITIES_DEFAULT)
            except FileExistsError:
                pass
            lines = target.read_text(encoding="utf-8").splitlines()

        priorities = []
        for line in lines:
            match = _PRIORITY_LINE_RE.match(line)
            if match:
                priorities.append(
                    Priority(project=match.group("project"), text=match.group("text"))
                )
        return priorities

    def add_active_priority(self, project: str, text: str) -> Path:
        # Collapsed to single lines and "]" stripped from project: both feed
        # directly into a "- [project] text" line parsed back by
        # _PRIORITY_LINE_RE, so an embedded newline or bracket would corrupt
        # the file's line structure or fabricate extra phantom entries.
        project = " ".join(project.split()).replace("]", "")
        text = " ".join(text.split())
        target = self.vault_root / ACTIVE_PRIORITIES_FILENAME
        with self._write_lock:
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.is_file():
                target.write_text(_ACTIVE_PRIORITIES_DEFAULT, encoding="utf-8")
            with target.open("a", encoding="utf-8") as f:
                f.write(f"- [{project}] {text}\n")
        return target

    def generate_folder_index(self, folder: str) -> str:
        index = self.scan_vault()
        prefix = f"{folder.rstrip('/')}/"
        records = sorted(
            (r for path, r in index.notes.items() if path.startswith(prefix)),
            key=lambda r: r.title.lower(),
        )
        lines = [f"# {folder} Index", ""]
        if not records:
            lines.append("_No notes yet._")
        for record in records:
            tag_str = f" ({', '.join(record.tags)})" if record.tags else ""
            lines.append(f"- [[{Path(record.path).stem}]] — {record.title}{tag_str}")
        return "\n".join(lines) + "\n"
