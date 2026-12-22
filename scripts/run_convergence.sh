#!/usr/bin/env bash
# Bounded diagnostic search; this artifact is not promoted to data/codebooks.csv.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
seconds="${CONVERGENCE_SECONDS:-10}"
if ! [[ "$seconds" =~ ^[0-9]+$ ]] || (( seconds < 1 || seconds > 30 )); then
  echo "CONVERGENCE_SECONDS must be an integer from 1 through 30" >&2
  exit 2
fi
make compile
mkdir -p results/convergence
out="results/convergence/n12_t1_progress_codebook.txt"
progress="results/convergence_progress.csv"
log="results/convergence_search.log"
report="results/convergence_verification.txt"
./bin/dna_indel_search -n 12 -t 1 --metric indel \
  --gc-mode strict --gc-min 45 --gc-max 55 --max-run 3 \
  --hairpin-stem 3 --hairpin-loop 2 --algo hybrid --seed 101 \
  --time-limit "$seconds" --out "$out" --progress "$progress" --self-check \
  > "$log" 2>&1
cat "$log"
digest="$(sha256sum "$out" | awk '{print $1}')"
python3 src/verify_codebook.py --codebook "$out" --n 12 --t 1 --metric indel \
  --gc-mode strict --gc-min 45 --gc-max 55 --max-run 3 \
  --hairpin-stem 3 --hairpin-loop 2 --expected-sha256 "$digest" \
  --dp-samples 1000 --cross-hybridization-samples 0 --report "$report"
cat "$report"
echo "CONVERGENCE_DIAGNOSTIC_COMPLETE seconds=$seconds progress=$progress report=$report"
