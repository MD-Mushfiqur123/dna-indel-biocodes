#!/usr/bin/env python3
"""Reproducible search-matrix orchestrator; Python standard library only."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODE = os.environ.get("MODE", "pilot").lower()
SEEDS = [101] if MODE == "pilot" else [101, 202, 303, 404, 505]
LOG_FIELDS = "run_id,timestamp_utc,mode,n,t,metric,gc_mode,gc_min_pct,gc_max_pct,max_run,hairpin_stem,hairpin_loop,no_pal4,no_pal6,boundary_run,algo,seed,universe_size_V,codebook_size,rate_bits_per_nt,rate_quat,dual_upper_bound,packing_efficiency,runtime_sec,time_to_best_sec,peak_rss_mb,verified_status,sha256,output_path".split(",")
SUMMARY_FIELDS = "n,t,metric,gc_mode,label,seeds,best_codebook_size,mean_codebook_size,std_codebook_size,median_codebook_size,min_codebook_size,max_codebook_size,Tenengolts_size,gain_vs_Tenengolts_abs,gain_vs_Tenengolts_pct,dual_upper_bound,gap_to_dual,rate_bits_per_nt,mean_runtime_sec,mean_time_to_best_sec,peak_rss_mb_max,verify_status,output_path,sha256,dual_bound_label".split(",")
MANIFEST_FIELDS = "path,n,t,metric,gc_mode,gc_min_pct,gc_max_pct,max_run,hairpin_stem,hairpin_loop,no_pal4,no_pal6,boundary_run,forbid_motifs".split(",")

PRIMARY = [
    dict(label="strict", n=8, t=1, gc_mode="strict", out="data/codebook_n8_t1_strict.txt", pilot_sec=3, standard_sec=10),
    dict(label="bal45", n=9, t=1, gc_mode="bal45", out="data/codebook_n9_t1_bal45.txt", pilot_sec=3, standard_sec=10),
    dict(label="strict", n=10, t=1, gc_mode="strict", out="data/codebook_n10_t1_strict.txt", pilot_sec=3, standard_sec=10),
    dict(label="strict", n=11, t=1, gc_mode="strict", out="data/codebook_n11_t1_strict.txt", pilot_sec=3, standard_sec=10),
    dict(label="strict", n=12, t=1, gc_mode="strict", out="data/codebook_n12_t1_strict.txt", pilot_sec=6, standard_sec=20),
    dict(label="strict", n=10, t=2, gc_mode="strict", out="data/codebook_n10_t2_strict.txt", pilot_sec=6, standard_sec=20),
    dict(label="strict", n=12, t=2, gc_mode="strict", out="data/codebook_n12_t2_strict.txt", pilot_sec=15, standard_sec=40),
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_stats() -> dict[tuple[int, int], dict[str, str]]:
    path = ROOT / "results" / "search_space_stats.csv"
    if not path.exists():
        return {}
    with path.open(newline="") as f:
        return {(int(r["n"]), int(r["t"])): r for r in csv.DictReader(f)}


def dual_bound(stats: dict[tuple[int, int], dict[str, str]], n: int, t: int):
    row = stats.get((n, t))
    if not row:
        return None
    values = []
    for key in ("U_vol", "U_gc_stratified"):
        try:
            values.append(int(row[key]))
        except (ValueError, TypeError):
            pass
    return min(values) if values else None


def dual_bound_label(stats: dict[tuple[int, int], dict[str, str]], n: int, t: int) -> str:
    row = stats.get((n, t))
    if not row:
        return "NOT_COMPUTED"
    try:
        uniform = int(row["U_vol"])
    except (ValueError, TypeError):
        uniform = None
    try:
        stratified = int(row["U_gc_stratified"])
    except (ValueError, TypeError):
        stratified = None
    if uniform is None and stratified is None:
        return "NOT_COMPUTED"
    if uniform is not None and (stratified is None or uniform <= stratified):
        return "trivial uniform volume/dual bound"
    return "gc_stratified_sum_of_exact_rows"


def command_for(cfg: dict, seed: int, output: Path, seconds: float) -> list[str]:
    cmd = [str(ROOT / "bin" / "dna_indel_search"),
           "-n", str(cfg["n"]), "-t", str(cfg["t"]),
           "--metric", "indel", "--gc-mode", "bal" if cfg["gc_mode"] == "bal45" else "strict",
           "--gc-min", "45", "--gc-max", "55", "--max-run", "3",
           "--hairpin-stem", "3", "--hairpin-loop", "2",
           "--algo", "hybrid", "--seed", str(seed), "--time-limit", str(seconds),
           "--out", str(output), "--progress", str(output.with_suffix(".progress.csv")),
           "--self-check"]
    return cmd


def parse_result(text: str) -> dict[str, str]:
    lines = [line for line in text.splitlines() if line.startswith("RESULT ")]
    if not lines:
        raise RuntimeError(f"search returned no RESULT line: {text}")
    result = {}
    for token in lines[-1].split()[1:]:
        if "=" in token:
            key, value = token.split("=", 1)
            result[key] = value
    return result


def verify_artifact(path: Path, cfg: dict, digest: str) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(ROOT / "src" / "verify_codebook.py"),
           "--codebook", str(path), "--n", str(cfg["n"]), "--t", str(cfg["t"]),
           "--metric", "indel", "--gc-mode", cfg["gc_mode"],
           "--gc-min", "45", "--gc-max", "55", "--max-run", "3",
           "--hairpin-stem", "3", "--hairpin-loop", "2",
           "--expected-sha256", digest, "--dp-samples", "1000",
           "--cross-hybridization-samples", "0"]
    return subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)


def atomic_copy(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    shutil.copyfile(source, temporary)
    os.replace(temporary, destination)


def manifest_row(path: str, cfg: dict) -> dict[str, object]:
    return {
        "path": path, "n": cfg["n"], "t": cfg["t"], "metric": "indel",
        "gc_mode": cfg["gc_mode"], "gc_min_pct": 45, "gc_max_pct": 55,
        "max_run": 3, "hairpin_stem": 3, "hairpin_loop": 2,
        "no_pal4": 0, "no_pal6": 0, "boundary_run": 0, "forbid_motifs": "",
    }


def main() -> int:
    if MODE not in {"pilot", "standard", "deep"}:
        print("MODE must be pilot, standard, or deep", file=sys.stderr)
        return 2
    (ROOT / "checkpoints").mkdir(exist_ok=True)
    (ROOT / "results").mkdir(exist_ok=True)
    stats = read_stats()
    log_path = ROOT / "results" / "experiment_log.csv"
    with log_path.open("w", newline="") as f:
        csv.DictWriter(f, fieldnames=LOG_FIELDS, lineterminator="\n").writeheader()
    log_rows: list[dict[str, object]] = []
    completed: list[dict[str, object]] = []
    for cfg in PRIMARY:
        runs = []
        seconds = cfg["pilot_sec"] if MODE == "pilot" else cfg["standard_sec"]
        if MODE == "deep":
            seconds *= 4
        for seed in SEEDS:
            run_id = f"{MODE}_n{cfg['n']}_t{cfg['t']}_{cfg['label']}_seed{seed}"
            temporary = ROOT / "checkpoints" / f"{run_id}.txt"
            print(f"RUN {run_id} time_limit={seconds}s", flush=True)
            proc = subprocess.run(command_for(cfg, seed, temporary, seconds), cwd=ROOT,
                                  text=True, capture_output=True, timeout=seconds + 180)
            if proc.returncode != 0:
                print(proc.stdout, proc.stderr, file=sys.stderr)
                raise RuntimeError(f"search failed for {run_id}")
            result = parse_result(proc.stdout)
            digest = sha256(temporary)
            bound = dual_bound(stats, cfg["n"], cfg["t"])
            size = int(result["C"])
            row = {
                "run_id": run_id,
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "mode": MODE, "n": cfg["n"], "t": cfg["t"], "metric": "indel",
                "gc_mode": cfg["gc_mode"], "gc_min_pct": 45, "gc_max_pct": 55,
                "max_run": 3, "hairpin_stem": 3, "hairpin_loop": 2,
                "no_pal4": 0, "no_pal6": 0, "boundary_run": 0,
                "algo": "hybrid", "seed": seed,
                "universe_size_V": int(result["V"]), "codebook_size": size,
                "rate_bits_per_nt": result["rate2"], "rate_quat": result["rate4"],
                "dual_upper_bound": bound if bound is not None else "NOT_COMPUTED",
                "packing_efficiency": f"{size / bound:.12f}" if bound else "NOT_COMPUTED",
                "runtime_sec": result["runtime_sec"],
                "time_to_best_sec": result["time_to_best_sec"],
                "peak_rss_mb": result["peak_rss_mb"],
                "verified_status": "C_SELF_CHECK_PASS", "sha256": digest,
                "output_path": str(temporary.relative_to(ROOT)),
            }
            log_rows.append(row)
            runs.append((cfg, temporary, result, row))
            print(f"  V={result['V']} C={size} status={result['status']}", flush=True)
        best = max(runs, key=lambda item: (int(item[2]["C"]), -int(item[3]["seed"])))
        cfg, temporary, result, best_log_row = best
        digest = sha256(temporary)
        verified = verify_artifact(temporary, cfg, digest)
        if verified.returncode != 0:
            debug = Path("/tmp/debug_fail")
            debug.mkdir(parents=True, exist_ok=True)
            shutil.copy2(temporary, debug / temporary.name)
            print(verified.stdout, verified.stderr, file=sys.stderr)
            raise RuntimeError(f"independent verification failed for {temporary}")
        destination = ROOT / cfg["out"]
        atomic_copy(temporary, destination)
        best_log_row["verified_status"] = "PASS_INDEPENDENT"
        sizes = [int(item[2]["C"]) for item in runs]
        vt_text = stats.get((cfg["n"], cfg["t"]), {}).get("tenengolts_size", "NOT_APPLICABLE")
        try:
            vt = int(vt_text)
            gain_abs: object = sizes and max(sizes) - vt
            gain_pct: object = f"{100.0 * (max(sizes) - vt) / vt:.12f}" if vt else "NOT_APPLICABLE"
        except (ValueError, TypeError):
            vt = None
            gain_abs = "NOT_APPLICABLE"
            gain_pct = "NOT_APPLICABLE"
        bound = dual_bound(stats, cfg["n"], cfg["t"])
        if bound is not None and max(sizes) > bound:
            raise RuntimeError(f"constructed size exceeds certified bound for n={cfg['n']} t={cfg['t']}")
        summary = {
            "n": cfg["n"], "t": cfg["t"], "metric": "indel", "gc_mode": cfg["gc_mode"],
            "label": cfg["label"], "seeds": ";".join(str(s) for s in SEEDS),
            "best_codebook_size": max(sizes),
            "mean_codebook_size": f"{statistics.mean(sizes):.12f}",
            "std_codebook_size": f"{statistics.stdev(sizes) if len(sizes) > 1 else 0.0:.12f}",
            "median_codebook_size": f"{statistics.median(sizes):.12f}",
            "min_codebook_size": min(sizes), "max_codebook_size": max(sizes),
            "Tenengolts_size": vt if vt is not None else "NOT_APPLICABLE",
            "gain_vs_Tenengolts_abs": gain_abs, "gain_vs_Tenengolts_pct": gain_pct,
            "dual_upper_bound": bound if bound is not None else "NOT_COMPUTED",
            "dual_bound_label": dual_bound_label(stats, cfg["n"], cfg["t"]),
            "gap_to_dual": bound - max(sizes) if bound is not None else "NOT_COMPUTED",
            "rate_bits_per_nt": result["rate2"],
            "mean_runtime_sec": f"{statistics.mean(float(item[2]['runtime_sec']) for item in runs):.12f}",
            "mean_time_to_best_sec": f"{statistics.mean(float(item[2]['time_to_best_sec']) for item in runs):.12f}",
            "peak_rss_mb_max": max(float(item[2]["peak_rss_mb"]) for item in runs),
            "verify_status": "PASS_INDEPENDENT", "output_path": cfg["out"],
            "sha256": sha256(destination),
        }
        completed.append(summary)
        print(f"PROMOTED {cfg['out']} C={max(sizes)} independent=PASS", flush=True)
    with log_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=LOG_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(log_rows)
    with (ROOT / "results" / "best_summary.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=SUMMARY_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(completed)
    manifest = [manifest_row(item["output_path"], item) for item in completed]
    # Add the pure Tenengolts baselines that were actually generated.
    for (n, t), row in stats.items():
        if t != 1:
            continue
        label = "bal45" if row["gc_mode"] == "bal45" else "strict"
        path = ROOT / "data" / "baselines" / f"tenengolts_n{n}_t1_{label}.txt"
        if path.exists():
            cfg = dict(n=n, t=1, gc_mode=row["gc_mode"])
            manifest.append(manifest_row(str(path.relative_to(ROOT)), cfg))
    with (ROOT / "data" / "codebooks.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(manifest)
    status = {
        "mode": MODE, "completed": len(completed), "total_primary": len(PRIMARY),
        "seeds": SEEDS, "deferred": [], "status": "PILOT_COMPLETE" if MODE == "pilot" else "STANDARD_COMPLETE",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
    }
    (ROOT / "results" / "matrix_status.json").write_text(json.dumps(status, indent=2) + "\n")
    print(f"MATRIX {MODE} COMPLETE: {len(completed)} primary tuples", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
