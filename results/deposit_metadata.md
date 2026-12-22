# Deposit metadata and local handoff

The reserved Figshare DOI for the dataset is `10.6084/m9.figshare.35454283`. This file preserves the earlier local deposit-preparation record.

## Citation fields

Title: Biochemically Constrained 4-ary DNA Indel-Correcting Codebooks

Author: Md Mushfiqur Rahim, Independent Researcher, Bangladesh

Repository: https://github.com/MD-Mushfiqur123/dna-indel-biocodes

Source code is MIT; generated data are CC BY 4.0. Email and ORCID are not asserted here.

DOI: `10.6084/m9.figshare.35454283`. The reserved Figshare DOI is recorded in `CITATION.cff`, `README.md`, and `paper/main.tex`; the insertion tool leaves existing bibliography DOIs and URLs unchanged.

## DOI tooling

`scripts/set_doi.py` uses only the Python standard library. It checks bare DOI syntax, replaces the marker in the three files above, supports `--dry-run`, and reports changed-line and replacement counts. It does not resolve or mint a DOI.

A dry run using a syntax-only test DOI validated the in-memory replacement without writing files. Observed output:

```text
CITATION.cff: changed_lines=1 replacements=1
README.md: changed_lines=2 replacements=2
paper/main.tex: changed_lines=2 replacements=2
DOI_VALID=YES
DRY_RUN=YES
TOTAL_CHANGED_LINES=5
TOTAL_REPLACEMENTS=5
FILES_MODIFIED=0
DRY_RUN_COMPLETE=no files written
```

SHA-256 hashes of all three files stayed unchanged after the dry run. The in-memory replacement check passed for all three files. The invalid input `not-a-doi` was rejected with exit status 2.

## Compile probe

`PDF_COMPILED=NO` and `PDF_REASON=TEX_NOT_AVAILABLE`. The environment lacks `pdflatex`, `bibtex`, `tectonic`, `rsvg-convert`, `inkscape`, and `pdfinfo`, and Python cannot import `cairosvg`. No PDF was created or fabricated. Structural lint passes with nine bibliography entries, zero broken citations, zero broken references, zero missing graphics, and zero missing macros. See `results/latex_status.txt`.

## Commands for the author

These commands are retained as historical local instructions; no external action was executed by those commands. The reserved Figshare DOI is already recorded above and should not be replaced.

```sh
cd /home/user/dna-indel-biocodes
REAL_DOI='10.6084/m9.figshare.35454283'
python3 scripts/set_doi.py "$REAL_DOI" --dry-run
python3 scripts/set_doi.py "$REAL_DOI"
```

Extract the two delivery packages:

```sh
mkdir -p /home/user/github_extract /home/user/overleaf_extract
unzip -q /home/user/dna-indel-biocodes-github-ready.zip -d /home/user/github_extract
unzip -q /home/user/overleaf_paper_upload.zip -d /home/user/overleaf_extract
```

The preserved full archive can be extracted without changing it:

```sh
mkdir -p /home/user/full_release_extract
tar -xzf /home/user/dna-indel-biocodes/dna-indel-biocodes-final-dance-verified.tar.gz -C /home/user/full_release_extract
```

For a fresh GitHub extraction, after author review and any required DOI insertion, use this push sequence:

```sh
cd /home/user/github_extract/dna-indel-biocodes
git init
git add .
git commit -m "Add DNA indel codebook pilot"
git branch -M main
git remote add origin https://github.com/MD-Mushfiqur123/dna-indel-biocodes.git
git push -u origin main
```

Do not run the push until the author has reviewed the package and approved the external action.
