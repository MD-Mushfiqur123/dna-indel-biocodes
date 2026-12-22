#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

# Revalidate before packaging; no network or external upload is performed.
make verify
make audit
make paper

archive="dna-indel-biocodes-verified.tar.gz"
manifest="results/release_files.sha256"
paths=(src include tests data results paper scripts Makefile README.md LICENSE DATA_LICENSE CITATION.cff environment.txt .gitignore)
find "${paths[@]}" -type f \
  ! -path '*/__pycache__/*' ! -name '*.tmp' ! -name 'release_files.sha256' \
  ! -name 'release_tarball.sha256' ! -name 'package.log' -print0 | sort -z | xargs -0 sha256sum > "$manifest"
tar --exclude='*/__pycache__' --exclude='*.tmp' \
  --exclude='results/release_tarball.sha256' --exclude='results/package.log' \
  -czf "$archive" "${paths[@]}"
sha256sum "$archive" > results/release_tarball.sha256

cat <<EOF
Local release package created: $archive
Archive SHA-256: $(sha256sum "$archive" | cut -d' ' -f1)
File manifest: $manifest

Zenodo handoff checklist (manual; not executed by this script):
1. Review results/audit_report.txt and paper/reviewer_checklist.md.
2. Review the automated literature/citation checks and the explicit no-matched-numerical-comparison scope in results/baselines.md.
3. Create the intended GitHub tag/release from MD-Mushfiqur123/dna-indel-biocodes.
4. Upload the archive to Zenodo and mint the DOI through Zenodo.
5. Add the actual Zenodo DOI to CITATION.cff/README.md only after it is minted.
No GitHub, Zenodo, or journal upload was performed.
EOF
