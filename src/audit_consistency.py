#!/usr/bin/env python3
"""Cross-artifact consistency and reproducibility audit."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

import generate_metrics_tex

ROOT = Path(__file__).resolve().parents[1]
FATAL: list[str] = []
FLAGS: list[str] = []


def fail(message: str):
    FATAL.append(message)


def flag(message: str):
    FLAGS.append(message)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_dict_csv(relative: str) -> list[dict[str, str]]:
    path = ROOT / relative
    try:
        with path.open(newline="") as f:
            reader = csv.reader(f)
            rows = list(reader)
        if not rows:
            fail(f"{relative}: empty CSV")
            return []
        width = len(rows[0])
        for i, row in enumerate(rows[1:], 2):
            if len(row) != width:
                fail(f"{relative}:{i}: {len(row)} columns, expected {width}")
        with path.open(newline="") as f:
            return list(csv.DictReader(f))
    except (OSError, csv.Error) as exc:
        fail(f"{relative}: {exc}")
        return []


def close(a: float, b: float, tolerance: float = 1e-8) -> bool:
    return abs(a - b) <= tolerance * max(1.0, abs(a), abs(b))


def wilson(successes: int, trials: int, z: float = 1.959963984540054):
    p = successes / trials
    denominator = 1 + z * z / trials
    center = (p + z * z / (2 * trials)) / denominator
    half = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials)) / denominator
    return max(0.0, center - half), min(1.0, center + half)


def audit_checksums_and_verification(manifest):
    expected_files = {str(p.relative_to(ROOT)) for p in (ROOT / "data").rglob("*.txt")}
    checksum_path = ROOT / "data/checksums.sha256"
    checksums: dict[str, str] = {}
    if not checksum_path.exists():
        fail("data/checksums.sha256 is missing")
    else:
        for line in checksum_path.read_text().splitlines():
            if not line.strip():
                continue
            digest, name = line.split(None, 1)
            checksums[name.strip().lstrip("*")] = digest
        if set(checksums) != expected_files:
            fail(f"checksum file set mismatch: missing={sorted(expected_files-set(checksums))}, extra={sorted(set(checksums)-expected_files)}")
        for name, digest in checksums.items():
            path = ROOT / name
            if not path.exists() or sha(path) != digest:
                fail(f"checksum mismatch: {name}")
    report_path = ROOT / "results/verification_report.txt"
    records = {}
    if not report_path.exists():
        fail("results/verification_report.txt is missing")
    else:
        for line in report_path.read_text().splitlines():
            if line.startswith("{"):
                try:
                    record = json.loads(line)
                    records[record["path"]] = record
                except (ValueError, KeyError) as exc:
                    fail(f"bad verification JSON: {exc}")
    for row in manifest:
        name = row["path"]
        path = ROOT / name
        if not path.exists():
            fail(f"manifest artifact missing: {name}")
            continue
        record = records.get(name)
        if record is None:
            fail(f"verification report has no record for {name}")
            continue
        if record.get("status") != "PASS":
            fail(f"verification report is not PASS for {name}")
        if record.get("sha256") != sha(path):
            fail(f"verification SHA mismatch for {name}")
        if int(record.get("codeword_count", -1)) != len(path.read_text().splitlines()):
            fail(f"verification codeword count mismatch for {name}")


def audit_best(best, log_rows, cert_rows, dual_rows=None):
    for row in best:
        name = row["output_path"]
        path = ROOT / name
        if not path.exists():
            fail(f"best-summary output missing: {name}")
            continue
        size = int(row["best_codebook_size"])
        if len(path.read_text().splitlines()) != size:
            fail(f"best-summary size mismatch: {name}")
        if sha(path) != row["sha256"]:
            fail(f"best-summary SHA mismatch: {name}")
        expected_rate = math.log2(size) / int(row["n"])
        if not close(float(row["rate_bits_per_nt"]), expected_rate):
            fail(f"rate mismatch: {name}")
        if not row["verify_status"].startswith("PASS"):
            fail(f"best artifact not independently verified: {name}")
        matching_logs = [r for r in log_rows if r["sha256"] == row["sha256"] and int(r["codebook_size"]) == size]
        if not matching_logs:
            fail(f"no experiment-log row for best artifact: {name}")
        n, t, label = int(row["n"]), int(row["t"]), row["label"]
        bounds = []
        for cert in cert_rows:
            if int(cert["n"]) != n or int(cert["t"]) != t or cert["label"] != label:
                continue
            if cert["certificate"] in {"uniform_constant_exact", "gc_stratified_sum_of_exact_rows"}:
                try:
                    bounds.append(int(cert["bound_floor"]))
                except ValueError:
                    pass
        for cert in dual_rows or []:
            if int(cert["n"]) != n or int(cert["t"]) != t or cert["label"] != label:
                continue
            if cert.get("status") == "PASS":
                try:
                    bounds.append(int(cert["U_dual"]))
                except (KeyError, ValueError):
                    fail(f"invalid independently verified dual bound row: {cert}")
        if bounds:
            bound = min(bounds)
            if int(row["dual_upper_bound"]) != bound:
                fail(f"dual bound mismatch: {name}")
            if size > bound or int(row["gap_to_dual"]) != bound - size:
                fail(f"constructed/bound gap mismatch: {name}")


def audit_ablation_metadata(log_rows):
    rows = read_dict_csv("results/ablation_summary.csv")
    for row in rows:
        ident = row["id"]
        if row.get("status") == "DEFERRED":
            continue
        seeds = [int(item) for item in row.get("seeds", "").split(";") if item]
        try:
            seconds = float(row.get("time_limit_sec", ""))
        except ValueError:
            fail(f"ablation {ident}: invalid time_limit_sec")
            continue
        if not seeds or seconds <= 0:
            fail(f"ablation {ident}: missing seeds or nonpositive time_limit_sec")
            continue
        logged = [item for item in log_rows
                  if item["run_id"].startswith(f"ablation_{ident}_seed")]
        logged_seeds = {int(item["seed"]) for item in logged}
        if set(seeds) != logged_seeds:
            fail(f"ablation {ident}: seed metadata {sorted(seeds)} != logged {sorted(logged_seeds)}")
        if row["sha256"] not in {item["sha256"] for item in logged}:
            fail(f"ablation {ident}: promoted SHA has no matching logged run")
        for item in logged:
            if float(item["runtime_sec"]) > seconds + 1.0:
                fail(f"ablation {ident}: logged runtime exceeds declared limit for seed {item['seed']}")


def audit_certificates(cert_rows):
    exact_rows = {}
    for row in cert_rows:
        certificate = row["certificate"]
        if certificate not in {"uniform_constant_exact", "gc_stratified_uniform_exact"}:
            continue
        if row["ground_universe"] == "EMPTY":
            flag(f"empty feasible universe recorded for n={row['n']} t={row['t']} label={row['label']}")
            continue
        try:
            ground = int(row["ground_universe"])
            minimum = int(row["min_ball"])
            numerator = int(row["weight_num"])
            denominator = int(row["weight_den"])
            bound = int(row["bound_floor"])
        except ValueError:
            fail(f"non-numeric exact certificate row: {row}")
            continue
        if minimum <= 0 or denominator != minimum or numerator != 1:
            fail(f"invalid exact weight row: {row}")
            continue
        fraction = Fraction(ground * numerator, denominator)
        if bound != fraction.numerator // fraction.denominator:
            fail(f"incorrect exact floor: {row}")
        if not close(float(row["weight_total_real"]), float(fraction), 1e-7):
            fail(f"incorrect exact weight total: {row}")
        exact_rows[(row["n"], row["t"], row["label"])] = bound
    sums: dict[tuple[str, str, str], int] = {}
    for row in cert_rows:
        if row["certificate"] != "gc_stratified_sum_of_exact_rows":
            continue
        key = (row["n"], row["t"], row["label"])
        parts = [bound for (n, t, label), bound in exact_rows.items()
                 if n == row["n"] and t == row["t"] and label.startswith(row["label"] + "_gc")]
        sums[key] = sum(parts)
        if int(row["bound_floor"]) != sum(parts):
            fail(f"GC-stratified sum mismatch: {row}")


def audit_simulation(rows, label="results/simulation_summary.csv", ber_field="ber_erasure_worst_case"):
    for i, row in enumerate(rows, 2):
        trials = int(row["trials"])
        corrected = int(row["corrected"])
        erasure = int(row["erasure"])
        silent = int(row["silent_misdecode"])
        if trials <= 0 or corrected + erasure + silent != trials:
            fail(f"{label} row {i}: outcome counts do not sum to trials")
            continue
        if row.get("seed") != "20261220":
            fail(f"{label} row {i}: simulation seed is not exact 20261220")
        fer = (trials - corrected) / trials
        if not close(float(row["fer"]), fer):
            fail(f"{label} row {i}: FER mismatch")
        low, high = wilson(trials - corrected, trials)
        if not close(float(row["fer_wilson_low"]), low) or not close(float(row["fer_wilson_high"]), high):
            fail(f"{label} row {i}: Wilson interval mismatch")
        if not (0 <= float(row[ber_field]) <= 1):
            fail(f"{label} row {i}: BER outside [0,1]")
        if row.get("decoder_metric") not in {"indel", "edit"} or int(row["decoder_t"]) < 1:
            fail(f"{label} row {i}: decoder metric/radius is not declared")


def audit_extended_artifacts():
    """Validate extended simulation and convergence artifacts when present."""
    for filename, ber_field in [
        ("results/simulation_full_summary.csv", "ber_erasure_worst_case"),
        ("results/payload_simulation_summary.csv", "ber"),
    ]:
        path = ROOT / filename
        if not path.exists():
            flag(f"extended simulation artifact missing: {filename}")
            continue
        rows = read_dict_csv(filename)
        if rows:
            audit_simulation(rows, filename, ber_field)
    progress_path = ROOT / "results/convergence_progress.csv"
    if not progress_path.exists():
        flag("convergence progress CSV is missing; run make convergence")
    else:
        rows = read_dict_csv("results/convergence_progress.csv")
        required = {"elapsed_sec", "iteration", "current_size", "best_size", "peak_rss_mb", "event"}
        if rows and not required.issubset(rows[0]):
            fail("convergence progress CSV has an unexpected schema")
        for i, row in enumerate(rows, 2):
            try:
                if float(row["elapsed_sec"]) < 0 or int(row["best_size"]) < 0:
                    fail(f"convergence progress row {i}: negative sample")
            except (KeyError, ValueError) as exc:
                fail(f"convergence progress row {i}: {exc}")
        if rows and int(rows[-1]["best_size"]) <= 0:
            fail("convergence progress has no positive incumbent")
    report_path = ROOT / "results/convergence_verification.txt"
    if not report_path.exists():
        flag("convergence verification report is missing; run make convergence")
    else:
        records = [json.loads(line) for line in report_path.read_text().splitlines()
                   if line.startswith("{")]
        if not records:
            fail("convergence verification report has no JSON records")
        for record in records:
            if record.get("status") != "PASS":
                fail(f"convergence verification is not PASS: {record.get('path', 'unknown')}")
    thermodynamics_path = ROOT / "results/thermodynamics_status.json"
    if not thermodynamics_path.exists():
        flag("thermodynamics status artifact is missing")
    else:
        try:
            status = json.loads(thermodynamics_path.read_text()).get("status")
            if not isinstance(status, str) or not status:
                fail("thermodynamics status is not declared")
        except (ValueError, AttributeError) as exc:
            fail(f"invalid thermodynamics status: {exc}")


def audit_paper():
    metrics_path = ROOT / "paper/metrics.tex"
    if not metrics_path.exists():
        fail("paper/metrics.tex is missing")
    else:
        try:
            expected = generate_metrics_tex.render()
            if metrics_path.read_text() != expected:
                fail("paper/metrics.tex is stale relative to CSV artifacts")
        except (OSError, ValueError, KeyError) as exc:
            fail(f"metrics generation failed: {exc}")
    main_path = ROOT / "paper/main.tex"
    bib_path = ROOT / "paper/references.bib"
    if not main_path.exists():
        fail("paper/main.tex is missing")
        return
    if not bib_path.exists():
        fail("paper/references.bib is missing")
        return
    tex = main_path.read_text()
    bib = bib_path.read_text()
    cited = set()
    for group in re.findall(r"\\cite\{([^}]+)\}", tex):
        cited.update(k.strip() for k in group.split(","))
    defined = set(re.findall(r"@\w+\{([^,\s]+)", bib))
    if cited - defined:
        fail(f"LaTeX citations missing from bibliography: {sorted(cited-defined)}")
    if defined - cited:
        flag(f"bibliography entries not cited in main.tex: {sorted(defined-cited)}")
    for path in [ROOT / "README.md", ROOT / "results/baselines.md", ROOT / "results/simulation_report.md", main_path]:
        if path.exists():
            content = path.read_text()
            for word in ("TODO", "TBD", "INSERT", "UNVERIFIED"):
                count = len(re.findall(rf"\b{word}\b", content))
                if count:
                    flag(f"{path.relative_to(ROOT)} contains {count} {word} marker(s)")


def main():
    stats = read_dict_csv("results/search_space_stats.csv")
    best = read_dict_csv("results/best_summary.csv")
    log_rows = read_dict_csv("results/experiment_log.csv")
    cert = read_dict_csv("results/upper_bounds_cert.csv")
    # Keep the frozen legacy seven-row CSV and the expanded MWU report as
    # distinct scopes; both are checked when validating bound/gap metadata.
    dual = []
    for dual_name in ("results/dual_bounds.csv", "results/upper_bounds_dual_mw.csv"):
        if (ROOT / dual_name).exists():
            dual.extend(read_dict_csv(dual_name))
    simulation = read_dict_csv("results/simulation_summary.csv")
    manifest = read_dict_csv("data/codebooks.csv")
    audit_checksums_and_verification(manifest)
    audit_best(best, log_rows, cert, dual)
    audit_ablation_metadata(log_rows)
    audit_certificates(cert)
    audit_simulation(simulation)
    audit_extended_artifacts()
    audit_paper()
    figure_dir = ROOT / "results/figures"
    figures = list(figure_dir.glob("*.svg")) if figure_dir.exists() else []
    regenerated_dir = ROOT / "results/figures_regenerated"
    regenerated = list(regenerated_dir.glob("*.svg")) if regenerated_dir.exists() else []
    if not figures:
        fail("no SVG figures found")
    for path in figures + regenerated:
        try:
            ET.parse(path)
        except ET.ParseError as exc:
            fail(f"invalid SVG {path.relative_to(ROOT)}: {exc}")
    if not (ROOT / "environment.txt").exists():
        fail("environment.txt is missing")
    lines = ["Consistency audit report", ""]
    lines += [f"FATAL: {item}" for item in FATAL]
    lines += [f"FLAG: {item}" for item in FLAGS]
    lines += ["", f"SUMMARY fatal={len(FATAL)} flags={len(FLAGS)} manifest={len(manifest)} best={len(best)} simulation_rows={len(simulation)} figures={len(figures)} regenerated_figures={len(regenerated)}"]
    report = "\n".join(lines) + "\n"
    (ROOT / "results/audit_report.txt").write_text(report)
    print(report, end="")
    return 1 if FATAL else 0


if __name__ == "__main__":
    sys.exit(main())
