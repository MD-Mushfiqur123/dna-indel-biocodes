#!/usr/bin/env python3
"""Create and hash the verified local final-dance archive; never upload."""
from __future__ import annotations

import hashlib
import os
import shutil
import tarfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "dna-indel-biocodes-final-dance-verified.tar.gz"
MANIFEST = ROOT / "results" / "final_dance_release_files.sha256"
TARBALL_HASH = ROOT / "results" / "final_dance_release_tarball.sha256"
PACKAGE_LOG = ROOT / "results" / "final_dance_package.log"
VERIFY_LOG = ROOT / "results" / "final_dance_archive_verification.log"
PATHS = ["src", "include", "tests", "data", "results", "paper", "scripts",
         "Makefile", "README.md", "LICENSE", "DATA_LICENSE",
         "CITATION.cff", "environment.txt", ".gitignore"]
EXCLUDED = {
    # Historical hash/log files describe the older archive and must not be
    # shipped as though they described this final-dance archive.
    "results/release_files.sha256", "results/release_tarball.sha256", "results/package.log",
    "results/final_dance_release_files.sha256", "results/final_dance_release_tarball.sha256",
    "results/final_dance_package.log", "results/final_dance_archive_verification.log",
    "results/final_dance_driver.lock", "results/final_dance_finalization_status.json",
}
EXCLUDED_PARTS = {"backups", "checkpoints", "bin", "__pycache__"}
EXCLUDED_PREFIXES = (
    "results/final_dance_jobs/", "results/final_dance_candidates/",
    "results/dual_attempts/", "results/dual_pipeline/", "results/figures_regenerated/",
)


def excluded_relative(relative: str) -> bool:
    path = PurePosixPath(relative)
    return (relative in EXCLUDED or relative.startswith(EXCLUDED_PREFIXES)
            or any(part in EXCLUDED_PARTS for part in path.parts)
            or ".tmp" in path.name or path.suffix == ".pyc")


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def selected_files() -> list[Path]:
    files: list[Path] = []
    for name in PATHS:
        path = ROOT / name
        if path.is_file():
            candidates = [path]
        elif path.is_dir():
            candidates = sorted(path.rglob("*"))
        else:
            continue
        for candidate in candidates:
            relative = candidate.relative_to(ROOT).as_posix()
            if excluded_relative(relative) or candidate.is_symlink() or not candidate.is_file():
                continue
            files.append(candidate)
    # The manifest is added separately after its rows have been computed.
    return sorted(set(files), key=lambda p: p.relative_to(ROOT).as_posix())


def atomic_manifest(rows: list[str]) -> None:
    temporary = MANIFEST.with_name(MANIFEST.name + f".tmp.{os.getpid()}")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        handle.write("\n".join(rows) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, MANIFEST)


def atomic_text(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + f".tmp.{os.getpid()}")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def main() -> int:
    files = selected_files()
    projected = sum(path.stat().st_size for path in files) + MANIFEST.stat().st_size if MANIFEST.exists() else sum(path.stat().st_size for path in files)
    if projected > 4 * 1024 ** 3 or shutil.disk_usage(ROOT).free < 1024 ** 3:
        print(f"PACKAGE_DEFERRED disk_guard projected={projected} free={shutil.disk_usage(ROOT).free}")
        return 1
    rows = [f"{sha(path)}  {path.relative_to(ROOT).as_posix()}" for path in files]
    atomic_manifest(rows)
    archive_tmp = ARCHIVE.with_name(ARCHIVE.name + f".tmp.{os.getpid()}")
    with tarfile.open(archive_tmp, "w:gz") as archive:
        for path in files + [MANIFEST]:
            archive.add(path, arcname=path.relative_to(ROOT).as_posix(), recursive=False)
    os.replace(archive_tmp, ARCHIVE)
    digest = sha(ARCHIVE)
    atomic_text(TARBALL_HASH, f"{digest}  {ARCHIVE.name}\n")
    atomic_text(PACKAGE_LOG,
                f"ARCHIVE={ARCHIVE.name}\nSIZE_BYTES={ARCHIVE.stat().st_size}\nSHA256={digest}\n"
                f"MANIFEST_ENTRIES={len(rows)}\nEXTERNAL_ACTIONS=NONE\n")
    print(f"FINAL_DANCE_ARCHIVE={ARCHIVE}")
    print(f"FINAL_DANCE_ARCHIVE_SHA256={digest}")
    print(f"FINAL_DANCE_MANIFEST_ENTRIES={len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
