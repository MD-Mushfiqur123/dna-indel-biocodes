#!/usr/bin/env python3
"""Replace the local deposit-DOI placeholder in three prose files.

The DOI is checked for syntax only. This script does not resolve the DOI, mint a
DOI, or contact a repository. By default it changes only CITATION.cff, README.md,
and paper/main.tex below the project root.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ("CITATION.cff", "README.md", "paper/main.tex")
MARKER = "PENDING_DEPOSIT_DOI"
DOI_PATTERN = re.compile(r"10\.\d{4,9}/[^\s]+", re.IGNORECASE)
CFF_DOI_LINE = re.compile(r"(?m)^(doi:\s*)([^\s]+)(\s*)$")


def validate_doi(doi: str) -> bool:
    """Return whether *doi* is a bare DOI with valid syntactic shape."""
    if not doi or doi != doi.strip() or any(char.isspace() for char in doi):
        return False
    if doi.lower().startswith(("https://", "http://", "doi:")):
        return False
    return DOI_PATTERN.fullmatch(doi) is not None


def changed_lines(before: str, after: str) -> int:
    """Count changed lines for the line-preserving substitutions used here."""
    old_lines = before.splitlines(keepends=True)
    new_lines = after.splitlines(keepends=True)
    if len(old_lines) == len(new_lines):
        return sum(old != new for old, new in zip(old_lines, new_lines))
    # This fallback is not normally needed, but keeps the count meaningful if a
    # future edit changes the number of lines.
    import difflib

    return sum(
        max(old_end - old_start, new_end - new_start)
        for tag, old_start, old_end, new_start, new_end in difflib.SequenceMatcher(
            None, old_lines, new_lines
        ).get_opcodes()
        if tag != "equal"
    )


def replacement_text(name: str, text: str, doi: str) -> tuple[str, int]:
    """Replace the marker, and update only the top-level CFF DOI field."""
    cff_replacements = 0
    updated = text
    if name == "CITATION.cff":
        def replace_cff(match: re.Match[str]) -> str:
            nonlocal cff_replacements
            value = match.group(2)
            if value == MARKER or value == doi:
                return match.group(0)
            cff_replacements += 1
            return f"{match.group(1)}{doi}{match.group(3)}"

        updated = CFF_DOI_LINE.sub(replace_cff, updated)
    updated = updated.replace(MARKER, doi)
    return updated, text.count(MARKER) + cff_replacements


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("doi", nargs="?", help="bare DOI to insert after a real deposit")
    parser.add_argument("--doi", dest="doi_option", help="bare DOI; alternative to the positional argument")
    parser.add_argument("--dry-run", action="store_true", help="report changes without writing files")
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.doi and args.doi_option and args.doi != args.doi_option:
        parser.error("give the DOI either positionally or with --doi, not both")
    doi = args.doi_option or args.doi
    if not doi:
        parser.error("a DOI is required")
    if not validate_doi(doi):
        print(f"ERROR=INVALID_DOI:{doi}", file=sys.stderr)
        print("DOI must be bare syntax from a real deposit; no network resolution is performed.", file=sys.stderr)
        return 2

    root = args.root.resolve()
    planned: list[tuple[Path, bytes, int, int]] = []
    total_lines = 0
    total_replacements = 0
    for name in TARGETS:
        path = root / name
        try:
            before = path.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            print(f"ERROR=READ:{name}:{exc}", file=sys.stderr)
            return 1
        after, replacements = replacement_text(name, before, doi)
        lines = changed_lines(before, after)
        total_lines += lines
        total_replacements += replacements
        print(f"{name}: changed_lines={lines} replacements={replacements}")
        if after != before:
            planned.append((path, after.encode("utf-8"), lines, replacements))

    print(f"DOI_VALID=YES")
    print(f"DRY_RUN={'YES' if args.dry_run else 'NO'}")
    print(f"TOTAL_CHANGED_LINES={total_lines}")
    print(f"TOTAL_REPLACEMENTS={total_replacements}")
    if args.dry_run:
        print("FILES_MODIFIED=0")
        print("DRY_RUN_COMPLETE=no files written")
        return 0

    for path, content, _, _ in planned:
        path.write_bytes(content)
    print(f"FILES_MODIFIED={len(planned)}")
    print("DOI_INSERTION_COMPLETE=local files only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
