#!/usr/bin/env python3
"""Extended synthetic-channel and end-to-end payload experiments.

This script reuses the independently written pilot channel primitives but writes
separate full-result artifacts. All sample sizes are reported explicitly.
"""
from __future__ import annotations

import csv
import json
import math
import os
import random
import shutil
from pathlib import Path

import simulate_dna_storage as sim
from verify_codebook import lcs_length, levenshtein

ROOT = Path(__file__).resolve().parents[1]
FULL_TRIALS = int(os.environ.get("SIM_FULL_TRIALS", "1000"))
PAYLOAD_TRIALS = int(os.environ.get("SIM_PAYLOAD_TRIALS", "50"))
# The named t=2 pure-indel decoder grids are not reduced to pilot-sized cells.
T2_INDEL_TRIALS = max(1000, FULL_TRIALS)


def make_frame(codebook: list[str]) -> dict:
    payload = (b"Biochemically constrained DNA indel codebook reproducibility payload. " * 24)
    payload = payload[:1024] if len(payload) >= 1024 else payload + b"X" * (1024 - len(payload))
    header = b"DNC1" + len(payload).to_bytes(4, "big") + sim.crc16_ccitt(payload).to_bytes(2, "big")
    frame = header + payload
    bit_string = "".join(f"{b:08b}" for b in frame)
    k = int(math.floor(math.log2(len(codebook))))
    padded = bit_string + "0" * ((-len(bit_string)) % k)
    indices = [int(padded[i:i + k], 2) for i in range(0, len(padded), k)]
    prefix = codebook[:2 ** k]
    return {"payload": payload, "frame": frame, "k": k, "prefix": prefix,
            "strands": [prefix[i] for i in indices]}


def decode_frame(received: list[str], frame_info: dict, n: int, decoder_t: int,
                 metric: str) -> tuple[str, bytes | None]:
    prefix = frame_info["prefix"]
    lookup = {s: i for i, s in enumerate(prefix)}
    code_set = set(prefix)
    k = frame_info["k"]
    indices: list[int] = []
    for z in received:
        decoded = sim.decode_received(z, n, decoder_t, metric, code_set)
        if decoded is None or decoded not in lookup:
            return "erasure", None
        indices.append(lookup[decoded])
    bit_string = "".join(f"{i:0{k}b}" for i in indices)
    if len(bit_string) < 80:
        return "silent", None
    first = bytes(int(bit_string[i:i + 8], 2) for i in range(0, 80, 8))
    if first[:4] != b"DNC1":
        return "silent", None
    length = int.from_bytes(first[4:8], "big")
    needed = (10 + length) * 8
    if needed > len(bit_string):
        return "silent", None
    raw = bytes(int(bit_string[i:i + 8], 2) for i in range(0, needed, 8))
    body = raw[10:]
    crc = int.from_bytes(raw[8:10], "big")
    if sim.crc16_ccitt(body) != crc:
        return "silent", body
    return "correct", body


def payload_trial(codebook: list[str], n: int, t: int, channel: str, p: float,
                  trials: int, seed: int) -> dict:
    info = make_frame(codebook)
    metric = "edit" if channel == "mixed_proxy" else "indel"
    decoder_t = 1 if metric == "edit" else t
    rng = random.Random(seed)
    correct = erasure = silent = 0
    ber_sum = 0.0
    for _ in range(trials):
        received = [sim.corrupt(s, p, channel, rng) for s in info["strands"]]
        status, body = decode_frame(received, info, n, decoder_t, metric)
        if status == "correct" and body == info["payload"]:
            correct += 1
        elif status == "erasure":
            erasure += 1
            ber_sum += 1.0
        else:
            silent += 1
            if body is not None and len(body) == len(info["payload"]):
                ber_sum += sum(a != b for a, b in zip(body, info["payload"])) / len(info["payload"])
            else:
                ber_sum += 1.0
    low, high = sim.wilson(trials - correct, trials)
    return {"corrected": correct, "erasure": erasure, "silent_misdecode": silent,
            "fer": (trials - correct) / trials, "fer_wilson_low": low,
            "fer_wilson_high": high, "ber": ber_sum / trials, "seed": seed,
            "decoder_metric": metric, "decoder_t": decoder_t,
            "payload_bytes": len(info["payload"]), "frame_bytes": len(info["frame"]),
            "bits_per_strand": info["k"], "strands_per_frame": len(info["strands"]),
            "crc16": f"0x{int.from_bytes(info['frame'][8:10], 'big'):04X}"}


def nearest_decode(received: str, codebook: list[str], metric: str) -> str | None:
    best = None
    best_distance = None
    tied = False
    for candidate in codebook:
        if metric == "edit":
            distance = levenshtein(received, candidate)
        else:
            distance = len(received) + len(candidate) - 2 * lcs_length(received, candidate)
        if best_distance is None or distance < best_distance:
            best_distance = distance
            best = candidate
            tied = False
        elif distance == best_distance:
            tied = True
    return None if tied else best


def nearest_check(codebook: list[str]) -> dict:
    tested = 0
    failures = 0
    # Exercise actual single deletions and insertions, not only noiseless words.
    # Keep the small baseline bounded so the standard-library check stays cheap.
    for original in codebook[:8]:
        received = [original[:i] + original[i + 1:] for i in range(len(original))]
        received += [original[:i] + b + original[i:]
                     for i in range(len(original) + 1) for b in "ACGT"]
        for z in received:
            tested += 1
            if nearest_decode(z, codebook, "indel") != original:
                failures += 1
    return {"tested": tested, "failures": failures,
            "status": "PASS" if failures == 0 else "FAIL",
            "scope": "128-codeword subset of the verified n=8 codebook; exact nearest-neighbor check over all single deletion/insertion words for eight codewords"}


def main() -> int:
    codebooks = {
        "proposed_n12_t1": (sim.read_codebook("data/codebook_n12_t1_strict.txt"), 12, 1),
        "proposed_n12_t2": (sim.read_codebook("data/codebook_n12_t2_strict.txt"), 12, 2),
        "proposed_n10_t2": (sim.read_codebook("data/codebook_n10_t2_strict.txt"), 10, 2),
        "proposed_n8_t1": (sim.read_codebook("data/codebook_n8_t1_strict.txt"), 8, 1),
    }
    rows: list[dict[str, object]] = []
    # Each tuple declares the decoder explicitly. A t=2 pure-indel codebook is
    # not represented as a t=2 full-Levenshtein codebook.
    configs = [
        ("proposed_n12_t1", [0.0, 0.001, 0.005, 0.010], FULL_TRIALS, "indel", 1),
        ("proposed_n12_t1", [0.0, 0.001, 0.005, 0.010], max(50, FULL_TRIALS // 20), "edit", 1),
        ("proposed_n12_t2", [0.0, 0.001, 0.005], T2_INDEL_TRIALS, "indel", 2),
        ("proposed_n12_t2", [0.0, 0.001, 0.005], max(50, FULL_TRIALS // 20), "edit", 1),
        ("proposed_n10_t2", [0.0, 0.001, 0.005], T2_INDEL_TRIALS, "indel", 2),
        ("proposed_n10_t2", [0.0, 0.001, 0.005], max(50, FULL_TRIALS // 20), "edit", 1),
    ]
    for name, ps, trials, metric, decoder_t in configs:
        codebook, n, t = codebooks[name]
        if metric == "edit":
            channels = ["mixed_proxy"]
        else:
            channels = ["symmetric_indel", "mixed_proxy", "homopolymer_biased"]
        for channel in channels:
            for p in ps:
                result = sim.simulate_one(codebook, n, t, channel, p, trials,
                                          sim.SIM_SEED,
                                          decoder_metric=metric, decoder_t=decoder_t)
                rows.append({"codebook": name + ("_edit_decoder" if metric == "edit" else "_indel_decoder"),
                             "n": n, "t": t, "channel": channel, "p": p, "trials": trials,
                             **result, "status": "FULL_EXTENSION_MEASURED",
                             "sha256": sim.codebook_digest(codebook)})
                print(f"FULL {name} {channel} decoder={metric}/{decoder_t} p={p} N={trials} FER={result['fer']:.6f}", flush=True)
    fields = ["codebook", "n", "t", "channel", "p", "trials", "corrected", "erasure",
              "silent_misdecode", "fer", "fer_wilson_low", "fer_wilson_high",
              "ber_erasure_worst_case", "decoder_metric", "decoder_t", "seed", "status", "sha256"]
    with (ROOT / "results/simulation_full_summary.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader(); writer.writerows(rows)

    payload_rows = []
    codebook, n, t = codebooks["proposed_n8_t1"]
    for channel in ["symmetric_indel", "mixed_proxy", "homopolymer_biased"]:
        for p in [0.0, 0.001, 0.005]:
            result = payload_trial(codebook, n, t, channel, p, PAYLOAD_TRIALS,
                                   sim.SIM_SEED)
            payload_rows.append({"codebook": "proposed_n8_t1", "n": n, "t": t,
                                 "channel": channel, "p": p, "trials": PAYLOAD_TRIALS, **result,
                                 "status": "END_TO_END_MEASURED"})
            print(f"PAYLOAD {channel} p={p} N={PAYLOAD_TRIALS} FER={result['fer']:.6f}", flush=True)
    payload_fields = ["codebook", "n", "t", "channel", "p", "trials", "corrected", "erasure",
                      "silent_misdecode", "fer", "fer_wilson_low", "fer_wilson_high",
                      "ber", "seed", "decoder_metric", "decoder_t", "payload_bytes",
                      "frame_bytes", "bits_per_strand", "strands_per_frame", "crc16", "status"]
    with (ROOT / "results/payload_simulation_summary.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=payload_fields, lineterminator="\n")
        writer.writeheader(); writer.writerows(payload_rows)

    # A subset of a verified code remains a code; using it keeps this exact
    # nearest-neighbor diagnostic bounded and avoids testing an arbitrary random
    # set that is not guaranteed to have a minimum-distance guarantee.
    nearest = nearest_check(codebook[:128])
    (ROOT / "results/nearest_neighbor_check.json").write_text(json.dumps(nearest, indent=2) + "\n")
    thermodynamics = {
        "RNAfold": shutil.which("RNAfold"), "primer3_core": shutil.which("primer3_core"),
        "status": "NOT_AVAILABLE_NO_THERMODYNAMIC_FOLDING" if not (shutil.which("RNAfold") or shutil.which("primer3_core")) else "AVAILABLE_MANUAL_RUN_REQUIRED",
        "note": "No nearest-neighbor energies or Delta G values were guessed."
    }
    (ROOT / "results/thermodynamics_status.json").write_text(json.dumps(thermodynamics, indent=2) + "\n")
    report = [
        "# Extended synthetic-channel and payload evaluation",
        "",
        f"Full-extension channel rows: {len(rows)}; payload frame rows: {len(payload_rows)}.",
        f"Payload frames use {len(make_frame(codebook)['payload'])} payload bytes, "
        f"{len(make_frame(codebook)['frame'])} frame bytes, and "
        f"{len(make_frame(codebook)['strands'])} strands per frame; trials per payload point: {PAYLOAD_TRIALS}.",
        f"Indel-decoder points: {sum(row['decoder_metric'] == 'indel' for row in rows)} rows; "
        f"trial counts are {sorted({row['trials'] for row in rows if row['decoder_metric'] == 'indel'})}.",
        f"Full-edit radius-one decoder diagnostics: {sum(row['decoder_metric'] == 'edit' for row in rows)} rows; "
        f"trial counts are {sorted({row['trials'] for row in rows if row['decoder_metric'] == 'edit'})}. "
        "These diagnostics do not claim t=2 full-edit correction.",
        f"All {len(payload_rows)} synthetic payload points use {PAYLOAD_TRIALS} trials per point.",
        f"All channels remain synthetic parametric models and every run uses exact seed {sim.SIM_SEED}. "
        "Exact radius decoding is used unless the separate small-codebook nearest-neighbor check is explicitly named.",
        "",
        f"Nearest-neighbor check: {nearest['status']} ({nearest['tested']} single-error received words from eight codewords in the 128-codeword subset).",
        "The t=2 codebooks are evaluated with pure-indel radius-two decoding; the separate edit-decoder rows use radius one and are not t=2 full-edit guarantees.",
        f"Thermodynamics: {thermodynamics['status']}.",
        "",
        "See `simulation_full_summary.csv` and `payload_simulation_summary.csv` for exact "
        "outcome counts and Wilson intervals. A frame becomes an erasure if any strand "
        "cannot be decoded into the framing prefix; no outer erasure-correcting code is claimed. "
        "Payload BER counts erasures as one and silent body mismatches by byte difference. "
        "No wet-lab performance claim is made.",
        "",
    ]
    (ROOT / "results/simulation_full_report.md").write_text("\n".join(report))
    print(f"FULL EXTENSION COMPLETE: {len(rows)} channel rows, {len(payload_rows)} payload rows")
    return 0 if nearest["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
