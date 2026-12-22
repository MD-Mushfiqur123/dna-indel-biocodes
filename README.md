# dna-indel-biocodes

This repository contains C11 and Python-standard-library tools for biochemically constrained 4-ary insertion/deletion-correcting codebooks. It includes the search engine, independent verifier, manifests, simulations, figures, and manuscript sources.

## Current scope

The standard matrix covers five seeds and 30 bounded ablation or algorithm artifacts. All 42 manifest codebooks pass independent verification. This pilot does not claim journal-level completeness or exact optimality.

## Verified primary results

`results/best_summary.csv` is the authoritative machine-readable table. The sizes are independently verified constructions. `U` is the smallest available exact uniform, GC-stratified, or independently verified sparse-integer MWU dual-packing bound.

Historical certificate rows remain in `results/upper_bounds_cert.csv`. The original seven-row MWU table is in `results/dual_bounds.csv`; expanded verified rows are in `results/upper_bounds_dual_mw.csv`. Timeout or unsealed records are in `results/dual_mwu_attempts.csv`.

| n | t | profile | best size | certified U | gap |
|---:|---:|:---|---:|---:|---:|
| 8 | 1 | strict | 1006 | 1424 | 418 |
| 9 | 1 | bal45 | 3842 | 5431 | 1589 |
| 10 | 1 | strict | 10095 | 16255 | 6160 |
| 11 | 1 | strict | 40479 | 63854 | 23375 |
| 12 | 1 | strict | 106140 | 187222 | 81082 |
| 10 | 2 | strict | 572 | 1310 | 738 |
| 12 | 2 | strict | 4495 | 14411 | 9916 |

The strict unrounded `[45%,55%]` GC window is empty for `n=9`; the `bal45` row uses GC counts `{4,5}`.

The 30 bounded ablation and algorithm artifacts are verified, including the bounded `n=12` cases. `results/ablation_status.json` reports `COMPLETE` with 30 measured and 0 deferred. The extended synthetic evaluation contains 40 channel rows and 9 noisy-payload rows. It uses 5,000 trials for 30 indel-decoder points, 250 trials for 10 full-edit radius-one diagnostics, and 500 trials per frame for all nine payload points. Every Monte Carlo row uses seed `20261220`.

The separate 80-row pilot uses 20,000 trials for its indel and edit points and 10,000 trials for its t=2 indel points. The convergence diagnostic also passes independent sampled-DP verification.

Every manifest artifact receives an exact deletion-ball ownership/disjointness check. The report declares exhaustive and sampled DP modes separately. The standard 42-row manifest and ablation artifacts declare `no_pal6=0`; separate deep A11 artifacts at n=8, 10, and 12 use `no_pal6=1` and pass their declared checks. Those deep records stay out of the standard manifest. A9 n=10 uses exact radius-one edit-ball verification plus sampled DP with 50,000 pairs and minimum sampled edit distance 3.

The separate deep summary in `results/deep_search_summary.csv` records the `soak_n8_t1_strict_hybrid_s801_1800s` n=8, t=1 artifact with 1,017 codewords. The ten-row `results/a10_equal_budget.csv` records verified tenengolts+greedy searches: 10,298 codewords at n=10, t=1 in 0.114547 s and 108,854 codewords at n=12, t=1 in 1.760352 s. These records are not standard five-seed aggregates or simulation-codebook hash substitutions.

## Quick start

```sh
make env
make compile
make test
make bounds
MODE=pilot make search       # fast one-seed pilot
make ablations
make checksums
make verify
make simulate                # set SIM_TRIALS=20000 for the reported pilot scale
make simulate-full           # SIM_FULL_TRIALS=5000 SIM_PAYLOAD_TRIALS=500 for the reported extended scale
make convergence             # 10-second diagnostic; progress CSV + sampled DP check
make figures              # canonical SVG set
make figures-regenerated  # separate comparison copies
make audit
make paper
```

To reproduce only the final n=8 primary refresh, run `PYTHONDONTWRITEBYTECODE=1 python3 scripts/rerun_primary_n8_20s.py`. It targets seeds `101;202;303;404;505` at 20 seconds each and does not run the full matrix.

To reproduce the full historical primary matrix, use `MODE=standard make search`, then rerun `make ablations`, `make verify`, `make simulate`, `make simulate-full`, `make convergence`, `make figures-regenerated`, and `make audit` in that order. The primary matrix is sequential and uses at most two CPU threads. Run simulation and convergence commands separately rather than concurrently with a search. Ablation rows explicitly record `seeds` and `time_limit_sec`.

## Scientific scope

Pure indel distance and full Levenshtein edit distance are separate metrics. GC filtering uses integer arithmetic only. Combinatorial reverse-complement stem exclusion is a structural proxy, not a thermodynamic folding calculation.

A constructed codebook gives a lower bound on the optimum. The certified upper bound is reported separately; equality is required for an exact-optimality claim. Channel results are synthetic parametric models, not wet-lab sequencing data. Every Monte Carlo run uses exact seed `20261220`, recorded in the result CSVs.

The final campaign keeps the standard 42-row and deep 23-row manifests separate. Ten supported equal-cap A10 searches are curated under `data/a10_equal_budget/`. The original seven dual rows, ten expanded verified rows, and four attempt records remain separate, including the unsealed n=12/t=3 fallback. No GitHub, Zenodo, journal, or other external upload is performed by these scripts. The reserved Figshare DOI for the dataset is `10.6084/m9.figshare.35454283`.

## Main artifacts

`data/codebooks.csv` is the parameter manifest for every verified standard codebook. `results/search_space_stats.csv` contains the exact filtering funnel and ball statistics, and `results/upper_bounds_cert.csv` contains exact rational packing certificates. `results/experiment_log.csv` records every primary and ablation run. `results/best_summary.csv` records verified best sizes, seed variance, rates, and gaps.

`results/verification_report.txt` contains per-file SHA-256 and PASS/FAIL records. `results/simulation_summary.csv` contains measured synthetic-channel outcomes and confidence intervals. `results/simulation_full_summary.csv` and `results/payload_simulation_summary.csv` contain the bounded extended channel and noisy-payload measurements with exact seeds and decoders. `results/convergence_progress.csv`, `results/convergence_report.md`, and `results/convergence_verification.txt` contain the bounded search-progress diagnostic.

`results/literature_check.json` and `results/baselines.md` contain dated automated bibliography and source checks. They state that no matched finite-length numerical literature comparison is claimed. `paper/main.tex` and `paper/metrics.tex` contain the manuscript and generated metrics. `paper/reviewer_checklist.md` is the 15-point human handoff audit. `results/final_polish_audit.md` contains targeted rerun, verification-scope, and pre-submission audit notes.

Canonical figures are in `results/figures/`; comparison copies are in `results/figures_regenerated/`, and the final audit checks XML validity and byte identity. Release-safe A10 artifacts and hash-indexed curated raw evidence are in `data/a10_equal_budget/` and `results/release_evidence/`. Transient candidate, job, and dual directories remain preserved in the workspace but are not shipped in the lightweight package.

Use `scripts/set_doi.py` for standard-library DOI placeholder replacement. `results/deposit_metadata.md` records the deposit metadata, dry-run test, compile probe, and author commands.

## Authorship and licensing

Principal investigator: Md Mushfiqur Rahim, Independent Researcher, Bangladesh. Source code is MIT (`LICENSE`), and generated data are CC BY 4.0 (`DATA_LICENSE`). Repository: https://github.com/MD-Mushfiqur123/dna-indel-biocodes

## Repository and full-release layout

The lightweight GitHub repository is https://github.com/MD-Mushfiqur123/dna-indel-biocodes. The preserved full local Zenodo-candidate snapshot is `dna-indel-biocodes-final-dance-verified.tar.gz` (49,626,254 bytes; SHA-256 `780a727b1477bf8adef060b75d7c3ca81f0e096dc24961217a9807763326908b`). It retains the large `.u64` dual-certificate binaries and raw evidence. The GitHub-ready ZIP omits `data/dual_certs/*.u64` files and transient scratch materials while keeping the canonical CSV/JSON reports, including `results/upper_bounds_dual_mw.csv` and `results/dual_bounds.csv`.

No GitHub or Zenodo upload is performed by this work. The reserved Figshare DOI for the dataset is `10.6084/m9.figshare.35454283`.
