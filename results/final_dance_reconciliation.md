# Final-dance reconciliation

## Scope and provenance

The pre-campaign verified archive remains `dna-indel-biocodes-verified.tar.gz`, with SHA-256 `b6c30a0b3de91381bdf8378cad0fdc42cf7daa2580f691faf787b741c1504fb9`. The pre-change source rollback snapshot is `backups/pre_final_dance_source_b6c30a0b.tar.gz`, with SHA-256 `23d314278458757451333340b57c37d77576a3de391cfea5f9a67c0968dc0ee1`.

Historical pre-10h reports, figures, CSV snapshots, and the original verified archive are provenance, not replacements for the final campaign artifacts. No external upload, DOI, submission, GitHub action, or thermodynamic value was produced.

## Dual bounds

`results/upper_bounds_cert.csv` preserves the historical uniform and GC-stratified certificates. The original seven-row `results/dual_bounds.csv` remains preserved. Expanded, independently verified sparse-integer results are written separately to `results/upper_bounds_dual_mw.csv`.

The MWU search is heuristic. The rounded integer vector, its declared scale, every exact source load, the union count, and the hashes are the evidence. A heuristic timeout does not invalidate a subsequently completed exact certification. A uniform fallback is labeled as a fallback, not as an MWU improvement.

Deep-search candidates do not replace the standard codebook sizes, paths, or SHA-256 values in `results/best_summary.csv`. Bound and gap metadata can be updated only from independently verified certificate rows.

The four additional attempt records are preserved in `results/dual_mwu_attempts.csv`. n=10/t=3, n=11/t=2, and n=11/t=3 have independent exact-certificate PASS records. n=11/t=3 also records a heuristic-phase timeout with completed exact certification. The n=12/t=3 record is exactly `TIMEOUT_UNSEALED_FALLBACK`: the bounded MWU attempt timed out, `uniform_exact_integer_fallback` was emitted, both heuristic and exact-certification clocks timed out, and no sealed certificate or independent PASS exists. Its certificate and payload hash fields are intentionally blank. Curated raw dual evidence is under `results/release_evidence/dual/`; no dual finalizer was rerun.

## A10 equal-cap evidence

`results/a10_equal_budget.csv` contains ten supported searches only. The two algebraic Tenengolts reference rows and two unsupported `dual_hybrid` placeholders are not search rows. They remain documented in `results/a10_equal_budget_provenance.json` and the read-only excluded draft backup.

Release-safe, byte-identical artifacts are in `data/a10_equal_budget/`, with `a10_equal_budget_codebooks.csv`, `checksums.sha256`, and `results/a10_equal_budget_verification.txt` (`SUMMARY pass=10 fail=0 total=10`). Original candidate bytes and logs remain in the workspace and are copied and hash-indexed under `results/release_evidence/`.

## Deep searches and ablations

Deep runs use `mode=deep` and stay separate from the standard five-seed statistics. Original candidates are written under `results/final_dance_candidates/`. A strictly larger, exactly parameter-matched, independently verified candidate may be registered under `data/deep/` with `data/deep/deep_codebooks.csv` and `results/deep_search_summary.csv`. The standard 42-row `data/codebooks.csv` manifest is not expanded or overwritten by this separate deep scope.

A10 deep runs compare against their existing A10 artifacts. No incumbent is overwritten by a smaller or equal candidate. For release, referenced raw candidates and logs are copied verbatim and hash-indexed under `results/release_evidence/`. The ten supported A10 searches also have byte-identical release copies under `data/a10_equal_budget/` with a separate manifest and verification report.

Every accepted codebook verification record includes the literal `exact deletion-ball ownership/disjointness check: PASS` field and a separately declared `dp_mode`. Sampled DP remains sampled; it is not an exhaustive proof.

## Simulations, figures, and final audit

The high-trial simulation wrapper preserves prior simulation bytes under `results/pre_10h_baseline/simulations/` and rolls back on failure. Figure baselines are archived under `results/pre_10h_baseline/` before final SVGs are regenerated under `results/figures/`.

The final local archive is `dna-indel-biocodes-final-dance-verified.tar.gz`, with `results/final_dance_release_files.sha256` and `results/final_dance_release_tarball.sha256`. The read-only verifier checks archive-internal hashes, file sets, duplicates, unexpected entries, and workspace hashes. LaTeX tool unavailability is recorded as `TEX_NOT_AVAILABLE`; no blind installation is attempted.

## Completed campaign evidence

Phase 2 recorded ten verified larger deep artifacts, including the three smoke artifacts and seven primary deep runs. Phase 3 recorded six larger deep artifacts. The two n=10 A10 candidates were independently verified but were not registered because they were smaller than their respective incumbents.

The high-trial refresh passed with 80 pilot rows: 48 indel and 24 edit rows at 20,000 trials, plus eight t=2 indel rows at 10,000. It also passed 40 extended rows: 30 indel rows at 5,000 trials and ten edit rows at 250 trials, and nine payload rows at 500 trials. The original simulation bytes and README are preserved in `results/pre_10h_baseline/simulations/`; the refreshed README records the new budgets.

The disposable `--no-package` audits and archive packager and verifier round-trip test passed as supporting evidence. The final live archive was built only after the remaining documentation, tests, audits, and final gates; its read-only verification result is recorded separately. No soak job, search driver, or dual finalizer was restarted by this release pass.

## Final reconciliation: current local records

Phase 0 has 2/2 recorded steps (`phase0_baseline_lock`, `phase0_make_test`) and is `COMPLETE`. Phase 1 has 1/1 recorded step (`phase1_exact_mwu_dual_bounds`) and is `COMPLETE`.

Phase 2 has 10/10 jobs recorded and is `COMPLETE`. Phase 3 has 8/8 jobs recorded and is `COMPLETE`. Six larger artifacts were registered; two smaller A10 candidates were retained as raw evidence without promotion.

Phase 4 targeted work is complete: A11 n=8/10/12, n=11/t=2, A9 edit n=12, the eight supported equal-cap A10 searches, and the shared A2/A3 no-hairpin artifact. These targeted records do not expand the standard or deep manifests.

The trimmed soak has 13 jobs total, 1 recorded (`soak_n8_t1_strict_hybrid_s801_1800s`), and 12 explicitly deferred, with status `TRIMMED_WITH_DEFERRALS`. The queue stopped after a clean s801 exit and candidate saving, then was trimmed for paper completion. No remaining soak job was restarted.

The current recount is 33 detailed job records plus 6 phase and control markers, giving 39 `completed_jobs` entries. There are 23 state deep artifacts, 23 deep text files, 23 deep manifest rows, and 23 deep summary rows, plus the separate standard 42-row manifest. No job records were duplicated.

The requested `data/deep/deep_n11_t3_hybrid_s703_1800s.txt` does not exist and was not run. The actual registered artifact is `data/deep/deep_n11_t3_hybrid_s703_180s.txt`, size 170, with SHA-256 `b05bf3cb0e93a7b3926e66f7c08ea6c6f13f2adbc13983bbc031d5824ee2dc7e`. Its summary link and hash pass.

Raw watchdog evidence is preserved verbatim. Its s801 line says `size=9153`, but the independently verified candidate and registered s801 artifact contain 1017 codewords with SHA-256 `bce1267bbc54d3d98b7c483cb4370329f8b8221005ffe49b0fcf2c0f3d4219c2`. The raw discrepancy is not silently edited.

Deterministic random-control bytes were reconstructed from the existing seed and generator, hash-checked, and saved under `data/controls/`; no simulation was rerun. `results/final_scope_checks.json` passes simulation hash linkage, five radius artifacts with zero failures, and the separated 7/37/42 cross-hybridization scopes.

The exact final campaign wall duration and the combined peak `VmHWM` across all active processes are not established by the surviving records; no value is inferred. The machine-readable assertions are in `results/final_reconciliation.json` and `results/final_scope_checks.json`.
