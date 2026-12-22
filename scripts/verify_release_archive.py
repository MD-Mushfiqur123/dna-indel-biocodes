#!/usr/bin/env python3
"""Read-only verification of a local release tarball and its hash manifest.

Defaults preserve the historical release paths.  The final-dance archive can be
verified with --archive/--manifest/--tarball-hash; no files are extracted.
"""
from __future__ import annotations

import argparse
import hashlib
import tarfile
from collections import Counter
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ARCHIVE = ROOT / "dna-indel-biocodes-verified.tar.gz"
DEFAULT_MANIFEST = "results/release_files.sha256"
DEFAULT_TARBALL_HASH = ROOT / "results/release_tarball.sha256"
BASE_EXCLUDED = {
    "results/release_files.sha256", "results/release_tarball.sha256", "results/package.log",
    "results/final_dance_release_tarball.sha256", "results/final_dance_package.log",
    "results/final_dance_archive_verification.log", "results/final_dance_driver.lock",
    "results/final_dance_finalization_status.json",
}
EXCLUDED_PARTS = {"backups", "checkpoints", "bin", "__pycache__"}
EXCLUDED_PREFIXES = (
    "results/final_dance_jobs/", "results/final_dance_candidates/",
    "results/dual_attempts/", "results/dual_pipeline/", "results/figures_regenerated/",
)


def excluded_name(name: str, excluded_names: set[str]) -> bool:
    path = PurePosixPath(name)
    return (name in excluded_names or name.startswith(EXCLUDED_PREFIXES)
            or any(part in EXCLUDED_PARTS for part in path.parts)
            or ".tmp" in path.name or path.suffix == ".pyc")


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def member_hash(archive: tarfile.TarFile, member: tarfile.TarInfo) -> str:
    handle = archive.extractfile(member)
    if handle is None:
        raise RuntimeError(f"cannot read archive member {member.name}")
    digest = hashlib.sha256()
    with handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def relative_name(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument("--manifest", default=DEFAULT_MANIFEST)
    parser.add_argument("--tarball-hash", type=Path, default=DEFAULT_TARBALL_HASH)
    parser.add_argument("--archive-only", action="store_true",
                        help="do not compare manifest entries with the live workspace")
    args = parser.parse_args(argv)
    archive_path = args.archive if args.archive.is_absolute() else ROOT / args.archive
    tarball_hash_path = args.tarball_hash if args.tarball_hash.is_absolute() else ROOT / args.tarball_hash
    manifest_name = Path(args.manifest).as_posix().removeprefix("./")
    excluded_names = set(BASE_EXCLUDED) | {relative_name(tarball_hash_path)}
    failures: list[str] = []
    archive_hash = file_hash(archive_path)
    size = archive_path.stat().st_size
    print(f"ARCHIVE_PATH={relative_name(archive_path)}")
    print(f"ARCHIVE_SIZE_BYTES={size}")
    print(f"ARCHIVE_SHA256={archive_hash}")

    with tarfile.open(archive_path, "r:gz") as archive:
        members = archive.getmembers()
        names = [member.name.removeprefix("./") for member in members]
        counts = Counter(names)
        duplicates = sorted(name for name, count in counts.items() if count > 1)
        files = {member.name.removeprefix("./"): member for member in members if member.isfile()}
        directories = [member for member in members if member.isdir()]
        other_members = [member for member in members if not member.isfile() and not member.isdir()]
        excluded = sorted(name for name in names if excluded_name(name, excluded_names))
        manifest_members = [name for name in files if name == manifest_name]
        print(f"TAR_TOTAL_ENTRIES={len(members)}")
        print(f"TAR_FILE_ENTRIES={len(files)}")
        print(f"TAR_DIRECTORY_ENTRIES={len(directories)}")
        print(f"TAR_OTHER_ENTRIES={len(other_members)}")
        for member in other_members:
            print(f"OTHER_ENTRY={member.name} type={member.type!r}")
        if other_members:
            failures.append("archive contains non-regular, non-directory entries")
        print(f"DUPLICATE_ENTRIES={len(duplicates)}")
        for name in duplicates:
            print(f"DUPLICATE={name}")
        print(f"EXCLUSION_MATCHES={len(excluded)}")
        for name in excluded:
            print(f"EXCLUDED={name}")
        print(f"RELEASE_MANIFEST_COUNT={len(manifest_members)}")
        if duplicates:
            failures.append("duplicate archive entries")
        if excluded:
            failures.append("excluded archive entries")
        if len(manifest_members) != 1:
            failures.append(f"expected one {manifest_name}, found {len(manifest_members)}")

        manifest_rows: list[tuple[str, str]] = []
        if len(manifest_members) == 1:
            handle = archive.extractfile(files[manifest_name])
            assert handle is not None
            with handle:
                text = handle.read().decode("utf-8")
            for line in text.splitlines():
                if not line.strip():
                    continue
                expected, name = line.split(None, 1)
                manifest_rows.append((name.strip().lstrip("*"), expected))
        print(f"RELEASE_MANIFEST_ENTRIES={len(manifest_rows)}")
        manifest_name_counts = Counter(name for name, _ in manifest_rows)
        duplicate_manifest = sorted(name for name, count in manifest_name_counts.items() if count > 1)
        print(f"DUPLICATE_MANIFEST_ENTRIES={len(duplicate_manifest)}")
        for name in duplicate_manifest:
            print(f"DUPLICATE_MANIFEST={name}")
        if duplicate_manifest:
            failures.append("duplicate release-manifest entries")

        expected_files = {name for name, _ in manifest_rows} | {manifest_name}
        print(f"EXPECTED_FILE_ENTRIES={len(expected_files)}")
        missing = sorted(expected_files - set(files))
        unexpected = sorted(set(files) - expected_files)
        print(f"MISSING_FILE_ENTRIES={len(missing)}")
        print(f"UNEXPECTED_FILE_ENTRIES={len(unexpected)}")
        for name in missing:
            print(f"MISSING={name}")
        for name in unexpected:
            print(f"UNEXPECTED={name}")
        if missing or unexpected:
            failures.append("archive file set differs from manifest plus release manifest")

        archive_matches = 0
        workspace_matches = 0
        for name, expected in manifest_rows:
            if name in files and member_hash(archive, files[name]) == expected:
                archive_matches += 1
            else:
                failures.append(f"archive hash mismatch: {name}")
            if not args.archive_only:
                workspace_path = ROOT / name
                if workspace_path.is_file() and file_hash(workspace_path) == expected:
                    workspace_matches += 1
                else:
                    failures.append(f"workspace hash mismatch: {name}")
        print(f"ARCHIVE_INTERNAL_HASH_MATCH={archive_matches}/{len(manifest_rows)}")
        if not args.archive_only:
            print(f"WORKSPACE_HASH_MATCH={workspace_matches}/{len(manifest_rows)}")

    recorded = tarball_hash_path.read_text().split(None, 1)[0] if tarball_hash_path.exists() else "MISSING"
    hash_match = recorded == archive_hash
    print(f"RELEASE_TARBALL_SHA256_FILE={recorded}")
    print(f"RELEASE_TARBALL_SHA256_MATCH={'PASS' if hash_match else 'FAIL'}")
    if not hash_match:
        failures.append("release tarball hash file does not match archive")

    for failure in failures:
        print(f"FAIL={failure}")
    print(f"RELEASE_ARCHIVE_VERIFICATION={'PASS' if not failures else 'FAIL'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
