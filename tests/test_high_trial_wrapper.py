#!/usr/bin/env python3
"""Exercise high-trial validation, README refresh, and retry rollback safely."""
from __future__ import annotations

import contextlib
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import simulate_dna_storage as sim  # noqa: E402
import simulate_full as full  # noqa: E402
import high_trial_simulations as wrapper  # noqa: E402


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="high-trial-rollback-") as directory:
        tmp = Path(directory)
        results = tmp / "results"
        results.mkdir()
        # Use individual file links, not a directory symlink: simulation main
        # persists deterministic controls and must not write into the real data.
        (tmp / "data").mkdir()
        for relative in (
            "data/codebook_n8_t1_strict.txt", "data/codebook_n10_t1_strict.txt",
            "data/codebook_n10_t2_strict.txt", "data/codebook_n12_t1_strict.txt",
            "data/codebook_n12_t2_strict.txt",
            "data/baselines/tenengolts_n8_t1_strict.txt",
        ):
            target = tmp / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.symlink_to(ROOT / relative)
        (tmp / "README.md").write_text((ROOT / "README.md").read_text())
        for name in wrapper.FILES:
            source = ROOT / "results" / name
            assert source.exists(), source
            (results / name).write_bytes(source.read_bytes())
        (results / "final_dance_jobs").mkdir()
        (results / "final_dance_state.json").write_text(json.dumps({
            "target_wall_sec": 36000, "start_monotonic": time.monotonic()}))
        wrapper.ROOT = tmp
        wrapper.RESULTS = results
        wrapper.BACKUP = results / "pre_10h_baseline" / "simulations"
        wrapper.LOG_DIR = results / "final_dance_jobs"

        sim.ROOT = tmp
        full.ROOT = tmp
        sim.TRIALS = 20000
        full.FULL_TRIALS = 5000
        full.PAYLOAD_TRIALS = 500
        full.T2_INDEL_TRIALS = 5000
        proposed = sim.read_codebook("data/codebook_n8_t1_strict.txt")
        sim.random_codebook = lambda n, count, constrained, seed: proposed[:count]
        sim.payload_noiseless = lambda codebook: {
            "status": "PASS", "payload_bytes": 1024, "frame_bytes": 1034,
            "bits_per_strand": 9, "strands": 920, "crc16": "0xD742"}
        sim.radius_sanity = lambda codebook, n, t: {
            "status": "PASS", "checked": 1, "failures": 0}

        def fake_simulate(codebook, n, t, channel, p, trials, seed,
                          decoder_metric=None, decoder_t=None):
            metric = decoder_metric or ("edit" if channel == "mixed_proxy" else "indel")
            dt = decoder_t if decoder_t is not None else (1 if metric == "edit" else t)
            return {"corrected": trials, "erasure": 0, "silent_misdecode": 0,
                    "fer": 0.0, "fer_wilson_low": 0.0, "fer_wilson_high": 0.0,
                    "ber_erasure_worst_case": 0.0, "decoder_metric": metric,
                    "decoder_t": dt, "seed": seed}

        sim.simulate_one = fake_simulate

        def fake_payload(codebook, n, t, channel, p, trials, seed):
            metric = "edit" if channel == "mixed_proxy" else "indel"
            dt = 1 if metric == "edit" else t
            return {"corrected": trials, "erasure": 0, "silent_misdecode": 0,
                    "fer": 0.0, "fer_wilson_low": 0.0, "fer_wilson_high": 0.0,
                    "ber": 0.0, "seed": seed, "decoder_metric": metric, "decoder_t": dt,
                    "payload_bytes": 1024, "frame_bytes": 1034, "bits_per_strand": 9,
                    "strands_per_frame": 920, "crc16": "0xD742"}

        full.payload_trial = fake_payload
        full.nearest_check = lambda codebook: {"tested": 1, "failures": 0, "status": "PASS"}

        def successful_run(command, env, log, timeout):
            with log.open("w") as handle, contextlib.redirect_stdout(handle):
                rc = sim.main() if command[1].endswith("simulate_dna_storage.py") else full.main()
            return rc, ""

        wrapper.run = successful_run
        # The test uses a small temporary filesystem; only its disk guard is mocked.
        with mock.patch.object(wrapper.shutil, "disk_usage",
                               return_value=SimpleNamespace(free=20 * 1024 ** 3)):
            assert wrapper.main() == 0
            status = json.loads((results / "final_dance_high_trial_status.json").read_text())
            assert status["status"] == "PASS", status
            assert "20,000 trials" in (tmp / "README.md").read_text()
            baseline = {name: digest(wrapper.BACKUP / name) for name in wrapper.FILES}
            baseline_readme = digest(wrapper.BACKUP / "README.pre_high_trial.md")

            def failed_run(command, env, log, timeout):
                (results / "simulation_summary.csv").write_text("invalid\n")
                log.write_text("injected failure\n")
                return 1, "injected"

            wrapper.run = failed_run
            assert wrapper.main() == 0
            status = json.loads((results / "final_dance_high_trial_status.json").read_text())
            assert status["status"] == "DEFERRED_ROLLED_BACK", status
            for name in wrapper.FILES:
                assert digest(results / name) == baseline[name], name
            assert digest(tmp / "README.md") == baseline_readme
            assert {name: digest(wrapper.BACKUP / name) for name in wrapper.FILES} == baseline
    print("HIGH_TRIAL_WRAPPER_SUCCESS_AND_RETRY_ROLLBACK=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
