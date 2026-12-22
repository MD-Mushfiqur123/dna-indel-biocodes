#!/usr/bin/env python3
"""Adversarial tests for the independent sparse dual-certificate verifier."""
from __future__ import annotations

import hashlib
import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from verify_dual_cert import END, CertError, parse_cert, verify  # noqa: E402


def replace_fields(raw: bytes, fields: dict[str, str]) -> bytes:
    marker = raw.find(END)
    assert marker >= 0
    lines = raw[:marker].decode("ascii").splitlines()
    payload = raw[marker + len(END):]
    output = []
    for line in lines:
        key = line.split("=", 1)[0]
        output.append(f"{key}={fields[key]}" if key in fields else line)
    return ("\n".join(output) + "\n").encode("ascii") + END + payload


def expect_failure(path: Path, expected_sha: str | None = None) -> None:
    try:
        verify(path, expected_sha)
    except (CertError, ValueError, OSError):
        return
    raise AssertionError(f"corrupt certificate unexpectedly passed: {path}")


def main() -> int:
    source = ROOT / "data" / "dual_certs" / "n8_t1_strict.u64"
    if not source.is_file():
        print("DUAL_VERIFIER_ADVERSARIAL=SKIP canonical certificate absent")
        return 0
    result = verify(source)
    assert result["status"] == "PASS"
    with tempfile.TemporaryDirectory(prefix="dual-verifier-") as directory:
        tmp = Path(directory)
        raw = source.read_bytes()
        # Payload hash tamper.
        changed = bytearray(raw)
        changed[-1] ^= 1
        path = tmp / "hash_tamper.u64"
        path.write_bytes(changed)
        expect_failure(path)
        # Wrong expected whole-certificate hash.
        path = tmp / "expected_hash.u64"
        path.write_bytes(raw)
        expect_failure(path, "0" * 64)
        # Duplicate target with a recomputed payload hash.
        header, payload, _ = parse_cert(source)
        mutable = bytearray(payload)
        first_target = mutable[:8]
        mutable[16:24] = first_target
        payload_bytes = bytes(mutable)
        header["payload_sha256"] = hashlib.sha256(payload_bytes).hexdigest()
        lines = []
        for line in raw[:raw.find(END)].decode("ascii").splitlines():
            key = line.split("=", 1)[0]
            lines.append(f"{key}={header[key]}" if key in header else line)
        path = tmp / "duplicate_target.u64"
        path.write_bytes(("\n".join(lines) + "\n").encode("ascii") + END + payload_bytes)
        expect_failure(path)
        # A self-consistent sparse vector that violates a source load.
        records = [struct.unpack_from("<QQ", payload, i) for i in range(0, len(payload), 16)]
        payload_bytes = b"".join(struct.pack("<QQ", target, 1) for target, _ in records)
        header["scale"] = "1000000"
        header["sum_W"] = str(len(records))
        header["u_dual"] = "0"
        header["payload_sha256"] = hashlib.sha256(payload_bytes).hexdigest()
        lines = []
        for line in raw[:raw.find(END)].decode("ascii").splitlines():
            key = line.split("=", 1)[0]
            lines.append(f"{key}={header[key]}" if key in header else line)
        path = tmp / "tight_source_failure.u64"
        path.write_bytes(("\n".join(lines) + "\n").encode("ascii") + END + payload_bytes)
        expect_failure(path)
    print("DUAL_VERIFIER_ADVERSARIAL=PASS cases=5")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
