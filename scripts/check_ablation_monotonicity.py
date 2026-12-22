#!/usr/bin/env python3
"""Check measured monotonicity in separate standard and deep scopes.

Standard rows remain the official 42-row manifest scope.  Deep rows are a
separate best-known construction scope; cross-scope lines are explicitly
incumbent comparisons, never merged into either manifest.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREFIX = {
    "A0": "A0_unconstrained", "A1": "A1_gc", "A2": "A2_gc_hp",
    "A3": "A3_long_stem", "A5": "A5_relaxed_gc", "A6": "A6_run2",
    "A7": "A7_no_pal4", "A8": "A8_boundary",
}
OWNERSHIP = "exact deletion-ball ownership/disjointness check: PASS"


def read_csv(relative: str) -> list[dict[str, str]]:
    with (ROOT / relative).open(newline="") as handle:
        return list(csv.DictReader(handle))


def standard_checks() -> int:
    ablations = read_csv("results/ablation_summary.csv")
    best = read_csv("results/best_summary.csv")
    failures = 0

    def ablation_size(label: str, n: int) -> int:
        matches = [row for row in ablations
                   if row["id"] == f"{PREFIX[label]}_n{n}" and row["metric"] == "indel"]
        if len(matches) != 1:
            raise RuntimeError(f"expected one {label} n={n} indel row, found {len(matches)}")
        return int(matches[0]["codebook_size"])

    def primary_size(n: int) -> int:
        matches = [row for row in best
                   if int(row["n"]) == n and int(row["t"]) == 1
                   and row["metric"] == "indel" and row["gc_mode"] == "strict"]
        if len(matches) != 1:
            raise RuntimeError(f"expected one primary strict n={n} row, found {len(matches)}")
        return int(matches[0]["best_codebook_size"])

    def check(label: str, left: int, right: int) -> None:
        nonlocal failures
        ok = left >= right
        failures += 0 if ok else 1
        print(f"{label}: {left} >= {right} -> {'PASS' if ok else 'FAIL'}")

    for n in (8, 10, 12):
        values = {label: ablation_size(label, n) for label in ("A0", "A1", "A2", "A3", "A5", "A6", "A7", "A8")}
        a4 = primary_size(n)
        print(f"n={n} A0={values['A0']} A1={values['A1']} A2={values['A2']} "
              f"A3={values['A3']} A4={a4} A5={values['A5']} "
              f"A6={values['A6']} A7={values['A7']} A8={values['A8']}")
        check(f"n={n} A0>=A1", values["A0"], values["A1"])
        check(f"n={n} A1>=A2", values["A1"], values["A2"])
        check(f"n={n} A2>=A3", values["A2"], values["A3"])
        check(f"n={n} A3>=A4", values["A3"], a4)
        check(f"n={n} A4>=A6", a4, values["A6"])
        check(f"n={n} A4>=A7", a4, values["A7"])
        check(f"n={n} A4>=A8", a4, values["A8"])
        check(f"n={n} A5>=A4", values["A5"], a4)
    return failures


def deep_checks() -> int:
    deep = read_csv("results/deep_search_summary.csv")
    manifest = {row["path"]: row for row in read_csv("data/deep/deep_codebooks.csv")}
    ablations = read_csv("results/ablation_summary.csv")
    standard_best = read_csv("results/best_summary.csv")
    failures = 0

    def fail(message: str) -> None:
        nonlocal failures
        failures += 1
        print(f"deep FAIL {message}")

    def check(label: str, left: int, right: int) -> None:
        nonlocal failures
        ok = left >= right
        failures += 0 if ok else 1
        print(f"{label}: {left} >= {right} -> {'PASS' if ok else 'FAIL'}")

    if len(deep) != 23 or len(manifest) != 23:
        fail(f"expected 23 deep summary/manifest rows, got {len(deep)}/{len(manifest)}")
    for row in deep:
        if row["verified_status"] != "PASS" or row["ownership_check"] != OWNERSHIP:
            fail(f"verification scope {row['run_id']}")
        if float(row["seconds"]) <= 0:
            fail(f"nonpositive bounded search record {row['run_id']}")
        if row["path"] not in manifest:
            fail(f"missing deep manifest row {row['run_id']}")
    print(f"DEEP_BOUNDED_SEARCHES={len(deep)}")

    # Only rows whose label equals gc_mode are the primary strict/bal45
    # profile.  A10, A11, A2/A3, and edit-metric records stay in their own scopes.
    primary: dict[tuple[int, int, str], list[dict[str, str]]] = {}
    for row in deep:
        if row["metric"] == "indel" and row["label"] == row["gc_mode"]:
            primary.setdefault((int(row["n"]), int(row["t"]), row["gc_mode"]), []).append(row)
    primary_best: dict[tuple[int, int, str], int] = {}
    for key, rows in primary.items():
        constraint_keys = set()
        for row in rows:
            parameter = manifest[row["path"]]
            constraint_keys.add(tuple(parameter[k] for k in (
                "gc_mode", "gc_min_pct", "gc_max_pct", "max_run", "hairpin_stem",
                "hairpin_loop", "no_pal4", "no_pal6", "boundary_run")))
        if len(constraint_keys) != 1:
            fail(f"parameter mismatch within primary deep scope {key}")
        primary_best[key] = max(int(row["codebook_size"]) for row in rows)

    # Deletion balls are nested as t increases.  These are measured construction
    # checks under the same declared primary profile, not optimality proofs.
    for n in sorted({key[0] for key in primary_best}):
        radii = sorted({key[1] for key in primary_best if key[0] == n})
        for smaller in radii:
            for larger in radii:
                if smaller >= larger:
                    continue
                left = [value for (nn, tt, _), value in primary_best.items()
                        if nn == n and tt == smaller]
                right = [value for (nn, tt, _), value in primary_best.items()
                         if nn == n and tt == larger]
                if len(left) == 1 and len(right) == 1:
                    check(f"deep n={n} t={smaller}>=t={larger}", left[0], right[0])

    # Explicit cross-scope incumbent comparisons; no rows are merged.
    for (n, t, gc_mode), deep_size in sorted(primary_best.items()):
        matches = [row for row in standard_best
                   if int(row["n"]) == n and int(row["t"]) == t
                   and row["metric"] == "indel" and row["gc_mode"] == gc_mode
                   and row["label"] == gc_mode]
        if len(matches) == 1:
            check(f"CROSS_SCOPE deep n={n} t={t} {gc_mode} >= standard incumbent",
                  deep_size, int(matches[0]["best_codebook_size"]))

    # A11 adds no_pal6=1 to the otherwise matched primary profile.
    for row in deep:
        if row["label"] != "A11_no_pal6":
            continue
        key = (int(row["n"]), 1, row["gc_mode"])
        if key not in primary_best:
            fail(f"A11 has no matched primary deep row: {row['run_id']}")
            continue
        if manifest[row["path"]]["no_pal6"] != "1":
            fail(f"A11 no_pal6 metadata mismatch: {row['run_id']}")
            continue
        check(f"deep n={key[0]} primary>=A11_no_pal6", primary_best[key], int(row["codebook_size"]))

    # The shared no-hairpin run has hairpin_stem=0 and is deliberately not
    # called a stem-3 primary or stem-4 A3 match.
    shared = [row for row in deep if row["run_id"] == "deep_A2_A3_shared_n8_s801_180s"]
    if len(shared) != 1:
        fail("expected one shared A2 no-hairpin deep row")
    else:
        row = shared[0]
        if manifest[row["path"]]["hairpin_stem"] != "0":
            fail("shared A2 row is not the declared no-hairpin profile")
        primary_n8 = primary_best.get((8, 1, "strict"))
        if primary_n8 is None:
            fail("shared A2 row has no matched deep primary row")
        else:
            check("deep A2 shared no-hairpin n=8 >= deep primary stem=3",
                  int(row["codebook_size"]), primary_n8)
        print("deep A3 comparison=NOT_COMPARED shared_hairpin_stem=0 != A3_hairpin_stem=4")

    # Registered deep A10 rows are compared only with the same algorithm/profile.
    for label, prefix in (("A10_random", "A10_random"), ("A10_runaware", "A10_runaware")):
        deep_rows = [row for row in deep if row["label"] == label]
        standard_rows = [row for row in ablations if row["id"] == f"{prefix}_n12"]
        if not deep_rows or not standard_rows:
            continue
        deep_size = max(int(row["codebook_size"]) for row in deep_rows)
        check(f"CROSS_SCOPE deep {label} n=12 >= standard {label} n=12",
              deep_size, int(standard_rows[0]["codebook_size"]))

    a10 = read_csv("results/a10_equal_budget.csv")
    supported = [row for row in a10 if row["cli_support"] == "SUPPORTED"]
    if len(a10) != 10 or len(supported) != 10:
        fail(f"A10 canonical scope expected 10 supported rows, got {len(a10)}/{len(supported)}")
    for row in supported:
        if not row["actual_runtime_sec"] or float(row["actual_runtime_sec"]) <= 0:
            fail(f"A10 missing real runtime {row['run_id']}")
        if row["method"] in {"dual_hybrid", "tenengolts_vt_algebraic"}:
            fail(f"A10 unsupported/algebraic row remains {row['run_id']}")
    print(f"A10_SUPPORTED_ROWS={len(supported)}")
    return failures


def main() -> int:
    standard_manifest = read_csv("data/codebooks.csv")
    deep_manifest = read_csv("data/deep/deep_codebooks.csv")
    standard_paths = {row["path"] for row in standard_manifest}
    deep_paths = {row["path"] for row in deep_manifest}
    disjoint = not (standard_paths & deep_paths)
    standard_failures = standard_checks()
    print(f"STANDARD_SUMMARY failures={standard_failures}")
    deep_failures = deep_checks()
    print(f"DEEP_SUMMARY failures={deep_failures}")
    scope_failures = 0
    if len(standard_manifest) != 42:
        scope_failures += 1
        print(f"SCOPE FAIL standard_manifest={len(standard_manifest)} expected=42")
    if len(deep_manifest) != 23:
        scope_failures += 1
        print(f"SCOPE FAIL deep_manifest={len(deep_manifest)} expected=23")
    if not disjoint:
        scope_failures += 1
        print("SCOPE FAIL standard/deep paths are not disjoint")
    total = standard_failures + deep_failures + scope_failures
    print(f"SUMMARY failures={total}")
    print(f"SCOPE_COUNTS standard_manifest={len(standard_manifest)} deep_manifest={len(deep_manifest)} standard_and_deep_paths_disjoint={'PASS' if disjoint else 'FAIL'}")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
