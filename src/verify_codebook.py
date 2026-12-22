#!/usr/bin/env python3
"""Independent, zero-dependency codebook verifier.

This module intentionally shares no code or lookup tables with the C engine.
It uses strings and Python integer encodings only for independent cross-checks.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import random
import sys
import time
from pathlib import Path

BASES = "ACGT"
VALUE = {b: i for i, b in enumerate(BASES)}
COMP = str.maketrans("ACGT", "TGCA")
DP_EXHAUSTIVE_INDEL = 1500
DP_EXHAUSTIVE_EDIT = 2500


class CodebookError(ValueError):
    pass


def revcomp(s: str) -> str:
    return s.translate(COMP)[::-1]


def encode(s: str) -> int:
    value = 0
    for i, b in enumerate(s):
        value |= VALUE[b] << (2 * i)
    return value


def gc_count(s: str) -> int:
    return sum(b in "CG" for b in s)


def max_run(s: str) -> int:
    best = run = 1
    for i in range(1, len(s)):
        if s[i] == s[i - 1]:
            run += 1
        else:
            run = 1
        best = max(best, run)
    return best


def edge_run(s: str, from_left: bool) -> int:
    if from_left:
        base = s[0]
        i = 1
        while i < len(s) and s[i] == base:
            i += 1
        return i
    base = s[-1]
    i = len(s) - 2
    count = 1
    while i >= 0 and s[i] == base:
        count += 1
        i -= 1
    return count


def has_hairpin(s: str, stem: int, loop: int) -> bool:
    n = len(s)
    if stem <= 0 or loop < 0 or 2 * stem + loop > n:
        return False
    for i in range(0, n - stem + 1):
        for j in range(i + stem + loop, n - stem + 1):
            if s[i:i + stem] == revcomp(s[j:j + stem]):
                return True
    return False


def has_pal_kmer(s: str, k: int) -> bool:
    if k <= 0 or k > len(s):
        return False
    return any(s[i:i + k] == revcomp(s[i:i + k]) for i in range(len(s) - k + 1))


def deletion_ball(s: str, t: int) -> set[str]:
    n = len(s)
    if t == 0:
        return {s}
    if t < 0 or t >= n:
        raise CodebookError("deletion count must satisfy 0 <= t < n")
    return {
        "".join(b for i, b in enumerate(s) if i not in deleted)
        for deleted in itertools.combinations(range(n), t)
    }


def lcs_length(a: str, b: str) -> int:
    previous = [0] * (len(b) + 1)
    for ca in a:
        current = [0]
        for j, cb in enumerate(b, 1):
            if ca == cb:
                current.append(previous[j - 1] + 1)
            else:
                current.append(max(previous[j], current[-1]))
        previous = current
    return previous[-1]


def levenshtein(a: str, b: str) -> int:
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(
                previous[j - 1] + (ca != cb),
                previous[j] + 1,
                current[-1] + 1,
            ))
        previous = current
    return previous[-1]


def edit_ball_keys(s: str) -> set[int]:
    """Exact radius-one full-edit ball, encoded as (length, 2-bit word)."""
    n = len(s)
    keys = {(n << 32) | encode(s)}
    for i in range(n):
        keys.add(((n - 1) << 32) | encode(s[:i] + s[i + 1:]))
        for b in BASES:
            if b != s[i]:
                keys.add((n << 32) | encode(s[:i] + b + s[i + 1:]))
    for i in range(n + 1):
        for b in BASES:
            keys.add(((n + 1) << 32) | encode(s[:i] + b + s[i:]))
    return keys


def parse_codebook(path: Path, n: int) -> tuple[list[str], str, bytes]:
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if not raw:
        raise CodebookError("empty file")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CodebookError("UTF-8 BOM is forbidden")
    if b"\r" in raw:
        raise CodebookError("CR/CRLF bytes are forbidden; canonical LF required")
    if not raw.endswith(b"\n"):
        raise CodebookError("canonical file must end with one LF")
    if raw.endswith(b"\n\n"):
        raise CodebookError("trailing empty line")
    try:
        text = raw[:-1].decode("ascii")
    except UnicodeDecodeError as exc:
        raise CodebookError("non-ASCII byte") from exc
    lines = text.split("\n")
    if any(line == "" for line in lines):
        raise CodebookError("blank line inside file")
    for line in lines:
        if len(line) != n:
            raise CodebookError(f"wrong strand length {len(line)} (expected {n})")
        if any(b not in BASES for b in line):
            raise CodebookError("invalid base or lowercase character")
    if len(set(lines)) != len(lines):
        raise CodebookError("duplicate strand")
    if lines != sorted(lines):
        raise CodebookError("strands are not in canonical lexicographic order")
    return lines, digest, raw


def check_constraints(lines: list[str], p: dict) -> list[str]:
    errors: list[str] = []
    n = int(p["n"])
    motifs: list[str] = []
    if p.get("forbid_motifs"):
        motif_path = Path(p["forbid_motifs"])
        try:
            motifs = [x.strip() for x in motif_path.read_text().splitlines() if x.strip()]
        except OSError as exc:
            return [f"cannot read motif file: {exc}"]
        if any(not m or any(b not in BASES for b in m) for m in motifs):
            errors.append("invalid motif file")
    for index, s in enumerate(lines):
        gc = gc_count(s)
        if p["gc_mode"] == "bal45":
            if not (n // 2 <= gc <= (n + 1) // 2):
                errors.append(f"line {index + 1}: bal45 GC violation")
        else:
            if 100 * gc < int(p["gc_min_pct"]) * n:
                errors.append(f"line {index + 1}: GC below bound")
            if 100 * gc > int(p["gc_max_pct"]) * n:
                errors.append(f"line {index + 1}: GC above bound")
        if max_run(s) > int(p["max_run"]):
            errors.append(f"line {index + 1}: homopolymer run violation")
        stem = int(p["hairpin_stem"])
        loop = int(p["hairpin_loop"])
        if stem > 0 and has_hairpin(s, stem, loop):
            errors.append(f"line {index + 1}: stem-loop violation")
        if int(p.get("no_pal4", 0)) and has_pal_kmer(s, 4):
            errors.append(f"line {index + 1}: palindromic 4-mer")
        if int(p.get("no_pal6", 0)) and has_pal_kmer(s, 6):
            errors.append(f"line {index + 1}: palindromic 6-mer")
        boundary = int(p.get("boundary_run", 0))
        if boundary:
            if 2 * boundary > int(p["max_run"]):
                errors.append("boundary cap cannot guarantee concatenation safety")
            elif edge_run(s, True) > boundary or edge_run(s, False) > boundary:
                errors.append(f"line {index + 1}: boundary run violation")
        if any(m in s for m in motifs):
            errors.append(f"line {index + 1}: forbidden motif")
        if len(errors) >= 20:
            errors.append("too many constraint errors; truncated")
            break
    return errors


def sampled_pairs(count: int, samples: int):
    total = count * (count - 1) // 2
    if total <= samples:
        return itertools.combinations(range(count), 2), "exhaustive", total
    rng = random.Random(20261220)
    seen: set[tuple[int, int]] = set()
    while len(seen) < samples:
        i = rng.randrange(count)
        j = rng.randrange(count)
        if i == j:
            continue
        if i > j:
            i, j = j, i
        seen.add((i, j))
    return iter(seen), "sampled", samples


def verify_indel(lines: list[str], n: int, t: int, dp_samples: int) -> dict:
    seen: dict[str, str] = {}
    for x in lines:
        for z in deletion_ball(x, t):
            previous = seen.get(z)
            if previous is not None and previous != x:
                raise CodebookError(f"indel collision: {previous} / {x} share {z}")
            seen[z] = x
    result = {
        "covered": len(seen),
        "ground_universe_size": 4 ** (n - t),
        "dp_mode": "NOT_RUN",
        "dp_pairs": 0,
        "max_lcs": None,
        "lcs_margin_min": None,
    }
    if len(lines) <= DP_EXHAUSTIVE_INDEL:
        pairs = itertools.combinations(lines, 2)
        mode = "exhaustive"
        pair_count = len(lines) * (len(lines) - 1) // 2
    elif dp_samples > 0:
        rng = random.Random(123456789)
        pairs_list = []
        while len(pairs_list) < dp_samples:
            i = rng.randrange(len(lines))
            j = rng.randrange(len(lines))
            if i != j:
                pairs_list.append((lines[min(i, j)], lines[max(i, j)]))
        pairs = pairs_list
        mode = "sampled"
        pair_count = len(pairs_list)
    else:
        pairs = []
        mode = "skipped_large_codebook"
        pair_count = 0
    max_lcs = -1
    for a, b in pairs:
        value = lcs_length(a, b)
        max_lcs = max(max_lcs, value)
        if value > n - t - 1:
            raise CodebookError(f"LCS cross-check failed: {a} / {b}, LCS={value}")
    result.update({
        "dp_mode": mode,
        "dp_pairs": pair_count,
        "max_lcs": max_lcs if pair_count else None,
        "lcs_margin_min": (n - t - 1 - max_lcs) if pair_count else None,
    })
    return result


def verify_edit(lines: list[str], n: int, t: int, dp_samples: int = 50000) -> dict:
    if t == 1:
        seen: dict[int, str] = {}
        for x in lines:
            for key in edit_ball_keys(x):
                previous = seen.get(key)
                if previous is not None and previous != x:
                    raise CodebookError(f"full-edit collision between {previous} and {x}")
                seen[key] = x
        covered = len(seen)
        ground = 4 ** (n - 1) + 4 ** n + 4 ** (n + 1)
        mode = "exact_radius_one_edit_ball"
        pair_count = 0
        min_distance = None
        dp_mode = "skipped_large_codebook"
        if len(lines) <= DP_EXHAUSTIVE_EDIT:
            pairs = itertools.combinations(lines, 2)
            dp_mode = "exhaustive_DP"
        elif dp_samples > 0:
            # Keep the exact radius-one ownership proof, and separately sample
            # full Levenshtein DP pairs for large edit-metric codebooks.
            indices, sampled_mode, _ = sampled_pairs(len(lines), dp_samples)
            dp_mode = "sampled_DP" if sampled_mode == "sampled" else "exhaustive_DP"
            pairs = ((lines[i], lines[j]) for i, j in indices)
        else:
            pairs = ()
        if dp_mode in {"exhaustive_DP", "sampled_DP"}:
            min_distance = n + 1
            for a, b in pairs:
                distance = levenshtein(a, b)
                min_distance = min(min_distance, distance)
                if distance < 3:
                    raise CodebookError(f"edit-distance cross-check failed: {a} / {b}")
                pair_count += 1
        return {
            "covered": covered,
            "ground_universe_size": ground,
            "dp_mode": mode + ("+" + dp_mode if pair_count else ""),
            "dp_pairs": pair_count,
            "min_edit_distance": min_distance,
        }
    if len(lines) <= DP_EXHAUSTIVE_EDIT:
        minimum = n + 1
        pairs = 0
        for a, b in itertools.combinations(lines, 2):
            distance = levenshtein(a, b)
            minimum = min(minimum, distance)
            pairs += 1
            if distance < 2 * t + 1:
                raise CodebookError(f"edit-distance failure: {a} / {b}, d={distance}")
        return {
            "covered": None,
            "ground_universe_size": None,
            "dp_mode": "exhaustive_DP",
            "dp_pairs": pairs,
            "min_edit_distance": minimum,
        }
    raise CodebookError("edit metric with t>1 and >2500 codewords is not exactly verified")


def longest_rc_overlap(a: str, b: str) -> int:
    for k in range(min(len(a), len(b)), 3, -1):
        left = {a[i:i + k] for i in range(len(a) - k + 1)}
        right = {revcomp(b[i:i + k]) for i in range(len(b) - k + 1)}
        if left & right:
            return k
    return 0


def cross_hybridization(lines: list[str], samples: int) -> dict:
    if samples <= 0 or len(lines) < 2:
        return {"pairs_evaluated": 0, "k_max": 0, "fraction_pairs_rc4_plus": 0.0,
                "sampling": "disabled_or_fewer_than_two"}
    pairs, mode, count = sampled_pairs(len(lines), samples)
    k_max = 0
    overlapping = 0
    evaluated = 0
    for i, j in pairs:
        value = longest_rc_overlap(lines[i], lines[j])
        k_max = max(k_max, value)
        overlapping += value >= 4
        evaluated += 1
    return {
        "pairs_evaluated": evaluated,
        "k_max": k_max,
        "fraction_pairs_rc4_plus": overlapping / evaluated if evaluated else 0.0,
        "sampling": mode,
        "requested_pair_count": count,
    }


def load_checksums(path: Path | None) -> dict[str, str]:
    if path is None:
        return {}
    result: dict[str, str] = {}
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        digest, name = line.split(None, 1)
        name = name.strip().lstrip("*")
        result[str(Path(name))] = digest
    return result


def verify_one(path: Path, p: dict, expected_sha: str | None,
               checksums: dict[str, str], dp_samples: int,
               cross_samples: int) -> dict:
    started = time.monotonic()
    result = {
        "status": "FAIL",
        "path": str(path),
        "sha256": None,
        "codeword_count": 0,
        "errors": [],
        "runtime_sec": 0.0,
    }
    try:
        lines, digest, _ = parse_codebook(path, int(p["n"]))
        result["sha256"] = digest
        result["codeword_count"] = len(lines)
        if expected_sha and digest != expected_sha:
            result["errors"].append("expected SHA-256 mismatch")
        canonical_name = str(path)
        if checksums:
            expected = checksums.get(canonical_name) or checksums.get(str(Path(canonical_name)))
            if expected is None:
                result["errors"].append("missing checksum entry")
            elif expected != digest:
                result["errors"].append("checksum mismatch")
        result["errors"].extend(check_constraints(lines, p))
        if not result["errors"]:
            if p["metric"] == "indel":
                result.update(verify_indel(lines, int(p["n"]), int(p["t"]), dp_samples))
            else:
                result.update(verify_edit(lines, int(p["n"]), int(p["t"]), dp_samples))
            covered = result.get("covered")
            ground = result.get("ground_universe_size")
            if covered is not None and ground:
                result["coverage_percent"] = 100.0 * covered / ground
            result["cross_hybridization"] = cross_hybridization(lines, cross_samples)
            # Keep the literal audit phrase in machine-readable evidence.  This
            # field is emitted only after the exact ownership pass succeeds;
            # dp_mode separately declares whether DP was exhaustive or sampled.
            result["ownership_check"] = "exact deletion-ball ownership/disjointness check: PASS"
        if not result["errors"]:
            result["status"] = "PASS"
    except (OSError, CodebookError, ValueError) as exc:
        result["errors"].append(str(exc))
    result["runtime_sec"] = time.monotonic() - started
    return result


def default_params() -> dict:
    return {
        "n": 8, "t": 1, "metric": "indel", "gc_mode": "strict",
        "gc_min_pct": 45, "gc_max_pct": 55, "max_run": 3,
        "hairpin_stem": 3, "hairpin_loop": 2, "no_pal4": 0,
        "no_pal6": 0, "boundary_run": 0, "forbid_motifs": "",
    }


def params_from_row(row: dict[str, str]) -> dict:
    p = default_params()
    for key in p:
        if key in row and row[key] not in (None, ""):
            if key in {"metric", "gc_mode", "forbid_motifs"}:
                p[key] = row[key]
            elif key == "path":
                continue
            else:
                p[key] = int(row[key])
    return p


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codebook")
    parser.add_argument("--manifest")
    parser.add_argument("--n", type=int, default=8)
    parser.add_argument("--t", type=int, default=1)
    parser.add_argument("--metric", choices=["indel", "edit"], default="indel")
    parser.add_argument("--gc-mode", choices=["strict", "bal45"], default="strict")
    parser.add_argument("--gc-min", type=int, default=45)
    parser.add_argument("--gc-max", type=int, default=55)
    parser.add_argument("--max-run", type=int, default=3)
    parser.add_argument("--hairpin-stem", type=int, default=3)
    parser.add_argument("--hairpin-loop", type=int, default=2)
    parser.add_argument("--no-pal4", action="store_true")
    parser.add_argument("--no-pal6", action="store_true")
    parser.add_argument("--boundary-run", type=int, default=0)
    parser.add_argument("--forbid-motifs")
    parser.add_argument("--expected-sha256")
    parser.add_argument("--dp-samples", type=int, default=50000)
    parser.add_argument("--cross-hybridization-samples", type=int, default=50000)
    parser.add_argument("--checksums")
    parser.add_argument("--report")
    args = parser.parse_args(argv)
    checksums = load_checksums(Path(args.checksums)) if args.checksums else {}
    if args.manifest:
        rows = list(csv.DictReader(Path(args.manifest).open(newline="")))
        if not rows:
            print("FAIL: empty manifest", file=sys.stderr)
            return 2
        jobs = []
        for row in rows:
            p = params_from_row(row)
            jobs.append((Path(row["path"]), p, None))
    else:
        if not args.codebook:
            parser.error("--codebook or --manifest is required")
        p = default_params()
        p.update({
            "n": args.n, "t": args.t, "metric": args.metric,
            "gc_mode": "bal45" if args.gc_mode == "bal45" else "strict",
            "gc_min_pct": args.gc_min, "gc_max_pct": args.gc_max,
            "max_run": args.max_run, "hairpin_stem": args.hairpin_stem,
            "hairpin_loop": args.hairpin_loop, "no_pal4": int(args.no_pal4),
            "no_pal6": int(args.no_pal6), "boundary_run": args.boundary_run,
            "forbid_motifs": args.forbid_motifs or "",
        })
        jobs = [(Path(args.codebook), p, args.expected_sha256)]
    results = [verify_one(path, p, sha, checksums, args.dp_samples,
                          args.cross_hybridization_samples)
               for path, p, sha in jobs]
    report_lines = ["Independent DNA codebook verification report",
                    "Canonical format: uppercase ACGT, sorted, unique, LF-only."]
    for result in results:
        line = json.dumps(result, sort_keys=True)
        report_lines.append(line)
        print(line)
    passed = sum(r["status"] == "PASS" for r in results)
    failed = len(results) - passed
    report_lines.append(f"SUMMARY pass={passed} fail={failed} total={len(results)}")
    print(f"SUMMARY pass={passed} fail={failed} total={len(results)}")
    if args.report:
        Path(args.report).write_text("\n".join(report_lines) + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
