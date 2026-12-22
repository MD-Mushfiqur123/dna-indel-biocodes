#!/usr/bin/env python3
"""Final local audits, figure refresh, and verified archive creation."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
STATE = RESULTS / "final_dance_state.json"


def run(command: list[str], log: Path, env: dict[str, str] | None = None) -> int:
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w") as handle:
        completed = subprocess.run(command, cwd=ROOT, env=env, stdout=handle,
                                   stderr=subprocess.STDOUT, check=False)
    print(f"COMMAND {' '.join(command)} EXIT={completed.returncode} LOG={log}")
    return completed.returncode


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path: Path, value: dict) -> None:
    temporary = path.with_name(path.name + f".tmp.{os.getpid()}")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        handle.write(json.dumps(value, indent=2, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def reconcile_campaign_state() -> None:
    """Derive campaign status from records, not a generic driver label."""
    from deep_search_driver import job_sets

    state = json.loads(STATE.read_text())
    records = {record["run_id"]: record for record in state.get("job_records", [])}
    accepted = {"VERIFIED_LARGER_DEEP_ARTIFACT", "VERIFIED_NOT_LARGER",
                "VERIFIED_LARGER_NOT_REGISTERED"}
    deferrals = {"DEFERRED", "DEFERRED_VERIFICATION"}
    summary = {}
    for set_name, key in (("phase2", "phase2_status"), ("phase3", "phase3_status"),
                          ("soak", "soak_status")):
        selected = job_sets()[set_name]
        selected_records = [records.get(item["run_id"]) for item in selected]
        missing = [item["run_id"] for item, record in zip(selected, selected_records) if record is None]
        if set_name == "soak" and state.get("soak_trimmed"):
            status = "TRIMMED_WITH_DEFERRALS"
        elif missing:
            status = ("FAST_FORWARDED" if state.get("phase6_status") ==
                      "FAST_FORWARD_REMAINING_LT_55_MINUTES" else "INCOMPLETE")
        elif any(record["status"] in deferrals for record in selected_records):
            status = "COMPLETE_WITH_DEFERRALS"
        elif any(record["status"] not in accepted for record in selected_records):
            status = "COMPLETE_WITH_FAILURES"
        else:
            status = "COMPLETE"
        state[key] = status
        summary[set_name] = {"status": status, "jobs": len(selected),
                             "recorded": len(selected) - len(missing), "missing": missing}
    high_trial_path = RESULTS / "final_dance_high_trial_status.json"
    if high_trial_path.exists():
        state["high_trial_status"] = json.loads(high_trial_path.read_text())
    state["campaign_job_summary"] = summary
    state["last_state_update_utc"] = datetime.now(timezone.utc).isoformat()
    atomic_json(STATE, state)


def backup_figures() -> None:
    for name in ("figures", "figures_regenerated"):
        source = RESULTS / name
        destination = RESULTS / "pre_10h_baseline" / name
        destination.mkdir(parents=True, exist_ok=True)
        for path in source.glob("*.svg"):
            target = destination / path.name
            if not target.exists():
                shutil.copy2(path, target)


def figure_audit() -> dict:
    records = []
    for directory in ("figures", "figures_regenerated"):
        for path in sorted((RESULTS / directory).glob("*.svg")):
            ET.parse(path)
            records.append({"path": str(path.relative_to(ROOT)), "sha256": sha(path)})
    backup = []
    for path in sorted((RESULTS / "pre_10h_baseline").glob("figures*/*.svg")):
        backup.append({"path": str(path.relative_to(ROOT)), "sha256": sha(path)})
    report = {"status": "PASS", "figures": records, "archived_baseline_figures": backup}
    atomic_json(RESULTS / "final_dance_figure_audit.json", report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-package", action="store_true")
    args = parser.parse_args()
    statuses: dict[str, object] = {"started_utc": datetime.now(timezone.utc).isoformat()}
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")

    rc = run([sys.executable, "scripts/finalize_dual_bounds.py"],
             RESULTS / "final_dance_jobs" / "finalize_dual_bounds.log", env)
    statuses["dual_bounds"] = rc
    if rc != 0:
        atomic_json(RESULTS / "final_dance_finalization_status.json", statuses)
        return rc

    deep_manifest = ROOT / "data" / "deep" / "deep_codebooks.csv"
    if deep_manifest.exists():
        import csv
        with deep_manifest.open(newline="") as handle:
            deep_rows = list(csv.DictReader(handle))
        manifest_files = {row["path"] for row in deep_rows}
        actual_files = {path.relative_to(ROOT).as_posix() for path in (ROOT / "data" / "deep").glob("*.txt")}
        if manifest_files != actual_files:
            statuses["deep_verification"] = "DEEP_MANIFEST_FILE_SET_MISMATCH"
            atomic_json(RESULTS / "final_dance_finalization_status.json", statuses)
            return 1
        rc = run([sys.executable, "src/verify_codebook.py", "--manifest", str(deep_manifest),
                  "--checksums", str(ROOT / "data" / "deep" / "checksums.sha256"),
                  "--report", str(RESULTS / "deep_verification_report.txt")],
                 RESULTS / "final_dance_jobs" / "deep_verification.log", env)
        statuses["deep_verification"] = rc
        if rc != 0:
            atomic_json(RESULTS / "final_dance_finalization_status.json", statuses)
            return rc
    else:
        statuses["deep_verification"] = "NO_DEEP_ARTIFACTS"

    reconcile_campaign_state()
    statuses["job_reconciliation"] = "PASS"
    rc = run([sys.executable, "scripts/check_final_scopes.py"],
             RESULTS / "final_dance_jobs" / "final_scope_checks.log", env)
    statuses["final_scope_checks"] = rc
    if rc != 0:
        atomic_json(RESULTS / "final_dance_finalization_status.json", statuses)
        return rc
    rc = run([sys.executable, "scripts/reconcile_final.py"],
             RESULTS / "final_dance_jobs" / "final_reconciliation.log", env)
    statuses["final_reconciliation"] = rc
    if rc != 0:
        atomic_json(RESULTS / "final_dance_finalization_status.json", statuses)
        return rc

    # Re-run the complete C/Python/adversarial test suite after all campaign
    # edits and before any release artifact is frozen.
    rc = run(["make", "test"], RESULTS / "final_dance_jobs" / "final_tests.log", env)
    statuses["tests"] = rc
    if rc != 0:
        atomic_json(RESULTS / "final_dance_finalization_status.json", statuses)
        return rc

    backup_figures()
    rc = run([sys.executable, "src/generate_figures.py"],
             RESULTS / "final_dance_jobs" / "final_figures.log",
             dict(env, FIGURE_DIR="results/figures"))
    statuses["figures"] = rc
    if rc == 0:
        rc = run([sys.executable, "src/generate_figures.py"],
                 RESULTS / "final_dance_jobs" / "final_figures_regenerated.log",
                 dict(env, FIGURE_DIR="results/figures_regenerated"))
        statuses["figures_regenerated"] = rc
    if rc != 0:
        atomic_json(RESULTS / "final_dance_finalization_status.json", statuses)
        return rc
    statuses["figure_audit"] = figure_audit()["status"]

    rc = run(["make", "checksums"], RESULTS / "final_dance_jobs" / "final_checksums.log", env)
    statuses["checksums"] = rc
    if rc == 0:
        rc = run(["make", "verify"], RESULTS / "final_dance_jobs" / "final_verify.log", env)
        statuses["verify"] = rc
    if rc != 0:
        atomic_json(RESULTS / "final_dance_finalization_status.json", statuses)
        return rc
    rc = run([sys.executable, "src/generate_metrics_tex.py"],
             RESULTS / "final_dance_jobs" / "final_metrics.log", env)
    statuses["metrics"] = rc
    if rc == 0:
        rc = run([sys.executable, "src/lint_latex.py"],
                 RESULTS / "final_dance_jobs" / "final_latex.log", env)
        statuses["latex"] = rc
    if rc == 0:
        rc = run(["make", "audit"], RESULTS / "final_dance_jobs" / "final_audit.log", env)
        statuses["audit"] = rc
    if rc != 0:
        atomic_json(RESULTS / "final_dance_finalization_status.json", statuses)
        return rc

    if not args.no_package:
        archive = ROOT / "dna-indel-biocodes-final-dance-verified.tar.gz"
        state = json.loads(STATE.read_text())
        state["phase4_status"] = "COMPLETE"
        state["current_phase"] = "phase6"
        state["phase6_status"] = "COMPLETE"
        state["final_dance_archive_path"] = archive.name
        state["last_state_update_utc"] = datetime.now(timezone.utc).isoformat()
        # Freeze the state before hashing so the archived copy and the live
        # workspace have identical bytes.  Failure below removes the candidate.
        atomic_json(STATE, state)
        rc = run([sys.executable, "scripts/package_final_dance.py"],
                 Path("/home/user/final_dance_package_driver.log"), env)
        statuses["package"] = rc
        if rc == 0:
            verification_log = Path("/home/user/final_dance_archive_verification.log")
            rc = run([sys.executable, "scripts/verify_release_archive.py",
                      "--archive", str(archive), "--manifest", "results/final_dance_release_files.sha256",
                      "--tarball-hash", "results/final_dance_release_tarball.sha256"],
                     verification_log, env)
            # Keep a convenience copy outside the archived manifest as well.
            shutil.copyfile(verification_log, RESULTS / "final_dance_archive_verification.log")
            statuses["archive_verification"] = rc
            if rc == 0:
                hash_file = ROOT / "results" / "final_dance_release_tarball.sha256"
                statuses["archive_sha256"] = hash_file.read_text().split(None, 1)[0]
                statuses["archive_size_bytes"] = archive.stat().st_size
        if rc != 0:
            failed_state = json.loads(STATE.read_text())
            failed_state["current_phase"] = "phase6"
            failed_state["phase6_status"] = "FAILED"
            failed_state["final_dance_error"] = f"package_or_archive_verification_exit={rc}"
            failed_state["last_state_update_utc"] = datetime.now(timezone.utc).isoformat()
            atomic_json(STATE, failed_state)
            for path in (archive, ROOT / "results" / "final_dance_release_tarball.sha256"):
                try:
                    path.unlink()
                except FileNotFoundError:
                    pass
            statuses["failure_stage"] = "package_or_archive_verification"
            atomic_json(RESULTS / "final_dance_finalization_status.json", statuses)
            return rc
    if args.no_package:
        state = json.loads(STATE.read_text())
        state["phase4_status"] = "COMPLETE"
        state["last_state_update_utc"] = datetime.now(timezone.utc).isoformat()
        atomic_json(STATE, state)
    atomic_json(RESULTS / "final_dance_finalization_status.json", statuses)
    print("FINAL_DANCE_FINALIZATION=PASS" if not args.no_package else "FINAL_DANCE_FINALIZATION_AUDITS_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
