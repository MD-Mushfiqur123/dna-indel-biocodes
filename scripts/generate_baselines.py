#!/usr/bin/env python3
"""Generate the baseline audit table from computed CSV artifacts only."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    with (ROOT / "results/search_space_stats.csv").open(newline="") as f:
        stats = list(csv.DictReader(f))
    best = {}
    summary_path = ROOT / "results/best_summary.csv"
    if summary_path.exists():
        with summary_path.open(newline="") as f:
            for row in csv.DictReader(f):
                best[(int(row["n"]), int(row["t"]), row["gc_mode"])] = row
    lines = [
        "# Baselines and verification status",
        "",
        "All numerical entries in the first two tables are self-computed from the",
        "repository's C enumerator/search and independently checked codebook files.",
        "No published numerical codebook size is imported without a verified source.",
        "",
        "## Exact search-space and certified-bound summary",
        "",
        "`U_vol` is the exact trivial uniform volume/dual bound `floor(|Y_V|/m)`,",
        "obtained from constant weights `w(y)=1/m`; it is not an optimized dual packing",
        "vector. `U_GC` is the sum of exact per-GC-stratum uniform-weight bounds. The",
        "smaller value is used as the certified upper bound in the pilot summary.",
        "",
        "| n | t | GC mode | V size | union Y_V size | U_vol | U_GC | Tenengolts | best verified |",
        "|---:|---:|:---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in stats:
        key = (int(row["n"]), int(row["t"]), row["gc_mode"])
        b = best.get(key, {})
        lines.append(
            f"| {row['n']} | {row['t']} | {row['gc_mode']} | {row['after_all_V']} | "
            f"{row['union_Y']} | {row['U_vol']} | {row['U_gc_stratified']} | "
            f"{row['tenengolts_size']} | {b.get('best_codebook_size', 'NOT_APPLICABLE_EMPTY_UNIVERSE' if row['after_all_V'] == '0' else 'NOT_AVAILABLE')} |"
        )
    lines += [
        "",
        "### Mathematical edge case",
        "",
        "For strict unrounded GC percentages in `[45%,55%]`, `n=9` has no feasible",
        "GC count: 4/9=44.44% and 5/9=55.56%. The `strict_empty` row records this",
        "fact. The separate `bal45` benchmark uses integer counts `{4,5}` and is",
        "explicitly labeled; it is not represented as satisfying strict 45–55%.",
        "",
        "## Constructive comparisons",
        "",
        "The Tenengolts files are filtered classes, not claims about the best",
        "published codebook under every biochemical constraint. Heuristic search",
        "sizes are lower bounds on the optimum unless they equal a certified upper",
        "bound. No tuple in the current pilot is labeled `PROVEN_EXACT_OPTIMUM`.",
        "",
        "## Bibliography entries for human verification",
        "",
        "| Work | Bibliographic record | Declared use |",
        "|:---|:---|:---|",
        "| Levenshtein (1966 English translation; 1965 Russian original) | Soviet Physics Doklady 10(8), 707–710; bibcode 1966SPhD...10..707L | Conceptual indel/edit background only |",
        "| Varshamov and Tenengolts (1965) | Automation and Remote Control 26(2), 286–290, English translation | Conceptual binary VT background only |",
        "| Tenengolts (1984) | IEEE Transactions on Information Theory 30(5), 766–769; DOI 10.1109/TIT.1984.1056962 | Definition and self-computed filtered baseline |",
        "| Cai, Chee, Gabrys, Kiah, and Nguyen (2019) | arXiv:1910.06501 | Conceptual DNA-storage/indel-edit background only |",
        "| Nguyen, Cai, and Siegel (2022 arXiv record) | arXiv:2212.10721; arXiv DOI 10.48550/arXiv.2212.10721 | Non-binary VT encoder/redundancy context only |",
        "| Chrisnata, Kiah, and Pham (2023) | arXiv:2305.07274; arXiv DOI 10.48550/arXiv.2305.07274 | Synthesis-constrained deletion/insertion context only |",
        "| Song, Cai, and Quek (2024, v3) | arXiv:2401.05859; arXiv DOI 10.48550/arXiv.2401.05859 | Burst-deletion construction context only |",
        "| Kong, Tamo, and Wei (2024, v1) | arXiv:2408.10961; arXiv DOI 10.48550/arXiv.2408.10961 | Alphabet-dependent insdel bound context only |",
        "| Sabary, Kiah, Siegel, and Yaakobi (2024) | IEEE TMBMC 10(2); DOI 10.1109/TMBMC.2024.3403488 | DNA-storage review context only |",
        "",
        "The complete nine-entry `paper/references.bib` has automated bibliographic,",
        "primary-source URL, and citation-key checks in `results/literature_check.json`.",
        "The cited works provide conceptual or asymptotic context only. No matched",
        "finite-length numerical comparison for this project's exact GC/run/hairpin",
        "profiles is claimed or imported from a secondary table. Human author review",
        "is still required before any external submission; no external source check",
        "or upload is performed by the local packaging scripts.",
        "",
        "## Reproducibility",
        "",
        "See `results/verification_report.txt` for per-file SHA-256 and PASS/FAIL",
        "records, `paper/references.bib` for the verified bibliography entries, and",
        "`results/literature_check.json` for the dated primary-source check.",
        "",
    ]
    (ROOT / "results/baselines.md").write_text("\n".join(lines))


if __name__ == "__main__":
    main()
