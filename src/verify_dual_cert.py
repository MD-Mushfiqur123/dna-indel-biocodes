#!/usr/bin/env python3
"""Independent exact verifier for sparse integer dual-packing certificates.

The certificate header is UTF-8 key=value text ending in END_HEADER.  The
payload is a sequence of little-endian <uint64 target, uint64 weight> pairs.
The header SHA-256 covers the payload; cert_sha256 in the sidecar meta file
covers the complete sealed certificate.  No C universe or load is trusted.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import time
from array import array
from pathlib import Path

from dual_universe import UniverseConfig, deletion_ball, feasible_universe

END = b"END_HEADER\n"


class CertError(ValueError):
    pass


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_meta(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        if "=" not in line:
            raise CertError(f"bad meta line: {line}")
        key, value = line.split("=", 1)
        result[key] = value
    return result


def seal(meta_path: Path) -> Path:
    meta = read_meta(meta_path)
    if meta.get("magic") != "DNADUAL1":
        raise CertError("bad magic")
    prefix = str(meta_path)[:-5] if str(meta_path).endswith(".meta") else str(meta_path)
    payload_path = Path(prefix + ".payload.u64")
    payload = payload_path.read_bytes()
    payload_hash = sha256_bytes(payload)
    lines = []
    for line in meta_path.read_text().splitlines():
        if line.startswith("payload_sha256="):
            line = "payload_sha256=" + payload_hash
        if line.startswith("cert_sha256="):
            continue
        lines.append(line)
    header = ("\n".join(lines) + "\n").encode("ascii") + END
    output = Path(prefix + ".u64")
    output.write_bytes(header + payload)
    whole_hash = sha256_bytes(output.read_bytes())
    meta["payload_sha256"] = payload_hash
    meta["cert_sha256"] = whole_hash
    meta_path.write_text("\n".join(f"{k}={v}" for k, v in meta.items()) + "\n")
    print(f"SEALED cert={output} payload_sha256={payload_hash} cert_sha256={whole_hash}")
    return output


def parse_cert(path: Path) -> tuple[dict[str, str], bytes, bytes]:
    raw = path.read_bytes()
    marker = raw.find(END)
    if marker < 0:
        raise CertError("missing END_HEADER")
    header_raw = raw[:marker]
    payload = raw[marker + len(END):]
    try:
        text = header_raw.decode("ascii")
    except UnicodeDecodeError as exc:
        raise CertError("non-ASCII header") from exc
    header: dict[str, str] = {}
    for line in text.splitlines():
        if not line:
            continue
        if "=" not in line:
            raise CertError(f"bad header line: {line}")
        key, value = line.split("=", 1)
        if key in header:
            raise CertError(f"duplicate header key: {key}")
        header[key] = value
    if header.get("magic") != "DNADUAL1":
        raise CertError("bad magic")
    if sha256_bytes(payload) != header.get("payload_sha256"):
        raise CertError("payload SHA-256 mismatch")
    return header, payload, raw


def config_from_header(header: dict[str, str]) -> UniverseConfig:
    return UniverseConfig(
        n=int(header["n"]), gc_mode=header["gc_mode"],
        gc_min_pct=int(header["gc_min_pct"]), gc_max_pct=int(header["gc_max_pct"]),
        max_run=int(header["max_run"]), hairpin_stem=int(header["stem"]),
        hairpin_loop=int(header["loop"]), no_pal4=int(header["no_pal4"]),
        no_pal6=int(header["no_pal6"]), boundary_run=int(header["boundary_run"]),
    )


def verify(path: Path, expected_sha: str | None = None, max_seconds: float | None = None) -> dict:
    started = time.monotonic()
    header, payload, raw = parse_cert(path)
    whole_hash = sha256_bytes(raw)
    if expected_sha is not None and whole_hash != expected_sha:
        raise CertError("whole-certificate SHA-256 mismatch")
    n, t = int(header["n"]), int(header["t"])
    scale = int(header["scale"])
    if scale <= 0:
        raise CertError("nonpositive scale")
    ysize = 1 << (2 * (n - t))
    if len(payload) % 16:
        raise CertError("payload is not a sequence of <QQ> pairs")
    count = len(payload) // 16
    if count != int(header["payload_count"]):
        raise CertError("payload_count mismatch")
    weights = array("Q", [0]) * ysize
    seen_targets: set[int] = set()
    sum_w = 0
    for offset in range(0, len(payload), 16):
        target, weight = struct.unpack_from("<QQ", payload, offset)
        if target >= ysize:
            raise CertError(f"target outside ground set: {target}")
        if target in seen_targets:
            raise CertError(f"duplicate target: {target}")
        if weight == 0:
            raise CertError(f"zero weight in sparse payload: {target}")
        seen_targets.add(target)
        weights[target] = weight
        sum_w += weight
    if sum_w != int(header["sum_W"]):
        raise CertError("sum_W mismatch")
    if sum_w // scale != int(header["u_dual"]):
        raise CertError("u_dual mismatch")
    cfg = config_from_header(header)
    union = bytearray(ysize)
    union_count = 0
    v_count = 0
    min_ball = None
    checked = 0
    for x in feasible_universe(cfg):
        ball = deletion_ball(x, n, t)
        load = 0
        for y in ball:
            if not union[y]:
                union[y] = 1
                union_count += 1
            load += weights[y]
        if load < scale:
            raise CertError(f"tight source failure x={x} load={load} scale={scale}")
        if min_ball is None or len(ball) < min_ball:
            min_ball = len(ball)
        v_count += 1
        checked += 1
        if max_seconds is not None and checked % 4096 == 0 and time.monotonic() - started > max_seconds:
            raise TimeoutError(f"full exact verification exceeded {max_seconds:.3f}s after {checked} sources")
    if v_count != int(header["v_count"]):
        raise CertError(f"v_count mismatch: computed={v_count} header={header['v_count']}")
    if union_count != int(header["y_union"]):
        raise CertError(f"y_union mismatch: computed={union_count} header={header['y_union']}")
    if min_ball is None or union_count // min_ball != int(header["u_trivial"]):
        raise CertError("u_trivial mismatch")
    result = {
        "status": "PASS", "path": str(path), "cert_sha256": whole_hash,
        "payload_sha256": header["payload_sha256"], "n": n, "t": t,
        "scale": scale, "V": v_count, "Y_union": union_count,
        "payload_count": count, "sum_W": sum_w, "U_dual": sum_w // scale,
        "U_trivial": union_count // min_ball, "runtime_sec": time.monotonic() - started,
        "exact_sources_checked": checked,
    }
    print(json.dumps(result, sort_keys=True))
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cert")
    parser.add_argument("--meta")
    parser.add_argument("--seal", action="store_true")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--expected-sha256")
    parser.add_argument("--max-seconds", type=float)
    args = parser.parse_args(argv)
    try:
        if args.seal:
            if not args.meta:
                parser.error("--seal requires --meta")
            seal(Path(args.meta))
            return 0
        if args.all:
            paths = sorted((Path("data/dual_certs")).glob("*.u64"))
            paths = [p for p in paths if not p.name.endswith(".payload.u64")]
            if not paths:
                print("NO_DUAL_CERTIFICATES", file=sys.stderr)
                return 2
        elif args.cert:
            paths = [Path(args.cert)]
        else:
            parser.error("choose --cert, --all, or --seal")
        failures = 0
        for path in paths:
            try:
                verify(path, args.expected_sha256, args.max_seconds)
            except (OSError, CertError, ValueError, TimeoutError) as exc:
                failures += 1
                print(json.dumps({"status": "FAIL", "path": str(path), "error": str(exc)}, sort_keys=True))
        passed = len(paths) - failures
        print(f"SUMMARY pass={passed} fail={failures} total={len(paths)}")
        return 1 if failures else 0
    except (OSError, CertError, ValueError) as exc:
        print(f"ERROR={exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
