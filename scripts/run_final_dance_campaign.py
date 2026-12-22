#!/usr/bin/env python3
"""Run the authorized local final-dance sequence without external actions."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
STATE = RESULTS / "final_dance_state.json"
LOG_DIR = RESULTS / "final_dance_jobs"


def atomic_state(state: dict) -> None:
    temporary = STATE.with_name(STATE.name + f".tmp.{os.getpid()}")
    temporary.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, STATE)


def mark_step(name: str, status: str, **extra) -> None:
    state = json.loads(STATE.read_text())
    state.setdefault("completed_jobs", [])
    if name not in state["completed_jobs"]:
        state["completed_jobs"].append(name)
    state.setdefault("campaign_steps", []).append({"name": name, "status": status, **extra})
    started = float(state.get("start_monotonic", time.monotonic()))
    elapsed = max(0.0, time.monotonic() - started)
    state["elapsed_wall_sec"] = elapsed
    state["remaining_sec"] = max(0.0, float(state.get("target_wall_sec", 36000)) - elapsed)
    state["last_state_update_utc"] = datetime.now(timezone.utc).isoformat()
    atomic_state(state)


def run_step(name: str, command: list[str], record: bool = True) -> int:
    log = LOG_DIR / f"master_{name}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    print(f"MASTER_STEP_START {name} {command}", flush=True)
    with log.open("w") as handle:
        completed = subprocess.run(command, cwd=ROOT, stdout=handle,
                                   stderr=subprocess.STDOUT, check=False,
                                   env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    print(f"MASTER_STEP_END {name} exit={completed.returncode} log={log}", flush=True)
    if record:
        mark_step(name, "PASS" if completed.returncode == 0 else "FAIL", exit_code=completed.returncode,
                  log=str(log.relative_to(ROOT)))
    return completed.returncode


def main() -> int:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    # Do not start search work while another heavy dual/search process is active.
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            cmd = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="ignore")
        except OSError:
            continue
        if "compute_dual_mwu" in cmd or "bin/dna_indel_search" in cmd:
            print(f"MASTER_BUSY_HEAVY_PROCESS pid={entry.name} cmd={cmd}", flush=True)
            return 2
    steps = [
        ("dual_finalize", [sys.executable, "scripts/finalize_dual_bounds.py"]),
        ("phase2_deep", [sys.executable, "scripts/deep_search_driver.py", "--set", "phase2"]),
        ("phase3_deep", [sys.executable, "scripts/deep_search_driver.py", "--set", "phase3"]),
        ("high_trial_simulations", [sys.executable, "scripts/high_trial_simulations.py"]),
        ("soak_deep", [sys.executable, "scripts/deep_search_driver.py", "--set", "soak"]),
    ]
    for name, command in steps:
        state = json.loads(STATE.read_text())
        if name == "dual_finalize" and state.get("phase1_status") == "COMPLETE" and (RESULTS / "dual_bounds.csv").exists():
            print("MASTER_SKIP_ALREADY_FINALIZED_DUAL_BOUNDS", flush=True)
            continue
        if state.get("current_phase") == "phase6":
            print("MASTER_FAST_FORWARD_DETECTED", flush=True)
            break
        rc = run_step(name, command)
        if rc != 0:
            print(f"MASTER_STEP_INFRASTRUCTURE_FAILURE {name} exit={rc}", flush=True)
            return rc
        if name == "dual_finalize":
            state = json.loads(STATE.read_text())
            state["phase1_status"] = "COMPLETE"
            state["current_phase"] = "phase2"
            atomic_state(state)
    # The finalizer freezes state and packages only after all included files are
    # stable.  Do not update the workspace state after this point.
    rc = run_step("final_dance_finalize", [sys.executable, "scripts/final_dance_finalize.py"], record=False)
    print(f"MASTER_COMPLETE exit={rc}", flush=True)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
