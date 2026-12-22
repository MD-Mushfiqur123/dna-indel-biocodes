#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
{
  date -u +'%Y-%m-%dT%H:%M:%SZ'
  uname -a
  echo
  cat /etc/os-release
  echo
  lscpu
  echo
  free -h
  echo
  df -h /home/user 2>/dev/null || df -h .
  echo
  gcc --version | head -1
  python3 --version
  make --version | head -1
  echo
  printf 'pdflatex='; command -v pdflatex || echo NOT_FOUND
  printf 'bibtex='; command -v bibtex || echo NOT_FOUND
  printf 'RNAfold='; command -v RNAfold || echo NOT_FOUND
  printf 'primer3_core='; command -v primer3_core || echo NOT_FOUND
} > environment.txt
