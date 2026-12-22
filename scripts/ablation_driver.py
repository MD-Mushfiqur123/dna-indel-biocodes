#!/usr/bin/env python3
"""Bounded ablation/algorithm pilot with explicit deferred large cases."""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import matrix_driver as md

ROOT = md.ROOT
FIELDS = "id,n,t,metric,gc_mode,gc_min_pct,gc_max_pct,max_run,hairpin_stem,hairpin_loop,no_pal4,no_pal6,boundary_run,algo,universe_size_V,codebook_size,rate_bits_per_nt,seeds,time_limit_sec,delta_vs_primary,status,verify_status,output_path,sha256,deferred_reason".split(",")


def cfg(id, n, t=1, metric="indel", gc=("45", "55"), run=None, stem=3, loop=2,
        pal4=0, pal6=0, boundary=0, algo="hybrid", out=None, seconds=3, deferred=""):
    return dict(id=id, n=n, t=t, metric=metric, gc_min=gc[0], gc_max=gc[1],
                gc_mode="strict", max_run=run if run is not None else n,
                hairpin_stem=stem, hairpin_loop=loop, no_pal4=pal4, no_pal6=pal6,
                boundary_run=boundary, algo=algo,
                out=out or f"data/ablations/{id}.txt", seconds=seconds, deferred=deferred)


CONFIGS = [
    cfg("A0_unconstrained_n8", 8, gc=("0", "100"), run=8, stem=0),
    cfg("A1_gc_n8", 8, run=8, stem=0),
    cfg("A2_gc_hp_n8", 8, run=3, stem=0),
    cfg("A3_long_stem_n8", 8, run=3, stem=4, loop=2),
    cfg("A5_relaxed_gc_n8", 8, gc=("40", "60"), run=3),
    cfg("A6_run2_n8", 8, run=2),
    cfg("A7_no_pal4_n8", 8, run=3, pal4=1),
    cfg("A8_boundary_n8", 8, run=3, boundary=1),
    cfg("A9_edit_n8", 8, metric="edit", run=3),
    cfg("A0_unconstrained_n10", 10, gc=("0", "100"), run=10, stem=0, seconds=4),
    cfg("A1_gc_n10", 10, run=10, stem=0),
    cfg("A2_gc_hp_n10", 10, run=3, stem=0),
    cfg("A3_long_stem_n10", 10, run=3, stem=4, loop=2),
    cfg("A5_relaxed_gc_n10", 10, gc=("40", "60"), run=3),
    cfg("A6_run2_n10", 10, run=2),
    cfg("A7_no_pal4_n10", 10, run=3, pal4=1),
    cfg("A8_boundary_n10", 10, run=3, boundary=1),
    cfg("A9_edit_n10", 10, metric="edit", run=3),
    cfg("A6_run2_n12", 12, run=2, seconds=5),
    cfg("A8_boundary_n12", 12, run=3, boundary=1, seconds=90),
    cfg("A10_random_n10", 10, run=3, algo="random"),
    cfg("A10_runaware_n10", 10, run=3, algo="runaware"),
    cfg("A10_random_n12", 12, run=3, algo="random", seconds=5),
    cfg("A10_runaware_n12", 12, run=3, algo="runaware", seconds=5),
    cfg("A0_unconstrained_n12", 12, gc=("0", "100"), run=12, stem=0, seconds=90),
    cfg("A1_gc_n12", 12, run=12, stem=0, seconds=90),
    cfg("A2_gc_hp_n12", 12, run=3, stem=0, seconds=90),
    cfg("A3_long_stem_n12", 12, run=3, stem=4, loop=2, seconds=90),
    cfg("A5_relaxed_gc_n12", 12, gc=("40", "60"), run=3, seconds=90),
    cfg("A7_no_pal4_n12", 12, run=3, pal4=1, seconds=90),
]


def selected_seeds() -> list[int]:
    raw = os.environ.get("ABLATION_SEEDS", "101")
    seeds = [int(item.strip()) for item in raw.split(",") if item.strip()]
    if not seeds or any(seed < 0 for seed in seeds):
        raise ValueError("ABLATION_SEEDS must be a nonempty comma-separated list of nonnegative integers")
    return seeds


def configured_seconds(c) -> float:
    override = os.environ.get(f"ABLATION_SECONDS_N{c['n']}")
    if override is None:
        override = os.environ.get("ABLATION_SECONDS")
    return float(override) if override is not None else float(c["seconds"])


def search_command(c, output, seed: int):
    seconds = configured_seconds(c)
    cmd = [str(ROOT / "bin/dna_indel_search"), "-n", str(c["n"]), "-t", str(c["t"]),
           "--metric", c["metric"], "--gc-mode", "strict", "--gc-min", c["gc_min"],
           "--gc-max", c["gc_max"], "--max-run", str(c["max_run"]),
           "--hairpin-stem", str(c["hairpin_stem"]), "--hairpin-loop", str(c["hairpin_loop"]),
           "--algo", c["algo"], "--seed", str(seed), "--time-limit", str(seconds),
           "--out", str(output), "--progress", str(output.with_suffix(".progress.csv")),
           "--self-check"]
    if c["no_pal4"]:
        cmd.append("--no-pal4")
    if c["no_pal6"]:
        cmd.append("--no-pal6")
    if c["boundary_run"]:
        cmd += ["--boundary-run", str(c["boundary_run"])]
    return cmd


def verify_command(path, c, digest):
    cmd = [sys.executable, str(ROOT / "src/verify_codebook.py"), "--codebook", str(path),
           "--n", str(c["n"]), "--t", str(c["t"]), "--metric", c["metric"],
           "--gc-mode", "strict", "--gc-min", c["gc_min"], "--gc-max", c["gc_max"],
           "--max-run", str(c["max_run"]), "--hairpin-stem", str(c["hairpin_stem"]),
           "--hairpin-loop", str(c["hairpin_loop"]), "--expected-sha256", digest,
           "--dp-samples", "1000", "--cross-hybridization-samples", "0"]
    if c["no_pal4"]:
        cmd.append("--no-pal4")
    if c["no_pal6"]:
        cmd.append("--no-pal6")
    if c["boundary_run"]:
        cmd += ["--boundary-run", str(c["boundary_run"])]
    return cmd


def manifest_row(c):
    return {"path": c["out"], "n": c["n"], "t": c["t"], "metric": c["metric"],
            "gc_mode": "strict", "gc_min_pct": c["gc_min"], "gc_max_pct": c["gc_max"],
            "max_run": c["max_run"], "hairpin_stem": c["hairpin_stem"],
            "hairpin_loop": c["hairpin_loop"], "no_pal4": c["no_pal4"],
            "no_pal6": c["no_pal6"], "boundary_run": c["boundary_run"], "forbid_motifs": ""}


def main():
    only = {item for item in os.environ.get("ABLATION_ONLY", "").split(",") if item}
    configs = [c for c in CONFIGS if not only or c["id"] in only]
    primary = {}
    with (ROOT / "results/best_summary.csv").open(newline="") as f:
        for row in csv.DictReader(f):
            primary[(int(row["n"]), int(row["t"]), row["metric"])] = int(row["best_codebook_size"])
    completed = []
    deferred = []
    log_add = []
    manifest_add = []
    for c in configs:
        if c["deferred"]:
            deferred.append({"id": c["id"], "reason": c["deferred"]})
            completed.append({"id": c["id"], "n": c["n"], "t": c["t"], "metric": c["metric"],
                              "gc_mode": "strict", "gc_min_pct": c["gc_min"], "gc_max_pct": c["gc_max"],
                              "max_run": c["max_run"], "hairpin_stem": c["hairpin_stem"],
                              "hairpin_loop": c["hairpin_loop"], "no_pal4": c["no_pal4"],
                              "no_pal6": c["no_pal6"], "boundary_run": c["boundary_run"],
                              "algo": c["algo"], "universe_size_V": "", "codebook_size": "",
                              "rate_bits_per_nt": "", "seeds": "", "time_limit_sec": "",
                              "delta_vs_primary": "", "status": "DEFERRED",
                              "verify_status": "DEFERRED", "output_path": "", "sha256": "",
                              "deferred_reason": c["deferred"]})
            continue
        seeds = selected_seeds()
        seconds = configured_seconds(c)
        runs = []
        print(f"ABLATION {c['id']} seeds={','.join(str(seed) for seed in seeds)} time_limit={seconds}", flush=True)
        for seed in seeds:
            temporary = ROOT / "checkpoints" / f"ablation_{c['id']}_seed{seed}.txt"
            proc = subprocess.run(search_command(c, temporary, seed), cwd=ROOT, text=True,
                                  capture_output=True, timeout=seconds + 180)
            if proc.returncode != 0:
                print(proc.stdout, proc.stderr, file=sys.stderr)
                raise RuntimeError(f"ablation search failed: {c['id']} seed={seed}")
            print(proc.stdout, end="", flush=True)
            result = md.parse_result(proc.stdout)
            digest = md.sha256(temporary)
            verified = subprocess.run(verify_command(temporary, c, digest), cwd=ROOT,
                                      text=True, capture_output=True)
            if verified.returncode != 0:
                debug = Path("/tmp/debug_fail"); debug.mkdir(parents=True, exist_ok=True)
                import shutil
                shutil.copy2(temporary, debug / temporary.name)
                print(verified.stdout, verified.stderr, file=sys.stderr)
                raise RuntimeError(f"ablation verification failed: {c['id']} seed={seed}")
            runs.append({"seed": seed, "temporary": temporary, "result": result, "digest": digest})
            print(f"  seed={seed} V={result['V']} C={result['C']} independent=PASS", flush=True)
        best = max(runs, key=lambda item: (int(item["result"]["C"]), -item["seed"]))
        temporary = best["temporary"]
        result = best["result"]
        md.atomic_copy(temporary, ROOT / c["out"])
        size = int(result["C"])
        reference = primary.get((c["n"], c["t"], c["metric"]))
        delta = size - reference if reference is not None else "NOT_COMPARABLE"
        row = {"id": c["id"], "n": c["n"], "t": c["t"], "metric": c["metric"],
               "gc_mode": "strict", "gc_min_pct": c["gc_min"], "gc_max_pct": c["gc_max"],
               "max_run": c["max_run"], "hairpin_stem": c["hairpin_stem"],
               "hairpin_loop": c["hairpin_loop"], "no_pal4": c["no_pal4"],
               "no_pal6": c["no_pal6"], "boundary_run": c["boundary_run"], "algo": c["algo"],
               "universe_size_V": int(result["V"]), "codebook_size": size,
               "rate_bits_per_nt": result["rate2"],
               "seeds": ";".join(str(seed) for seed in seeds), "time_limit_sec": f"{seconds:g}",
               "delta_vs_primary": delta,
               "status": "PILOT_MEASURED", "verify_status": "PASS_INDEPENDENT",
               "output_path": c["out"], "sha256": md.sha256(ROOT / c["out"]),
               "deferred_reason": ""}
        completed.append(row)
        manifest_add.append(manifest_row(c))
        for run in runs:
            run_result = run["result"]
            log_add.append({
                "run_id": f"ablation_{c['id']}_seed{run['seed']}",
                "timestamp_utc": datetime.now(timezone.utc).isoformat(), "mode": "pilot",
                "n": c["n"], "t": c["t"], "metric": c["metric"], "gc_mode": "strict",
                "gc_min_pct": c["gc_min"], "gc_max_pct": c["gc_max"], "max_run": c["max_run"],
                "hairpin_stem": c["hairpin_stem"], "hairpin_loop": c["hairpin_loop"],
                "no_pal4": c["no_pal4"], "no_pal6": c["no_pal6"], "boundary_run": c["boundary_run"],
                "algo": c["algo"], "seed": run["seed"], "universe_size_V": int(run_result["V"]),
                "codebook_size": int(run_result["C"]), "rate_bits_per_nt": run_result["rate2"],
                "rate_quat": run_result["rate4"], "dual_upper_bound": "NOT_COMPUTED",
                "packing_efficiency": "NOT_COMPUTED", "runtime_sec": run_result["runtime_sec"],
                "time_to_best_sec": run_result["time_to_best_sec"], "peak_rss_mb": run_result["peak_rss_mb"],
                "verified_status": "PASS_INDEPENDENT", "sha256": run["digest"],
                "output_path": str(run["temporary"].relative_to(ROOT)),
            })
        print(f"  PROMOTED seed={best['seed']} V={result['V']} C={size} independent=PASS", flush=True)
    summary_path = ROOT / "results/ablation_summary.csv"
    if only and summary_path.exists():
        with summary_path.open(newline="") as f:
            previous_rows = list(csv.DictReader(f))
        by_id = {row["id"]: row for row in previous_rows}
        by_id.update({row["id"]: row for row in completed})
        completed = [by_id[c["id"]] for c in CONFIGS if c["id"] in by_id]
    with summary_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader(); writer.writerows(completed)
    # Replace only the selected ablation log rows in merge mode.
    log_path = ROOT / "results/experiment_log.csv"
    with log_path.open(newline="") as f:
        old_log = list(csv.DictReader(f))
    if only:
        selected_prefixes = tuple(f"ablation_{c['id']}_seed" for c in configs)
        old_log = [r for r in old_log if not r["run_id"].startswith(selected_prefixes)]
    else:
        old_log = [r for r in old_log if not r["run_id"].startswith("ablation_")]
    with log_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=md.LOG_FIELDS, lineterminator="\n")
        writer.writeheader(); writer.writerows(old_log + log_add)
    manifest_path = ROOT / "data/codebooks.csv"
    with manifest_path.open(newline="") as f:
        old_manifest = list(csv.DictReader(f))
    new_paths = {c["out"] for c in configs if not c["deferred"]}
    old_manifest = [r for r in old_manifest if r["path"] not in new_paths]
    with manifest_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=md.MANIFEST_FIELDS, lineterminator="\n")
        writer.writeheader(); writer.writerows(old_manifest + manifest_add)
    if only:
        status_path = ROOT / "results/ablation_status.json"
        previous_deferred = []
        if status_path.exists():
            previous_deferred = json.loads(status_path.read_text()).get("deferred", [])
        deferred_by_id = {item["id"]: item for item in previous_deferred}
        for c in configs:
            deferred_by_id.pop(c["id"], None)
        deferred_by_id.update({item["id"]: item for item in deferred})
        deferred = [deferred_by_id[c["id"]] for c in CONFIGS if c["id"] in deferred_by_id]
    measured_count = sum(row["status"] != "DEFERRED" for row in completed)
    status = {"status": "COMPLETE_WITH_DEFERRED" if deferred else "COMPLETE",
              "completed": measured_count, "deferred": deferred,
              "generated_utc": datetime.now(timezone.utc).isoformat()}
    (ROOT / "results/ablation_status.json").write_text(json.dumps(status, indent=2) + "\n")
    print(f"ABLATION COMPLETE: {measured_count} measured, {len(deferred)} deferred")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
