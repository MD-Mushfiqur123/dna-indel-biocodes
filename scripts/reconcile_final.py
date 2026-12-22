#!/usr/bin/env python3
"""Final local provenance, hash-syntax, and campaign-scope reconciliation."""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from deep_search_driver import job_sets  # noqa: E402

HASH_RE = re.compile(r"^[0-9a-f]{64}$")
STATE_PATH = ROOT / "results" / "final_dance_state.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_text(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + f".tmp.{__import__('os').getpid()}")
    temporary.write_text(text)
    __import__('os').replace(temporary, path)


def csv_hash_fields() -> list[tuple[str, int, str, str]]:
    """Return every nonempty hash-like CSV field for syntax validation."""
    found: list[tuple[str, int, str, str]] = []
    for base in (ROOT / "data", ROOT / "results"):
        for path in sorted(base.rglob("*.csv")):
            try:
                with path.open(newline="") as handle:
                    rows = list(csv.DictReader(handle))
            except (OSError, csv.Error):
                continue
            if not rows:
                continue
            for line_number, row in enumerate(rows, 2):
                for field, value in row.items():
                    if not field or value is None or value == "":
                        continue
                    if any(token in field.lower() for token in ("sha256", "sha", "hash", "checksum")):
                        found.append((path.relative_to(ROOT).as_posix(), line_number, field, value))
    return found


def json_hash_fields(value: object, prefix: str = "state") -> list[tuple[str, str, str]]:
    found: list[tuple[str, str, str]] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, str) and item and any(token in key.lower() for token in ("sha256", "sha", "hash", "checksum")):
                found.append((prefix + "." + key, key, item))
            found.extend(json_hash_fields(item, prefix + "." + key))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found.extend(json_hash_fields(item, f"{prefix}[{index}]"))
    return found


def check_hash_syntax() -> tuple[list[str], dict[str, int]]:
    errors: list[str] = []
    csv_fields = csv_hash_fields()
    for name, line, field, value in csv_fields:
        if not HASH_RE.fullmatch(value):
            errors.append(f"CSV_HASH_SYNTAX {name}:{line}:{field}={value!r}")
    state = json.loads(STATE_PATH.read_text())
    json_fields = json_hash_fields(state)
    for path, field, value in json_fields:
        if not HASH_RE.fullmatch(value):
            errors.append(f"STATE_HASH_SYNTAX {path}:{field}={value!r}")
    checksum_files = [ROOT / "data" / "checksums.sha256", ROOT / "data" / "deep" / "checksums.sha256"]
    checksum_files += sorted((ROOT / "results").glob("*.sha256"))
    checksum_count = 0
    for path in checksum_files:
        if not path.exists():
            continue
        for line_number, line in enumerate(path.read_text().splitlines(), 1):
            if not line.strip():
                continue
            checksum_count += 1
            parts = line.split(None, 1)
            if len(parts) != 2 or not HASH_RE.fullmatch(parts[0]):
                errors.append(f"CHECKSUM_HASH_SYNTAX {path.relative_to(ROOT)}:{line_number}")
    # Dual certificate sidecars are another machine-readable hash scope.
    for path in sorted((ROOT / "data" / "dual_certs").glob("*.meta")):
        for line_number, line in enumerate(path.read_text().splitlines(), 1):
            if not line.startswith(("payload_sha256=", "cert_sha256=")):
                continue
            checksum_count += 1
            key, value = line.split("=", 1)
            if value != "PENDING" and not HASH_RE.fullmatch(value):
                errors.append(f"DUAL_META_HASH_SYNTAX {path.relative_to(ROOT)}:{line_number}:{key}")
    return errors, {"csv_hash_fields": len(csv_fields), "state_hash_fields": len(json_fields),
                    "checksum_and_dual_meta_fields": checksum_count}


def check_artifact_links() -> list[str]:
    errors: list[str] = []
    # Codebook manifests and summaries: path and hash must identify the same bytes.
    for name, path_field, hash_field in (
        ("results/deep_search_summary.csv", "path", "sha256"),
        ("results/best_summary.csv", "output_path", "sha256"),
        ("results/experiment_log.csv", "output_path", "sha256"),
        ("results/ablation_summary.csv", "output_path", "sha256"),
        ("results/a10_equal_budget.csv", "candidate_path", "sha256"),
    ):
        path = ROOT / name
        if not path.exists():
            continue
        for line_number, row in enumerate(csv.DictReader(path.open(newline="")), 2):
            relative = row.get(path_field, "")
            expected = row.get(hash_field, "")
            if not relative or not expected or not HASH_RE.fullmatch(expected):
                continue
            artifact = ROOT / relative
            if not artifact.is_file():
                errors.append(f"ARTIFACT_MISSING {name}:{line_number}:{relative}")
            elif sha(artifact) != expected:
                errors.append(f"ARTIFACT_HASH_MISMATCH {name}:{line_number}:{relative}")
    # Dual CSVs distinguish whole-certificate and payload hashes explicitly.
    for name in ("results/dual_bounds.csv", "results/upper_bounds_dual_mw.csv"):
        path = ROOT / name
        if not path.exists():
            continue
        for line_number, row in enumerate(csv.DictReader(path.open(newline="")), 2):
            cert = ROOT / row.get("cert_path", "")
            if not cert.is_file():
                errors.append(f"DUAL_CERT_MISSING {name}:{line_number}")
                continue
            if sha(cert) != row.get("cert_sha256"):
                errors.append(f"DUAL_CERT_HASH_MISMATCH {name}:{line_number}")
            payload = cert.with_name(cert.name[:-4] + ".payload.u64") if cert.name.endswith(".u64") else None
            # The actual payload name is <prefix>.payload.u64, not <prefix>.u64.payload.u64.
            payload = cert.with_name(cert.name[:-4] + ".payload.u64")
            if payload.is_file() and sha(payload) != row.get("payload_sha256"):
                errors.append(f"DUAL_PAYLOAD_HASH_MISMATCH {name}:{line_number}")
    return errors


def check_release_evidence(state: dict) -> tuple[list[str], dict[str, int]]:
    """Validate curated links and the separate A10 release scope.

    Raw original paths in the evidence index are historical provenance.  Every
    entry marked release_included must instead resolve to an included file with
    the recorded digest.  Canonical state links must never point back to the
    transient directories excluded by the packager.
    """
    errors: list[str] = []
    index_path = ROOT / "results/release_evidence/raw_evidence_index.json"
    included = 0
    if not index_path.is_file():
        errors.append("RELEASE_EVIDENCE_INDEX_MISSING")
        entries: list[dict] = []
    else:
        index = json.loads(index_path.read_text())
        entries = index.get("entries", [])
        for entry in entries:
            if not entry.get("release_included"):
                continue
            included += 1
            relative = entry.get("curated_path", "")
            expected = entry.get("sha256", "")
            path = ROOT / relative
            if not relative or not path.is_file():
                errors.append(f"RELEASE_EVIDENCE_MISSING {entry.get('original_path', '')}:{relative}")
            elif not HASH_RE.fullmatch(expected) or sha(path) != expected:
                errors.append(f"RELEASE_EVIDENCE_HASH_MISMATCH {relative}")

    transient = ("results/final_dance_jobs/", "results/final_dance_candidates/",
                 "results/dual_attempts/", "results/dual_pipeline/")

    def scan_transient(value: object, prefix: str = "state") -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                scan_transient(item, f"{prefix}.{key}")
        elif isinstance(value, list):
            for position, item in enumerate(value):
                scan_transient(item, f"{prefix}[{position}]")
        elif isinstance(value, str) and value.startswith(transient):
            errors.append(f"STATE_TRANSIENT_PATH {prefix}={value}")

    scan_transient(state)
    for job in state.get("job_records", []):
        run_id = job.get("run_id", "UNKNOWN")
        for field in ("release_artifact_path", "raw_candidate_path", "search_log", "verify_log"):
            relative = job.get(field, "")
            if relative and not (ROOT / relative).is_file():
                errors.append(f"STATE_LINK_MISSING {run_id}:{field}:{relative}")
        verification = job.get("verification", {})
        relative = verification.get("path", "")
        expected = verification.get("sha256", "")
        if relative and expected:
            path = ROOT / relative
            if not path.is_file():
                errors.append(f"STATE_VERIFICATION_ARTIFACT_MISSING {run_id}:{relative}")
            elif sha(path) != expected:
                errors.append(f"STATE_VERIFICATION_HASH_MISMATCH {run_id}:{relative}")
        canonical = job.get("release_artifact_path", "")
        expected = job.get("release_artifact_sha256", "")
        if canonical and expected:
            path = ROOT / canonical
            if not path.is_file() or sha(path) != expected:
                errors.append(f"STATE_RELEASE_ARTIFACT_HASH_MISMATCH {run_id}:{canonical}")

    # A10 has its own manifest/checksum/verification scope and does not alter
    # either the standard 42-row or deep 23-row manifest.
    canonical_path = ROOT / "results/a10_equal_budget.csv"
    manifest_path = ROOT / "data/a10_equal_budget/a10_equal_budget_codebooks.csv"
    checksum_path = ROOT / "data/a10_equal_budget/checksums.sha256"
    report_path = ROOT / "results/a10_equal_budget_verification.txt"
    canonical = list(csv.DictReader(canonical_path.open(newline=""))) if canonical_path.is_file() else []
    manifest = list(csv.DictReader(manifest_path.open(newline=""))) if manifest_path.is_file() else []
    if len(canonical) != 10 or len(manifest) != 10:
        errors.append(f"A10_RELEASE_ROW_COUNT canonical={len(canonical)} manifest={len(manifest)}")
    by_run = {row.get("run_id"): row for row in manifest}
    checksums: dict[str, str] = {}
    if checksum_path.is_file():
        for line in checksum_path.read_text().splitlines():
            if line.strip():
                digest, name = line.split(None, 1)
                checksums[name.strip().lstrip("*")] = digest
    else:
        errors.append("A10_RELEASE_CHECKSUMS_MISSING")
    for row in canonical:
        run_id = row.get("run_id", "")
        linked = by_run.get(run_id)
        relative = row.get("candidate_path", "")
        expected = row.get("sha256", "")
        if linked is None or linked.get("path") != relative:
            errors.append(f"A10_MANIFEST_LINK_MISMATCH {run_id}")
        path = ROOT / relative
        if not path.is_file() or not HASH_RE.fullmatch(expected) or sha(path) != expected:
            errors.append(f"A10_RELEASE_ARTIFACT_MISMATCH {run_id}:{relative}")
        if checksums.get(relative) != expected:
            errors.append(f"A10_RELEASE_CHECKSUM_MISMATCH {run_id}:{relative}")
    report_records: dict[str, dict] = {}
    if report_path.is_file():
        for line in report_path.read_text().splitlines():
            if line.startswith("{"):
                record = json.loads(line)
                report_records[record.get("path", "")] = record
    else:
        errors.append("A10_RELEASE_VERIFICATION_REPORT_MISSING")
    if set(report_records) != {row.get("path") for row in manifest}:
        errors.append("A10_RELEASE_VERIFICATION_PATH_SET_MISMATCH")
    for row in manifest:
        record = report_records.get(row.get("path", ""), {})
        path = ROOT / row.get("path", "")
        if not path.is_file():
            errors.append(f"A10_RELEASE_VERIFICATION_ARTIFACT_MISSING {row.get('path', '')}")
            continue
        if record.get("status") != "PASS" or record.get("sha256") != sha(path):
            errors.append(f"A10_RELEASE_VERIFICATION_NOT_PASS {row.get('path', '')}")
        if int(record.get("codeword_count", -1)) != len(path.read_text().splitlines()):
            errors.append(f"A10_RELEASE_VERIFICATION_COUNT_MISMATCH {row.get('path', '')}")

    # Reconcile the two distinct completed_jobs namespaces explicitly.
    records = {job.get("run_id") for job in state.get("job_records", [])}
    completed = set(state.get("completed_jobs", []))
    markers = completed - records
    recount = state.get("campaign_recount", {})
    expected_recount = {
        "detailed_job_records": len(records),
        "completed_phase_or_control_markers": len(markers),
        "completed_jobs_entries": len(completed),
        "deep_artifacts": len(state.get("deep_artifacts", [])),
    }
    for key, expected in expected_recount.items():
        if recount.get(key) != expected:
            errors.append(f"STATE_RECOUNT_MISMATCH {key}={recount.get(key)!r} expected={expected}")
    if len(completed) != len(records) + len(markers):
        errors.append("STATE_COMPLETED_JOBS_NAMESPACE_MISMATCH")
    return errors, {"release_evidence_included": included, "release_evidence_entries": len(entries),
                    "a10_release_rows": len(canonical), "a10_verification_records": len(report_records),
                    "state_completed_markers": len(markers)}


def check_s703() -> dict[str, object]:
    requested = "data/deep/deep_n11_t3_hybrid_s703_1800s.txt"
    actual = "data/deep/deep_n11_t3_hybrid_s703_180s.txt"
    actual_path = ROOT / actual
    digest = sha(actual_path) if actual_path.is_file() else "MISSING"
    summary_rows = list(csv.DictReader((ROOT / "results" / "deep_search_summary.csv").open(newline="")))
    matching = [row for row in summary_rows if row.get("run_id") == "deep_n11_t3_hybrid_s703_180s"]
    linked = len(matching) == 1 and matching[0].get("path") == actual and matching[0].get("sha256") == digest
    return {
        "status": "PASS" if (not (ROOT / requested).exists() and actual_path.is_file()
                              and HASH_RE.fullmatch(digest) and linked) else "FAIL",
        "requested_path": requested, "requested_path_exists": (ROOT / requested).exists(),
        "actual_path": actual, "actual_sha256": digest,
        "actual_codebook_size": len(actual_path.read_text().splitlines()) if actual_path.is_file() else 0,
        "run_id": "deep_n11_t3_hybrid_s703_180s",
        "reason": "The configured phase3 run is deep_n11_t3_hybrid_s703_180s (180-second cap); no 1800-second s703 artifact was run or registered.",
        "summary_link_consistent": linked,
    }


def campaign_counts(state: dict) -> dict[str, object]:
    records = {row.get("run_id"): row for row in state.get("job_records", [])}
    completed = set(state.get("completed_jobs", []))
    phase0_ids = ["phase0_baseline_lock", "phase0_make_test"]
    phase1_ids = ["phase1_exact_mwu_dual_bounds"]
    sets = job_sets()
    result: dict[str, object] = {
        "phase0": {"jobs": len(phase0_ids), "recorded": sum(item in completed for item in phase0_ids),
                   "ids": phase0_ids, "status": "COMPLETE" if all(item in completed for item in phase0_ids) else "INCOMPLETE"},
        "phase1": {"jobs": len(phase1_ids), "recorded": sum(item in completed for item in phase1_ids),
                   "ids": phase1_ids, "status": "COMPLETE" if all(item in completed for item in phase1_ids) else "INCOMPLETE"},
    }
    for name in ("phase2", "phase3"):
        selected = sets[name]
        missing = [item["run_id"] for item in selected if item["run_id"] not in records]
        result[name] = {"jobs": len(selected), "recorded": len(selected) - len(missing),
                        "missing": missing, "status": "COMPLETE" if not missing else "INCOMPLETE"}
    selected = sets["soak"]
    recorded_ids = [item["run_id"] for item in selected if item["run_id"] in records]
    deferred = [item["run_id"] for item in selected if item["run_id"] not in records]
    result["soak"] = {
        "jobs": len(selected), "recorded": len(recorded_ids), "recorded_ids": recorded_ids,
        "deferred": len(deferred), "deferred_ids": deferred,
        "status": "TRIMMED_WITH_DEFERRALS" if state.get("soak_trimmed") and len(deferred) == 12 else "INCOMPLETE",
        "reason": state.get("soak_trim_reason"),
        "raw_watchdog_log": "/home/user/soak_queue_watchdog.log",
    }
    result["recount"] = {
        "job_records": len(state.get("job_records", [])),
        "completed_jobs": len(state.get("completed_jobs", [])),
        "phase_or_control_markers": len(completed - set(records)),
        "state_deep_artifacts": len(state.get("deep_artifacts", [])),
        "deep_txt_files": len(list((ROOT / "data" / "deep").glob("*.txt"))),
        "deep_manifest_rows": len(list(csv.DictReader((ROOT / "data" / "deep" / "deep_codebooks.csv").open(newline="")))),
        "deep_summary_rows": len(list(csv.DictReader((ROOT / "results" / "deep_search_summary.csv").open(newline="")))),
        "standard_manifest_rows": len(list(csv.DictReader((ROOT / "data" / "codebooks.csv").open(newline="")))),
    }
    return result


def check_targeted_canonical() -> tuple[list[str], dict[str, object]]:
    """Check the fresh verification records, not stale historical job logs."""
    errors: list[str] = []
    deep_manifest = list(csv.DictReader((ROOT / "data/deep/deep_codebooks.csv").open(newline="")))
    deep_report = ROOT / "results/deep_verification_report.txt"
    deep_records: dict[str, dict] = {}
    if not deep_report.is_file():
        errors.append("DEEP_VERIFICATION_REPORT_MISSING")
    else:
        for line in deep_report.read_text().splitlines():
            if line.startswith("{"):
                record = json.loads(line)
                deep_records[record.get("path", "")] = record
        expected_paths = {row["path"] for row in deep_manifest}
        if set(deep_records) != expected_paths:
            errors.append("DEEP_VERIFICATION_PATH_SET_MISMATCH")
        for row in deep_manifest:
            record = deep_records.get(row["path"])
            if record is None:
                continue
            if record.get("status") != "PASS":
                errors.append(f"DEEP_VERIFICATION_NOT_PASS {row['path']}")
            if record.get("sha256") != sha(ROOT / row["path"]):
                errors.append(f"DEEP_VERIFICATION_HASH_MISMATCH {row['path']}")
            if int(record.get("codeword_count", -1)) != len((ROOT / row["path"]).read_text().splitlines()):
                errors.append(f"DEEP_VERIFICATION_COUNT_MISMATCH {row['path']}")
    a9 = deep_records.get("data/deep/A9_edit_n12.txt", {})
    if (a9.get("dp_mode") != "exact_radius_one_edit_ball+sampled_DP"
            or a9.get("dp_pairs") != 50000 or a9.get("min_edit_distance") != 3):
        errors.append("A9_N12_DP_CANONICAL_MISMATCH")
    standard_manifest = list(csv.DictReader((ROOT / "data/codebooks.csv").open(newline="")))
    standard_records: dict[str, dict] = {}
    for line in (ROOT / "results/verification_report.txt").read_text().splitlines():
        if line.startswith("{"):
            record = json.loads(line)
            standard_records[record.get("path", "")] = record
    for path, mode, pairs in (
        ("data/ablations/A9_edit_n8.txt", "exact_radius_one_edit_ball+exhaustive_DP", 190653),
        ("data/ablations/A9_edit_n10.txt", "exact_radius_one_edit_ball+sampled_DP", 50000),
    ):
        record = standard_records.get(path, {})
        if (record.get("dp_mode") != mode or record.get("dp_pairs") != pairs
                or record.get("min_edit_distance") != 3):
            errors.append(f"A9_STANDARD_DP_CANONICAL_MISMATCH {path}")
    if any(row.get("no_pal6") != "0" for row in standard_manifest):
        errors.append("STANDARD_NO_PAL6_SCOPE_NOT_ZERO")
    a11 = [row for row in deep_manifest if "A11_no_pal6" in row["path"]]
    if len(a11) != 3 or any(row.get("no_pal6") != "1" for row in a11):
        errors.append("DEEP_A11_NO_PAL6_SCOPE_MISMATCH")
    s703_rows = [row for row in deep_manifest if row["path"].endswith("deep_n11_t3_hybrid_s703_180s.txt")]
    if len(s703_rows) != 1:
        errors.append("S703_DEEP_MANIFEST_LINK_MISSING")
    state = json.loads(STATE_PATH.read_text())
    state_a9 = [job for job in state.get("job_records", []) if job.get("run_id") == "A9_edit_n12"]
    if len(state_a9) != 1 or state_a9[0].get("verification", {}).get("dp_mode") != a9.get("dp_mode"):
        errors.append("A9_STATE_DP_CANONICAL_MISMATCH")
    return errors, {"deep_verification_records": len(deep_records), "standard_verification_records": len(standard_records),
                    "standard_no_pal6_rows": len(standard_manifest), "deep_a11_no_pal6_rows": len(a11)}


def check_dual_canonical() -> tuple[list[str], dict[str, object]]:
    errors: list[str] = []
    results = ROOT / "results"
    legacy = results / "dual_bounds.csv"
    frozen = results / "dual_bounds_pre_expansion.csv"
    expanded = results / "upper_bounds_dual_mw.csv"
    attempts_path = results / "dual_mwu_attempts.csv"
    if not all(path.is_file() for path in (legacy, frozen, expanded, attempts_path)):
        return ["DUAL_CANONICAL_FILES_MISSING"], {"legacy_rows": 0, "expanded_rows": 0, "timeout_unsealed": 0}
    if legacy.read_bytes() != frozen.read_bytes():
        errors.append("DUAL_LEGACY_NOT_FROZEN")
    legacy_rows = list(csv.DictReader(legacy.open(newline="")))
    expanded_rows = list(csv.DictReader(expanded.open(newline="")))
    attempts = list(csv.DictReader(attempts_path.open(newline="")))
    if len(legacy_rows) != 7 or len(expanded_rows) != 10:
        errors.append("DUAL_ROW_COUNT_MISMATCH")
    if any(row.get("status") != "PASS" for row in expanded_rows):
        errors.append("DUAL_EXPANDED_NOT_ALL_PASS")
    timeouts = [row for row in attempts if row.get("status") == "TIMEOUT_UNSEALED_FALLBACK"]
    if len(attempts) != 4 or len(timeouts) != 1:
        errors.append("DUAL_ATTEMPT_COUNT_OR_TIMEOUT_MISMATCH")
    else:
        timeout = timeouts[0]
        if (timeout.get("n"), timeout.get("t"), timeout.get("certificate_method")) != ("12", "3", "uniform_exact_integer_fallback"):
            errors.append("DUAL_TIMEOUT_IDENTITY_MISMATCH")
        if timeout.get("cert_sha256") or timeout.get("payload_sha256"):
            errors.append("DUAL_TIMEOUT_HASH_NOT_BLANK")
        if timeout.get("verification_status") != "NOT_RUN_UNSEALED":
            errors.append("DUAL_TIMEOUT_VERIFICATION_STATUS_MISMATCH")
    return errors, {"legacy_rows": len(legacy_rows), "expanded_rows": len(expanded_rows),
                    "attempt_rows": len(attempts), "timeout_unsealed": len(timeouts)}


def main() -> int:
    state = json.loads(STATE_PATH.read_text())
    syntax_errors, counts = check_hash_syntax()
    link_errors = check_artifact_links()
    targeted_errors, targeted_counts = check_targeted_canonical()
    dual_errors, dual_counts = check_dual_canonical()
    release_errors, release_counts = check_release_evidence(state)
    s703 = check_s703()
    phases = campaign_counts(state)
    scope_path = ROOT / "results" / "final_scope_checks.json"
    scope_checks = json.loads(scope_path.read_text()) if scope_path.exists() else {"status": "MISSING", "errors": ["final_scope_checks.json missing"]}
    errors = syntax_errors + link_errors + targeted_errors + dual_errors + release_errors
    if scope_checks.get("status") != "PASS":
        errors.append("FINAL_SCOPE_CHECKS_NOT_PASS")
    if s703["status"] != "PASS":
        errors.append("S703_RECONCILIATION_FAIL")
    # The standard manifest must remain exactly 42 data rows, separate from deep records.
    if phases["recount"]["standard_manifest_rows"] != 42:
        errors.append("STANDARD_MANIFEST_NOT_42_ROWS")
    report = {
        "status": "PASS" if not errors else "FAIL",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "hash_syntax": {**counts, "errors": syntax_errors},
        "artifact_link_errors": link_errors,
        "targeted_canonical": {**targeted_counts, "errors": targeted_errors},
        "dual_evidence": {**dual_counts, "errors": dual_errors},
        "release_evidence": {**release_counts, "errors": release_errors},
        "s703": s703,
        "final_scope_checks": scope_checks,
        "campaign": phases,
        "exact_final_campaign_wall_sec": "NOT_ESTABLISHED",
        "combined_peak_VmHWM_MiB": "NOT_ESTABLISHED",
        "notes": [
            "Raw watchdog logs are preserved verbatim; corrected provenance is recorded separately.",
            "The raw s801 watchdog line contains size=9153, while the independently verified candidate and registered artifact contain 1017 codewords; the hash is the registered s801 hash.",
            "The earlier A9 dp_pairs=0 log is raw history; canonical state and deep verification use the later independent sampled-DP PASS record.",
            "No upload, push, submission, DOI minting, or thermodynamic Delta G is performed.",
        ],
        "errors": errors,
    }
    atomic_text(ROOT / "results" / "final_reconciliation.json", json.dumps(report, indent=2, sort_keys=True) + "\n")
    lines = ["FINAL_RECONCILIATION " + report["status"]]
    lines += [f"HASH_SYNTAX csv={counts['csv_hash_fields']} state={counts['state_hash_fields']} checksums={counts['checksum_and_dual_meta_fields']} errors={len(syntax_errors)}"]
    lines += [f"ARTIFACT_LINK_ERRORS={len(link_errors)}"]
    lines += [f"RELEASE_EVIDENCE included={release_counts['release_evidence_included']} entries={release_counts['release_evidence_entries']} A10_ROWS={release_counts['a10_release_rows']} A10_VERIFIED={release_counts['a10_verification_records']} ERRORS={len(release_errors)}"]
    lines += [f"DEEP_VERIFICATION_RECORDS={targeted_counts['deep_verification_records']} A9_N12_DP=exact_radius_one_edit_ball+sampled_DP DP_PAIRS=50000 MIN_EDIT_DISTANCE=3"]
    lines += [f"DUAL_EVIDENCE legacy={dual_counts['legacy_rows']} expanded={dual_counts['expanded_rows']} attempts={dual_counts['attempt_rows']} timeout_unsealed={dual_counts['timeout_unsealed']}"]
    lines += [f"S703_STATUS={s703['status']} REQUESTED_EXISTS={str(s703['requested_path_exists']).lower()} ACTUAL={s703['actual_path']} SHA256={s703['actual_sha256']}"]
    for name in ("phase0", "phase1", "phase2", "phase3", "soak"):
        item = phases[name]
        lines.append(f"{name.upper()}_COUNTS jobs={item['jobs']} recorded={item['recorded']} status={item['status']}" + (f" deferred={item.get('deferred')}" if name == "soak" else ""))
    lines.append("RECOUNT " + json.dumps(phases["recount"], sort_keys=True))
    lines += [f"ERROR={error}" for error in errors]
    atomic_text(ROOT / "results" / "final_reconciliation.txt", "\n".join(lines) + "\n")
    print("\n".join(lines))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
