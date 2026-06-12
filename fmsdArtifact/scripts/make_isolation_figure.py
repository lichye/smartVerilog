#!/usr/bin/env python3
import csv
import html
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "Table"
SUMMARY = TABLE / "policy_summary.csv"

POLICY_ORDER = ["log_2p0", "paper_old", "fixed_5", "code_current", "fixed_10"]
DISPLAY = {
    "log_2p0": "log-fit",
    "paper_old": "old-paper",
    "fixed_5": "fixed-5",
    "code_current": "current",
    "fixed_10": "fixed-10",
}


def load_rows():
    if not SUMMARY.exists():
        raise SystemExit(f"missing {SUMMARY}; run make table first")

    with SUMMARY.open(newline="", encoding="utf-8") as f:
        rows = {row["policy"]: row for row in csv.DictReader(f)}

    missing = [policy for policy in POLICY_ORDER if policy not in rows]
    if missing:
        raise SystemExit(f"missing policies in {SUMMARY}: {', '.join(missing)}")

    ordered = []
    for policy in POLICY_ORDER:
        row = rows[policy]
        ordered.append({
            "policy": policy,
            "label": DISPLAY[policy],
            "md": float(row["mean_md_rate"]),
            "runtime": float(row["mean_runtime_s"]),
        })
    return ordered


def nice_floor(value, step):
    return math.floor(value / step) * step


def nice_ceil(value, step):
    return math.ceil(value / step) * step


def fmt(value):
    return f"{value:.2f}".rstrip("0").rstrip(".")


def svg_text(x, y, text, size=12, anchor="middle", weight="400", fill="#202124", rotate=None):
    transform = f' transform="rotate({rotate} {x} {y})"' if rotate is not None else ""
    return (
        f'<text x="{x}" y="{y}" font-family="Arial, sans-serif" font-size="{size}" '
        f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{transform}>'
        f'{html.escape(text)}</text>'
    )


def write_svg(rows):
    path = TABLE / "isolation_study_figure.svg"

    width, height = 760, 420
    left, right, top, bottom = 78, 86, 42, 88
    chart_w = width - left - right
    chart_h = height - top - bottom
    bar_color = "#2f6fbb"
    bar_highlight = "#1d4f91"
    line_color = "#b44a3c"
    grid_color = "#d8dde6"
    axis_color = "#3c4043"

    md_values = [row["md"] for row in rows]
    runtime_values = [row["runtime"] for row in rows]
    md_min = nice_floor(min(md_values) - 1, 2)
    md_max = nice_ceil(max(md_values) + 1, 2)
    rt_min = nice_floor(min(runtime_values) - 2, 5)
    rt_max = nice_ceil(max(runtime_values) + 2, 5)
    best_md = max(md_values)
    best_rt = min(runtime_values)

    def y_md(value):
        return top + (md_max - value) / (md_max - md_min) * chart_h

    def y_rt(value):
        return top + (rt_max - value) / (rt_max - rt_min) * chart_h

    group_w = chart_w / len(rows)
    bar_w = min(58, group_w * 0.46)

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        svg_text(width / 2, 22, "FMSD subset-policy isolation study", size=16, weight="700"),
        svg_text(left - 54, top + chart_h / 2, "Mean MD-rate (%)", size=13, rotate=-90),
        svg_text(width - 26, top + chart_h / 2, "Mean runtime (s)", size=13, rotate=90),
    ]

    for tick in range(int(md_min), int(md_max) + 1, 2):
        y = y_md(tick)
        lines.append(f'<line x1="{left}" y1="{y:.2f}" x2="{left + chart_w}" y2="{y:.2f}" stroke="{grid_color}" stroke-width="1"/>')
        lines.append(svg_text(left - 10, y + 4, str(tick), anchor="end", size=11, fill="#4b5563"))

    for tick in range(int(rt_min), int(rt_max) + 1, 5):
        y = y_rt(tick)
        lines.append(svg_text(left + chart_w + 10, y + 4, str(tick), anchor="start", size=11, fill="#7a3e36"))

    lines.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + chart_h}" stroke="{axis_color}" stroke-width="1.4"/>')
    lines.append(f'<line x1="{left}" y1="{top + chart_h}" x2="{left + chart_w}" y2="{top + chart_h}" stroke="{axis_color}" stroke-width="1.4"/>')
    lines.append(f'<line x1="{left + chart_w}" y1="{top}" x2="{left + chart_w}" y2="{top + chart_h}" stroke="{line_color}" stroke-width="1.4"/>')

    runtime_points = []
    for index, row in enumerate(rows):
        center = left + group_w * (index + 0.5)
        bar_x = center - bar_w / 2
        bar_y = y_md(row["md"])
        bar_h = top + chart_h - bar_y
        fill = bar_highlight if row["md"] == best_md else bar_color
        lines.append(f'<rect x="{bar_x:.2f}" y="{bar_y:.2f}" width="{bar_w:.2f}" height="{bar_h:.2f}" rx="3" fill="{fill}"/>')
        label_weight = "700" if row["md"] == best_md else "400"
        lines.append(svg_text(center, bar_y - 7, fmt(row["md"]), size=11, weight=label_weight, fill=fill))
        lines.append(svg_text(center, top + chart_h + 22, row["label"], size=12))
        runtime_points.append((center, y_rt(row["runtime"]), row))

    point_path = " ".join(f"{x:.2f},{y:.2f}" for x, y, _ in runtime_points)
    lines.append(f'<polyline points="{point_path}" fill="none" stroke="{line_color}" stroke-width="2.8"/>')
    for x, y, row in runtime_points:
        radius = 5 if row["runtime"] == best_rt else 4
        lines.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius}" fill="{line_color}" stroke="white" stroke-width="1.5"/>')
        label_weight = "700" if row["runtime"] == best_rt else "400"
        lines.append(svg_text(x, y - 10, fmt(row["runtime"]), size=11, weight=label_weight, fill=line_color))

    legend_y = height - 26
    lines.append(f'<rect x="{left}" y="{legend_y - 10}" width="16" height="10" fill="{bar_color}"/>')
    lines.append(svg_text(left + 22, legend_y, "MD-rate", anchor="start", size=12))
    lines.append(f'<line x1="{left + 112}" y1="{legend_y - 5}" x2="{left + 132}" y2="{legend_y - 5}" stroke="{line_color}" stroke-width="2.8"/>')
    lines.append(f'<circle cx="{left + 122}" cy="{legend_y - 5}" r="4" fill="{line_color}"/>')
    lines.append(svg_text(left + 140, legend_y, "runtime", anchor="start", size=12))
    lines.append("</svg>")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def tex_escape(text):
    return text.replace("_", r"\_")


def write_pgfplots(rows):
    path = TABLE / "isolation_study_figure.tex"
    coords = ",".join(row["label"] for row in rows)
    md_coords = " ".join(f"({row['label']},{fmt(row['md'])})" for row in rows)
    rt_coords = " ".join(f"({row['label']},{fmt(row['runtime'])})" for row in rows)

    lines = [
        r"\begin{figure}[t]",
        r"\centering",
        r"\begin{tikzpicture}",
        r"\begin{axis}[",
        r"  width=0.86\linewidth,",
        r"  height=0.48\linewidth,",
        r"  ybar,",
        r"  bar width=13pt,",
        r"  ymin=62, ymax=69,",
        r"  ylabel={Mean MD-rate (\%)},",
        rf"  symbolic x coords={{{coords}}},",
        r"  xtick=data,",
        r"  x tick label style={rotate=25, anchor=east},",
        r"  nodes near coords,",
        r"  nodes near coords style={font=\scriptsize},",
        r"  grid=major,",
        r"  major grid style={draw=gray!20},",
        r"]",
        rf"\addplot[fill=blue!55, draw=blue!70!black] coordinates {{{md_coords}}};",
        r"\end{axis}",
        r"\begin{axis}[",
        r"  width=0.86\linewidth,",
        r"  height=0.48\linewidth,",
        r"  axis y line*=right,",
        r"  axis x line=none,",
        r"  ymin=68, ymax=90,",
        r"  ylabel={Mean runtime (s)},",
        rf"  symbolic x coords={{{coords}}},",
        r"  xtick=data,",
        r"]",
        rf"\addplot[red!70!black, mark=*, thick] coordinates {{{rt_coords}}};",
        r"\end{axis}",
        r"\end{tikzpicture}",
        r"\caption{FMSD subset-policy isolation study on 22 non-LTL benchmarks. Bars show mean MD-rate; the line shows mean runtime.}",
        r"\label{fig:fmsd-subset-policy}",
        r"\end{figure}",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def main():
    rows = load_rows()
    TABLE.mkdir(parents=True, exist_ok=True)
    for path in [write_svg(rows), write_pgfplots(rows)]:
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
