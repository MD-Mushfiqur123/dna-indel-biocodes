# Final polish and pre-submission audit

Date: 2026-12-20. This audit covers local computations only. It is not an external submission, publication, DOI mint, or wet-lab validation.

## Targeted n=8 rerun and A4/A5 relationship

Only `n=8, t=1, metric=indel, gc_mode=strict` was rerun. Seeds `101;202;303;404;505` each had a 20-second limit. The measured sizes were `1001;999;1006;1000;999`, and every run passed independent verification. The promoted artifact has size `1006` and SHA-256 `ee398e7a56adf1cf810df7e657e90a2a96931d0e9acafe060e46d46f4d128b93`. Raw run output is in `results/primary_n8_20s_rerun.log`.

The n=8 primary (A4) and A5 artifacts are byte-identical, have the same universe size `V=17416`, and pass their respective independent checks. A4 used five seeds; A5 used seeds `101;202;303`. Both used a 20-second limit. The seed-list difference is explicit and does not imply different final artifacts. See `results/n8_a4_a5_relationship.txt` and `results/ablation_monotonicity.txt`.

## Verification and mathematical scope

Every manifest artifact receives an exact deletion-ball ownership/disjointness check. LCS dynamic programming is exhaustive only when the per-file record says `dp_mode=exhaustive`. Records marked `sampled` use the declared bounded sample of up to 50,000 pairs and are not represented as exhaustive proofs. `results/verification_report.txt` is authoritative for each artifact's mode, pair count, errors, and SHA-256.

The A9 edit artifacts use different declared modes. `A9_edit_n8` uses `exact_radius_one_edit_ball+exhaustive_DP`, with 190,653 DP pairs and minimum edit distance 3. `A9_edit_n10` uses `exact_radius_one_edit_ball+sampled_DP`, with 50,000 DP pairs and minimum sampled edit distance 3. The separate deep `A9_edit_n12` artifact uses the same sampled-DP mode, 50,000 pairs, and minimum sampled edit distance 3.

The standard manifest and ablation artifacts declare `no_pal6=0`. Separate deep A11 n=8/10/12 artifacts were run with `no_pal6=1` and passed their declared checks; no no-palindrome-6 claim is made for the standard manifest.

Constructed sizes remain heuristic lower bounds, and certified bounds remain upper bounds. Exact optimality requires a constructed size to meet a certified bound; no such equality is claimed in this pilot. The `uniform_constant_exact` certificate is the trivial uniform volume/dual bound `floor(|Y_V|/m)` from constant weight `w(y)=1/m`, not an optimized dual packing vector.

## Simulation budgets and evidence scope

The separate 80-row pilot uses 20,000 trials for its 72 indel/edit t=1 rows and 10,000 trials for its eight t=2 indel rows. The refreshed extended grid has 30 indel-decoder points at 5,000 trials, 10 full-edit radius-one diagnostics at 250 trials, and nine end-to-end synthetic payload points at 500 trials. Every Monte Carlo row uses seed `20261220`. The edit diagnostics do not claim t=2 full-edit correction.

All channels are synthetic parametric models. Hairpin and cross-hybridization constraints are structural and combinatorial proxies, not thermodynamic validation. Payload framing has no outer erasure-correcting code. Exact per-row counts, decoders, seeds, and hashes are in the simulation CSV files.

## Manuscript and package status

Separate LaTeX macros are generated for primary (7), primary-plus-ablations (37), and all manifest (42) cross-hybridization scopes. Fraction ranges and `k_max` ranges are never mixed across scopes. The five canonical SVG figures and five regenerated comparison copies are checked for XML validity and byte identity after the final refresh. The earlier pre-10h baseline is preserved separately and is not represented as the current canonical figure set.

PDF compilation is conditional on local tools and permissions. No blind sudo or unattended installation is used. If the required TeX tools are absent, the status is `TEX_NOT_AVAILABLE` and structural lint is the only claimed check.

The ten supported A10 searches have a separate release manifest, checksum file, and independent report (`SUMMARY pass=10 fail=0 total=10`). The original seven dual rows and ten expanded rows remain separate; the n=12/t=3 fallback is unsealed and is not an MWU certificate. Curated raw evidence and its hash index are in `results/release_evidence/`.

The release archive is built locally with `scripts/package_final_dance.py` and read-only verified with `scripts/verify_release_archive.py`. No GitHub, Zenodo, journal, DOI minting, or other external action is performed.
