#!/usr/bin/env python3
"""Synthetic DNA-storage channel pilot using only Python's standard library.

The channel is a parametric model, not a wet-lab Nanopore/Illumina trace. The
decoder is exact inside its declared radius and declares ambiguity/erasure outside
that radius; it does not claim maximum-likelihood decoding for arbitrary noise.
"""
from __future__ import annotations

import csv
import hashlib
import math
import os
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASES = "ACGT"
VALUE = {b: i for i, b in enumerate(BASES)}
P_VALUES = [0.0, 0.001, 0.002, 0.005, 0.010, 0.020, 0.050]
TRIALS = int(os.environ.get("SIM_TRIALS", "1000"))
# The requested experiment seed is deliberately not offset per configuration.
# Every Monte Carlo call uses this exact value; the CSV records it explicitly.
SIM_SEED = 20261220


def read_codebook(relative: str) -> list[str]:
    return (ROOT / relative).read_text().splitlines()


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def codebook_digest(codebook: list[str]) -> str:
    canonical = ("\n".join(codebook) + "\n").encode("ascii")
    return hashlib.sha256(canonical).hexdigest()


def gc_count(s: str) -> int:
    return sum(b in "CG" for b in s)


def max_run(s: str) -> int:
    best = run = 1
    for i in range(1, len(s)):
        run = run + 1 if s[i] == s[i - 1] else 1
        best = max(best, run)
    return best


def revcomp(s: str) -> str:
    return s.translate(str.maketrans("ACGT", "TGCA"))[::-1]


def hairpin(s: str, stem: int = 3, loop: int = 2) -> bool:
    n = len(s)
    if 2 * stem + loop > n:
        return False
    for i in range(n - stem + 1):
        for j in range(i + stem + loop, n - stem + 1):
            if s[i:i + stem] == revcomp(s[j:j + stem]):
                return True
    return False


def feasible(s: str, constrained: bool) -> bool:
    if not constrained:
        return True
    n = len(s)
    return (100 * gc_count(s) >= 45 * n and 100 * gc_count(s) <= 55 * n
            and max_run(s) <= 3 and not hairpin(s))


def random_codebook(n: int, count: int, constrained: bool, seed: int) -> list[str]:
    rng = random.Random(seed)
    result: set[str] = set()
    while len(result) < count:
        s = "".join(rng.choice(BASES) for _ in range(n))
        if feasible(s, constrained):
            result.add(s)
    return sorted(result)


def neighbors(s: str, metric: str):
    n = len(s)
    for i in range(n):
        yield s[:i] + s[i + 1:]
    for i in range(n + 1):
        for b in BASES:
            yield s[:i] + b + s[i:]
    if metric == "edit":
        for i in range(n):
            for b in BASES:
                if b != s[i]:
                    yield s[:i] + b + s[i + 1:]


def decode_received(received: str, n: int, t: int, metric: str,
                    code_set: set[str]) -> str | None:
    """Return the unique codeword within t edits/indels, or None.

    The search is over inverse channel operations from the received word. It is
    exact for the declared radius; multiple candidates are declared erasures.
    """
    if abs(len(received) - n) > t:
        return None
    current = {received}
    seen = {received}
    candidates: set[str] = set()
    for depth in range(t + 1):
        if depth:
            following: set[str] = set()
            remaining = t - depth
            for s in current:
                for q in neighbors(s, metric):
                    if q in seen or abs(len(q) - n) > remaining:
                        continue
                    seen.add(q)
                    following.add(q)
            current = following
        for s in current:
            if len(s) == n and s in code_set:
                candidates.add(s)
        if not current:
            break
    if len(candidates) == 1:
        return next(iter(candidates))
    return None


def corrupt(s: str, p: float, channel: str, rng: random.Random) -> str:
    if p <= 0:
        return s
    out: list[str] = []
    n = len(s)
    for i, b in enumerate(s):
        factor = 1.0
        if channel == "homopolymer_biased":
            run = 1
            j = i - 1
            while j >= 0 and s[j] == b:
                run += 1
                j -= 1
            j = i + 1
            while j < n and s[j] == b:
                run += 1
                j += 1
            factor = 4.0 if run >= 3 else (2.0 if run >= 2 else 1.0)
        if channel == "mixed_proxy":
            r = rng.random()
            if r < 0.40 * p:
                continue
            if r < 0.70 * p:
                out.append(rng.choice(BASES))
                out.append(b)
            elif r < p:
                out.append(rng.choice([x for x in BASES if x != b]))
            else:
                out.append(b)
        else:
            pe = min(1.0, p * factor)
            r = rng.random()
            if r < pe / 2:
                continue
            if r < pe:
                out.append(rng.choice(BASES))
                out.append(b)
            else:
                out.append(b)
    return "".join(out)


def bits(s: str) -> str:
    return "".join(f"{VALUE[b]:02b}" for b in s)


def wilson(successes: int, trials: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if trials <= 0:
        return 0.0, 0.0
    proportion = successes / trials
    denominator = 1 + z * z / trials
    center = (proportion + z * z / (2 * trials)) / denominator
    half = z * math.sqrt(proportion * (1 - proportion) / trials +
                         z * z / (4 * trials * trials)) / denominator
    return max(0.0, center - half), min(1.0, center + half)


def crc16_ccitt(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def payload_noiseless(codebook: list[str]) -> dict:
    payload = (b"Biochemically constrained DNA indel codebook reproducibility payload. " * 24)
    payload = payload[:1024] if len(payload) >= 1024 else payload + b"X" * (1024 - len(payload))
    header = b"DNC1" + len(payload).to_bytes(4, "big") + crc16_ccitt(payload).to_bytes(2, "big")
    frame = header + payload
    bit_string = "".join(f"{b:08b}" for b in frame)
    k = int(math.floor(math.log2(len(codebook))))
    if k < 1:
        raise ValueError("codebook too small for payload framing")
    padded = bit_string + "0" * ((-len(bit_string)) % k)
    indices = [int(padded[i:i + k], 2) for i in range(0, len(padded), k)]
    # A power-of-two prefix makes every fixed-width digit directly addressable.
    prefix = codebook[:2 ** k]
    strands = [prefix[i] for i in indices]
    lookup = {s: i for i, s in enumerate(prefix)}
    recovered_bits = "".join(f"{lookup[s]:0{k}b}" for s in strands)
    recovered_frame = bytes(int(recovered_bits[i:i + 8], 2)
                            for i in range(0, len(frame) * 8, 8))
    magic = recovered_frame[:4]
    length = int.from_bytes(recovered_frame[4:8], "big")
    crc = int.from_bytes(recovered_frame[8:10], "big")
    body = recovered_frame[10:10 + length]
    ok = (magic == b"DNC1" and length == len(payload) and body == payload and
          crc16_ccitt(body) == crc)
    return {"status": "PASS" if ok else "FAIL", "payload_bytes": len(payload),
            "frame_bytes": len(frame), "bits_per_strand": k, "strands": len(strands),
            "crc16": f"0x{crc:04X}"}


def radius_sanity(codebook: list[str], n: int, t: int) -> dict:
    code_set = set(codebook)
    checked = 0
    failures = 0
    for original in codebook[: min(16, len(codebook))]:
        received = []
        if t == 1:
            received = [original[:i] + original[i + 1:] for i in range(n)]
            received += [original[:i] + b + original[i:] for i in range(n + 1) for b in BASES]
        else:
            received = [original[:i] + original[i + 1:] for i in range(n)]
            received += [original[:i] + b + original[i:] for i in range(n + 1) for b in BASES]
        for z in received:
            checked += 1
            if decode_received(z, n, t, "indel", code_set) != original:
                failures += 1
    return {"status": "PASS" if failures == 0 else "FAIL", "checked": checked,
            "failures": failures}


def simulate_one(codebook: list[str], n: int, t: int, channel: str, p: float,
                 trials: int, seed: int, decoder_metric: str | None = None,
                 decoder_t: int | None = None) -> dict:
    code_set = set(codebook)
    metric = decoder_metric or ("edit" if channel == "mixed_proxy" else "indel")
    decoder_t = decoder_t if decoder_t is not None else (1 if metric == "edit" else t)
    rng = random.Random(seed)
    correct = erasure = silent = 0
    ber_sum = 0.0
    for _ in range(trials):
        original = codebook[rng.randrange(len(codebook))]
        received = corrupt(original, p, channel, rng)
        decoded = decode_received(received, n, decoder_t, metric, code_set)
        if decoded == original:
            correct += 1
        elif decoded is None:
            erasure += 1
            ber_sum += 1.0
        else:
            silent += 1
            a, b = bits(original), bits(decoded)
            ber_sum += sum(x != y for x, y in zip(a, b)) / len(a)
    low, high = wilson(trials - correct, trials)
    return {
        "corrected": correct, "erasure": erasure, "silent_misdecode": silent,
        "fer": (trials - correct) / trials if trials else 0.0,
        "fer_wilson_low": low, "fer_wilson_high": high,
        "ber_erasure_worst_case": ber_sum / trials if trials else 0.0,
        "decoder_metric": metric, "decoder_t": decoder_t, "seed": seed,
    }


def main() -> int:
    proposed8 = read_codebook("data/codebook_n8_t1_strict.txt")
    proposed10 = read_codebook("data/codebook_n10_t1_strict.txt")
    proposed10_t2 = read_codebook("data/codebook_n10_t2_strict.txt")
    vt8 = read_codebook("data/baselines/tenengolts_n8_t1_strict.txt")
    random_bio = random_codebook(8, len(proposed8), True, SIM_SEED)
    random_raw = random_codebook(8, len(proposed8), False, SIM_SEED)
    # Persist the deterministic synthetic controls so every simulation CSV hash
    # has auditable bytes; these are controls, not standard-manifest incumbents.
    control_dir = ROOT / "data" / "controls"
    control_dir.mkdir(parents=True, exist_ok=True)
    for name, codebook in (("random_bio_n8_matched", random_bio),
                           ("random_unconstrained_n8_matched", random_raw)):
        with (control_dir / f"{name}.txt").open("w", encoding="ascii", newline="\n") as handle:
            handle.write("\n".join(codebook) + "\n")
    configs = [
        ("proposed_n8_t1", proposed8, 8, 1, P_VALUES, TRIALS),
        ("proposed_n10_t1", proposed10, 10, 1, [0.0, 0.001, 0.005, 0.010, 0.020], TRIALS),
        ("proposed_n10_t2", proposed10_t2, 10, 2, [0.0, 0.001, 0.005, 0.010], max(200, TRIALS // 2)),
        ("tenengolts_n8_t1", vt8, 8, 1, [0.0, 0.001, 0.005, 0.010], TRIALS),
        ("random_bio_n8_matched", random_bio, 8, 1, [0.0, 0.001, 0.005, 0.010], TRIALS),
        ("random_unconstrained_n8_matched", random_raw, 8, 1, [0.0, 0.001, 0.005, 0.010], TRIALS),
    ]
    rows: list[dict[str, object]] = []
    deferred: list[str] = []
    for name, codebook, n, t, ps, trials in configs:
        for channel in ("symmetric_indel", "mixed_proxy", "homopolymer_biased"):
            if t > 1 and channel == "mixed_proxy":
                deferred.append(f"{name}/{channel}: full-edit t>1 Monte Carlo deferred")
                continue
            for p in ps:
                result = simulate_one(codebook, n, t, channel, p, trials,
                                      SIM_SEED)
                row = {
                    "codebook": name, "n": n, "t": t, "channel": channel, "p": p,
                    "trials": trials, **result,
                    "status": "PILOT_MEASURED",
                    "sha256": codebook_digest(codebook),
                }
                rows.append(row)
    fields = ["codebook", "n", "t", "channel", "p", "trials", "corrected", "erasure",
              "silent_misdecode", "fer", "fer_wilson_low", "fer_wilson_high",
              "ber_erasure_worst_case", "decoder_metric", "decoder_t", "seed", "status", "sha256"]
    with (ROOT / "results/simulation_summary.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    payload = payload_noiseless(proposed8)
    sanity = radius_sanity(proposed8, 8, 1)
    report = [
        "# Synthetic DNA-storage channel pilot",
        "",
        f"Monte Carlo pilot uses up to {TRIALS} trials per measured point (override with SIM_TRIALS); "
        f"the t=2 configuration uses half that count, and exact per-row counts are in the CSV. "
        f"Every run uses the exact seed {SIM_SEED}; the seed column records each call.",
        "These are synthetic parametric channels, not empirical wet-lab sequencing data.",
        "BER is reported with erasures counted as worst-case bit errors; FER includes",
        "corrected failures, declared erasures, and silent misdecodes. Wilson 95% CIs",
        "are for FER. Exact radius decoding declares ambiguity as erasure.",
        "",
        f"Noiseless payload/CRC round-trip: **{payload['status']}** ({payload['payload_bytes']} payload bytes, "
        f"{payload['strands']} strands, {payload['bits_per_strand']} bits/strand).",
        f"Single-error pure-indel sanity check: **{sanity['status']}** "
        f"({sanity['checked']} received words, {sanity['failures']} failures).",
        "",
        "## Channel definitions",
        "",
        "- `symmetric_indel`: per-base deletion/insertion events, equal probability split.",
        "- `mixed_proxy`: 40% deletion, 30% insertion, 30% substitution of total p; "
        "decoded with the full-edit radius-one decoder.",
        "- `homopolymer_biased`: indel probability multiplied by 2 for run length 2 and "
        "by 4 for run length at least 3, capped at one.",
        "- The matched random control codebooks are generated with the same exact seed "
        "and are synthetic controls, not published baseline codebooks.",
        "",
        "## Deferred / limitations",
        "",
        "Full standard sweeps beyond the measured pilot grid, full nearest-neighbor "
        "decoding outside the declared radius, and empirical Nanopore/Illumina traces "
        "are not claimed by this pilot. Separate bounded n=12 and noisy-payload "
        "experiments are recorded in `simulation_full_report.md`.",
        "",
    ] + [f"- {item}" for item in deferred] + [""]
    (ROOT / "results/simulation_report.md").write_text("\n".join(report))
    print(f"Simulation pilot rows={len(rows)} payload={payload['status']} sanity={sanity['status']}")
    return 0 if payload["status"] == "PASS" and sanity["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
