#!/usr/bin/env python3
"""Sampled pure-indel radius checks using exact deletion-signature maps."""
from __future__ import annotations

import csv
import hashlib
import itertools
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from verify_codebook import params_from_row, verify_one  # noqa: E402

ARTIFACTS = [
    "data/deep/deep_n8_t3_hybrid_s701_60s.txt",
    "data/deep/deep_n10_t3_hybrid_s702_120s.txt",
    "data/deep/deep_n11_t3_hybrid_s703_180s.txt",
    "data/deep/deep_n12_t3_hybrid_s704_300s.txt",
    "data/deep/deep_n11_t2_strict_hybrid_s609_300s.txt",
]
SAMPLES = 1000
SEED = 20261220
BASES = "ACGT"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def deletion_variant(word: str, positions: tuple[int, ...]) -> str:
    removed = set(positions)
    return "".join(base for i, base in enumerate(word) if i not in removed)


def deletion_map(codebook: list[str], t: int) -> tuple[list[dict[str, str]], int]:
    maps: list[dict[str, str]] = [{} for _ in range(t + 1)]
    collisions = 0
    entries = 0
    for original in codebook:
        for radius in range(t + 1):
            for positions in itertools.combinations(range(len(original)), radius):
                variant = deletion_variant(original, positions)
                previous = maps[radius].get(variant)
                if previous is not None and previous != original:
                    collisions += 1
                else:
                    maps[radius][variant] = original
                entries += 1
    return maps, collisions


def decode(received: str, n: int, t: int, maps: list[dict[str, str]]) -> str | None:
    candidates: set[str] = set()
    m = len(received)
    for deleted_from_original in range(t + 1):
        for inserted_into_received in range(t + 1 - deleted_from_original):
            if m - inserted_into_received != n - deleted_from_original:
                continue
            for positions in itertools.combinations(range(m), inserted_into_received):
                shortened = deletion_variant(received, positions)
                original = maps[deleted_from_original].get(shortened)
                if original is not None:
                    candidates.add(original)
    return next(iter(candidates)) if len(candidates) == 1 else None


def corrupt(original: str, n: int, t: int, rng: random.Random) -> str:
    operations = rng.randrange(t + 1)
    deleted = rng.randrange(operations + 1)
    inserted = operations - deleted
    word = original
    # Apply random pure-indel operations in a random order.
    actions = ["D"] * deleted + ["I"] * inserted
    rng.shuffle(actions)
    for action in actions:
        if action == "D" and word:
            pos = rng.randrange(len(word))
            word = word[:pos] + word[pos + 1:]
        elif action == "I":
            pos = rng.randrange(len(word) + 1)
            word = word[:pos] + rng.choice(BASES) + word[pos:]
    return word


def check_artifact(relative: str, manifest_rows: dict[str, dict[str, str]]) -> dict:
    path = ROOT / relative
    row = manifest_rows[relative]
    params = params_from_row(row)
    lines, digest, _ = __import__("verify_codebook").parse_codebook(path, int(row["n"]))
    verification = verify_one(path, params, digest, {}, 0, 0)
    maps, collisions = deletion_map(lines, int(row["t"]))
    rng = random.Random(SEED)
    failures = 0
    erasures = 0
    for _ in range(SAMPLES):
        original = lines[rng.randrange(len(lines))]
        received = corrupt(original, int(row["n"]), int(row["t"]), rng)
        decoded = decode(received, int(row["n"]), int(row["t"]), maps)
        if decoded is None:
            erasures += 1
        if decoded != original:
            failures += 1
    return {
        "path": relative, "n": int(row["n"]), "t": int(row["t"]),
        "codebook_size": len(lines), "sha256": digest,
        "verification_status": verification["status"],
        "ownership_check": verification.get("ownership_check", ""),
        "deletion_signature_collisions": collisions,
        "deletion_signature_entries": sum(len(item) for item in maps),
        "samples": SAMPLES, "seed": SEED, "scope": "sampled pure-indel words up to t",
        "erasures": erasures, "failures": failures,
        "status": "PASS" if (verification["status"] == "PASS" and collisions == 0
                              and failures == 0) else "FAIL",
    }


def main() -> int:
    with (ROOT / "data/deep/deep_codebooks.csv").open(newline="") as handle:
        manifest_rows = {row["path"]: row for row in csv.DictReader(handle)}
    records = [check_artifact(relative, manifest_rows) for relative in ARTIFACTS]
    report = {"status": "PASS" if all(r["status"] == "PASS" for r in records) else "FAIL",
              "samples_per_artifact": SAMPLES, "seed": SEED, "records": records}
    (ROOT / "results/radius_sanity.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    for record in records:
        print(json.dumps(record, sort_keys=True))
    print(f"RADIUS_SANITY_SUMMARY status={report['status']} artifacts={len(records)} samples={SAMPLES * len(records)} failures={sum(r['failures'] for r in records)}")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
