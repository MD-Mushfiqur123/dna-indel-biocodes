#!/usr/bin/env python3
"""Adversarial tests for the independent verifier (standard library only)."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
VERIFIER = ROOT / "src" / "verify_codebook.py"
FIX = ROOT / "tests" / "fixtures"
FREE = ["--gc-min", "0", "--gc-max", "100", "--max-run", "4",
        "--hairpin-stem", "0", "--hairpin-loop", "0"]


def invoke(name, extra):
    cmd = [sys.executable, str(VERIFIER), "--codebook", str(FIX / name),
           "--dp-samples", "100", "--cross-hybridization-samples", "0"] + extra
    return subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)


def main():
    cases = [
        ("valid_n2.txt", True, ["--n", "2", "--t", "1"] + FREE),
        ("valid_n8.txt", True, []),
        ("valid_edit_n4.txt", True, ["--n", "4", "--t", "1", "--metric", "edit"] + FREE),
        ("duplicate_n2.txt", False, ["--n", "2", "--t", "1"] + FREE),
        ("wrong_length_n2.txt", False, ["--n", "2", "--t", "1"] + FREE),
        ("invalid_base_n2.txt", False, ["--n", "2", "--t", "1"] + FREE),
        ("lowercase_n2.txt", False, ["--n", "2", "--t", "1"] + FREE),
        ("unsorted_n2.txt", False, ["--n", "2", "--t", "1"] + FREE),
        ("gc_off_n8.txt", False, []),
        ("hp_start_n8.txt", False, []),
        ("hp_middle_n8.txt", False, []),
        ("hp_end_n8.txt", False, []),
        ("hairpin_n8.txt", False, []),
        ("indel_collision_n2.txt", False, ["--n", "2", "--t", "1"] + FREE),
        ("indel_collision_t2_n4.txt", False, ["--n", "4", "--t", "2"] + FREE),
        ("metric_pair_n4.txt", True, ["--n", "4", "--t", "1", "--metric", "indel"] + FREE),
        ("metric_pair_n4.txt", False, ["--n", "4", "--t", "1", "--metric", "edit"] + FREE),
        ("crlf_n2.txt", False, ["--n", "2", "--t", "1"] + FREE),
        ("trailing_empty_n2.txt", False, ["--n", "2", "--t", "1"] + FREE),
        ("valid_n2.txt", False, ["--n", "2", "--t", "1", "--expected-sha256", "0" * 64] + FREE),
    ]
    for name, should_pass, extra in cases:
        proc = invoke(name, extra)
        passed = proc.returncode == 0
        if passed != should_pass:
            print(f"FAIL: {name} expected_pass={should_pass} rc={proc.returncode}")
            print(proc.stdout)
            print(proc.stderr, file=sys.stderr)
            return 1
        print(f"PASS: {name} expected={'PASS' if should_pass else 'FAIL'}")
    print(f"Adversarial verifier tests: PASS ({len(cases)} cases)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
