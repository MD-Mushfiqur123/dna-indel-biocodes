#!/usr/bin/env python3
"""Generate scoped sampled cross-hybridization ranges from verification JSON."""
from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    with (ROOT / "data/codebooks.csv").open(newline="") as handle:
        manifest = list(csv.DictReader(handle))
    paths = {row["path"] for row in manifest}
    records = []
    report = ROOT / "results/verification_report.txt"
    for line in report.read_text().splitlines():
        if not line.startswith("{"):
            continue
        record = json.loads(line, parse_float=Decimal)
        if record.get("path") not in paths:
            continue
        cross = record.get("cross_hybridization", {})
        if cross.get("pairs_evaluated"):
            records.append((record["path"], cross["fraction_pairs_rc4_plus"], int(cross["k_max"])))

    scopes = [
        ("primary", lambda path: path.startswith("data/codebook_")),
        ("primary_and_ablations", lambda path: path.startswith("data/codebook_") or path.startswith("data/ablations/")),
        ("all_manifest", lambda path: True),
    ]
    lines = []
    for label, predicate in scopes:
        selected = [item for item in records if predicate(item[0])]
        if not selected:
            raise RuntimeError(f"no sampled cross-hybridization records for {label}")
        fractions = [item[1] for item in selected]
        ks = [item[2] for item in selected]
        minimum = min(fractions)
        maximum = max(fractions)
        min_records = [item[0] for item in selected if item[1] == minimum]
        max_records = [item[0] for item in selected if item[1] == maximum]
        lines.append(f"{label} records={len(selected)} fraction_min={minimum} fraction_max={maximum} k_min={min(ks)} k_max={max(ks)}")
        lines.append(f"{label} min_record={','.join(min_records)} max_record={','.join(max_records)}")
    lines.append("Scope: manifest records with pairs_evaluated>0; fraction_pairs_rc4_plus and k_max are sampled structural diagnostics, not thermodynamic validation.")
    output = ROOT / "results/cross_hybridization_summary.txt"
    output.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
