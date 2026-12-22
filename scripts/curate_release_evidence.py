#!/usr/bin/env python3
"""Curate release evidence without running searches or dual certification.

The transient campaign directories remain unchanged.  This script copies the
specific raw files referenced by the canonical state into a separate release
scope, writes byte-for-byte A10 evidence copies, and rewrites only path links
in the canonical CSV/state.  It never invokes a search or dual finalizer.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
STATE = RESULTS / "final_dance_state.json"
EVIDENCE = RESULTS / "release_evidence"
INDEX = EVIDENCE / "raw_evidence_index.json"
A10_CSV = RESULTS / "a10_equal_budget.csv"
A10_DIR = ROOT / "data" / "a10_equal_budget"
A10_MANIFEST = A10_DIR / "a10_equal_budget_codebooks.csv"
A10_CHECKSUMS = A10_DIR / "checksums.sha256"
BACKUPS = ROOT / "backups"


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_bytes(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".tmp.{os.getpid()}")
    with temporary.open("wb") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def atomic_text(path: Path, text: str) -> None:
    atomic_bytes(path, text.encode("utf-8"))


def atomic_json(path: Path, value: object) -> None:
    atomic_text(path, json.dumps(value, indent=2, sort_keys=True) + "\n")


def relative(path: Path | str) -> str:
    p = Path(path)
    if p.is_absolute():
        try:
            p = p.relative_to(ROOT)
        except ValueError:
            return p.as_posix()
    return p.as_posix()


def source_path(value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else ROOT / p


def read_index() -> dict[str, dict]:
    if not INDEX.exists():
        return {}
    value = json.loads(INDEX.read_text())
    return {entry["original_path"]: entry for entry in value.get("entries", [])}


def copy_evidence(source: Path, destination: Path, index: dict[str, dict],
                  expected_sha: str | None = None, note: str = "") -> str:
    """Copy one raw file verbatim and record both path scopes."""
    if not source.is_file():
        raise FileNotFoundError(source)
    digest = sha(source)
    if expected_sha and digest != expected_sha:
        raise ValueError(f"hash mismatch for {source}: {digest} != {expected_sha}")
    content = source.read_bytes()
    if destination.exists() and sha(destination) != digest:
        raise ValueError(f"refusing to overwrite different evidence {destination}")
    if not destination.exists():
        atomic_bytes(destination, content)
    original = relative(source)
    curated = relative(destination)
    index[original] = {
        "original_path": original,
        "curated_path": curated,
        "sha256": digest,
        "size_bytes": len(content),
        "release_included": True,
        "note": note,
    }
    return curated


def preserve_backup(path: Path) -> None:
    if not path.exists():
        raise FileNotFoundError(path)
    path.chmod(0o444)


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    temporary = path.with_name(path.name + f".tmp.{os.getpid()}")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def main() -> int:
    state = json.loads(STATE.read_text())
    index = read_index()
    BACKUPS.mkdir(exist_ok=True)
    # Keep an excluded, read-only snapshot before changing any canonical link.
    state_backup = BACKUPS / "pre_release_state_before_curation.json"
    if not state_backup.exists():
        atomic_bytes(state_backup, STATE.read_bytes())
    preserve_backup(state_backup)
    canonical_backup = BACKUPS / "a10_equal_budget_pre_release_curation.csv"
    if not canonical_backup.exists():
        atomic_bytes(canonical_backup, A10_CSV.read_bytes())
    preserve_backup(canonical_backup)
    mixed_backup = BACKUPS / "a10_equal_budget_draft_with_baselines.csv"
    preserve_backup(mixed_backup)

    # Curate the ten supported A10 searches in a separate, release-safe data
    # scope.  The standard and deep manifests are deliberately not touched.
    with A10_CSV.open(newline="") as handle:
        reader = csv.DictReader(handle)
        a10_fields = list(reader.fieldnames or [])
        a10_rows = list(reader)
    if len(a10_rows) != 10 or any(row.get("cli_support") != "SUPPORTED" for row in a10_rows):
        raise RuntimeError("canonical A10 scope must contain exactly ten supported rows")
    records = {row["run_id"]: row for row in state.get("job_records", [])}
    a10_by_run: dict[str, dict[str, str]] = {}
    a10_manifest_rows: list[dict[str, str]] = []
    a10_provenance_rows: list[dict[str, str]] = []
    for row in a10_rows:
        run_id = row["run_id"]
        record = records.get(run_id)
        if record is None:
            raise RuntimeError(f"A10 run missing from state: {run_id}")
        config = record.get("config", {})
        source = source_path(row["candidate_path"])
        # On a repeated invocation the canonical path is already the curated
        # destination; the original raw copy remains in the evidence index.
        if not source.is_file():
            matches = [entry for entry in index.values()
                       if entry.get("curated_path") == relative(source)]
            if not matches:
                raise FileNotFoundError(source)
            source = ROOT / matches[0]["original_path"]
        if sha(source) != row["sha256"]:
            raise ValueError(f"A10 source hash mismatch: {run_id}")
        if len(source.read_text().splitlines()) != int(row["codebook_size"]):
            raise ValueError(f"A10 source size mismatch: {run_id}")
        destination = A10_DIR / f"{run_id}.txt"
        if destination.exists() and sha(destination) != row["sha256"]:
            raise ValueError(f"A10 destination differs: {destination}")
        if not destination.exists():
            atomic_bytes(destination, source.read_bytes())
        destination_rel = relative(destination)
        # Preserve the original candidate as a raw evidence copy as well.
        raw_source = ROOT / "results" / "final_dance_candidates" / f"{run_id}.txt"
        if raw_source.is_file():
            copy_evidence(raw_source, EVIDENCE / "candidates" / f"{run_id}.txt",
                          index, row["sha256"], "raw A10 candidate; canonical copy is in data/a10_equal_budget")
        row["candidate_path"] = destination_rel
        a10_by_run[run_id] = row
        a10_provenance_rows.append({
            "run_id": run_id,
            "original_candidate_path": relative(raw_source) if raw_source.is_file() else relative(source),
            "release_artifact_path": destination_rel,
            "sha256": row["sha256"],
            "byte_identical": "true",
        })
        manifest_row = {
            "path": destination_rel,
            "n": str(config["n"]),
            "t": str(config["t"]),
            "metric": config["metric"],
            "gc_mode": config["gc_mode"],
            "gc_min_pct": str(config["gc_min_pct"]),
            "gc_max_pct": str(config["gc_max_pct"]),
            "max_run": str(config["max_run"]),
            "hairpin_stem": str(config["hairpin_stem"]),
            "hairpin_loop": str(config["hairpin_loop"]),
            "no_pal4": str(config["no_pal4"]),
            "no_pal6": str(config["no_pal6"]),
            "boundary_run": str(config["boundary_run"]),
            "forbid_motifs": config.get("forbid_motifs", ""),
            "run_id": run_id,
            "method": row["method"],
        }
        a10_manifest_rows.append(manifest_row)
    write_csv(A10_CSV, a10_fields, a10_rows)
    manifest_fields = ["path", "n", "t", "metric", "gc_mode", "gc_min_pct", "gc_max_pct",
                       "max_run", "hairpin_stem", "hairpin_loop", "no_pal4", "no_pal6",
                       "boundary_run", "forbid_motifs", "run_id", "method"]
    write_csv(A10_MANIFEST, manifest_fields, a10_manifest_rows)
    checksum_lines = [f"{row['sha256']}  {row['candidate_path']}" for row in a10_rows]
    atomic_text(A10_CHECKSUMS, "\n".join(checksum_lines) + "\n")

    # Curate every raw candidate and log referenced by a detailed state job.
    # The canonical verification path is changed to an included artifact; the
    # raw copy and original path remain in the index.
    for job in state.get("job_records", []):
        run_id = job["run_id"]
        verification = job.get("verification", {})
        expected = verification.get("sha256") or job.get("deep_artifact", {}).get("sha256")
        raw_candidate = ROOT / "results" / "final_dance_candidates" / f"{run_id}.txt"
        raw_candidate_rel = ""
        if raw_candidate.is_file():
            raw_candidate_rel = copy_evidence(
                raw_candidate, EVIDENCE / "candidates" / f"{run_id}.txt", index,
                expected, "raw candidate retained verbatim; canonical artifact is linked separately")
            job["raw_candidate_path"] = raw_candidate_rel
            job["raw_candidate_sha256"] = expected
        if run_id in a10_by_run:
            canonical = a10_by_run[run_id]["candidate_path"]
        elif job.get("deep_artifact", {}).get("path"):
            canonical = job["deep_artifact"]["path"]
        else:
            canonical = relative(verification.get("path", ""))
        canonical_path = ROOT / canonical
        if not canonical_path.is_file():
            raise FileNotFoundError(f"canonical artifact for {run_id}: {canonical}")
        if expected and sha(canonical_path) != expected:
            raise ValueError(f"canonical artifact hash mismatch for {run_id}")
        verification["path"] = canonical
        job["release_artifact_path"] = canonical
        job["release_artifact_sha256"] = sha(canonical_path)
        job["release_evidence_index"] = relative(INDEX)
        # Copy all logs for this run, not just the two fields used by state.
        log_dir = EVIDENCE / "logs" / run_id
        for source in sorted((RESULTS / "final_dance_jobs").glob(f"{run_id}.*")):
            if source.suffix not in {".log", ".txt"}:
                continue
            curated = copy_evidence(source, log_dir / source.name, index,
                                    note="raw campaign log retained verbatim")
            if source.name == Path(job.get("search_log", "")).name and job.get("search_log"):
                job["search_log"] = curated
            if source.name == Path(job.get("verify_log", "")).name and job.get("verify_log"):
                job["verify_log"] = curated
        for field in ("search_log", "verify_log"):
            if job.get(field) and not (ROOT / job[field]).is_file():
                raise FileNotFoundError(f"curated log for {run_id}: {job[field]}")

    # Curate campaign-step and high-trial logs referenced by JSON metadata.
    for step in state.get("campaign_steps", []):
        if step.get("log"):
            source = source_path(step["log"])
            step["log"] = copy_evidence(source, EVIDENCE / "campaign" / source.name, index,
                                        note="raw master-step log retained verbatim")
    high_trial_path = RESULTS / "final_dance_high_trial_status.json"
    if high_trial_path.exists():
        high = json.loads(high_trial_path.read_text())
        for field in ("full_log", "pilot_log"):
            if high.get(field):
                source = source_path(high[field])
                high[field] = copy_evidence(source, EVIDENCE / "simulations" / source.name, index,
                                            note="raw high-trial wrapper log retained verbatim")
        atomic_json(high_trial_path, high)

    # Include the raw dual attempt/pipeline evidence in a clearly separate
    # scope.  The n=12/t=3 files are unsealed fallback evidence, not certificates.
    for source_dir, destination_dir in (
        (RESULTS / "dual_attempts", EVIDENCE / "dual" / "attempts"),
        (RESULTS / "dual_pipeline", EVIDENCE / "dual" / "pipeline"),
    ):
        for source in sorted(source_dir.rglob("*")):
            if source.is_file():
                note = "raw dual evidence retained verbatim"
                if "n12_t3" in source.name:
                    note += "; UNSEALED fallback evidence, not an MWU certificate"
                copy_evidence(source, destination_dir / source.name, index, note=note)
    for source in sorted((RESULTS / "final_dance_jobs").glob("dual_*")):
        if source.is_file():
            copy_evidence(source, EVIDENCE / "dual" / "jobs" / source.name, index,
                          note="raw dual-finalizer/publisher log retained verbatim; no rerun performed")
    dual_summary_path = RESULTS / "dual_verification_summary.json"
    if dual_summary_path.exists():
        dual = json.loads(dual_summary_path.read_text())
        for field, name in (("original_verification_log", "dual_verify_all.log"),
                            ("poison_tests_log", "dual_poison_cli.log")):
            source = RESULTS / "final_dance_jobs" / name
            if source.is_file():
                dual[field] = copy_evidence(source, EVIDENCE / "dual" / "jobs" / name, index,
                                            note="raw dual verification log retained verbatim")
        atomic_json(dual_summary_path, dual)
    atomic_text(EVIDENCE / "dual" / "README.md",
                "# Curated dual evidence\n\n"
                "The files under attempts/, pipeline/, and jobs/ are verbatim raw copies. "
                "Canonical sealed certificates remain in data/dual_certs/ and the two dual CSVs. "
                "The n=12/t=3 raw fallback payload is unsealed evidence only; it is not an MWU certificate "
                "and has no canonical certificate/payload hash or independent PASS. No dual finalizer was rerun.\n")

    # The old baseline archive is provenance only.  Keep its original location
    # in the index without making the release state depend on an excluded file.
    baseline = state.get("baseline_archive", {})
    old_backup = baseline.get("backup", "")
    if old_backup:
        source = source_path(old_backup)
        if source.is_file():
            digest = sha(source)
            index[relative(source)] = {
                "original_path": relative(source), "curated_path": "",
                "sha256": digest, "size_bytes": source.stat().st_size,
                "release_included": False,
                "note": "historical baseline backup excluded from release; hash retained as provenance",
            }
        baseline.pop("backup", None)
        baseline["backup_provenance"] = "results/release_evidence/baseline_archive_provenance.txt"
        state["baseline_archive"] = baseline
        atomic_text(EVIDENCE / "baseline_archive_provenance.txt",
                    "Historical baseline archive provenance (not included in the final-dance archive).\n"
                    f"original_path={old_backup}\n"
                    f"sha256={baseline.get('sha256', '')}\n"
                    f"size_bytes={baseline.get('size_bytes', '')}\n"
                    "The original backup remains in the excluded backups/ scope in the workspace.\n")
    # Do not leave an ambiguous top-level claim that the baseline is the final
    # archive.  The final archive hash is written to the external receipt after
    # read-only verification, avoiding a self-referential archive hash.
    state.pop("last_verified_archive_sha256", None)
    state["release_evidence_index"] = relative(INDEX)
    state["release_evidence_status"] = "CURATED_RAW_COPIES_HASH_INDEXED"
    state["campaign_recount"] = {
        "detailed_job_records": len(state.get("job_records", [])),
        "completed_phase_or_control_markers": len(set(state.get("completed_jobs", [])) - {j["run_id"] for j in state.get("job_records", [])}),
        "completed_jobs_entries": len(state.get("completed_jobs", [])),
        "deep_artifacts": len(state.get("deep_artifacts", [])),
        "standard_manifest_rows": len(list(csv.DictReader((ROOT / "data" / "codebooks.csv").open(newline="")))),
        "deep_manifest_rows": len(list(csv.DictReader((ROOT / "data" / "deep" / "deep_codebooks.csv").open(newline="")))),
        "note": "39 completed_jobs entries = 33 detailed job records + 6 phase/control markers; no records duplicated",
    }
    state["campaign_wall_duration_status"] = "NOT_ESTABLISHED"
    state["combined_peak_VmHWM_status"] = "NOT_ESTABLISHED_PER_JOB_PEAK_RSS_ONLY"
    state["last_state_update_utc"] = datetime.now(timezone.utc).isoformat()
    atomic_json(STATE, state)

    # Write a compact A10 provenance record with both original and release paths.
    mixed_rows = list(csv.DictReader(mixed_backup.open(newline="")))
    algebraic = [row for row in mixed_rows if row.get("equal_budget_status") == "ALGEBRAIC_BASELINE"]
    unsupported = [row for row in mixed_rows if row.get("equal_budget_status") == "UNSUPPORTED"]
    provenance = {
        "status": "PASS",
        "canonical_rows": len(a10_rows),
        "release_manifest": relative(A10_MANIFEST),
        "release_checksums": relative(A10_CHECKSUMS),
        "original_mixed_draft": {
            "path": relative(mixed_backup), "sha256": sha(mixed_backup),
            "release_included": False, "mode": "0444",
        },
        "pre_curation_canonical_csv": {
            "path": relative(canonical_backup), "sha256": sha(canonical_backup),
            "release_included": False, "mode": "0444",
        },
        "rows": a10_provenance_rows,
        "algebraic_baselines_not_equal_budget_search_rows": [
            {"n": row["n"], "method": row["method"], "path": row["candidate_path"],
             "sha256": row["sha256"]} for row in algebraic
        ],
        "unsupported_rows_excluded_from_canonical_csv": [
            {"n": row["n"], "method": row["method"], "reason": row["notes"]} for row in unsupported
        ],
        "raw_evidence_index": relative(INDEX),
        "generated_utc": datetime.now(timezone.utc).isoformat(),
    }
    atomic_json(RESULTS / "a10_equal_budget_provenance.json", provenance)
    atomic_text(RESULTS / "a10_equal_budget_support.txt",
                "A10 equal-budget supported-search scope\n"
                " bin/dna_indel_search --algo greedy|random|runaware|tenengolts|ils|hybrid\n"
                " dual_hybrid=NOT_SUPPORTED; its two draft placeholder rows were removed from the canonical CSV.\n"
                " tenengolts+greedy=SUPPORTED (algo=tenengolts performs Tenengolts seeding followed by greedy_pass).\n"
                " equal_budget_rule=budget_sec is the CLI cap; actual_runtime_sec is measured engine runtime.\n"
                " early_completion=NOT equal wall-clock; no duration is fabricated.\n"
                " canonical_rows=10 (five n=10 and five n=12 supported searches); every row has a real runtime, PASS verification, and exact deletion-ball ownership/disjointness check: PASS.\n"
                " release_evidence=data/a10_equal_budget/ with a separate manifest and checksum file; candidate_path values are release-safe byte-identical copies.\n"
                " algebraic Tenengolts reference sizes retained only as provenance: n=10=6113, n=12=62880; they have no search runtime and are not equal-budget search rows.\n"
                " unsupported dual_hybrid rows are recorded only in results/a10_equal_budget_provenance.json, not in the canonical measured table.\n"
                " original mixed draft and pre-curation CSV are read-only excluded backups; raw candidate copies and the original-to-release hash index are in results/release_evidence/.\n")

    # Persist the index last so it describes the actual curated file set.
    entries = sorted(index.values(), key=lambda entry: entry["original_path"])
    atomic_json(INDEX, {
        "status": "PASS",
        "scope": "referenced raw evidence curated verbatim; original transient directories are not shipped",
        "entries": entries,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
    })
    print(f"A10_RELEASE_COPIES={len(a10_rows)}")
    print(f"RELEASE_EVIDENCE_INDEX_ENTRIES={len(entries)}")
    print(f"STATE_JOB_RECORDS={len(state.get('job_records', []))} COMPLETED_JOBS={len(state.get('completed_jobs', []))}")
    print("CURATE_RELEASE_EVIDENCE=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
