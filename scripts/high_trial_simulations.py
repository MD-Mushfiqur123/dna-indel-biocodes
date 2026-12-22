#!/usr/bin/env python3
"""Run a bounded high-trial simulation refresh with baseline rollback.

The standard five-seed search statistics are unrelated to these simulations.
The prior simulation CSV/report bytes are preserved under results/pre_10h_baseline.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
BACKUP = RESULTS / "pre_10h_baseline" / "simulations"
LOG_DIR = RESULTS / "final_dance_jobs"
FILES = [
    "simulation_summary.csv", "simulation_report.md", "simulation_full_summary.csv",
    "simulation_full_report.md", "payload_simulation_summary.csv",
    "nearest_neighbor_check.json", "thermodynamics_status.json", "simulation_budget_audit.txt",
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_text(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + f".tmp.{os.getpid()}")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def atomic_copy(source: Path, destination: Path) -> None:
    temporary = destination.with_name(destination.name + f".tmp.{os.getpid()}")
    with source.open("rb") as src, temporary.open("wb") as dst:
        shutil.copyfileobj(src, dst)
        dst.flush()
        os.fsync(dst.fileno())
    os.replace(temporary, destination)


def restore() -> None:
    for name in FILES:
        source = BACKUP / name
        if source.exists():
            atomic_copy(source, RESULTS / name)
    readme_backup = BACKUP / "README.pre_high_trial.md"
    if readme_backup.exists():
        atomic_copy(readme_backup, ROOT / "README.md")


def run(command: list[str], env: dict[str, str], log: Path, timeout: int) -> tuple[int, str]:
    with log.open("w") as handle:
        try:
            completed = subprocess.run(command, cwd=ROOT, env=env, stdout=handle,
                                       stderr=subprocess.STDOUT, timeout=timeout, check=False)
            return completed.returncode, ""
        except subprocess.TimeoutExpired:
            return 124, f"timeout after {timeout}s"


def validate() -> dict:
    """Validate the new generator output, never the pre-refresh CSV bytes.

    With SIM_TRIALS=20000, the pilot generator emits 48 indel and 24 edit
    rows at 20,000 trials plus eight t=2 indel rows at 10,000.  With
    SIM_FULL_TRIALS=5000, the extended generator emits 30 indel rows at 5,000
    and ten radius-one edit rows at 250; payload points use 500 trials.
    """
    pilot = list(csv.DictReader((RESULTS / "simulation_summary.csv").open(newline="")))
    full = list(csv.DictReader((RESULTS / "simulation_full_summary.csv").open(newline="")))
    payload = list(csv.DictReader((RESULTS / "payload_simulation_summary.csv").open(newline="")))
    assert len(pilot) == 80, len(pilot)
    assert len(full) == 40, len(full)
    assert len(payload) == 9, len(payload)
    for rows in (pilot, full, payload):
        for row in rows:
            assert row["seed"] == "20261220", row
            trials = int(row["trials"])
            assert trials > 0
            assert int(row["corrected"]) + int(row["erasure"]) + int(row["silent_misdecode"]) == trials, row
    pilot_counts = Counter((int(row["trials"]), row["decoder_metric"]) for row in pilot)
    full_counts = Counter((int(row["trials"]), row["decoder_metric"]) for row in full)
    payload_counts = Counter(int(row["trials"]) for row in payload)
    expected_pilot = Counter({(20000, "indel"): 48, (20000, "edit"): 24, (10000, "indel"): 8})
    expected_full = Counter({(5000, "indel"): 30, (250, "edit"): 10})
    assert pilot_counts == expected_pilot, pilot_counts
    assert full_counts == expected_full, full_counts
    assert payload_counts == Counter({500: 9}), payload_counts

    # The generator records a canonical codebook digest in pilot/full rows.
    # Check every row whose codebook has a corresponding standard artifact;
    # synthetic random controls are generated in memory and have no file path.
    standard_paths = {
        "proposed_n8_t1": "data/codebook_n8_t1_strict.txt",
        "proposed_n10_t1": "data/codebook_n10_t1_strict.txt",
        "proposed_n10_t2": "data/codebook_n10_t2_strict.txt",
        "proposed_n12_t1": "data/codebook_n12_t1_strict.txt",
        "proposed_n12_t2": "data/codebook_n12_t2_strict.txt",
        "tenengolts_n8_t1": "data/baselines/tenengolts_n8_t1_strict.txt",
    }
    for row in pilot + full:
        name = row["codebook"].replace("_indel_decoder", "").replace("_edit_decoder", "")
        if name in standard_paths:
            expected = sha(ROOT / standard_paths[name])
            assert row.get("sha256") == expected, (row["codebook"], row.get("sha256"), expected)
    nearest = json.loads((RESULTS / "nearest_neighbor_check.json").read_text())
    assert nearest.get("status") == "PASS" and nearest.get("failures") == 0, nearest
    n8_hash = sha(ROOT / "data" / "codebook_n8_t1_strict.txt")
    n8_rows = [row for row in pilot if row["codebook"] == "proposed_n8_t1"]
    assert n8_rows and all(row["sha256"] == n8_hash for row in n8_rows)
    payload_trials = sorted(payload_counts)
    assert len(payload_trials) == 1
    pilot_t2_trials = sorted({int(row["trials"]) for row in pilot if int(row["t"]) == 2})
    assert len(pilot_t2_trials) == 1
    return {"pilot_rows": len(pilot), "full_rows": len(full), "payload_rows": len(payload),
            "n8_promoted_hash_match": n8_hash, "standard_codebook_hash_checks": "PASS",
            "pilot_trial_decoder_counts": {str(k): v for k, v in pilot_counts.items()},
            "full_trial_decoder_counts": {str(k): v for k, v in full_counts.items()},
            "pilot_t2_trials": pilot_t2_trials[0],
            "payload_trials": payload_trials[0], "nearest_neighbor": nearest["status"]}


def refresh_readme(details: dict) -> None:
    """Make the human-readable simulation scope match the validated CSVs."""
    path = ROOT / "README.md"
    text = path.read_text()
    start_marker = "The extended synthetic\nevaluation contains"
    end_marker = "Every manifest artifact receives"
    start = text.find(start_marker)
    end = text.find(end_marker, start + 1) if start >= 0 else -1
    if start < 0 or end < 0:
        raise ValueError("README simulation section markers not found")
    paragraph = f"""The extended synthetic
evaluation contains {details['full_rows']} channel rows and {details['payload_rows']} noisy-payload rows: 30 indel-decoder
points use {details['full_indel_trials']:,} trials, 10 full-edit radius-one diagnostics use {details['full_edit_trials']:,} trials, and
all nine payload points use {details['payload_trials']:,} trials per frame. Every Monte Carlo row uses seed
`20261220`. The separate 80-row pilot uses {details['pilot_trials']:,} trials for its indel/edit points
and {details['pilot_t2_trials']:,} trials for its t=2 indel points; the convergence diagnostic also
passes independent sampled-DP verification.
"""
    text = text[:start] + paragraph + text[end:]
    text = text.replace("SIM_TRIALS=10000 for the reported pilot scale",
                        "SIM_TRIALS=20000 for the reported pilot scale")
    text = text.replace("make simulate-full           # bounded extended channels and noisy payload frames",
                        "make simulate-full           # SIM_FULL_TRIALS=5000 SIM_PAYLOAD_TRIALS=500 for the reported extended scale")
    atomic_text(path, text)


def main() -> int:
    started = time.monotonic()
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    state = json.loads((RESULTS / "final_dance_state.json").read_text())
    remaining = float(state.get("target_wall_sec", 36000)) - max(0.0, time.monotonic() - float(state.get("start_monotonic", time.monotonic())))
    status_path = RESULTS / "final_dance_high_trial_status.json"
    if remaining < 1200:
        status = {"status": "DEFERRED", "reason": f"INSUFFICIENT_REMAINING_TIME remaining_sec={remaining:.3f}"}
        atomic_text(status_path, json.dumps(status, indent=2, sort_keys=True) + "\n")
        print(json.dumps(status), flush=True)
        return 0
    available = 0
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            available = int(line.split()[1]) * 1024
    if available < 1024 ** 3:
        status = {"status": "DEFERRED", "reason": f"INSUFFICIENT_MEM_AVAILABLE available={available}"}
        atomic_text(status_path, json.dumps(status, indent=2, sort_keys=True) + "\n")
        print(json.dumps(status), flush=True)
        return 0
    free_disk = shutil.disk_usage(ROOT).free
    if free_disk < 1024 ** 3:
        status = {"status": "DEFERRED", "reason": f"LESS_THAN_1_GiB_FREE_DISK free={free_disk}"}
        atomic_text(status_path, json.dumps(status, indent=2, sort_keys=True) + "\n")
        print(json.dumps(status), flush=True)
        return 0
    BACKUP.mkdir(parents=True, exist_ok=True)
    missing = [name for name in FILES
               if not (RESULTS / name).exists() and not (BACKUP / name).exists()]
    if not (ROOT / "README.md").exists():
        missing.append("README.md")
    if missing:
        status = {"status": "DEFERRED", "reason": f"MISSING_BASELINE_FILES {missing}"}
        atomic_text(status_path, json.dumps(status, indent=2, sort_keys=True) + "\n")
        print(json.dumps(status), flush=True)
        return 0
    # Write-once rollback baseline: a retry must never replace the original
    # pre-refresh bytes with output from a previous successful refresh.
    for name in FILES:
        source = RESULTS / name
        target = BACKUP / name
        if source.exists() and not target.exists():
            atomic_copy(source, target)
    readme_backup = BACKUP / "README.pre_high_trial.md"
    if not readme_backup.exists():
        atomic_copy(ROOT / "README.md", readme_backup)
    missing_backup = [name for name in FILES if not (BACKUP / name).exists()]
    if missing_backup:
        status = {"status": "DEFERRED", "reason": f"INCOMPLETE_BACKUP {missing_backup}"}
        atomic_text(status_path, json.dumps(status, indent=2, sort_keys=True) + "\n")
        print(json.dumps(status), flush=True)
        return 0
    baseline_hash_file = BACKUP / "baseline_hashes.sha256"
    if not baseline_hash_file.exists():
        hashes = [f"{sha(BACKUP / name)}  {name}" for name in FILES]
        atomic_text(baseline_hash_file, "\n".join(hashes) + "\n")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    pilot_log = LOG_DIR / "high_trial_pilot.log"
    full_log = LOG_DIR / "high_trial_full.log"
    try:
        rc, error = run([sys.executable, "src/simulate_dna_storage.py"],
                        dict(env, SIM_TRIALS="20000"), pilot_log, 1800)
        if rc != 0:
            raise RuntimeError(f"pilot simulation exit={rc} {error}")
        rc, error = run([sys.executable, "src/simulate_full.py"],
                        dict(env, SIM_FULL_TRIALS="5000", SIM_PAYLOAD_TRIALS="500"), full_log, 1800)
        if rc != 0:
            raise RuntimeError(f"full simulation exit={rc} {error}")
        details = validate()
        details.update({"status": "PASS", "seed": 20261220,
                        "pilot_trials": 20000, "full_indel_trials": 5000,
                        "full_edit_trials": 250, "payload_trials": 500,
                        "baseline_backup": str(BACKUP.relative_to(ROOT)),
                        "pilot_log": str(pilot_log.relative_to(ROOT)),
                        "full_log": str(full_log.relative_to(ROOT)),
                        "elapsed_sec": time.monotonic() - started,
                        "completed_utc": datetime.now(timezone.utc).isoformat()})
        refresh_readme(details)
        details["readme_updated"] = "PASS"
    except (OSError, ValueError, AssertionError, RuntimeError) as exc:
        restore()
        status = {"status": "DEFERRED_ROLLED_BACK", "reason": str(exc),
                  "pilot_log": str(pilot_log.relative_to(ROOT)), "full_log": str(full_log.relative_to(ROOT))}
        atomic_text(status_path, json.dumps(status, indent=2, sort_keys=True) + "\n")
        print(json.dumps(status), flush=True)
        return 0
    atomic_text(status_path, json.dumps(details, indent=2, sort_keys=True) + "\n")
    audit = ["HIGH_TRIAL_SIMULATION_AUDIT=PASS", f"PILOT_ROWS={details['pilot_rows']}",
             f"FULL_ROWS={details['full_rows']}", f"PAYLOAD_ROWS={details['payload_rows']}",
             f"PILOT_TRIAL_DECODER_COUNTS={details['pilot_trial_decoder_counts']}",
             f"FULL_TRIAL_DECODER_COUNTS={details['full_trial_decoder_counts']}",
             "SEEDS=['20261220']", f"NEAREST_NEIGHBOR={details['nearest_neighbor']}",
             f"N8_PROMOTED_HASH_MATCH=PASS {details['n8_promoted_hash_match']}",
             f"STANDARD_CODEBOOK_HASH_CHECKS={details['standard_codebook_hash_checks']}",
             f"README_UPDATED={details['readme_updated']}",
             f"BASELINE_BACKUP={BACKUP.relative_to(ROOT)}"]
    atomic_text(RESULTS / "simulation_budget_audit.txt", "\n".join(audit) + "\n")
    print(json.dumps(details, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
