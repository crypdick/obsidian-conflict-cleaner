# obsidian-conflict-cleaner

Detect Syncthing sync-conflict files in an Obsidian vault whose only divergence from the base file is a YAML frontmatter timestamp (`updated:` or `created:`) and delete them via the Obsidian CLI (sends to vault trash, recoverable).

## Why

Obsidian-linter (or similar plugins) rewrites the `updated:` frontmatter on every open/save. When the vault is synced across multiple hosts via Syncthing, each host's lint pass produces a slightly different timestamp. Syncthing flags the divergence as a conflict and writes a `*.sync-conflict-YYYYMMDD-HHMMSS-NODEID.md` file, even though the body content is byte-identical. These accumulate fast.

A generic Syncthing-conflict cleaner can't tell timestamp churn from real divergence; this tool exploits the Obsidian-specific knowledge that frontmatter timestamps alone are safe to discard.

## Install

```bash
git clone <this repo>
cd obsidian-conflict-cleaner
pip install -e .
# or: uv pip install -e .
```

## Usage

```bash
# dry-run (default) — list deletable, keep, and orphan conflicts
obsidian-conflict-cleaner /path/to/vault --vault-name=obsidian

# actually delete the timestamp-only conflicts
obsidian-conflict-cleaner /path/to/vault --vault-name=obsidian --apply
```

`--vault-name` is required and must match the vault name registered with the Obsidian CLI (`obsidian list-vaults`). The CLI sends deletions to Obsidian's trash, so they are recoverable.

## Output

```
# scanned: 65 sync-conflict files
# timestamp-only (deletable): 55
# substantive diff (keep):    10
# orphaned (no base):         0

DELETABLE   wiki/People/@Foo.sync-conflict-20260504-135635-I3CHISF.md
...
KEEP        Inbox/notes.sync-conflict-20260503-225417-FQIZEEO.md  # substantive diff vs notes.md
...
```

- **DELETABLE**: only `updated:` or `created:` lines differ — safe to delete.
- **KEEP**: real content divergence — needs human merge.
- **ORPHAN**: conflict file with no matching base file — needs investigation.

## Development

```bash
pip install -e ".[dev]"
pytest
```

## Limitations

- Hard-coded timestamp keys: `updated`, `created`. Configurable via constant in `main.py` if needed.
- Assumes Markdown files only (`*.sync-conflict-*.md`). Other Syncthing conflicts (binaries, attachments) are out of scope.
- Hidden directories (`.obsidian`, `.trash`, etc.) are skipped.
