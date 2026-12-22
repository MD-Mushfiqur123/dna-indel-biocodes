#!/usr/bin/env python3
"""Verify sealed dual certificates and publish non-codebook bound metadata.

The historical seven-row `results/dual_bounds.csv` is deliberately left
untouched.  The expanded `results/upper_bounds_dual_mw.csv` records the
independently checked sparse integer certificates; best-summary updates change
only bounds, gaps, and labels.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from verify_dual_cert import read_meta, verify  # noqa: E402

CERT_DIR = ROOT / "data" / "dual_certs"
SPECS = {
    "n8_t1_strict": (8, 1, "strict"),
    "n9_t1_bal45": (9, 1, "bal45"),
    "n10_t1_strict": (10, 1, "strict"),
    "n11_t1_strict": (11, 1, "strict"),
    "n12_t1_strict": (12, 1, "strict"),
    "n10_t2_strict": (10, 2, "strict"),
    "n12_t2_strict": (12, 2, "strict"),
    "n10_t3_strict": (10, 3, "strict"),
    "n11_t2_strict": (11, 2, "strict"),
    "n11_t3_strict": (11, 3, "strict"),
}
FIELDS = ["n", "t", "label", "certificate", "method", "scale", "sum_W",
          "U_dual", "U_trivial", "Y_union", "V", "cert_path", "cert_sha256",
          "payload_sha256", "status"]


def atomic_text(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + f".tmp.{os.getpid()}")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    rows: list[dict[str, object]] = []
    failures: list[str] = []
    skipped: list[dict[str, str]] = []
    for name, (n, t, label) in SPECS.items():
        cert = CERT_DIR / f"{name}.u64"
        meta_path = CERT_DIR / f"{name}.meta"
        if not cert.exists() and not meta_path.exists():
            continue
        if not cert.exists():
            skipped.append({"name": name, "reason": "GENERATOR_OUTPUT_NOT_SEALED"})
            continue
        try:
            meta = read_meta(meta_path)
            expected = meta.get("cert_sha256")
            if not expected or expected == "PENDING":
                skipped.append({"name": name, "reason": "CERTIFICATE_NOT_SEALED"})
                continue
            result = verify(cert, expected_sha=expected)
            if result["status"] != "PASS" or (n, t) != (result["n"], result["t"]):
                raise ValueError("certificate identity/status mismatch")
            rows.append({
                "n": n, "t": t, "label": label,
                "certificate": "sparse_integer_dual_packing",
                "method": meta.get("certificate_method", "UNKNOWN"),
                "scale": result["scale"], "sum_W": result["sum_W"],
                "U_dual": result["U_dual"], "U_trivial": result["U_trivial"],
                "Y_union": result["Y_union"], "V": result["V"],
                "cert_path": str(cert.relative_to(ROOT)),
                "cert_sha256": result["cert_sha256"],
                "payload_sha256": result["payload_sha256"], "status": "PASS",
            })
        except (OSError, ValueError, KeyError) as exc:
            failures.append(f"{name}: {exc}")
    if failures:
        for failure in failures:
            print(f"DUAL_FINALIZE_FAIL={failure}", file=sys.stderr)
        return 1
    atomic_text(ROOT / "results" / "dual_bounds_skips.json",
                json.dumps({"status": "RECORDED", "items": skipped}, indent=2, sort_keys=True) + "\n")
    if not rows:
        print("NO_VERIFIED_DUAL_CERTIFICATES", file=sys.stderr)
        return 1
    # Preserve the original seven-row dual_bounds.csv as a frozen legacy
    # record.  Expanded MWU evidence has its own requested output path.
    output = ROOT / "results" / "upper_bounds_dual_mw.csv"
    temporary = output.with_name(output.name + f".tmp.{os.getpid()}")
    with temporary.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, output)

    summary_path = ROOT / "results" / "best_summary.csv"
    with summary_path.open(newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames
        best = list(reader)
    assert fields is not None
    by_key = {(int(row["n"]), int(row["t"]), row["label"]): row for row in rows}
    for row in best:
        key = (int(row["n"]), int(row["t"]), row["label"])
        dual = by_key.get(key)
        if dual is None:
            continue
        try:
            old_bound = int(row["dual_upper_bound"])
        except ValueError:
            old_bound = None
        new_bound = int(dual["U_dual"])
        if old_bound is None or new_bound < old_bound:
            row["dual_upper_bound"] = str(new_bound)
            row["dual_bound_label"] = "exact integer MWU dual packing certificate" if "mwu" in str(dual["method"]) else "exact integer dual packing certificate"
        bound = int(row["dual_upper_bound"])
        size = int(row["best_codebook_size"])
        if size > bound:
            raise RuntimeError(f"constructed size exceeds certified bound for {key}: {size}>{bound}")
        row["gap_to_dual"] = str(bound - size)
    temporary = summary_path.with_name(summary_path.name + f".tmp.{os.getpid()}")
    with temporary.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(best)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, summary_path)

    # Keep campaign state's bound metadata in sync without touching incumbents.
    state_path = ROOT / "results" / "final_dance_state.json"
    if state_path.exists():
        state = json.loads(state_path.read_text())
        for incumbent in state.get("best_incumbents", []):
            key = (int(incumbent["n"]), int(incumbent["t"]), incumbent.get("label", incumbent.get("gc_mode")))
            dual = by_key.get(key)
            if dual is not None and int(dual["U_dual"]) < int(incumbent.get("dual_upper_bound", dual["U_dual"])):
                incumbent["dual_upper_bound"] = int(dual["U_dual"])
                incumbent["dual_cert_sha256"] = dual["cert_sha256"]
                incumbent["dual_bound_label"] = "exact integer MWU dual packing certificate"
        atomic_text(state_path, json.dumps(state, indent=2, sort_keys=True) + "\n")
    print(f"DUAL_BOUNDS_FINALIZED rows={len(rows)} summary_rows={len(best)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
