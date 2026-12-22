#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export OMP_NUM_THREADS=2
export MODE="${MODE:-pilot}"
exec python3 scripts/matrix_driver.py
