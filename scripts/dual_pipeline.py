#!/usr/bin/env python3
"""Generate and independently seal/verify exact dual certificates.

Every source universe is regenerated from its declared constraints.  Failed
or incomplete certificates are rejected, never promoted by heuristic value.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from verify_dual_cert import read_meta, seal, verify
CERT_DIR = ROOT / "data" / "dual_certs"
LOG_DIR = ROOT / "results" / "dual_pipeline"

SPECS = [
    ("n8_t1_strict", dict(n=8, t=1, gc_mode="strict")),
    ("n9_t1_bal45", dict(n=9, t=1, gc_mode="bal")),
    ("n10_t1_strict", dict(n=10, t=1, gc_mode="strict")),
    ("n11_t1_strict", dict(n=11, t=1, gc_mode="strict")),
    ("n12_t1_strict", dict(n=12, t=1, gc_mode="strict")),
    ("n10_t2_strict", dict(n=10, t=2, gc_mode="strict")),
    ("n12_t2_strict", dict(n=12, t=2, gc_mode="strict")),
]


def integer(path: Path, key: str) -> int:
    try:
        return int(read_meta(path)[key])
    except (OSError, KeyError, ValueError) as exc:
        raise RuntimeError(f"{path}: missing/invalid {key}") from exc


def run_job(name: str, spec: dict, time_limit: float, iterations: int, seed: int = 1) -> dict:
    started = time.time()
    stamp = time.strftime("%Y%m%dT%H%M%S")
    log = LOG_DIR / f"{name}.{stamp}.{os.getpid()}.log"
    prefix = CERT_DIR / name
    record = {"name": name, "spec": spec, "started_unix": started, "log": str(log)}
    command = [
        str(ROOT / "bin" / "compute_dual_mwu"), "-n", str(spec["n"]), "-t", str(spec["t"]),
        "--gc-mode", spec["gc_mode"], "--out-prefix", str(prefix),
        "--time-limit", str(time_limit), "--iterations", str(iterations),
    ]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    try:
        with log.open("w") as stream:
            completed = subprocess.run(command, cwd=ROOT, env=env, stdout=stream,
                                       stderr=subprocess.STDOUT, timeout=time_limit + 30,
                                       check=False)
        record["generator_exit"] = completed.returncode
        if completed.returncode == 3:
            record["status"] = "EMPTY_UNIVERSE"
            return record
        if completed.returncode != 0:
            record["status"] = "GENERATOR_FAIL"
            return record
        meta_path = Path(str(prefix) + ".meta")
        meta = read_meta(meta_path)
        record.update({k: meta.get(k) for k in
                       ("scale", "sum_W", "U_dual", "U_trivial", "timed_out")})
        record["V"] = meta.get("v_count")
        record["Y_union"] = meta.get("y_union")
        # A timeout is evidence about the heuristic, not a substitute for the
        # independent exact verifier.  Seal and verify every generator output;
        # only a full PASS is eligible for canonical promotion.
        sealed = seal(meta_path)
        result = verify(sealed)
        record.update({k: result[k] for k in ("cert_sha256", "payload_sha256", "U_dual", "U_trivial")})
        record["heuristic_timed_out"] = meta.get("heuristic_timed_out", "0")
        record["certification_timed_out"] = meta.get("certification_timed_out", "0")
        record["status"] = "PASS"
        # Atomic destination update only after full independent verification.
        for suffix in (".u64", ".meta", ".payload.u64"):
            source = Path(str(prefix) + suffix)
            destination = CERT_DIR / (name + suffix)
            if source.exists():
                temporary = CERT_DIR / (name + suffix + f".tmp.{os.getpid()}")
                shutil.copyfile(source, temporary)
                os.replace(temporary, destination)
        # Keep only canonical sealed files in the destination directory.
        for path in CERT_DIR.glob(name + ".u64.payload.u64"):
            path.unlink()
        record["cert_path"] = str(CERT_DIR / (name + ".u64"))
        record["canonical_cert_sha256"] = __import__("hashlib").sha256((CERT_DIR / (name + ".u64")).read_bytes()).hexdigest()
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        record["status"] = "ERROR"
        record["error"] = str(exc)
    record["elapsed_sec"] = time.time() - started
    return record


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", nargs="*", choices=[name for name, _ in SPECS])
    parser.add_argument("--time-limit", type=float, default=180.0)
    parser.add_argument("--iterations", type=int, default=20)
    args = parser.parse_args()
    CERT_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    selected = [item for item in SPECS if not args.only or item[0] in args.only]
    records = []
    for name, spec in selected:
        record = run_job(name, spec, args.time_limit, args.iterations)
        records.append(record)
        print(json.dumps(record, sort_keys=True), flush=True)
        (LOG_DIR / (name + ".latest.json")).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    passed = sum(r["status"] == "PASS" for r in records)
    print(f"DUAL_PIPELINE_SUMMARY attempted={len(records)} pass={passed} other={len(records)-passed}")
    return 0 if passed == len(records) else 1


if __name__ == "__main__":
    raise SystemExit(main())
