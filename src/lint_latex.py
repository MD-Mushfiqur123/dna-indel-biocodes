#!/usr/bin/env python3
"""Dependency-free structural lint for the Overleaf manuscript sources."""
from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper"


def without_comments(text: str) -> str:
    return "\n".join(re.split(r"(?<!\\)%", line, maxsplit=1)[0]
                     for line in text.splitlines())


def main() -> int:
    errors: list[str] = []
    main_path = PAPER / "main.tex"
    metrics_path = PAPER / "metrics.tex"
    bib_path = PAPER / "references.bib"
    if not main_path.exists():
        errors.append("paper/main.tex is missing")
        text = ""
    else:
        text = without_comments(main_path.read_text())
    metrics = without_comments(metrics_path.read_text()) if metrics_path.exists() else ""
    all_tex = text + "\n" + metrics

    depth = 0
    for i, char in enumerate(text):
        if char == "{" and (i == 0 or text[i - 1] != "\\"):
            depth += 1
        elif char == "}" and (i == 0 or text[i - 1] != "\\"):
            depth -= 1
            if depth < 0:
                errors.append(f"unmatched closing brace at byte {i}")
                depth = 0
    if depth:
        errors.append(f"unbalanced braces: final depth {depth}")

    stack: list[str] = []
    for match in re.finditer(r"\\(begin|end)\{([^}]+)\}", text):
        kind, environment = match.groups()
        if kind == "begin":
            stack.append(environment)
        elif not stack or stack[-1] != environment:
            errors.append(f"mismatched environment end: {environment}")
        else:
            stack.pop()
    if stack:
        errors.append(f"unclosed environments: {stack}")

    cited = set()
    for group in re.findall(r"\\cite\{([^}]+)\}", text):
        cited.update(k.strip() for k in group.split(","))
    bib = bib_path.read_text() if bib_path.exists() else ""
    defined_bib = set(re.findall(r"@\w+\{([^,\s]+)", bib))
    missing_cites = sorted(cited - defined_bib)
    if missing_cites:
        errors.append(f"missing bibliography keys: {missing_cites}")

    labels = set(re.findall(r"\\label\{([^}]+)\}", all_tex))
    refs = set()
    for command in ("ref", "eqref", "pageref"):
        refs.update(re.findall(r"\\" + command + r"\{([^}]+)\}", text))
    missing_refs = sorted(refs - labels)
    if missing_refs:
        errors.append(f"missing labels for references: {missing_refs}")

    # Check input files and both common SVG/PDF inclusion commands.
    inputs = re.findall(r"\\input\{([^}]+)\}", text)
    for target in inputs:
        candidate = PAPER / target
        if not candidate.suffix:
            candidate = candidate.with_suffix(".tex")
        if not candidate.is_file():
            errors.append(f"missing input file: {target}")
    includes = re.findall(r"\\(?:includegraphics|includesvg)(?:\[[^]]*\])?\{([^}]+)\}", text)
    missing_includes = []
    for target in includes:
        candidate = PAPER / target
        choices = [candidate] if candidate.suffix else [candidate.with_suffix(ext)
                  for ext in (".svg", ".pdf", ".png", ".jpg", ".jpeg")]
        if not any(choice.is_file() for choice in choices):
            missing_includes.append(target)
    if missing_includes:
        errors.append(f"missing figure files: {sorted(missing_includes)}")

    defined_macros = set(re.findall(r"\\newcommand\{\\([A-Za-z0-9]+)\}", all_tex))
    defined_macros.update(re.findall(r"\\def\\([A-Za-z0-9]+)", all_tex))
    # Uppercase commands used by the manuscript that are not project macros.
    standard_upper = {
        "LaTeX", "LaTeXe", "TeX", "Alpha", "Beta", "Gamma", "Delta", "Epsilon",
        "Zeta", "Eta", "Theta", "Iota", "Kappa", "Lambda", "Mu", "Nu", "Xi",
        "Omicron", "Pi", "Rho", "Sigma", "Tau", "Upsilon", "Phi", "Chi", "Psi",
        "Omega", "DNA", "GC", "VT", "MWU", "FER", "BER", "CRC", "LCS", "DP",
        "PASS", "SVG", "PDF", "URL", "URI", "HTML", "CSS", "ACGT", "RNA",
    }
    used_upper = set(re.findall(r"(?<!\\)\\([A-Z][A-Za-z0-9]*)", text))
    missing_macros = sorted(used_upper - defined_macros - standard_upper)
    if missing_macros:
        errors.append(f"undefined custom macros: {missing_macros}")

    tools = ["pdflatex", "bibtex", "rsvg-convert", "inkscape", "tectonic", "pdfinfo"]
    available = {tool: shutil.which(tool) for tool in tools}
    tex_available = bool(available["pdflatex"] and available["bibtex"])
    status = ("LINT_PASS_TEX_NOT_AVAILABLE" if not errors and not tex_available
              else "LINT_PASS_TEX_AVAILABLE_MANUAL_COMPILE_REQUIRED" if not errors else "LINT_FAIL")
    report = [f"STATUS={status}", f"BIB_ENTRIES={len(defined_bib)}",
              f"BROKEN_CITES={len(missing_cites)}", f"BROKEN_REFS={len(missing_refs)}",
              f"BROKEN_INCLUDEGRAPHICS={len(missing_includes)}",
              f"MISSING_MACROS={len(missing_macros)}"]
    report += [f"{tool}={available[tool] or 'NOT_FOUND'}" for tool in tools]
    report += [f"paper_writable={'YES' if os.access(PAPER, os.W_OK) else 'NO'}",
               f"results_writable={'YES' if os.access(ROOT / 'results', os.W_OK) else 'NO'}",
               "PDF_COMPILED=NO",
               f"PDF_REASON={'MANUAL_COMPILE_REQUIRED' if tex_available else 'TEX_NOT_AVAILABLE'}",
               f"PDF_INFO={'AVAILABLE_MANUAL_RUN_REQUIRED' if available['pdfinfo'] else 'NOT_AVAILABLE'}"]
    report += [f"ERROR={error}" for error in errors]
    (ROOT / "results/latex_status.txt").write_text("\n".join(report) + "\n")
    print("\n".join(report))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
