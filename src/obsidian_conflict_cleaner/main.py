"""Detect Syncthing conflict files in an Obsidian vault whose only divergence
from the base file is a YAML frontmatter timestamp (`updated:` or `created:`)
and delete them via `obsidian delete` (Obsidian trash, recoverable).

Substantive conflicts — any non-timestamp-line divergence, line-count
mismatch, or missing base file — are reported and left in place for human
merge.

Conflict filename pattern (Syncthing default):
    <stem>.sync-conflict-YYYYMMDD-HHMMSS-<NODEID>.<ext>

The frontmatter-timestamp pattern is specific to Obsidian setups where a
linter rewrites `updated:` on each open/save — different hosts produce
different timestamps for otherwise-identical files, and Syncthing flags the
divergence as a conflict.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

CONFLICT_RE = re.compile(r"\.sync-conflict-\d{8}-\d{6}-[A-Z0-9]+(?=\.[^.]+$)")
TIMESTAMP_KEYS = frozenset({"updated", "created"})


@dataclass(frozen=True)
class ScanResult:
    deletable: list[Path]
    keep: list[tuple[Path, Path]]
    orphan: list[Path]


def base_path_for(conflict: Path) -> Path | None:
    """Return base file path for a sync-conflict path, or None if pattern absent."""
    name = conflict.name
    m = CONFLICT_RE.search(name)
    if not m:
        return None
    base_name = name[: m.start()] + name[m.end() :]
    return conflict.with_name(base_name)


def is_timestamp_only_diff(base: Path, conflict: Path) -> bool:
    """True iff every non-equal line pair is a frontmatter timestamp line on
    both sides. Line-count mismatch returns False (real divergence)."""
    base_lines = base.read_text(encoding="utf-8").splitlines()
    conflict_lines = conflict.read_text(encoding="utf-8").splitlines()
    if len(base_lines) != len(conflict_lines):
        return False
    for b, c in zip(base_lines, conflict_lines):
        if b == c:
            continue
        if not (_is_timestamp_line(b) and _is_timestamp_line(c)):
            return False
    return True


def _is_timestamp_line(line: str) -> bool:
    if ":" not in line:
        return False
    key = line.split(":", 1)[0].strip()
    return key in TIMESTAMP_KEYS


def scan(vault_root: Path) -> ScanResult:
    deletable: list[Path] = []
    keep: list[tuple[Path, Path]] = []
    orphan: list[Path] = []
    for conflict in sorted(vault_root.rglob("*.sync-conflict-*.md")):
        if any(part.startswith(".") for part in conflict.relative_to(vault_root).parts):
            continue
        base = base_path_for(conflict)
        if base is None or not base.is_file():
            orphan.append(conflict)
            continue
        if is_timestamp_only_diff(base, conflict):
            deletable.append(conflict)
        else:
            keep.append((base, conflict))
    return ScanResult(deletable=deletable, keep=keep, orphan=orphan)


def delete_via_obsidian(vault_name: str, vault_root: Path, conflict: Path) -> bool:
    rel = conflict.relative_to(vault_root)
    cmd = ["obsidian", f"vault={vault_name}", "delete", f"path={rel}"]
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    )
    if result.returncode != 0:
        print(
            f"  delete FAILED ({rel}): {result.stderr.strip() or result.stdout.strip()}",
            file=sys.stderr,
        )
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vault", type=Path, help="vault root directory")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="delete timestamp-only conflicts (default: dry-run)",
    )
    parser.add_argument(
        "--vault-name",
        required=True,
        help="vault name passed to obsidian CLI (e.g. 'obsidian')",
    )
    args = parser.parse_args(argv)

    vault = args.vault.resolve()
    if not vault.is_dir():
        print(f"not a directory: {vault}", file=sys.stderr)
        return 2

    result = scan(vault)
    total = len(result.deletable) + len(result.keep) + len(result.orphan)
    print(f"# scanned: {total} sync-conflict files")
    print(f"# timestamp-only (deletable): {len(result.deletable)}")
    print(f"# substantive diff (keep):    {len(result.keep)}")
    print(f"# orphaned (no base):         {len(result.orphan)}")
    print()

    for c in result.deletable:
        print(f"DELETABLE\t{c.relative_to(vault)}")
    for base, c in result.keep:
        print(f"KEEP\t{c.relative_to(vault)}\t# substantive diff vs {base.name}")
    for c in result.orphan:
        print(f"ORPHAN\t{c.relative_to(vault)}\t# no base file found")

    if not args.apply:
        if result.deletable:
            print("\n# dry-run; pass --apply to delete the DELETABLE entries")
        return 0

    deleted = 0
    for c in result.deletable:
        if delete_via_obsidian(args.vault_name, vault, c):
            deleted += 1
    print(f"\n# deleted: {deleted}/{len(result.deletable)}")
    return 0 if deleted == len(result.deletable) else 1


if __name__ == "__main__":
    sys.exit(main())
