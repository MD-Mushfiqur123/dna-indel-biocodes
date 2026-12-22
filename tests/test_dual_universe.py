#!/usr/bin/env python3
"""Cross-check independent universe enumeration and deletion balls."""
from __future__ import annotations

import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dual_universe import UniverseConfig, count_universe, deletion_ball  # noqa: E402
from verify_codebook import deletion_ball as reference_ball, encode  # noqa: E402


def main() -> int:
    rng = random.Random(7)
    cases = []
    for n in range(2, 9):
        for _ in range(5):
            mode = rng.choice(["strict", "bal45"])
            lo = rng.choice([0, 25, 45, 50])
            hi = rng.choice([55, 75, 100])
            if lo > hi:
                lo, hi = hi, lo
            max_run = rng.choice([0, 2, 3, n])
            stem = rng.choice([0, 1, 2, 3])
            loop = rng.choice([0, 1, 2])
            pal4 = rng.choice([0, 1])
            pal6 = rng.choice([0, 1])
            boundary = rng.choice([0, 1, 2])
            if boundary and max_run > 0 and 2 * boundary > max_run:
                boundary = 0
            cases.append((n, mode, lo, hi, max_run, stem, loop, pal4, pal6, boundary))
    with tempfile.TemporaryDirectory(prefix="dual-universe-") as directory:
        helper = Path(directory) / "count_config"
        subprocess.run(["cc", "-Iinclude", "-O2", "-std=c11", "-o", str(helper),
                        "tests/count_config.c", "-lm"], cwd=ROOT, check=True)
        for case in cases:
            n, mode, lo, hi, max_run, stem, loop, pal4, pal6, boundary = case
            cfg = UniverseConfig(n, mode, lo, hi, max_run, stem, loop, pal4, pal6, boundary)
            python_count = count_universe(cfg)
            args = [str(helper), str(n), "1" if mode == "bal45" else "0", str(lo), str(hi),
                    str(max_run), str(stem), str(loop), str(pal4), str(pal6), str(boundary)]
            c_count = int(subprocess.check_output(args, text=True))
            if python_count != c_count:
                print(f"MISMATCH {case} python={python_count} C={c_count}")
                return 1
    print(f"NONDEFAULT_UNIVERSE_CROSSCHECK=PASS cases={len(cases)}")
    rng = random.Random(19)
    comparisons = 0
    for n in range(2, 9):
        for t in (1, 2, 3):
            if t >= n:
                continue
            for _ in range(20):
                strand = "".join(rng.choice("ACGT") for _ in range(n))
                expected = {encode(word) for word in reference_ball(strand, t)}
                actual = set(deletion_ball(encode(strand), n, t))
                if expected != actual:
                    print(f"BALL_MISMATCH n={n} t={t} strand={strand}")
                    return 1
                comparisons += 1
    print(f"DELETION_BALL_INDEPENDENT_COMPARISON=PASS cases={comparisons}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
