# Baselines and verification status

The numerical entries in the first two tables are self-computed from the repository's C enumerator and search, then checked against independently verified codebook files. No published numerical codebook size is imported without a verified source.

## Exact search-space and certified-bound summary

`U_vol` is the exact trivial uniform volume/dual bound `floor(|Y_V|/m)`. It uses constant weights `w(y)=1/m` and is not an optimized dual packing vector. `U_GC` sums the exact per-GC-stratum uniform-weight bounds. The pilot summary uses the smaller value as the certified upper bound.

| n | t | GC mode | V size | union Y_V size | U_vol | U_GC | Tenengolts | best verified |
|---:|---:|:---|---:|---:|---:|---:|---:|---:|
| 8 | 1 | strict | 17416 | 8960 | 2240 | 2240 | 630 | 1006 |
| 9 | 1 | strict | 0 | EMPTY | EMPTY | EMPTY | NOT_APPLICABLE | NOT_APPLICABLE_EMPTY_UNIVERSE |
| 9 | 1 | bal45 | 120272 | 46584 | 11646 | 16124 | 3368 | 3842 |
| 10 | 1 | strict | 231176 | 128912 | 32228 | 32228 | 6113 | 10095 |
| 11 | 1 | strict | 1586144 | 686888 | 171722 | 236096 | 36336 | 40479 |
| 12 | 1 | strict | 2976672 | 1883152 | 470788 | 470788 | 62880 | 106140 |
| 10 | 2 | strict | 231176 | 46592 | 4659 | 4659 | NOT_APPLICABLE | 572 |
| 12 | 2 | strict | 2976672 | 688128 | 68812 | 68812 | NOT_APPLICABLE | 4495 |

### Mathematical edge case

For strict unrounded GC percentages in `[45%,55%]`, `n=9` has no feasible GC count: 4/9=44.44% and 5/9=55.56%. The `strict_empty` row records this fact. The separate `bal45` benchmark uses integer counts `{4,5}` and is explicitly labeled; it is not represented as satisfying strict 45–55%.

## Constructive comparisons

The Tenengolts files are filtered classes. They do not claim to be the best published codebook under every biochemical constraint. Heuristic search sizes are lower bounds on the optimum unless they equal a certified upper bound. No tuple in the current pilot is labeled `PROVEN_EXACT_OPTIMUM`.

## Bibliography entries for human verification

| Work | Bibliographic record | Declared use |
|:---|:---|:---|
| Levenshtein (1966 English translation; 1965 Russian original) | Soviet Physics Doklady 10(8), 707–710; bibcode 1966SPhD...10..707L | Conceptual indel/edit background only |
| Varshamov and Tenengolts (1965) | Automation and Remote Control 26(2), 286–290, English translation | Conceptual binary VT background only |
| Tenengolts (1984) | IEEE Transactions on Information Theory 30(5), 766–769; DOI 10.1109/TIT.1984.1056962 | Definition and self-computed filtered baseline |
| Cai, Chee, Gabrys, Kiah, and Nguyen (2019) | arXiv:1910.06501 | Conceptual DNA-storage/indel-edit background only |
| Nguyen, Cai, and Siegel (2022 arXiv record) | arXiv:2212.10721; arXiv DOI 10.48550/arXiv.2212.10721 | Non-binary VT encoder/redundancy context only |
| Chrisnata, Kiah, and Pham (2023) | arXiv:2305.07274; arXiv DOI 10.48550/arXiv.2305.07274 | Synthesis-constrained deletion/insertion context only |
| Song, Cai, and Quek (2024, v3) | arXiv:2401.05859; arXiv DOI 10.48550/arXiv.2401.05859 | Burst-deletion construction context only |
| Kong, Tamo, and Wei (2024, v1) | arXiv:2408.10961; arXiv DOI 10.48550/arXiv.2408.10961 | Alphabet-dependent insdel bound context only |
| Sabary, Kiah, Siegel, and Yaakobi (2024) | IEEE TMBMC 10(2); DOI 10.1109/TMBMC.2024.3403488 | DNA-storage review context only |

The nine entries in `paper/references.bib` have automated bibliographic, primary-source URL, and citation-key checks in `results/literature_check.json`. The cited works provide conceptual or asymptotic context only. No matched finite-length numerical comparison for this project's exact GC, run, and hairpin profiles is claimed or imported from a secondary table. Manual citation review and author review remain pending before external submission. The local packaging scripts perform no external source check or upload.

## Reproducibility

Use `results/verification_report.txt` for per-file SHA-256 and PASS/FAIL records, `paper/references.bib` for the bibliography entries, and `results/literature_check.json` for the dated primary-source check.
