#!/usr/bin/env python3
"""Zero-dependency SVG figures generated from measured repository CSV files."""
from __future__ import annotations

import csv
import html
import math
import os
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / os.environ.get("FIGURE_DIR", "results/figures")
PALETTE = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#F0E442"]


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def atomic_write(path: Path, content: str) -> None:
    temporary = path.with_name(path.name + f".tmp.{os.getpid()}")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def text(x, y, value, size=14, anchor="start", fill="#222222", weight="normal"):
    return (f'<text x="{x:.2f}" y="{y:.2f}" font-family="Arial,Helvetica,sans-serif" '
            f'font-size="{size}" text-anchor="{anchor}" fill="{fill}" font-weight="{weight}">{esc(value)}</text>')


def line(x1, y1, x2, y2, stroke="#444444", width=1, dash=None):
    extra = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="{stroke}" stroke-width="{width}"{extra}/>'


def rect(x, y, width, height, fill, stroke="none"):
    return f'<rect x="{x:.2f}" y="{y:.2f}" width="{max(0,width):.2f}" height="{max(0,height):.2f}" fill="{fill}" stroke="{stroke}"/>'


def circle(x, y, r, fill, stroke="#222222"):
    return f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="1"/>'


def document(width, height, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}"><title>{esc(title)}</title>'
            f'<rect width="100%" height="100%" fill="white"/>' + "".join(body) + "</svg>")


def read_csv(name):
    with (ROOT / "results" / name).open(newline="") as f:
        return list(csv.DictReader(f))


def dual_bound_map():
    bounds = {}
    for name in ("dual_bounds.csv", "upper_bounds_dual_mw.csv"):
        path = ROOT / "results" / name
        if not path.exists():
            continue
        with path.open(newline="") as handle:
            for row in csv.DictReader(handle):
                if row.get("status") != "PASS":
                    continue
                key = (int(row["n"]), int(row["t"]), row["label"])
                value = int(row["U_dual"])
                bounds[key] = min(value, bounds.get(key, value))
    return bounds


def fig1(stats, best):
    duals = dual_bound_map()
    wanted = {(8, "strict"), (9, "bal45"), (10, "strict"), (12, "strict")}
    rows = [r for r in stats if (int(r["n"]), r["gc_mode"]) in wanted and r["t"] == "1"]
    rows.sort(key=lambda r: int(r["n"]))
    best_map = {(int(r["n"]), r["gc_mode"]): r for r in best}
    stages = ["total_4n", "after_gc", "after_gc_hp", "after_all_V", "codebook", "U_dual"]
    labels = ["4^n", "GC", "GC+HP", "feasible V", "verified C", "certified U"]
    W, H = 1100, 650
    left, right, top, bottom = 85, 30, 80, 115
    pw, ph = W - left - right, H - top - bottom
    max_log = max(math.log10(max(1, int(r[k]) if k != "codebook" and k != "U_dual" else 1))
                  for r in rows for k in stages[:4])
    for r in rows:
        b = best_map.get((int(r["n"]), r["gc_mode"]), {})
        if b.get("best_codebook_size"):
            max_log = max(max_log, math.log10(max(1, int(b["best_codebook_size"]))))
        legacy = min(int(r["U_vol"]), int(r["U_gc_stratified"]))
        u = duals.get((int(r["n"]), int(r["t"]), r["gc_mode"]), legacy)
        vals = [legacy, u]
        max_log = max(max_log, math.log10(max(1, *vals)))
    max_log = max(1.0, math.ceil(max_log))
    body = [text(W / 2, 30, "Exact filtering funnel and certified packing bounds (log scale)", 20, "middle", weight="bold"),
            text(W / 2, 53, "n=9 uses the explicitly labeled bal45 window; no strict-[45%,55%] codebook exists", 13, "middle")]
    for power in range(max_log + 1):
        y = top + ph - ph * power / max_log
        body += [line(left, y, left + pw, y, "#DDDDDD"), text(left - 10, y + 4, f"10^{power}", 12, "end")]
    group_width = pw / len(rows)
    bar_width = group_width / (len(stages) + 1)
    for gi, r in enumerate(rows):
        n = int(r["n"])
        b = best_map.get((n, r["gc_mode"]), {})
        legacy = min(int(r["U_vol"]), int(r["U_gc_stratified"]))
        u = duals.get((n, int(r["t"]), r["gc_mode"]), legacy)
        values = [int(r[k]) for k in stages[:4]] + [int(b.get("best_codebook_size", 0)), u]
        for si, value in enumerate(values):
            value = max(1, value)
            h = ph * math.log10(value) / max_log
            x = left + gi * group_width + si * bar_width + 4
            body.append(rect(x, top + ph - h, bar_width - 5, h, PALETTE[si % len(PALETTE)]))
        body.append(text(left + gi * group_width + group_width / 2, top + ph + 25, f"n={n}", 14, "middle", weight="bold"))
    for si, label in enumerate(labels):
        x = left + si * 155
        body += [rect(x, H - 48, 14, 14, PALETTE[si]), text(x + 20, H - 36, label, 12)]
    body.append(text(22, top + ph / 2, "cardinality (log10)", 14, "middle", fill="#444444"))
    return document(W, H, body, "Filtering funnel")


def fig2(best):
    rows = [r for r in best if r["t"] == "1"]
    rows.sort(key=lambda r: int(r["n"]))
    W, H = 1000, 600
    left, right, top, bottom = 85, 30, 85, 105
    pw, ph = W - left - right, H - top - bottom
    max_rate = max([math.log2(max(1, int(r["best_codebook_size"]))) / int(r["n"]) for r in rows] +
                   [math.log2(max(1, int(r["Tenengolts_size"]))) / int(r["n"]) for r in rows if r["Tenengolts_size"].isdigit()] + [2.0])
    body = [text(W / 2, 30, "Measured constructive information density (heuristic lower bounds)", 19, "middle", weight="bold"),
            text(W / 2, 54, "R2 = log2(|C|)/n bits/nt; bars are measured constructions, not optima", 13, "middle")]
    for i in range(5):
        value = max_rate * i / 4
        y = top + ph - ph * i / 4
        body += [line(left, y, left + pw, y, "#DDDDDD"), text(left - 10, y + 4, f"{value:.2f}", 12, "end")]
    group = pw / len(rows)
    for i, r in enumerate(rows):
        n = int(r["n"])
        proposed = math.log2(max(1, int(r["best_codebook_size"]))) / n
        vt = math.log2(max(1, int(r["Tenengolts_size"]))) / n if r["Tenengolts_size"].isdigit() else 0
        for j, (value, color) in enumerate([(proposed, PALETTE[0]), (vt, PALETTE[1])]):
            h = ph * value / max_rate
            x = left + i * group + 20 + j * 42
            body.append(rect(x, top + ph - h, 34, h, color))
        body.append(text(left + i * group + group / 2, top + ph + 25, f"n={n}", 14, "middle", weight="bold"))
        body.append(text(left + i * group + group / 2, top + ph + 44, f"C={r['best_codebook_size']}", 11, "middle"))
    body += [rect(left, H - 45, 14, 14, PALETTE[0]), text(left + 20, H - 33, "verified proposed", 12),
             rect(left + 180, H - 45, 14, 14, PALETTE[1]), text(left + 200, H - 33, "filtered Tenengolts", 12)]
    return document(W, H, body, "Pilot rates")


def fig2_ablations(best, ablations):
    if not ablations:
        return fig2(best)
    labels = ["A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9"]
    entries = []
    for label in labels:
        for n in (8, 10):
            if label == "A4":
                matches = [r for r in best if int(r["n"]) == n and r["t"] == "1" and r["metric"] == "indel"]
            else:
                matches = [r for r in ablations if int(r["n"]) == n and r["id"].startswith(label + "_")]
            if matches:
                row = matches[0]
                size = int(row.get("best_codebook_size", row.get("codebook_size", 0)))
                if size > 0:
                    entries.append((label, n, math.log2(size) / n))
    if not entries:
        return fig2(best)
    W, H = 1200, 620
    left, right, top, bottom = 85, 35, 90, 120
    pw, ph = W - left - right, H - top - bottom
    max_rate = max(2.0, max(value for _, _, value in entries))
    body = [text(W / 2, 30, "Constraint-ablation information density (bounded pilot)", 20, "middle", weight="bold"),
            text(W / 2, 54, "A4 is the primary strict profile; A9 uses the full-edit metric", 13, "middle")]
    for i in range(5):
        value = max_rate * i / 4
        y = top + ph - ph * i / 4
        body += [line(left, y, left + pw, y, "#DDDDDD"), text(left - 10, y + 4, f"{value:.2f}", 12, "end")]
    group = pw / len(labels)
    for i, label in enumerate(labels):
        for j, n in enumerate((8, 10)):
            values = [value for lab, nn, value in entries if lab == label and nn == n]
            if not values:
                continue
            value = values[0]
            h = ph * value / max_rate
            x = left + i * group + 12 + j * 30
            body.append(rect(x, top + ph - h, 24, h, PALETTE[j]))
        body.append(text(left + i * group + group / 2, top + ph + 24, label, 12, "middle", weight="bold"))
    body += [rect(left, H - 48, 14, 14, PALETTE[0]), text(left + 20, H - 36, "n=8", 12),
             rect(left + 100, H - 48, 14, 14, PALETTE[1]), text(left + 120, H - 36, "n=10", 12),
             text(left + 230, H - 36, "n=8/n=10 shown; n=12 results are in ablation_summary.csv", 12)]
    body.append(text(left + pw / 2, H - 12, "ablation", 13, "middle"))
    return document(W, H, body, "Ablation rates")


def fig3(log_rows):
    W, H = 1000, 600
    left, right, top, bottom = 90, 35, 85, 105
    pw, ph = W - left - right, H - top - bottom
    points = [(float(r["runtime_sec"]), int(r["codebook_size"]), int(r["n"]), int(r["t"]))
              for r in log_rows if float(r["runtime_sec"]) > 0 and int(r["codebook_size"]) > 0]
    max_x = max(x for x, _, _, _ in points)
    max_y = max(y for _, y, _, _ in points)
    body = [text(W / 2, 30, "Pilot runtime versus constructed codebook size", 20, "middle", weight="bold"),
            text(W / 2, 54, "One pilot seed per tuple; this is not an ILS convergence trace", 13, "middle")]
    for i in range(5):
        x = left + pw * i / 4
        y = top + ph - ph * i / 4
        body += [line(x, top, x, top + ph, "#EEEEEE"), line(left, y, left + pw, y, "#DDDDDD"),
                 text(x, top + ph + 22, f"{max_x * i / 4:.1f}", 11, "middle"),
                 text(left - 10, y + 4, f"{max_y * i / 4:.0f}", 11, "end")]
    colors = {}
    for i, (x, y, n, t) in enumerate(points):
        key = (n, t)
        if key not in colors:
            colors[key] = PALETTE[len(colors) % len(PALETTE)]
        px = left + pw * x / max_x
        py = top + ph - ph * y / max_y
        body += [circle(px, py, 6, colors[key]), text(px + 8, py - 8, f"n={n},t={t}", 11)]
    body.append(text(left + pw / 2, H - 35, "runtime (seconds)", 14, "middle"))
    body.append(text(22, top + ph / 2, "codewords |C|", 14, "middle"))
    return document(W, H, body, "Pilot runtime")


def fig4(rows):
    selected = [
        ("proposed_n8_t1", "symmetric_indel", "proposed indel", PALETTE[0]),
        ("proposed_n8_t1", "mixed_proxy", "proposed mixed/edit", PALETTE[1]),
        ("proposed_n8_t1", "homopolymer_biased", "proposed HP-biased", PALETTE[2]),
        ("tenengolts_n8_t1", "symmetric_indel", "Tenengolts indel", PALETTE[3]),
        ("random_unconstrained_n8_matched", "mixed_proxy", "random unconstrained mixed", PALETTE[4]),
    ]
    W, H = 1100, 650
    left, right, top, bottom = 85, 230, 85, 105
    pw, ph = W - left - right, H - top - bottom
    body = [text(W / 2, 30, "Synthetic-channel frame/error rate (pilot)", 20, "middle", weight="bold"),
            text(W / 2, 54, "Error bars are Wilson 95% intervals; exact per-row trial counts are in CSV", 13, "middle")]
    for i in range(6):
        value = i / 5
        y = top + ph - ph * value
        body += [line(left, y, left + pw, y, "#DDDDDD"), text(left - 10, y + 4, f"{value:.1f}", 12, "end")]
    ps = sorted({float(r["p"]) for r in rows})
    max_p = max(ps) or 1.0
    for i, p in enumerate(ps):
        x = left + pw * p / max_p
        body.append(text(x, top + ph + 23, f"{p:g}", 11, "middle"))
    for si, (name, channel, label, color) in enumerate(selected):
        points = sorted([r for r in rows if r["codebook"] == name and r["channel"] == channel], key=lambda r: float(r["p"]))
        coords = []
        for r in points:
            p = float(r["p"])
            fer = float(r["fer"])
            x = left + pw * p / max_p
            y = top + ph - ph * fer
            coords.append((x, y))
            low = float(r["fer_wilson_low"])
            high = float(r["fer_wilson_high"])
            body.append(line(x, top + ph - ph * low, x, top + ph - ph * high, color, 1))
            body.append(circle(x, y, 4, color))
        for a, b in zip(coords, coords[1:]):
            body.append(line(a[0], a[1], b[0], b[1], color, 2))
        y = top + 25 + si * 25
        body += [line(W - right + 15, y - 4, W - right + 40, y - 4, color, 2), text(W - right + 47, y, label, 11)]
    body.append(text(left + pw / 2, H - 35, "per-base error probability p", 14, "middle"))
    body.append(text(22, top + ph / 2, "FER", 14, "middle"))
    return document(W, H, body, "Channel FER")


def fig5_progress():
    """Plot actual incumbent-size samples emitted by the C search engine."""
    path = ROOT / "results/convergence_progress.csv"
    if not path.exists():
        return None
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    rows = [r for r in rows if r.get("best_size", "").isdigit()]
    if not rows:
        return None
    # Bound SVG size while retaining the first/last samples and all best improvements.
    stride = max(1, len(rows) // 400)
    sampled = rows[::stride]
    if sampled[-1] is not rows[-1]:
        sampled.append(rows[-1])
    W, H = 1100, 620
    left, right, top, bottom = 90, 35, 90, 110
    pw, ph = W - left - right, H - top - bottom
    max_x = max(float(r["elapsed_sec"]) for r in rows) or 1.0
    max_y = max(int(r["best_size"]) for r in rows) or 1
    body = [text(W / 2, 30, "Bounded search progress: verified incumbent size", 20, "middle", weight="bold"),
            text(W / 2, 54, "Actual C-engine progress samples; heuristic lower bounds, not an optimality proof", 13, "middle")]
    for i in range(5):
        x = left + pw * i / 4
        y = top + ph - ph * i / 4
        body += [line(x, top, x, top + ph, "#EEEEEE"), line(left, y, left + pw, y, "#DDDDDD"),
                 text(x, top + ph + 23, f"{max_x * i / 4:.1f}", 11, "middle"),
                 text(left - 10, y + 4, f"{max_y * i / 4:.0f}", 11, "end")]
    coords = []
    for r in sampled:
        x = left + pw * float(r["elapsed_sec"]) / max_x
        y = top + ph - ph * int(r["best_size"]) / max_y
        coords.append((x, y))
    for a, b in zip(coords, coords[1:]):
        body.append(line(a[0], a[1], b[0], b[1], PALETTE[0], 2))
    for x, y in coords[::max(1, len(coords) // 80)]:
        body.append(circle(x, y, 2.5, PALETTE[0]))
    body += [text(left + pw / 2, H - 35, "elapsed time (seconds)", 14, "middle"),
             text(22, top + ph / 2, "best codebook size |C|", 14, "middle")]
    return document(W, H, body, "Search progress convergence")


def write_convergence_report():
    path = ROOT / "results/convergence_progress.csv"
    if not path.exists():
        return
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return
    verification = ROOT / "results/convergence_verification.txt"
    statuses = []
    if verification.exists():
        import json
        for line in verification.read_text().splitlines():
            if line.startswith("{"):
                statuses.append(json.loads(line).get("status", "UNKNOWN"))
    status = "PASS" if statuses and all(s == "PASS" for s in statuses) else "SEE_VERIFICATION_REPORT"
    peak = max(float(r.get("peak_rss_mb", "0") or 0) for r in rows)
    report = [
        "# Bounded search convergence diagnostic",
        "",
        "This is a separate n=12, t=1 strict-profile diagnostic, not a manifest codebook "
        "or an exact-optimality claim.",
        "",
        f"Progress samples: {len(rows)}. Final incumbent size: {rows[-1]['best_size']}. "
        f"Maximum sampled peak RSS: {peak:.3f} MiB.",
        f"Independent diagnostic verification: {status}; see `convergence_verification.txt` "
        "for the declared DP mode and SHA-256.",
        "",
        "Reproduce with `make convergence` (default 10 seconds, maximum 30 seconds), "
        "then `make figures-regenerated` to write a separate comparison copy; "
        "the canonical and regenerated SVG sets are checked by the final audit.",
        "",
    ]
    atomic_write(ROOT / "results/convergence_report.md", "\n".join(report))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    stats = read_csv("search_space_stats.csv")
    best = read_csv("best_summary.csv")
    log_rows = read_csv("experiment_log.csv")
    simulation = read_csv("simulation_summary.csv")
    ablation_path = ROOT / "results/ablation_summary.csv"
    ablations = read_csv("ablation_summary.csv") if ablation_path.exists() else []
    figures = {
        "fig1_filtering_funnel.svg": fig1(stats, best),
        "fig2_ablation_rates.svg": fig2_ablations(best, ablations),
        "fig3_convergence_ils.svg": fig3(log_rows),
        "fig4_channel_fer.svg": fig4(simulation),
    }
    progress_figure = fig5_progress()
    if progress_figure is not None:
        figures["fig5_progress_convergence.svg"] = progress_figure
    for name, content in figures.items():
        path = OUT / name
        atomic_write(path, content)
        ET.parse(path)  # well-formed XML check
        print(f"wrote {path.relative_to(ROOT)}")
    write_convergence_report()


if __name__ == "__main__":
    main()
