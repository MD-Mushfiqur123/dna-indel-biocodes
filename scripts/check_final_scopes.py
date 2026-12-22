#!/usr/bin/env python3
"""Read-only checks for simulation hashes and separated diagnostic scopes."""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(relative: str) -> list[dict[str, str]]:
    with (ROOT / relative).open(newline="") as handle:
        return list(csv.DictReader(handle))


def main() -> int:
    errors: list[str] = []
    index: dict[str, list[str]] = {}
    lengths: dict[str, set[int]] = {}
    for path in sorted((ROOT / "data").rglob("*.txt")):
        digest = sha(path)
        relative = path.relative_to(ROOT).as_posix()
        index.setdefault(digest, []).append(relative)
        try:
            lengths.setdefault(digest, set()).add(len(path.read_text().splitlines()))
        except OSError:
            pass

    linked: dict[str, dict[str, object]] = {}
    simulation_rows = 0
    for relative in ("results/simulation_summary.csv", "results/simulation_full_summary.csv"):
        for line_number, row in enumerate(rows(relative), 2):
            simulation_rows += 1
            name = row["codebook"]
            digest = row.get("sha256", "")
            if not HASH_RE.fullmatch(digest):
                errors.append(f"SIMULATION_HASH_SYNTAX {relative}:{line_number}:{digest!r}")
                continue
            matches = index.get(digest, [])
            if not matches:
                errors.append(f"SIMULATION_HASH_NO_SAVED_CODEBOOK {relative}:{line_number}:{name}:{digest}")
                continue
            n = int(row["n"])
            if not any(len((ROOT / match).read_text().splitlines()[0]) == n for match in matches):
                errors.append(f"SIMULATION_HASH_N_MISMATCH {relative}:{line_number}:{name}")
            entry = linked.setdefault(name, {"sha256": digest, "paths": matches,
                                              "simulation_rows": 0, "payload_rows": 0})
            entry["simulation_rows"] = int(entry["simulation_rows"]) + 1

    # Payload rows intentionally have no hash column; link their named codebook
    # to the already hash-linked pilot row and verify the n/t identity.
    for line_number, row in enumerate(rows("results/payload_simulation_summary.csv"), 2):
        name = row["codebook"]
        if name not in linked:
            errors.append(f"PAYLOAD_CODEBOOK_NOT_LINKED row={line_number} name={name}")
            continue
        entry = linked[name]
        entry["payload_rows"] = int(entry["payload_rows"]) + 1
        for match in entry["paths"]:
            path = ROOT / match
            try:
                codewords = path.read_text().splitlines()
            except OSError:
                continue
            if codewords and len(codewords[0]) == int(row["n"]):
                break
        else:
            errors.append(f"PAYLOAD_CODEBOOK_N_MISMATCH row={line_number} name={name}")

    nearest_path = ROOT / "results/nearest_neighbor_check.json"
    nearest = json.loads(nearest_path.read_text()) if nearest_path.exists() else {}
    if nearest.get("status") != "PASS" or nearest.get("failures") != 0:
        errors.append("NEAREST_NEIGHBOR_NOT_PASS")

    radius_path = ROOT / "results/radius_sanity.json"
    radius = json.loads(radius_path.read_text()) if radius_path.exists() else {}
    radius_records = radius.get("records", [])
    if (radius.get("status") != "PASS" or len(radius_records) != 5
            or sum(int(record.get("failures", -1)) for record in radius_records) != 0):
        errors.append("RADIUS_SANITY_NOT_PASS_OR_INCOMPLETE")

    cross_path = ROOT / "results/cross_hybridization_summary.txt"
    cross = cross_path.read_text() if cross_path.exists() else ""
    for label, count in (("primary", 7), ("primary_and_ablations", 37), ("all_manifest", 42)):
        if not re.search(rf"^{re.escape(label)} records={count} ", cross, re.MULTILINE):
            errors.append(f"CROSS_HYBRIDIZATION_SCOPE_MISMATCH {label}={count}")
    metrics_path = ROOT / "paper/metrics.tex"
    metrics = metrics_path.read_text() if metrics_path.exists() else ""
    for prefix in ("CrossHybridPrimary", "CrossHybridPrimaryAblation", "CrossHybridAll"):
        if f"\\{prefix}FractionMin" not in metrics:
            errors.append(f"METRICS_CROSS_SCOPE_MISSING {prefix}")

    budget_path = ROOT / "results/simulation_budget_audit.txt"
    budget = budget_path.read_text() if budget_path.exists() else ""
    for required in ("HIGH_TRIAL_SIMULATION_AUDIT=PASS", "STANDARD_CODEBOOK_HASH_CHECKS=PASS",
                     "NEAREST_NEIGHBOR=PASS"):
        if required not in budget:
            errors.append(f"SIMULATION_BUDGET_AUDIT_MISSING {required}")

    report = {
        "status": "PASS" if not errors else "FAIL",
        "simulation_rows_checked": simulation_rows,
        "payload_rows_checked": len(rows("results/payload_simulation_summary.csv")),
        "linked_codebooks": linked,
        "radius": {"status": radius.get("status"), "artifacts": len(radius_records),
                   "samples": radius.get("samples_per_artifact"),
                   "failures": sum(int(record.get("failures", -1)) for record in radius_records)},
        "cross_hybridization_scopes": {"primary": 7, "primary_and_ablations": 37, "all_manifest": 42},
        "errors": errors,
    }
    (ROOT / "results/final_scope_checks.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(f"FINAL_SCOPE_CHECKS={report['status']}")
    print(f"SIMULATION_ROWS={simulation_rows} PAYLOAD_ROWS={report['payload_rows_checked']} LINKED_CODEBOOKS={len(linked)}")
    print(f"RADIUS_ARTIFACTS={len(radius_records)} RADIUS_FAILURES={report['radius']['failures']}")
    print("CROSS_HYBRIDIZATION_SCOPES primary=7 primary_and_ablations=37 all_manifest=42")
    for error in errors:
        print(f"ERROR={error}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
