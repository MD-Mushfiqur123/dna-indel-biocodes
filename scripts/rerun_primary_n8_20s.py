#!/usr/bin/env python3
"""Targeted five-seed, 20-second rerun of only the n=8,t=1 strict primary."""
from __future__ import annotations

import csv
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import matrix_driver as md

ROOT = md.ROOT
SEEDS = [101, 202, 303, 404, 505]
SECONDS = 20
MODE = "standard_20s"
OLD_PREFIX = "standard_n8_t1_strict_seed"
NEW_PREFIX = f"{MODE}_n8_t1_strict_seed"


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


def write_csv(path: Path, fields: list[str], rows: list[dict[str, object]]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    cfg = next(item for item in md.PRIMARY if item["n"] == 8 and item["t"] == 1 and item["label"] == "strict")
    stats = md.read_stats()
    destination = ROOT / cfg["out"]
    old_hash = md.sha256(destination)
    print(f"OLD_PRIMARY_SHA256={old_hash}", flush=True)

    log_path = ROOT / "results/experiment_log.csv"
    log_fields, old_log = read_csv(log_path)
    best_path = ROOT / "results/best_summary.csv"
    best_fields, best_rows = read_csv(best_path)
    runs: list[tuple[Path, dict[str, str], dict[str, object]]] = []

    for seed in SEEDS:
        run_id = f"{NEW_PREFIX}{seed}"
        temporary = ROOT / "checkpoints" / f"{run_id}.txt"
        print(f"RUN {run_id} time_limit={SECONDS}s", flush=True)
        proc = subprocess.run(md.command_for(cfg, seed, temporary, SECONDS), cwd=ROOT,
                              text=True, capture_output=True, timeout=SECONDS + 180)
        if proc.returncode != 0:
            print(proc.stdout, proc.stderr, file=sys.stderr)
            return proc.returncode
        print(proc.stdout, end="", flush=True)
        result = md.parse_result(proc.stdout)
        digest = md.sha256(temporary)
        verified = md.verify_artifact(temporary, cfg, digest)
        print(verified.stdout, end="", flush=True)
        if verified.returncode != 0:
            print(verified.stderr, file=sys.stderr)
            return verified.returncode
        size = int(result["C"])
        bound = md.dual_bound(stats, 8, 1)
        row: dict[str, object] = {
            "run_id": run_id,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "mode": MODE, "n": 8, "t": 1, "metric": "indel", "gc_mode": "strict",
            "gc_min_pct": 45, "gc_max_pct": 55, "max_run": 3,
            "hairpin_stem": 3, "hairpin_loop": 2, "no_pal4": 0, "no_pal6": 0,
            "boundary_run": 0, "algo": "hybrid", "seed": seed,
            "universe_size_V": int(result["V"]), "codebook_size": size,
            "rate_bits_per_nt": result["rate2"], "rate_quat": result["rate4"],
            "dual_upper_bound": bound if bound is not None else "NOT_COMPUTED",
            "packing_efficiency": f"{size / bound:.12f}" if bound else "NOT_COMPUTED",
            "runtime_sec": result["runtime_sec"], "time_to_best_sec": result["time_to_best_sec"],
            "peak_rss_mb": result["peak_rss_mb"], "verified_status": "PASS_INDEPENDENT",
            "sha256": digest, "output_path": str(temporary.relative_to(ROOT)),
        }
        runs.append((temporary, result, row))
        print(f"  VERIFIED seed={seed} C={size} sha256={digest}", flush=True)

    best_temp, best_result, best_log_row = max(runs, key=lambda item: (int(item[1]["C"]), -int(item[2]["seed"])))
    md.atomic_copy(best_temp, destination)
    new_hash = md.sha256(destination)
    destination_check = md.verify_artifact(destination, cfg, new_hash)
    print(destination_check.stdout, end="", flush=True)
    if destination_check.returncode != 0:
        print(destination_check.stderr, file=sys.stderr)
        return destination_check.returncode

    retained_log = [row for row in old_log if not row["run_id"].startswith((OLD_PREFIX, NEW_PREFIX))]
    write_csv(log_path, log_fields, retained_log + [row for _, _, row in runs])

    target = next(row for row in best_rows
                  if int(row["n"]) == 8 and int(row["t"]) == 1
                  and row["metric"] == "indel" and row["gc_mode"] == "strict" and row["label"] == "strict")
    sizes = [int(result["C"]) for _, result, _ in runs]
    best_size = max(sizes)
    vt_text = stats.get((8, 1), {}).get("tenengolts_size", "NOT_APPLICABLE")
    vt = int(vt_text)
    bound = md.dual_bound(stats, 8, 1)
    target.update({
        "seeds": ";".join(str(seed) for seed in SEEDS),
        "best_codebook_size": best_size,
        "mean_codebook_size": f"{statistics.mean(sizes):.12f}",
        "std_codebook_size": f"{statistics.stdev(sizes):.12f}",
        "median_codebook_size": f"{statistics.median(sizes):.12f}",
        "min_codebook_size": min(sizes), "max_codebook_size": max(sizes),
        "Tenengolts_size": vt,
        "gain_vs_Tenengolts_abs": best_size - vt,
        "gain_vs_Tenengolts_pct": f"{100.0 * (best_size - vt) / vt:.12f}",
        "dual_upper_bound": bound,
        "dual_bound_label": md.dual_bound_label(stats, 8, 1),
        "gap_to_dual": bound - best_size,
        "rate_bits_per_nt": best_result["rate2"],
        "mean_runtime_sec": f"{statistics.mean(float(result['runtime_sec']) for _, result, _ in runs):.12f}",
        "mean_time_to_best_sec": f"{statistics.mean(float(result['time_to_best_sec']) for _, result, _ in runs):.12f}",
        "peak_rss_mb_max": f"{max(float(result['peak_rss_mb']) for _, result, _ in runs):.3f}",
        "verify_status": "PASS_INDEPENDENT", "output_path": cfg["out"], "sha256": new_hash,
    })
    write_csv(best_path, best_fields, best_rows)

    # Keep the n=8 ablation deltas derived from the new primary construction.
    ablation_path = ROOT / "results/ablation_summary.csv"
    ablation_fields, ablations = read_csv(ablation_path)
    for row in ablations:
        if int(row["n"]) == 8 and row["metric"] == "indel":
            row["delta_vs_primary"] = str(int(row["codebook_size"]) - best_size)
    write_csv(ablation_path, ablation_fields, ablations)

    print(f"NEW_PRIMARY_SHA256={new_hash}", flush=True)
    print(f"PROMOTED {cfg['out']} C={best_size} independent=PASS", flush=True)
    print(f"PRIMARY_N8_MODE={MODE} SEEDS={';'.join(map(str, SEEDS))} TIME_LIMIT_SEC={SECONDS}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
