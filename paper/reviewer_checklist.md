# Reviewer self-audit checklist

`PASS` means that a repository command or artifact supports the check. `FLAG` marks a limitation or manual action that remains. This checklist does not imply an external submission.

1. Environment and resource envelope: PASS. `environment.txt` records the kernel, CPU, memory, disk, compiler, Python, and missing optional tools. Searches run sequentially with bounded allocations.
2. Strict C11 build: PASS. `make compile` uses `-std=c11 -Wall -Wextra -Wpedantic -Werror`; `make test` runs the C unit suite.
3. Independent codebook verification: PASS. `src/verify_codebook.py` and `results/verification_report.txt` cover all 42 rows of `data/codebooks.csv` (`SUMMARY pass=42 fail=0 total=42`). The verifier performs an exact deletion-ball ownership/disjointness check for each artifact. The report marks DP as exhaustive or sampled.
4. Adversarial fault injection: PASS. `tests/test_verifier.py` passes 20 valid and corrupted fixtures, including CRLF, duplicates, collisions, and hashes.
5. Indel versus full-edit metric: PASS with declared modes. `tests/fixtures/metric_pair_n4.txt` passes under `--metric indel` and fails under `--metric edit` as intended. A9 n=8 uses `exact_radius_one_edit_ball+exhaustive_DP`. A9 n=10 and the separate A9 n=12 deep artifact use `exact_radius_one_edit_ball+sampled_DP` with 50,000 sampled pairs and minimum sampled edit distance 3. The standard manifest and ablation artifacts declare `no_pal6=0`; separate deep A11 n=8/10/12 artifacts were run with `no_pal6=1` and passed their declared checks.
6. Integer GC arithmetic and odd-length edge case: PASS. `results/search_space_stats.csv` contains both the strict-empty `n=9` row and the separately labeled `bal45` row.
7. Hairpin scientific scope: PASS with limitation. The combinatorial stem predicate is documented as a proxy. `RNAfold` and `primer3_core` are absent; `results/thermodynamics_status.json` records this explicitly, and no thermodynamic free-energy claim is made.
8. Raw artifacts and chain of custody: PASS. Raw uppercase ACGT files, `data/checksums.sha256`, and per-file hashes in the verification report are present and checked by `make verify`.
9. Certified upper bounds: PASS. `results/upper_bounds_cert.csv` contains exact rational uniform-weight rows and GC-stratified sums. The auditor recomputes their floors; no floating-point LP result is called rigorous.
10. Optimality language: FLAG. Constructed sizes are heuristic lower bounds. `results/best_summary.csv` reports positive gaps to the certified bounds; no tuple is labeled `PROVEN_EXACT_OPTIMUM`.
11. Primary multi-seed matrix: PASS. `results/experiment_log.csv` contains five seeds (`101,202,303,404,505`) for each primary tuple. `results/best_summary.csv` aggregates the measured sizes.
12. Ablation completeness: PASS. Thirty bounded ablation and algorithm artifacts are verified. Every row records explicit `seeds` and `time_limit_sec`. The controlled A5/A7/A8 profiles declare `max_run=3`; the n=8/n=10 remediation used three seeds and the affected n=12 profiles used 90-second bounded runs. `results/ablation_status.json` reports `COMPLETE`, 30 measured and 0 deferred. The n=8 primary and A5 artifacts are byte-identical with the same `V=17416`; their five-seed versus three-seed histories are both retained. `results/ablation_reconciliation.md` records official byte relationships.
13. Synthetic channel evaluation: PASS with limitation. The 80-row pilot uses up to 20,000 trials per point, or 10,000 for the eight t=2 indel rows, with exact seed `20261220`. Payload/CRC and all 704 pure-indel sanity cases pass. That separate pilot retains its 10,000/5,000-trial budgets. The extended run adds 40 channel rows: 30 indel-decoder points use 5,000 trials and 10 full-edit radius-one diagnostics use 250 trials. Nine synthetic payload points use 500 trials per frame; every Monte Carlo row uses seed `20261220`. Nearest-neighbor checking passes 352 single-error words. Empirical Nanopore/Illumina traces and mixed full-edit `t>1` remain deferred; no wet-lab realism claim is made.
14. Figures, manuscript, and consistency: PASS with tool limitation. Five canonical SVG files and five regenerated comparison copies in `results/figures_regenerated/` parse as XML and are byte-identical after the final figure refresh. The earlier pre-10h baseline is preserved separately. The measured convergence trace is included. `paper/metrics.tex` is generated from CSVs; `make audit` reports zero fatal mismatches and one intentional strict-n=9 empty-universe flag. TeX tools are unavailable, so `results/latex_status.txt` records `TEX_NOT_AVAILABLE` and structural-lint success rather than a compiled PDF.
15. Release and literature handoff: PASS locally; human review required. `scripts/package_final_dance.py` creates the local final-dance archive and `scripts/verify_release_archive.py` verifies it read-only. No GitHub, Zenodo, journal, or DOI action is performed. The nine bibliography records have automated source and citation-key checks in `results/literature_check.json`; no matched finite-length numerical literature comparison is claimed. Manual citation review and author review remain pending before external submission.

## Independent commands for the author

```sh
make test
make verify
make simulate
make simulate-full
make convergence
make figures-regenerated
make audit
```

Before an external release, inspect `results/best_summary.csv`, `results/verification_report.txt`, `results/ablation_status.json`, `results/simulation_full_report.md`, `results/convergence_report.md`, `results/ablation_reconciliation.md`, and this checklist.
