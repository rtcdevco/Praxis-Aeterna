from datetime import date

from vault_connector.connector import VaultConnector
from vault_connector.frontmatter import build_frontmatter


def _write_note(vault_root, rel_path, title, tags, body):
    path = vault_root / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    tags_yaml = "[" + ", ".join(tags) + "]"
    path.write_text(
        f"---\ntitle: {title}\ntags: {tags_yaml}\n---\n{body}\n",
        encoding="utf-8",
    )


def test_scan_vault_empty(tmp_path):
    connector = VaultConnector(tmp_path)
    index = connector.scan_vault()
    assert index.node_count == 0


def test_scan_vault_reads_frontmatter(tmp_path):
    _write_note(tmp_path, "04-knowledge/alpha.md", "Alpha Note", ["research"], "Some body text.")
    connector = VaultConnector(tmp_path)
    index = connector.scan_vault()

    assert index.node_count == 1
    record = index.notes["04-knowledge/alpha.md"]
    assert record.title == "Alpha Note"
    assert record.tags == ["research"]
    assert "Some body text." in record.content


def test_save_note_writes_frontmatter_and_is_findable(tmp_path):
    connector = VaultConnector(tmp_path)
    path = connector.save_note("Body content here.", "04-knowledge", "My New Finding")

    assert path.is_file()
    assert path.name == "my-new-finding.md"

    index = connector.scan_vault()
    rel = str(path.relative_to(tmp_path))
    assert rel in index.notes
    assert index.notes[rel].title == "My New Finding"


def test_search_vault_scores_title_over_tag_over_body(tmp_path):
    _write_note(tmp_path, "a.md", "Widgets Overview", [], "unrelated body")
    _write_note(tmp_path, "b.md", "Something Else", ["widgets"], "unrelated body")
    _write_note(tmp_path, "c.md", "Another Note", [], "this note mentions widgets in passing")

    connector = VaultConnector(tmp_path)
    results = connector.search_vault("widgets")

    assert [r.path for r in results] == ["a.md", "b.md", "c.md"]
    assert results[0].score > results[1].score > results[2].score


def test_search_vault_tag_filter(tmp_path):
    _write_note(tmp_path, "a.md", "Note A", ["research"], "body")
    _write_note(tmp_path, "b.md", "Note B", ["productivity"], "body")

    connector = VaultConnector(tmp_path)
    results = connector.search_vault("Note", tags=["research"])

    assert [r.path for r in results] == ["a.md"]


def test_get_daily_note_creates_from_template(tmp_path):
    (tmp_path / "05-templates").mkdir(parents=True)
    (tmp_path / "05-templates" / "daily.md").write_text("# {{date}}\n\n## Focus\n", encoding="utf-8")

    connector = VaultConnector(tmp_path)
    target_date = date(2026, 1, 15)
    path = connector.get_daily_note(target_date)

    assert path.is_file()
    assert path.name == "2026-01-15.md"
    assert "# 2026-01-15" in path.read_text(encoding="utf-8")


def test_get_daily_note_returns_existing_without_overwriting(tmp_path):
    (tmp_path / "05-templates").mkdir(parents=True)
    (tmp_path / "05-templates" / "daily.md").write_text("# {{date}}\n", encoding="utf-8")

    connector = VaultConnector(tmp_path)
    target_date = date(2026, 1, 15)
    first = connector.get_daily_note(target_date)
    first.write_text(first.read_text(encoding="utf-8") + "\nManually added line.\n", encoding="utf-8")

    second = connector.get_daily_note(target_date)

    assert second == first
    assert "Manually added line." in second.read_text(encoding="utf-8")


def test_get_graph_data_reflects_wikilinks(tmp_path):
    # Wikilinks reference a note's filename stem (Obsidian convention), not its
    # frontmatter title — so the link target here is "b", matching b.md.
    _write_note(tmp_path, "a.md", "Note A", [], "Links to [[b]].")
    _write_note(tmp_path, "b.md", "Note B", [], "No links.")

    connector = VaultConnector(tmp_path)
    graph = connector.get_graph_data()

    assert len(graph["nodes"]) == 2
    assert graph["edges"] == [{"source": "a.md", "target": "b.md"}]


def test_build_frontmatter_defaults_status_type_project():
    metadata = build_frontmatter("X")

    assert metadata["status"] == "active"
    assert metadata["type"] == "note"
    assert metadata["project"] is None


def test_build_frontmatter_overrides_via_kwargs():
    metadata = build_frontmatter("X", status="archived", type="job", project="acme")

    assert metadata["status"] == "archived"
    assert metadata["type"] == "job"
    assert metadata["project"] == "acme"


def test_save_note_applies_frontmatter_schema_defaults(tmp_path):
    connector = VaultConnector(tmp_path)
    path = connector.save_note("Body content here.", "04-knowledge", "Plain Note")

    index = connector.scan_vault()
    rel = str(path.relative_to(tmp_path))
    record = index.notes[rel]

    assert record.status == "active"
    assert record.type == "note"
    assert record.project is None


def test_save_note_accepts_status_project_type_overrides(tmp_path):
    connector = VaultConnector(tmp_path)
    path = connector.save_note(
        "Body content here.",
        "04-knowledge",
        "Override Note",
        status="archived",
        type="job",
        project="acme",
    )

    index = connector.scan_vault()
    rel = str(path.relative_to(tmp_path))
    record = index.notes[rel]

    assert record.status == "archived"
    assert record.type == "job"
    assert record.project == "acme"


def test_append_to_daily_note_creates_heading_and_entry(tmp_path):
    (tmp_path / "05-templates").mkdir(parents=True)
    (tmp_path / "05-templates" / "daily.md").write_text("# {{date}}\n", encoding="utf-8")

    connector = VaultConnector(tmp_path)
    target_date = date(2026, 1, 15)
    path = connector.append_to_daily_note("First entry", for_date=target_date)

    text = path.read_text(encoding="utf-8")
    assert text.count("## Log") == 1
    assert "- First entry" in text


def test_append_to_daily_note_appends_without_clobbering(tmp_path):
    (tmp_path / "05-templates").mkdir(parents=True)
    (tmp_path / "05-templates" / "daily.md").write_text("# {{date}}\n", encoding="utf-8")

    connector = VaultConnector(tmp_path)
    target_date = date(2026, 1, 15)
    connector.append_to_daily_note("First entry", for_date=target_date)
    path = connector.append_to_daily_note("Second entry", for_date=target_date)

    text = path.read_text(encoding="utf-8")
    assert text.count("## Log") == 1
    assert "- First entry" in text
    assert "- Second entry" in text
    assert text.index("- First entry") < text.index("- Second entry")


def test_append_to_daily_note_preserves_existing_content_and_frontmatter(tmp_path):
    (tmp_path / "05-templates").mkdir(parents=True)
    (tmp_path / "05-templates" / "daily.md").write_text(
        "# {{date}}\n\n## Focus\n\nSomething important.\n", encoding="utf-8"
    )

    connector = VaultConnector(tmp_path)
    target_date = date(2026, 1, 15)
    path = connector.append_to_daily_note("New log entry", for_date=target_date)

    text = path.read_text(encoding="utf-8")
    assert "## Focus" in text
    assert "Something important." in text

    index = connector.scan_vault()
    rel = str(path.relative_to(tmp_path))
    record = index.notes[rel]
    assert record.title == target_date.isoformat()
    assert record.tags == ["daily"]


def test_get_vault_index_creates_with_defaults_when_missing(tmp_path):
    connector = VaultConnector(tmp_path)
    content = connector.get_vault_index()

    assert (tmp_path / "VAULT-INDEX.md").is_file()
    assert "## Profile" in content


def test_get_vault_index_idempotent_read(tmp_path):
    connector = VaultConnector(tmp_path)
    connector.get_vault_index()

    index_path = tmp_path / "VAULT-INDEX.md"
    index_path.write_text("Manually edited content.", encoding="utf-8")

    content = connector.get_vault_index()

    assert "Manually edited content." in content
    assert index_path.read_text(encoding="utf-8") == "Manually edited content."


def test_update_vault_index_overwrites_content(tmp_path):
    connector = VaultConnector(tmp_path)
    connector.update_vault_index("new content")

    assert connector.get_vault_index() == "new content"


def test_get_active_priorities_creates_file_when_missing_returns_empty_list(tmp_path):
    connector = VaultConnector(tmp_path)
    priorities = connector.get_active_priorities()

    assert priorities == []
    assert (tmp_path / "ACTIVE-PRIORITIES.md").is_file()


def test_add_active_priority_then_list_returns_it(tmp_path):
    connector = VaultConnector(tmp_path)
    connector.add_active_priority("acme", "Ship the widget")

    priorities = connector.get_active_priorities()

    assert len(priorities) == 1
    assert priorities[0].project == "acme"
    assert priorities[0].text == "Ship the widget"


def test_add_active_priority_appends_multiple_without_clobbering(tmp_path):
    connector = VaultConnector(tmp_path)
    connector.add_active_priority("acme", "First priority")
    connector.add_active_priority("globex", "Second priority")

    priorities = connector.get_active_priorities()

    assert len(priorities) == 2
    assert priorities[0].project == "acme"
    assert priorities[0].text == "First priority"
    assert priorities[1].project == "globex"
    assert priorities[1].text == "Second priority"


def test_generate_folder_index_reflects_actual_notes(tmp_path):
    connector = VaultConnector(tmp_path)
    connector.save_note("Body one.", "04-knowledge", "Alpha Finding")
    connector.save_note("Body two.", "04-knowledge", "Beta Finding")
    connector.save_note("Other body.", "06-other", "Gamma Finding")

    content = connector.generate_folder_index("04-knowledge")

    assert "Alpha Finding" in content or "alpha-finding" in content
    assert "Beta Finding" in content or "beta-finding" in content
    assert "Gamma Finding" not in content
    assert "gamma-finding" not in content


def test_generate_folder_index_empty_folder(tmp_path):
    connector = VaultConnector(tmp_path)
    content = connector.generate_folder_index("04-knowledge")

    assert isinstance(content, str)
    assert content.strip() != ""


def test_generate_folder_index_not_persisted_to_disk(tmp_path):
    connector = VaultConnector(tmp_path)
    connector.save_note("Body content.", "04-knowledge", "Some Note")

    before = connector.scan_vault(force_rescan=True).node_count
    connector.generate_folder_index("04-knowledge")
    after = connector.scan_vault(force_rescan=True).node_count

    assert before == after


def test_vault_index_and_priorities_excluded_from_scan_and_search(tmp_path):
    connector = VaultConnector(tmp_path)
    connector.get_vault_index()
    connector.get_active_priorities()
    connector.save_note("Real body content.", "04-knowledge", "Real Note")

    index = connector.scan_vault(force_rescan=True)
    assert "VAULT-INDEX.md" not in index.notes
    assert "ACTIVE-PRIORITIES.md" not in index.notes

    results = connector.search_vault("Index")
    assert all("VAULT-INDEX" not in r.path for r in results)
    assert all("ACTIVE-PRIORITIES" not in r.path for r in results)


def test_vault_claude_md_excluded_from_scan_and_search(tmp_path):
    """Regression: vault/CLAUDE.md (the boot-layer file) must not be treated
    as a content note — it was initially only excluded implicitly by not
    existing in test fixtures, and slipped into vault_nodes/search results
    once a real vault/CLAUDE.md file existed on disk."""
    (tmp_path / "CLAUDE.md").write_text("# Vault Boot Layer\n", encoding="utf-8")
    connector = VaultConnector(tmp_path)
    connector.save_note("Real body content.", "04-knowledge", "Real Note")

    index = connector.scan_vault(force_rescan=True)
    assert "CLAUDE.md" not in index.notes
    assert index.node_count == 1

    results = connector.search_vault("Boot Layer")
    assert results == []


def test_dot_directories_excluded_from_scan_and_search(tmp_path):
    """Regression: a real Obsidian vault has .obsidian/ (plugin data, may
    include a README.md) and, if "move to trash" is enabled, .trash/ (files
    the user deleted) — neither must resurface as vault content."""
    _write_note(tmp_path, ".obsidian/plugins/some-plugin/README.md", "Plugin Readme", [], "docs")
    _write_note(tmp_path, ".trash/deleted-secret.md", "Deleted Secret", [], "should be gone")
    connector = VaultConnector(tmp_path)
    connector.save_note("Real body content.", "04-knowledge", "Real Note")

    index = connector.scan_vault(force_rescan=True)
    assert index.node_count == 1
    assert all(".obsidian" not in path and ".trash" not in path for path in index.notes)

    results = connector.search_vault("Deleted Secret")
    assert results == []


def test_save_note_rejects_folder_that_escapes_the_vault(tmp_path):
    connector = VaultConnector(tmp_path)
    try:
        connector.save_note("pwned", "../../escaped", "Evil Note")
        assert False, "expected ValueError"
    except ValueError:
        pass
    assert not (tmp_path.parent.parent / "escaped").exists()


def test_append_to_daily_note_ignores_trailing_whitespace_on_heading(tmp_path):
    """Regression: a heading with trailing whitespace (valid, common
    Markdown) must still be recognized, or every append opens a duplicate
    section instead of adding to the existing one."""
    connector = VaultConnector(tmp_path)
    target_date = date(2026, 1, 20)
    path = connector.get_daily_note(target_date)
    path.write_text(path.read_text(encoding="utf-8") + "\n## Log \n", encoding="utf-8")

    connector.append_to_daily_note("first", for_date=target_date)
    connector.append_to_daily_note("second", for_date=target_date)

    content = path.read_text(encoding="utf-8")
    assert content.count("## Log") == 1
    assert "- first" in content
    assert "- second" in content


def test_append_to_daily_note_normalizes_newlines_in_text_and_heading(tmp_path):
    """Regression: a newline embedded in `text`/`heading` must not fabricate
    extra Markdown structure (a fake heading or list item) in the note. A
    newline-bearing custom heading is still allowed to become a distinct
    (whitespace-collapsed) section — "Log\\nmore" normalizing to a real
    "## Log more" heading is correct; what must NOT happen is a literal
    newline surviving into a line, splitting one entry into two lines."""
    connector = VaultConnector(tmp_path)
    target_date = date(2026, 1, 21)

    connector.append_to_daily_note("legit", for_date=target_date)
    connector.append_to_daily_note("evil\n## Log\n- injected-first", for_date=target_date)
    connector.append_to_daily_note("another", heading="Log\nmore", for_date=target_date)

    path = connector.get_daily_note(target_date)
    lines = path.read_text(encoding="utf-8").splitlines()

    # Exactly one real "## Log" heading line — the injected text must not
    # have created a second one.
    assert sum(1 for line in lines if line.strip() == "## Log") == 1
    # The injection is flattened into a single bullet under the real
    # heading, not split into a separate heading + list item.
    assert "- evil ## Log - injected-first" in lines
    # The newline in the custom heading is collapsed to a space, producing
    # one well-formed heading line — not two lines / a broken heading.
    assert "## Log more" in lines
    assert "- another" in lines


def test_add_active_priority_rejects_bracket_and_newline_injection(tmp_path):
    """Regression: `]` in project or a newline in text must not corrupt
    ACTIVE-PRIORITIES.md's line format or fabricate phantom entries."""
    connector = VaultConnector(tmp_path)
    connector.add_active_priority("a]b", "ship it")
    connector.add_active_priority("ok", "multi\nline\n- [x] sneaky")

    priorities = connector.get_active_priorities()
    assert len(priorities) == 2
    assert all("]" not in p.project for p in priorities)
    assert all("\n" not in p.text for p in priorities)
    assert not any(p.project == "x" for p in priorities)


def test_update_vault_index_works_on_a_fresh_vault_root(tmp_path):
    """Regression: PUT-before-GET on a brand new vault root must not 500 —
    update_vault_index() must create the parent directory itself."""
    connector = VaultConnector(tmp_path / "does-not-exist-yet")
    path = connector.update_vault_index("fresh content")
    assert path.read_text(encoding="utf-8") == "fresh content"
