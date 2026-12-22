#!/usr/bin/env python3
"""Independent integer/DFS enumeration of the constrained DNA universe.

This module deliberately does not import the C engine or its lookup tables.  It
is used by the dual-certificate verifier to re-enumerate every feasible source
strand and every exact deletion ball with Python arbitrary-precision integers.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator


@dataclass(frozen=True)
class UniverseConfig:
    n: int
    gc_mode: str = "strict"
    gc_min_pct: int = 45
    gc_max_pct: int = 55
    max_run: int = 3
    hairpin_stem: int = 3
    hairpin_loop: int = 2
    no_pal4: int = 0
    no_pal6: int = 0
    boundary_run: int = 0


def _reverse_complement_table(k: int) -> list[int]:
    table = [0] * (1 << (2 * k))
    for code in range(len(table)):
        value = 0
        for i in range(k):
            base = (code >> (2 * (k - 1 - i))) & 3
            value |= (3 - base) << (2 * i)
        table[code] = value
    return table


REV = {k: _reverse_complement_table(k) for k in range(1, 7)}


def chunk_code(seq: list[int], start: int, k: int) -> int:
    value = 0
    for i in range(k):
        value |= seq[start + i] << (2 * i)
    return value


def deletion_ball(x: int, n: int, t: int) -> list[int]:
    """Return every distinct exact t-deletion word, independently generated."""
    if t == 0:
        return [x]
    if t < 0 or t >= n or t > 3:
        raise ValueError("dual verifier supports deletion radii 0..3")
    if t == 1:
        positions = ((i,) for i in range(n))
    elif t == 2:
        positions = ((i, j) for i in range(n) for j in range(i + 1, n))
    else:
        positions = ((i, j, k) for i in range(n - 2) for j in range(i + 1, n - 1) for k in range(j + 1, n))
    result: set[int] = set()
    for deleted in positions:
        y = x
        length = n
        # Descending positions keep the remaining original indices stable.
        for p in sorted(deleted, reverse=True):
            low_mask = (1 << (2 * p)) - 1
            high = y >> (2 * (p + 1))
            y = (high << (2 * p)) | (y & low_mask)
            length -= 1
        result.add(y)
    return list(result)


def gc_limits(cfg: UniverseConfig) -> tuple[int, int]:
    n = cfg.n
    if cfg.gc_mode == "bal45":
        return n // 2, (n + 1) // 2
    if cfg.gc_mode != "strict":
        raise ValueError("gc_mode must be strict or bal45")
    minimum = (cfg.gc_min_pct * n + 99) // 100
    maximum = (cfg.gc_max_pct * n) // 100
    return minimum, maximum


def feasible_universe(cfg: UniverseConfig) -> Iterator[int]:
    """Yield each feasible encoded strand exactly once.

    Hairpin and palindrome checks are incremental: only a suffix ending at the
    newly appended symbol can be new.  This avoids a full O(n^2) check at every
    leaf while preserving the C predicate's exact semantics.
    """
    n = cfg.n
    if not 1 <= n <= 12:
        raise ValueError("n must be in 1..12")
    min_gc, max_gc = gc_limits(cfg)
    if min_gc > max_gc:
        return
    if cfg.boundary_run and 2 * cfg.boundary_run > cfg.max_run:
        return
    stem = cfg.hairpin_stem
    loop = cfg.hairpin_loop
    hairpin_active = stem > 0 and 2 * stem + loop <= n
    seq = [0] * n
    chunk_at: dict[int, int] = {}
    eligible: dict[int, int] = {}

    def rec(pos: int, gc: int, last: int, run: int, encoded: int) -> Iterator[int]:
        if pos == n:
            if cfg.boundary_run:
                prefix = 1
                while prefix < n and seq[prefix] == seq[0]:
                    prefix += 1
                suffix = 1
                while suffix < n and seq[n - 1 - suffix] == seq[n - 1]:
                    suffix += 1
                if prefix > cfg.boundary_run or suffix > cfg.boundary_run:
                    return
            yield encoded
            return
        left = n - pos - 1
        for base in range(4):
            new_gc = gc + (1 if base in (1, 2) else 0)
            if new_gc > max_gc or new_gc + left < min_gc:
                continue
            new_run = run + 1 if pos and base == last else 1
            if cfg.max_run > 0 and new_run > cfg.max_run:
                continue
            seq[pos] = base
            new_encoded = encoded | (base << (2 * pos))
            added_eligible: int | None = None
            eligible_key: int | None = None
            old_chunk: int | None = None
            chunk_start: int | None = None
            reject = False
            if hairpin_active and pos + 1 >= stem:
                chunk_start = pos - stem + 1
                new_chunk = chunk_code(seq, chunk_start, stem)
                eligible_start = chunk_start - stem - loop
                if eligible_start >= 0:
                    old_eligible_chunk = chunk_at.get(eligible_start)
                    if old_eligible_chunk is None:
                        raise RuntimeError("internal hairpin enumeration error")
                    eligible_key = REV[stem][old_eligible_chunk]
                    eligible[eligible_key] = eligible.get(eligible_key, 0) + 1
                    added_eligible = eligible_start
                old_chunk = chunk_at.get(chunk_start, 0)
                chunk_at[chunk_start] = new_chunk
                if eligible.get(new_chunk, 0):
                    reject = True
            if not reject:
                for k, enabled in ((4, cfg.no_pal4), (6, cfg.no_pal6)):
                    if enabled and pos + 1 >= k:
                        value = chunk_code(seq, pos - k + 1, k)
                        if value == REV[k][value]:
                            reject = True
                            break
            if not reject:
                yield from rec(pos + 1, new_gc, base, new_run, new_encoded)
            if added_eligible is not None and eligible_key is not None:
                remaining = eligible[eligible_key] - 1
                if remaining:
                    eligible[eligible_key] = remaining
                else:
                    del eligible[eligible_key]
            if chunk_start is not None:
                if old_chunk:
                    chunk_at[chunk_start] = old_chunk
                else:
                    chunk_at.pop(chunk_start, None)

    yield from rec(0, 0, 0, 0, 0)


def count_universe(cfg: UniverseConfig) -> int:
    return sum(1 for _ in feasible_universe(cfg))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, required=True)
    parser.add_argument("--gc-mode", default="strict")
    parser.add_argument("--gc-min", type=int, default=45)
    parser.add_argument("--gc-max", type=int, default=55)
    parser.add_argument("--max-run", type=int, default=3)
    parser.add_argument("--hairpin-stem", type=int, default=3)
    parser.add_argument("--hairpin-loop", type=int, default=2)
    parser.add_argument("--no-pal4", action="store_true")
    parser.add_argument("--no-pal6", action="store_true")
    parser.add_argument("--boundary-run", type=int, default=0)
    args = parser.parse_args()
    cfg = UniverseConfig(args.n, args.gc_mode, args.gc_min, args.gc_max,
                         args.max_run, args.hairpin_stem, args.hairpin_loop,
                         int(args.no_pal4), int(args.no_pal6), args.boundary_run)
    print(f"V={count_universe(cfg)}")
