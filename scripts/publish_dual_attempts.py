#!/usr/bin/env python3
"""Publish already verified dual evidence without rerunning a generator/finalizer.

The legacy seven-row CSV is frozen.  The expanded CSV contains only sealed
certificates with an independent PASS record.  The n=12/t=3 fallback timeout is
reported separately and is never promoted as an MWU certificate.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
JOBS = RESULTS / "final_dance_jobs"
ATTEMPTS = RESULTS / "dual_attempts"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_bytes(path: Path, data: bytes) -> None:
    temporary = path.with_name(path.name + f".tmp.{os.getpid()}")
    temporary.write_bytes(data)
    os.replace(temporary, path)


def atomic_text(path: Path, text: str) -> None:
    atomic_bytes(path, text.encode("utf-8"))


def meta(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in path.read_text().splitlines():
        if line and "=" in line:
            key, value = line.split("=", 1)
            result[key] = value
    return result


def json_lines(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()
            if line.startswith("{")]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def separate_outputs() -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    legacy = RESULTS / "dual_bounds.csv"
    frozen = RESULTS / "dual_bounds_pre_expansion.csv"
    expanded = RESULTS / "upper_bounds_dual_mw.csv"
    assert frozen.is_file(), frozen
    frozen_bytes = frozen.read_bytes()
    original = read_csv(frozen)
    assert len(original) == 7 and all(row["status"] == "PASS" for row in original)
    if not expanded.exists():
        # The already-running old finalizer wrote ten rows to the legacy path.
        # Separate those exact bytes; do not invoke another finalizer.
        current = read_csv(legacy)
        assert len(current) == 10, f"expected expanded legacy output, got {len(current)} rows"
        atomic_bytes(expanded, legacy.read_bytes())
        atomic_bytes(legacy, frozen_bytes)
    assert legacy.read_bytes() == frozen_bytes
    legacy_rows = read_csv(legacy)
    expanded_rows = read_csv(expanded)
    assert len(legacy_rows) == 7 and len(expanded_rows) == 10
    assert all(row["status"] == "PASS" for row in expanded_rows)
    return legacy_rows, expanded_rows


def verification_records() -> list[dict]:
    records = json_lines(JOBS / "dual_verify_all.log")
    for short in ("n10_t3", "n11_t2", "n11_t3"):
        records.extend(json_lines(JOBS / f"dual_attempt_{short}.verification.log"))
    return [record for record in records if record.get("status") == "PASS"]


def check_expanded(expanded: list[dict[str, str]], verified: list[dict]) -> None:
    by_hash = {record["cert_sha256"]: record for record in verified}
    assert len(by_hash) == 10, f"expected ten distinct PASS certificates, got {len(by_hash)}"
    for row in expanded:
        cert = ROOT / row["cert_path"]
        assert cert.is_file(), cert
        assert sha(cert) == row["cert_sha256"], cert
        payload = cert.with_name(cert.name[:-4] + ".payload.u64")
        assert payload.is_file() and sha(payload) == row["payload_sha256"], payload
        record = by_hash.get(row["cert_sha256"])
        assert record is not None, row["cert_path"]
        assert (int(record["n"]), int(record["t"])) == (int(row["n"]), int(row["t"]))
        assert int(record["U_dual"]) == int(row["U_dual"])
        assert record["payload_sha256"] == row["payload_sha256"]


def attempt_rows() -> list[dict[str, str]]:
    fields = [
        "n", "t", "attempt", "certificate_method", "scale", "generator_runtime_sec",
        "timed_out", "heuristic_timed_out", "certification_timed_out", "cert_sha256",
        "payload_sha256", "verification_status", "verification_runtime_sec", "status", "reason",
    ]
    rows: list[dict[str, str]] = []
    for short in ("n10_t3", "n11_t2", "n11_t3", "n12_t3"):
        information = meta(ATTEMPTS / f"{short}_strict.meta")
        verification = json_lines(JOBS / f"dual_attempt_{short}.verification.log")
        row = {field: "" for field in fields}
        row.update({
            "n": information["n"], "t": information["t"], "attempt": short + "_strict",
            "certificate_method": information["certificate_method"], "scale": information["scale"],
            "generator_runtime_sec": information["runtime_sec"],
            "timed_out": information.get("timed_out", ""),
            "heuristic_timed_out": information.get("heuristic_timed_out", ""),
            "certification_timed_out": information.get("certification_timed_out", ""),
        })
        if short == "n12_t3":
            assert information.get("timed_out") == "1"
            assert information.get("heuristic_timed_out") == "1"
            assert information.get("certification_timed_out") == "1"
            assert information.get("certificate_method") == "uniform_exact_integer_fallback"
            assert information.get("cert_sha256") == "PENDING"
            assert information.get("payload_sha256") == "PENDING"
            assert not (ATTEMPTS / "n12_t3_strict.u64").exists()
            assert not verification
            row.update({
                "verification_status": "NOT_RUN_UNSEALED",
                "status": "TIMEOUT_UNSEALED_FALLBACK",
                "reason": ("bounded MWU attempt timed out; uniform_exact_integer_fallback was emitted; "
                           "heuristic and exact-certification clocks timed out; no sealed certificate or independent PASS"),
            })
        else:
            assert len(verification) == 1 and verification[0]["status"] == "PASS", short
            record = verification[0]
            assert record["cert_sha256"] == information["cert_sha256"]
            assert record["payload_sha256"] == information["payload_sha256"]
            row.update({
                "cert_sha256": record["cert_sha256"], "payload_sha256": record["payload_sha256"],
                "verification_status": "PASS", "verification_runtime_sec": str(record["runtime_sec"]),
                "status": "PASS_VERIFIED_HEURISTIC_TIMEOUT" if information.get("heuristic_timed_out") == "1" else "PASS_VERIFIED",
                "reason": ("independent exact arbitrary-precision sparse dual-certificate verifier PASS; "
                           + ("heuristic phase timed out, but exact certification completed" if information.get("heuristic_timed_out") == "1" else "no heuristic timeout recorded")),
            })
        rows.append(row)
    return rows


def main() -> int:
    legacy, expanded = separate_outputs()
    verified = verification_records()
    check_expanded(expanded, verified)
    attempts = attempt_rows()
    fields = ["n", "t", "attempt", "certificate_method", "scale", "generator_runtime_sec",
              "timed_out", "heuristic_timed_out", "certification_timed_out", "cert_sha256",
              "payload_sha256", "verification_status", "verification_runtime_sec", "status", "reason"]
    temporary = RESULTS / "dual_mwu_attempts.csv.tmp"
    with temporary.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(attempts)
    os.replace(temporary, RESULTS / "dual_mwu_attempts.csv")

    timeout = next(row for row in attempts if row["status"] == "TIMEOUT_UNSEALED_FALLBACK")
    skip_report = {
        "status": "RECORDED",
        "items": [{
            "name": "n12_t3_strict", "reason": timeout["status"],
            "certificate_method": timeout["certificate_method"],
            "timed_out": timeout["timed_out"],
            "heuristic_timed_out": timeout["heuristic_timed_out"],
            "certification_timed_out": timeout["certification_timed_out"],
            "sealed_certificate": False, "independent_verification": "NOT_RUN_UNSEALED",
        }],
    }
    atomic_text(RESULTS / "dual_bounds_skips.json", json.dumps(skip_report, indent=2, sort_keys=True) + "\n")
    summary = {
        "status": "RECORDED_WITH_DECLARED_TIMEOUT",
        "legacy_rows": len(legacy), "expanded_rows": len(expanded),
        "verified_certificate_rows": len(verified),
        "additional_attempts": len(attempts),
        "additional_verified": sum(row["verification_status"] == "PASS" for row in attempts),
        "additional_timeouts_unsealed": sum(row["status"] == "TIMEOUT_UNSEALED_FALLBACK" for row in attempts),
        "original_verification_log": "results/final_dance_jobs/dual_verify_all.log",
        "poison_tests_log": "results/final_dance_jobs/dual_poison_cli.log",
        "attempts": attempts,
        "note": "Only sealed certificates with independent PASS rows appear in upper_bounds_dual_mw.csv; the n=12/t=3 fallback is not an MWU certificate.",
    }
    atomic_text(RESULTS / "dual_verification_summary.json", json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(f"DUAL_EVIDENCE_PUBLISH legacy_rows={len(legacy)} expanded_rows={len(expanded)} verified={len(verified)}")
    print(f"DUAL_ATTEMPTS verified={summary['additional_verified']} timeout_unsealed={summary['additional_timeouts_unsealed']}")
    print(f"LEGACY_SHA256={sha(RESULTS / 'dual_bounds.csv')}")
    print(f"EXPANDED_SHA256={sha(RESULTS / 'upper_bounds_dual_mw.csv')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
