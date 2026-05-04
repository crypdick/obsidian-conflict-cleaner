"""Unit tests for obsidian_conflict_cleaner.main."""

from pathlib import Path

import pytest

from obsidian_conflict_cleaner import main as csc


# base_path_for

def test_base_path_strips_conflict_suffix(tmp_path):
    conflict = tmp_path / "@Foo.sync-conflict-20260504-135635-I3CHISF.md"
    assert csc.base_path_for(conflict) == tmp_path / "@Foo.md"


def test_base_path_handles_dotted_stem(tmp_path):
    conflict = tmp_path / "note.v2.sync-conflict-20260504-135635-ABCDEFG.md"
    assert csc.base_path_for(conflict) == tmp_path / "note.v2.md"


def test_base_path_returns_none_for_non_conflict(tmp_path):
    assert csc.base_path_for(tmp_path / "@Foo.md") is None


# is_timestamp_only_diff

def _write_pair(base_dir: Path, base_text: str, conflict_text: str):
    base = base_dir / "@X.md"
    conflict = base_dir / "@X.sync-conflict-20260504-135635-AAAAAAA.md"
    base.write_text(base_text, encoding="utf-8")
    conflict.write_text(conflict_text, encoding="utf-8")
    return base, conflict


def test_only_updated_timestamp_differs(tmp_path):
    base, conflict = _write_pair(
        tmp_path,
        "---\nname: X\nupdated: 2026-05-04T14:38\n---\nbody\n",
        "---\nname: X\nupdated: 2026-05-04T13:56\n---\nbody\n",
    )
    assert csc.is_timestamp_only_diff(base, conflict) is True


def test_both_timestamp_keys_differ(tmp_path):
    base, conflict = _write_pair(
        tmp_path,
        "---\nupdated: 2026-05-04T14:38\ncreated: 2026-05-04T10:00\n---\nbody\n",
        "---\nupdated: 2026-05-04T13:56\ncreated: 2026-05-04T09:00\n---\nbody\n",
    )
    assert csc.is_timestamp_only_diff(base, conflict) is True


def test_body_diff_not_timestamp_only(tmp_path):
    base, conflict = _write_pair(
        tmp_path,
        "---\nupdated: 2026-05-04T14:38\n---\noriginal body\n",
        "---\nupdated: 2026-05-04T13:56\n---\nedited body\n",
    )
    assert csc.is_timestamp_only_diff(base, conflict) is False


def test_non_timestamp_frontmatter_diff_not_timestamp_only(tmp_path):
    base, conflict = _write_pair(
        tmp_path,
        "---\ncircle: A\nupdated: 2026-05-04T14:38\n---\nbody\n",
        "---\ncircle: B\nupdated: 2026-05-04T13:56\n---\nbody\n",
    )
    assert csc.is_timestamp_only_diff(base, conflict) is False


def test_line_count_mismatch_not_timestamp_only(tmp_path):
    base, conflict = _write_pair(
        tmp_path,
        "---\nupdated: 2026-05-04T14:38\n---\nbody\nextra\n",
        "---\nupdated: 2026-05-04T13:56\n---\nbody\n",
    )
    assert csc.is_timestamp_only_diff(base, conflict) is False


def test_identical_files_treated_as_timestamp_only(tmp_path):
    base, conflict = _write_pair(
        tmp_path,
        "---\nupdated: 2026-05-04T14:38\n---\nbody\n",
        "---\nupdated: 2026-05-04T14:38\n---\nbody\n",
    )
    assert csc.is_timestamp_only_diff(base, conflict) is True


# scan

def test_scan_classifies_correctly(tmp_path):
    vault = tmp_path / "vault"
    (vault / "wiki" / "People").mkdir(parents=True)

    # Deletable: timestamp-only diff
    (vault / "wiki" / "People" / "@A.md").write_text(
        "---\nupdated: 2026-05-04T14:00\n---\nbody\n"
    )
    (vault / "wiki" / "People" / "@A.sync-conflict-20260504-130000-XXXXXXX.md").write_text(
        "---\nupdated: 2026-05-04T13:00\n---\nbody\n"
    )

    # Keep: substantive diff
    (vault / "wiki" / "People" / "@B.md").write_text(
        "---\nupdated: 2026-05-04T14:00\n---\nbody v1\n"
    )
    (vault / "wiki" / "People" / "@B.sync-conflict-20260504-130000-XXXXXXX.md").write_text(
        "---\nupdated: 2026-05-04T13:00\n---\nbody v2\n"
    )

    # Orphan: base missing
    (vault / "wiki" / "People" / "@C.sync-conflict-20260504-130000-XXXXXXX.md").write_text(
        "---\nupdated: 2026-05-04T13:00\n---\nbody\n"
    )

    # Hidden dirs ignored
    (vault / ".obsidian").mkdir()
    (vault / ".obsidian" / "@D.md").write_text("body\n")
    (vault / ".obsidian" / "@D.sync-conflict-20260504-130000-XXXXXXX.md").write_text("body\n")

    result = csc.scan(vault)
    assert [p.name for p in result.deletable] == ["@A.sync-conflict-20260504-130000-XXXXXXX.md"]
    assert len(result.keep) == 1
    assert result.keep[0][1].name == "@B.sync-conflict-20260504-130000-XXXXXXX.md"
    assert [p.name for p in result.orphan] == ["@C.sync-conflict-20260504-130000-XXXXXXX.md"]


# main argparse

def test_main_requires_vault_name(tmp_path):
    with pytest.raises(SystemExit):
        csc.main([str(tmp_path)])


def test_main_dry_run_returns_zero(tmp_path, capsys):
    rc = csc.main([str(tmp_path), "--vault-name=test"])
    assert rc == 0
    captured = capsys.readouterr()
    assert "scanned: 0" in captured.out
