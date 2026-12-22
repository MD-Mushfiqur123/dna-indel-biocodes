#!/usr/bin/env python3
"""Targeted, guarded deep searches with independent larger-only handling.

This driver never calls the unsafe untargeted matrix driver.  Standard
five-seed incumbents and best_summary statistics are not overwritten by deep
runs.  A strictly larger verified candidate is registered as a separate deep
artifact; all other candidates remain raw evidence under results/.
"""
from __future__ import annotations

import argparse
import csv
import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE_PATH = ROOT / "results" / "final_dance_state.json"
CANDIDATE_DIR = ROOT / "results" / "final_dance_candidates"
JOB_LOG_DIR = ROOT / "results" / "final_dance_jobs"
DEEP_DIR = ROOT / "data" / "deep"
DEEP_SUMMARY = ROOT / "results" / "deep_search_summary.csv"
MAX_RSS_MIB = 1177.6
CSR_LIMIT_MIB = 700.0
DISK_CAP = 4 * 1024 ** 3
OWNERSHIP_PHRASE = "exact deletion-ball ownership/disjointness check"

PRIMARY = [
    dict(label="strict", n=8, t=1, metric="indel", gc_mode="strict", path="data/codebook_n8_t1_strict.txt"),
    dict(label="bal45", n=9, t=1, metric="indel", gc_mode="bal45", path="data/codebook_n9_t1_bal45.txt"),
    dict(label="strict", n=10, t=1, metric="indel", gc_mode="strict", path="data/codebook_n10_t1_strict.txt"),
    dict(label="strict", n=11, t=1, metric="indel", gc_mode="strict", path="data/codebook_n11_t1_strict.txt"),
    dict(label="strict", n=12, t=1, metric="indel", gc_mode="strict", path="data/codebook_n12_t1_strict.txt"),
    dict(label="strict", n=10, t=2, metric="indel", gc_mode="strict", path="data/codebook_n10_t2_strict.txt"),
    dict(label="strict", n=12, t=2, metric="indel", gc_mode="strict", path="data/codebook_n12_t2_strict.txt"),
]


def job(run_id, phase, n, t, seconds, algo="hybrid", seed=606, metric="indel",
        gc_mode="strict", label=None, incumbent=None, register=False):
    return dict(run_id=run_id, phase=phase, n=n, t=t, metric=metric,
                gc_mode=gc_mode, gc_min_pct=45, gc_max_pct=55, max_run=3,
                hairpin_stem=3, hairpin_loop=2, no_pal4=0, no_pal6=0,
                boundary_run=0, algo=algo, seed=seed, seconds=seconds,
                label=label or gc_mode, incumbent=incumbent, register=register)


def job_sets() -> dict[str, list[dict]]:
    primary = {(p["n"], p["t"], p["gc_mode"]): p for p in PRIMARY}
    def pjob(n, t, seconds, seed, algo="hybrid", gc_mode="strict"):
        p = primary[(n, t, gc_mode)]
        return job(f"deep_n{n}_t{t}_{gc_mode}_{algo}_s{seed}_{seconds}s", "phase2",
                   n, t, seconds, algo, seed, gc_mode=gc_mode, label=p["label"],
                   incumbent=p["path"], register=True)
    phase2 = [
        job("smoke_n8_t3_hybrid_s606_5s", "phase2", 8, 3, 5, seed=606, register=True),
        job("smoke_n9_t3_bal45_hybrid_s607_10s", "phase2", 9, 3, 10, seed=607,
            gc_mode="bal45", label="bal45", register=True),
        job("smoke_n10_t3_hybrid_s608_15s", "phase2", 10, 3, 15, seed=608, register=True),
        pjob(8, 1, 120, 606), pjob(9, 1, 120, 607, gc_mode="bal45"),
        pjob(10, 1, 120, 608), pjob(11, 1, 240, 609),
        pjob(12, 1, 300, 610), pjob(10, 2, 120, 611), pjob(12, 2, 300, 612),
    ]
    phase3 = [
        job("deep_n8_t3_hybrid_s701_60s", "phase3", 8, 3, 60, seed=701, register=True),
        job("deep_n10_t3_hybrid_s702_120s", "phase3", 10, 3, 120, seed=702, register=True),
        job("deep_n11_t3_hybrid_s703_180s", "phase3", 11, 3, 180, seed=703, register=True),
        job("deep_n12_t3_hybrid_s704_300s", "phase3", 12, 3, 300, seed=704, register=True),
        job("deep_A10_random_n10_s705_60s", "phase3", 10, 1, 60, algo="random", seed=705,
            label="A10_random", incumbent="data/ablations/A10_random_n10.txt", register=True),
        job("deep_A10_runaware_n10_s706_60s", "phase3", 10, 1, 60, algo="runaware", seed=706,
            label="A10_runaware", incumbent="data/ablations/A10_runaware_n10.txt", register=True),
        job("deep_A10_random_n12_s707_120s", "phase3", 12, 1, 120, algo="random", seed=707,
            label="A10_random", incumbent="data/ablations/A10_random_n12.txt", register=True),
        job("deep_A10_runaware_n12_s708_120s", "phase3", 12, 1, 120, algo="runaware", seed=708,
            label="A10_runaware", incumbent="data/ablations/A10_runaware_n12.txt", register=True),
    ]
    soak = [
        pjob(8, 1, 1800, 801), pjob(9, 1, 1800, 802, gc_mode="bal45"),
        pjob(10, 1, 1800, 803), pjob(11, 1, 1800, 804),
        pjob(12, 1, 3600, 805), pjob(10, 2, 1800, 806),
        pjob(12, 2, 3600, 807),
        job("soak_n8_t3_hybrid_s808_1800s", "phase3", 8, 3, 1800, seed=808, register=True),
        job("soak_n10_t3_hybrid_s809_1800s", "phase3", 10, 3, 1800, seed=809, register=True),
        job("soak_n11_t3_hybrid_s810_1800s", "phase3", 11, 3, 1800, seed=810, register=True),
        job("soak_n12_t3_hybrid_s811_3600s", "phase3", 12, 3, 3600, seed=811, register=True),
        job("soak_A10_random_n12_s812_1800s", "phase3", 12, 1, 1800, algo="random", seed=812,
            label="A10_random", incumbent="data/ablations/A10_random_n12.txt", register=True),
        job("soak_A10_runaware_n12_s813_1800s", "phase3", 12, 1, 1800, algo="runaware", seed=813,
            label="A10_runaware", incumbent="data/ablations/A10_runaware_n12.txt", register=True),
    ]
    # Give soak jobs distinct run IDs without changing their exact parameters.
    for item in soak:
        item["phase"] = "phase3"
        if item["run_id"].startswith("deep_"):
            item["run_id"] = "soak_" + item["run_id"][5:]
    return {"phase2": phase2, "phase3": phase3, "soak": soak, "all": phase2 + phase3 + soak}


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_write(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + f".tmp.{os.getpid()}")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def read_state() -> dict:
    return json.loads(STATE_PATH.read_text())


def derive_set_status(state: dict, set_name: str, selected: list[dict]) -> str:
    """Derive a set status from actual job records, never a blanket label."""
    records = {record.get("run_id"): record for record in state.get("job_records", [])}
    selected_records = [records.get(item["run_id"]) for item in selected]
    missing = [item["run_id"] for item, record in zip(selected, selected_records)
               if record is None]
    if set_name == "soak" and state.get("soak_trimmed"):
        return "TRIMMED_WITH_DEFERRALS"
    if missing:
        if state.get("phase6_status") == "FAST_FORWARD_REMAINING_LT_55_MINUTES":
            return "FAST_FORWARDED"
        return "INCOMPLETE"
    accepted = {"VERIFIED_LARGER_DEEP_ARTIFACT", "VERIFIED_NOT_LARGER",
                "VERIFIED_LARGER_NOT_REGISTERED"}
    deferrals = {"DEFERRED", "DEFERRED_VERIFICATION"}
    if any(record["status"] in deferrals for record in selected_records):
        return "COMPLETE_WITH_DEFERRALS"
    if any(record["status"] not in accepted for record in selected_records):
        return "COMPLETE_WITH_FAILURES"
    return "COMPLETE"


def update_state(record: dict, phase: str | None = None) -> dict:
    state = read_state()
    started = float(state.get("start_monotonic", time.monotonic()))
    elapsed = max(0.0, time.monotonic() - started)
    state["elapsed_wall_sec"] = elapsed
    state["remaining_sec"] = max(0.0, float(state.get("target_wall_sec", 36000)) - elapsed)
    state["last_state_update_utc"] = datetime.now(timezone.utc).isoformat()
    state.setdefault("completed_jobs", [])
    if record.get("status") != "STARTED":
        if record["run_id"] not in state["completed_jobs"]:
            state["completed_jobs"].append(record["run_id"])
        state.setdefault("job_records", []).append(record)
        state.pop("active_job", None)
    else:
        state["active_job"] = record["run_id"]
    state.setdefault("deep_artifacts", [])
    if record.get("deep_artifact"):
        state["deep_artifacts"].append(record["deep_artifact"])
    state["max_combined_vm_hwm_mib"] = max(
        float(state.get("max_combined_vm_hwm_mib", 0.0)),
        float(record.get("peak_rss_mb", 0.0)), float(record.get("verify_peak_rss_mb", 0.0)))
    state["csr_status"] = "DISABLED_NO_CSR_ALLOCATION"
    state["disk_soft_cap_bytes"] = DISK_CAP
    if phase:
        state["current_phase"] = phase
        state[f"{phase}_status"] = "IN_PROGRESS"
    atomic_write(STATE_PATH, json.dumps(state, indent=2, sort_keys=True) + "\n")
    return state


def mem_available() -> int:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    return 0


def campaign_disk_usage() -> int:
    total = 0
    for base in (CANDIDATE_DIR, JOB_LOG_DIR, DEEP_DIR):
        if base.exists():
            for path in base.rglob("*"):
                if path.is_file():
                    try:
                        total += path.stat().st_size
                    except OSError:
                        pass
    return total


def estimate_search_bytes(j: dict) -> int:
    # Conservative working-set estimate, including the independent self-check.
    stats_path = ROOT / "results" / "search_space_stats.csv"
    v = 0
    if stats_path.exists():
        with stats_path.open(newline="") as handle:
            for row in csv.DictReader(handle):
                if int(row["n"]) == j["n"] and int(row["t"]) == j["t"] and row["gc_mode"] == j["gc_mode"]:
                    try:
                        v = int(row["after_all_V"])
                    except ValueError:
                        pass
    if not v:
        v = 4 ** j["n"]
    if j["metric"] == "edit":
        y = 4 ** (j["n"] - 1) + 4 ** j["n"] + 4 ** (j["n"] + 1)
    else:
        y = 4 ** (j["n"] - j["t"])
    return 22 * v + 8 * y + 128 * 1024 ** 2


def resource_deferral(j: dict, verification: bool = False, candidate_size: int = 0) -> str | None:
    if not verification:
        estimate = estimate_search_bytes(j)
    else:
        n, t = j["n"], j["t"]
        if j["metric"] == "edit":
            ball_ops = 1 + 2 * n + 3 * n + 4 * (n + 1)
        else:
            ball_ops = n if t == 1 else (n * (n - 1) // 2 if t == 2 else n * (n - 1) * (n - 2) // 6)
        estimate = 256 * 1024 ** 2 + candidate_size * ball_ops * 100
    available = mem_available()
    if available < estimate + 128 * 1024 ** 2:
        return f"INSUFFICIENT_MEM_AVAILABLE required_estimate={estimate} available={available}"
    if estimate > int(MAX_RSS_MIB * 1024 ** 2):
        return f"WORKING_SET_EXCEEDS_1177.6_MiB estimate={estimate}"
    # CSR is not allocated by this engine.  Keep the guard explicit for any
    # future CSR estimate: it is disabled above 700 MiB or the campaign cap.
    csr_estimate = 0
    if csr_estimate + estimate > CSR_LIMIT_MIB * 1024 ** 2 or estimate > MAX_RSS_MIB * 1024 ** 2:
        pass  # csr=DISABLED is recorded in every search RESULT line.
    if campaign_disk_usage() + 64 * 1024 ** 2 > DISK_CAP:
        return "DISK_SOFT_CAP_4_GB_WOULD_BE_EXCEEDED"
    if shutil.disk_usage(ROOT).free < 1024 ** 3:
        return "LESS_THAN_1_GiB_FREE_DISK"
    return None


def parse_result(text: str) -> dict:
    lines = [line for line in text.splitlines() if line.startswith("RESULT ")]
    if not lines:
        raise ValueError("search returned no RESULT line")
    result = {}
    for token in lines[-1].split()[1:]:
        if "=" in token:
            key, value = token.split("=", 1)
            result[key] = value
    return result


def run_logged(command: list[str], log_path: Path, timeout: float) -> tuple[int, str]:
    with log_path.open("w") as handle:
        try:
            completed = subprocess.run(command, cwd=ROOT, stdout=handle,
                                       stderr=subprocess.STDOUT, timeout=timeout,
                                       check=False)
            return completed.returncode, ""
        except subprocess.TimeoutExpired as exc:
            return 124, f"subprocess timeout after {timeout:.3f}s"


def verify_candidate(j: dict, candidate: Path, report: Path) -> tuple[dict, str]:
    command = [sys.executable, str(ROOT / "src" / "verify_codebook.py"),
               "--codebook", str(candidate), "--n", str(j["n"]), "--t", str(j["t"]),
               "--metric", j["metric"], "--gc-mode", "bal45" if j["gc_mode"] == "bal45" else "strict",
               "--gc-min", str(j["gc_min_pct"]), "--gc-max", str(j["gc_max_pct"]),
               "--max-run", str(j["max_run"]), "--hairpin-stem", str(j["hairpin_stem"]),
               "--hairpin-loop", str(j["hairpin_loop"]), "--dp-samples", "50000",
               "--cross-hybridization-samples", "50000", "--report", str(report)]
    if j["no_pal4"]:
        command.append("--no-pal4")
    if j["no_pal6"]:
        command.append("--no-pal6")
    if j["boundary_run"]:
        command += ["--boundary-run", str(j["boundary_run"])]
    log = report.with_suffix(".log")
    rc, error = run_logged(command, log, 900)
    text = log.read_text() if log.exists() else ""
    records = []
    for line in text.splitlines():
        if line.startswith("{"):
            try:
                records.append(json.loads(line))
            except ValueError:
                pass
    if rc != 0 or not records:
        return {"status": "VERIFICATION_FAIL", "error": error or f"verifier exit {rc}"}, text
    record = records[-1]
    if record.get("status") != "PASS":
        return {"status": "VERIFICATION_FAIL", "error": record.get("errors", "not PASS")}, text
    if OWNERSHIP_PHRASE not in str(record.get("ownership_check", "")):
        return {"status": "VERIFICATION_FAIL", "error": "required ownership-check phrase missing"}, text
    if not record.get("dp_mode"):
        return {"status": "VERIFICATION_FAIL", "error": "dp_mode missing"}, text
    return record, text


def register_deep(j: dict, candidate: Path, verification: dict, incumbent_size: int) -> dict | None:
    DEEP_DIR.mkdir(parents=True, exist_ok=True)
    destination = DEEP_DIR / f"{j['run_id']}.txt"
    digest = sha(candidate)
    if verification.get("sha256") != digest:
        raise RuntimeError("verified candidate hash does not match registered bytes")
    if destination.exists() and sha(destination) != digest:
        raise RuntimeError(f"deep destination collision: {destination}")
    temporary = destination.with_name(destination.name + f".tmp.{os.getpid()}")
    shutil.copyfile(candidate, temporary)
    with temporary.open("rb") as handle:
        os.fsync(handle.fileno())
    os.replace(temporary, destination)
    if sha(destination) != digest:
        raise RuntimeError(f"deep destination hash mismatch: {destination}")
    # Deep artifacts have their own manifest; the standard 42-row codebooks
    # manifest and its manuscript scopes remain unchanged.
    manifest = DEEP_DIR / "deep_codebooks.csv"
    fields = ["path", "n", "t", "metric", "gc_mode", "gc_min_pct", "gc_max_pct",
              "max_run", "hairpin_stem", "hairpin_loop", "no_pal4", "no_pal6",
              "boundary_run", "forbid_motifs"]
    rows = []
    if manifest.exists():
        with manifest.open(newline="") as handle:
            rows = list(csv.DictReader(handle))
    relative = str(destination.relative_to(ROOT))
    rows = [row for row in rows if row["path"] != relative]
    rows.append({"path": relative, "n": j["n"], "t": j["t"], "metric": j["metric"],
                 "gc_mode": j["gc_mode"], "gc_min_pct": j["gc_min_pct"], "gc_max_pct": j["gc_max_pct"],
                 "max_run": j["max_run"], "hairpin_stem": j["hairpin_stem"],
                 "hairpin_loop": j["hairpin_loop"], "no_pal4": j["no_pal4"],
                 "no_pal6": j["no_pal6"], "boundary_run": j["boundary_run"], "forbid_motifs": ""})
    temporary = manifest.with_name(manifest.name + f".tmp.{os.getpid()}")
    with temporary.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader(); writer.writerows(rows)
        handle.flush(); os.fsync(handle.fileno())
    os.replace(temporary, manifest)
    # The main checksum set covers every data text artifact, including deep
    # ones, while the main verification manifest remains the standard scope.
    checksum_lines = []
    for path in sorted((ROOT / "data").rglob("*.txt")):
        checksum_lines.append(f"{sha(path)}  {path.relative_to(ROOT).as_posix()}")
    atomic_write(ROOT / "data" / "checksums.sha256", "\n".join(checksum_lines) + "\n")
    deep_checksum_lines = [f"{sha(path)}  {path.relative_to(ROOT).as_posix()}"
                           for path in sorted(DEEP_DIR.rglob("*.txt"))]
    atomic_write(DEEP_DIR / "checksums.sha256", "\n".join(deep_checksum_lines) + "\n")
    fields_deep = ["run_id", "mode", "n", "t", "metric", "gc_mode", "label", "seed",
                   "seconds", "codebook_size", "incumbent_size", "larger_than_incumbent",
                   "verified_status", "path", "sha256", "dp_mode", "ownership_check"]
    row = {"run_id": j["run_id"], "mode": "deep", "n": j["n"], "t": j["t"],
           "metric": j["metric"], "gc_mode": j["gc_mode"], "label": j["label"],
           "seed": j["seed"], "seconds": j["seconds"], "codebook_size": verification["codeword_count"],
           "incumbent_size": incumbent_size, "larger_than_incumbent": int(verification["codeword_count"] > incumbent_size),
           "verified_status": "PASS", "path": relative, "sha256": digest,
           "dp_mode": verification["dp_mode"], "ownership_check": verification["ownership_check"]}
    existing = []
    if DEEP_SUMMARY.exists():
        with DEEP_SUMMARY.open(newline="") as handle:
            existing = list(csv.DictReader(handle))
    existing = [item for item in existing if item["run_id"] != j["run_id"]]
    existing.append(row)
    temporary = DEEP_SUMMARY.with_name(DEEP_SUMMARY.name + f".tmp.{os.getpid()}")
    with temporary.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields_deep, lineterminator="\n")
        writer.writeheader(); writer.writerows(existing)
        handle.flush(); os.fsync(handle.fileno())
    os.replace(temporary, DEEP_SUMMARY)
    return {"run_id": j["run_id"], "path": relative, "sha256": digest,
            "size": verification["codeword_count"], "incumbent_size": incumbent_size,
            "dp_mode": verification["dp_mode"], "mode": "deep"}


def execute(j: dict) -> dict:
    started = time.monotonic()
    record = {"run_id": j["run_id"], "phase": j["phase"], "status": "RUNNING",
              "started_utc": datetime.now(timezone.utc).isoformat(), "config": j}
    CANDIDATE_DIR.mkdir(parents=True, exist_ok=True)
    JOB_LOG_DIR.mkdir(parents=True, exist_ok=True)
    candidate = CANDIDATE_DIR / f"{j['run_id']}.txt"
    progress = CANDIDATE_DIR / f"{j['run_id']}.progress.csv"
    search_log = JOB_LOG_DIR / f"{j['run_id']}.search.log"
    verify_report = JOB_LOG_DIR / f"{j['run_id']}.verification.txt"
    deferral = resource_deferral(j)
    if deferral:
        record.update(status="DEFERRED", reason=deferral, csr="DISABLED")
        return record
    command = [str(ROOT / "bin" / "dna_indel_search"), "-n", str(j["n"]), "-t", str(j["t"]),
               "--metric", j["metric"], "--gc-mode", "bal" if j["gc_mode"] == "bal45" else "strict",
               "--gc-min", str(j["gc_min_pct"]), "--gc-max", str(j["gc_max_pct"]),
               "--max-run", str(j["max_run"]), "--hairpin-stem", str(j["hairpin_stem"]),
               "--hairpin-loop", str(j["hairpin_loop"]), "--algo", j["algo"],
               "--seed", str(j["seed"]), "--time-limit", str(j["seconds"]),
               "--out", str(candidate), "--progress", str(progress), "--self-check",
               "--memory-limit-mib", "1100"]
    if j["no_pal4"]:
        command.append("--no-pal4")
    if j["no_pal6"]:
        command.append("--no-pal6")
    if j["boundary_run"]:
        command += ["--boundary-run", str(j["boundary_run"])]
    rc, error = run_logged(command, search_log, j["seconds"] + 90)
    text = search_log.read_text() if search_log.exists() else ""
    try:
        search = parse_result(text)
    except ValueError as exc:
        record.update(status="SEARCH_FAIL", error=str(exc), error_detail=error,
                      search_log=str(search_log.relative_to(ROOT)))
        return record
    record.update(search=search, peak_rss_mb=float(search.get("peak_rss_mb", 0.0)),
                  csr=search.get("csr", "DISABLED"), search_log=str(search_log.relative_to(ROOT)))
    if not candidate.exists():
        record.update(status="SEARCH_FAIL", error="search did not write candidate")
        return record
    deferral = resource_deferral(j, verification=True, candidate_size=int(search.get("C", "0")))
    if deferral:
        record.update(status="DEFERRED_VERIFICATION", reason=deferral)
        return record
    verification, verify_text = verify_candidate(j, candidate, verify_report)
    record["verification"] = verification
    record["verify_log"] = str(verify_report.relative_to(ROOT))
    if verification.get("status") != "PASS":
        record["status"] = "VERIFICATION_FAIL"
        return record
    incumbent = ROOT / j["incumbent"] if j["incumbent"] else None
    incumbent_size = len(incumbent.read_text().splitlines()) if incumbent and incumbent.exists() else 0
    candidate_size = int(verification["codeword_count"])
    record["incumbent_size"] = incumbent_size
    record["candidate_size"] = candidate_size
    record["larger_than_incumbent"] = candidate_size > incumbent_size
    if not record["larger_than_incumbent"]:
        record["status"] = "VERIFIED_NOT_LARGER"
        return record
    if not j["register"]:
        record["status"] = "VERIFIED_LARGER_NOT_REGISTERED"
        return record
    try:
        artifact = register_deep(j, candidate, verification, incumbent_size)
        record["deep_artifact"] = artifact
        record["status"] = "VERIFIED_LARGER_DEEP_ARTIFACT"
    except (OSError, RuntimeError, ValueError) as exc:
        record["status"] = "VERIFIED_LARGER_REGISTRATION_FAIL"
        record["error"] = str(exc)
    record["elapsed_sec"] = time.monotonic() - started
    return record


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set", choices=["phase2", "phase3", "soak", "all"], default="phase2")
    parser.add_argument("--only", nargs="*")
    args = parser.parse_args()
    for directory in (CANDIDATE_DIR, JOB_LOG_DIR, DEEP_DIR):
        directory.mkdir(parents=True, exist_ok=True)
    lock_path = ROOT / "results" / "final_dance_driver.lock"
    with lock_path.open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("DRIVER_ALREADY_RUNNING", file=sys.stderr)
            return 2
        state = read_state()
        completed = set(state.get("completed_jobs", []))
        selected = job_sets()[args.set]
        if args.only:
            selected = [j for j in selected if j["run_id"] in args.only]
        current_phase = args.set if args.set != "all" else "phase2"
        fast_forward = False
        for j in selected:
            if j["run_id"] in completed:
                print(f"SKIP_ALREADY_RECORDED {j['run_id']}", flush=True)
                continue
            state = read_state()
            remaining = float(state.get("remaining_sec", 0.0))
            available_search = remaining - 3300 - 900
            if remaining < 3300 or available_search < 60:
                state["current_phase"] = "phase6"
                state["phase6_status"] = "FAST_FORWARD_REMAINING_LT_55_MINUTES"
                atomic_write(STATE_PATH, json.dumps(state, indent=2, sort_keys=True) + "\n")
                print("FAST_FORWARD_PHASE6", flush=True)
                fast_forward = True
                break
            if j["seconds"] > available_search:
                j = dict(j)
                j["requested_seconds"] = j["seconds"]
                j["seconds"] = int(available_search)
            update_state({"run_id": j["run_id"], "phase": j["phase"],
                          "status": "STARTED", "peak_rss_mb": 0.0}, phase=j["phase"])
            record = execute(j)
            update_state(record)
            print(json.dumps({k: v for k, v in record.items() if k != "config"}, sort_keys=True), flush=True)
            completed.add(j["run_id"])
        state = read_state()
        if not fast_forward:
            sets = ["phase2", "phase3", "soak"] if args.set == "all" else [args.set]
            for set_name in sets:
                state[f"{set_name}_status"] = derive_set_status(
                    state, set_name, job_sets()[set_name])
            if args.set == "phase2":
                state["current_phase"] = "phase3"
            elif args.set in {"phase3", "soak", "all"}:
                state["current_phase"] = "phase4"
            summary = {}
            for set_name in ("phase2", "phase3", "soak"):
                selected = job_sets()[set_name]
                records = {record.get("run_id"): record
                           for record in state.get("job_records", [])}
                missing = [item["run_id"] for item in selected
                           if item["run_id"] not in records]
                summary[set_name] = {
                    "status": state.get(f"{set_name}_status"),
                    "jobs": len(selected), "recorded": len(selected) - len(missing),
                    "missing": missing,
                }
            state["campaign_job_summary"] = summary
            state["last_state_update_utc"] = datetime.now(timezone.utc).isoformat()
            atomic_write(STATE_PATH, json.dumps(state, indent=2, sort_keys=True) + "\n")
        print(f"DEEP_DRIVER_SET_{args.set.upper()}_COMPLETE", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
