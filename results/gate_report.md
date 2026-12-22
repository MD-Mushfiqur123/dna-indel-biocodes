# Gate report: local research handoff

Date: 2026-12-20. These statuses describe the local computational handoff. They do not establish exact optimality, wet-lab validation, or external publication.

## Gate 0: PASS: environment, build, and adversarial tests

The 2-vCPU/1.9-GiB/no-swap environment is recorded in `environment.txt`. `make test` passed the strict C11 build, 50,000 deletion-ball trials, 20,000 banded-LCS trials, Tenengolts `n=4`, and all 20 adversarial verifier cases. Python compilation and shell syntax checks passed. Searches ran sequentially with bounded time and memory.

## Gate 1: PASS: pilot construction and independent verification

The seven primary pilot tuples were constructed and independently checked. The final manifest contains 42 codebook artifacts, and `make verify` reports `SUMMARY pass=42 fail=0 total=42` in `results/verification_report.txt`. Every artifact receives an exact deletion-ball ownership/disjointness check and SHA-256 check. Large-codebook DP checks are marked `sampled` where applicable; they are not represented as exhaustive. A9 n=8 uses `exact_radius_one_edit_ball+exhaustive_DP`. A9 n=10 and the separate A9 n=12 deep artifact use `exact_radius_one_edit_ball+sampled_DP` with 50,000 pairs and minimum sampled edit distance 3. The standard manifest and ablation artifacts declare `no_pal6=0`; separate deep A11 n=8/10/12 artifacts were run with `no_pal6=1` and passed their declared checks.

## Gate 2: PASS: standard matrix, bounds, and mathematical edge cases

The five-seed standard matrix is complete for the seven primary tuples. Best sizes remain heuristic lower bounds, with certified upper bounds and gaps in `results/best_summary.csv` and `results/upper_bounds_cert.csv`. The strict GC `[45%,55%]` universe is empty for `n=9`; the separate `bal45` benchmark uses GC counts `{4,5}`.

## Gate 3: PASS: bounded ablation completion

`results/ablation_status.json` reports `COMPLETE`: 30 measured ablations and 0 deferred. Every ablation row records explicit `seeds` and `time_limit_sec`. The controlled A5/A7/A8 profiles declare `max_run=3`; bounded n=12 cases were rerun at 90 seconds. The n=8 primary and A5 artifacts are byte-identical with `V=17416`. A4 used five seeds and A5 used three seeds, all at 20 seconds. `results/ablation_reconciliation.md` records official codebook and checkpoint byte relationships.

## Gate 4: PASS with declared limitations: simulation, convergence, figures, and audit

The exact-seed `20261220` pilot has 80 rows with 20,000 trials per t=1 row and 10,000 trials for the eight t=2 indel rows. Payload/CRC and 704 pure-indel sanity checks passed. The bounded extended run has 40 channel rows and 9 noisy-payload rows, with explicit decoder modes and Wilson intervals.

The extended grid has 30 indel-decoder points at 5,000 trials, 10 full-edit radius-one diagnostics at 250 trials, and nine synthetic payload points at 500 trials per frame. Every Monte Carlo row uses seed `20261220`. The convergence diagnostic has real progress samples and a PASS sampled-DP verification report.

Five SVG figures parse as XML. `make audit` reports `fatal=0`, `manifest=42`, `best=7`, `simulation_rows=80`, and `figures=5`; the sole flag is the intentional strict-n=9 empty universe.

Channels are synthetic. Large-codebook DP verification is sampled where declared. Payload framing has no outer erasure-correcting code, and mixed full-edit `t>1` remains deferred. Constructed sizes are heuristic lower bounds; certified bounds are upper bounds, and exact optimality requires equality. `pdflatex`, `RNAfold`, and `primer3_core` are unavailable. The LaTeX status is `TEX_NOT_AVAILABLE`; only structural lint is claimed. No thermodynamic folding result is claimed.

## Gate 5: PASS: local package and chain of custody

`scripts/package_final_dance.py` creates `dna-indel-biocodes-final-dance-verified.tar.gz` locally. `scripts/verify_release_archive.py` verifies it read-only. The final-dance manifest and tarball hash are recorded separately from the old baseline archive. No GitHub, Zenodo, journal, or other external upload was performed, and no Zenodo DOI was minted.

## Gate 6: PARTIAL: human audit handoff; external publication blocked

The local handoff is ready for human review using `make test`, `make verify`, `make audit`, `results/best_summary.csv`, `results/verification_report.txt`, and `paper/reviewer_checklist.md`. The literature check records automated source and citation-key checks; no matched finite-length numerical comparison is claimed. Manual citation review remains pending. The soak queue remains trimmed with 12 deferrals, and no additional search or larger Monte Carlo grid is run in this final paper and release pass. External publication or submission remains blocked by the standing instruction and requires human author review.
