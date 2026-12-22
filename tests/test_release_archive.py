#!/usr/bin/env python3
"""Round-trip the final-dance packager and read-only archive verifier."""
from __future__ import annotations

import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="release-archive-test-", dir=ROOT.parent) as directory:
        tmp = Path(directory)
        (tmp / "scripts").mkdir()
        for name in ("package_final_dance.py", "verify_release_archive.py"):
            (tmp / "scripts" / name).write_bytes((ROOT / "scripts" / name).read_bytes())
        for name in ("src", "data/deep", "paper", "results/final_dance_jobs"):
            (tmp / name).mkdir(parents=True, exist_ok=True)
        (tmp / "src/keep.c").write_text("/* test */\n")
        (tmp / "data/deep/keep.txt").write_text("ACGT\n")
        (tmp / "data/deep/deep_codebooks.csv").write_text("path,n,t\ndata/deep/keep.txt,4,1\n")
        (tmp / "paper/keep.tex").write_text("test\n")
        (tmp / "Makefile").write_text("test: ; @true\n")
        (tmp / "README.md").write_text("test\n")
        (tmp / "results/keep.txt").write_text("keep\n")
        (tmp / "results/release_files.sha256").write_text("historical manifest\n")
        excluded = [
            "results/release_tarball.sha256", "results/package.log",
            "results/final_dance_release_tarball.sha256", "results/final_dance_package.log",
            "results/final_dance_archive_verification.log", "results/final_dance_driver.lock",
            "results/final_dance_finalization_status.json",
            "results/final_dance_jobs/final_package.log",
            "results/final_dance_jobs/master_final_dance_finalize.log",
            "results/final_dance_jobs/keep.log",
            "results/final_dance_candidates/scratch.txt",
            "results/dual_attempts/scratch.txt",
            "results/dual_pipeline/scratch.log",
            "results/figures_regenerated/keep.svg",
            "backups/keep.txt", "checkpoints/keep.txt", "bin/keep.txt",
            "src/__pycache__/keep.pyc", "src/keep.tmp",
        ]
        for name in excluded:
            path = tmp / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("stale or live\n")
        (tmp / "results/final_dance_jobs/keep.log").write_text("stable log\n")
        packaged = subprocess.run([sys.executable, "scripts/package_final_dance.py"], cwd=tmp,
                                  capture_output=True, text=True, check=False)
        assert packaged.returncode == 0, packaged.stdout + packaged.stderr
        archive = tmp / "dna-indel-biocodes-final-dance-verified.tar.gz"
        verified = subprocess.run([
            sys.executable, "scripts/verify_release_archive.py", "--archive", str(archive),
            "--manifest", "results/final_dance_release_files.sha256",
            "--tarball-hash", "results/final_dance_release_tarball.sha256"],
            cwd=tmp, capture_output=True, text=True, check=False)
        assert verified.returncode == 0, verified.stdout + verified.stderr
        assert "RELEASE_ARCHIVE_VERIFICATION=PASS" in verified.stdout
        with tarfile.open(archive, "r:gz") as handle:
            names = set(handle.getnames())
        for name in excluded:
            assert name not in names, name
        assert not any(".tmp" in name for name in names)
        assert not any(name.startswith(("backups/", "checkpoints/", "bin/"))
                       for name in names)
        assert not any("__pycache__" in Path(name).parts for name in names)
        print("RELEASE_PACKAGE_ROUNDTRIP=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
