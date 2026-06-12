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
    "log_2p0": "MAPminer log-fit",
    "paper_old": "SMART policy",
    "fixed_5": r"Fixed k=5 control",
    "code_current": "SMART k=V-3 variant",
    "fixed_10": r"Fixed k=10 control",
}

COLORS = {
    "log_2p0": "#1f77b4",
    "paper_old": "#2ca02c",
    "fixed_5": "#d62728",
    "code_current": "#9467bd",
    "fixed_10": "#ff7f0e",
}

TEX_COLORS = {
    "log_2p0": "blue!70!black",
    "paper_old": "green!55!black",
    "fixed_5": "red!70!black",
    "code_current": "purple!75!black",
    "fixed_10": "orange!85!black",
}

TEX_LABEL_ANCHORS = {
    "log_2p0": "west",
    "paper_old": "east",
    "fixed_5": "west",
    "code_current": "west",
    "fixed_10": "east",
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
    left, right, top, bottom = 82, 38, 42, 78
    chart_w = width - left - right
    chart_h = height - top - bottom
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

    def x_runtime(value):
        return left + (value - rt_min) / (rt_max - rt_min) * chart_w

    def y_md(value):
        return top + (md_max - value) / (md_max - md_min) * chart_h

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        svg_text(width / 2, 22, "FMSD subset-policy isolation study", size=16, weight="700"),
        svg_text(left - 54, top + chart_h / 2, "Mean MD-rate (%)", size=13, rotate=-90),
        svg_text(left + chart_w / 2, height - 28, "Mean runtime (s)", size=13),
    ]

    for tick in range(int(md_min), int(md_max) + 1, 2):
        y = y_md(tick)
        lines.append(f'<line x1="{left}" y1="{y:.2f}" x2="{left + chart_w}" y2="{y:.2f}" stroke="{grid_color}" stroke-width="1"/>')
        lines.append(svg_text(left - 10, y + 4, str(tick), anchor="end", size=11, fill="#4b5563"))

    for tick in range(int(rt_min), int(rt_max) + 1, 5):
        x = x_runtime(tick)
        lines.append(f'<line x1="{x:.2f}" y1="{top}" x2="{x:.2f}" y2="{top + chart_h}" stroke="{grid_color}" stroke-width="1"/>')
        lines.append(svg_text(x, top + chart_h + 20, str(tick), size=11, fill="#4b5563"))

    lines.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + chart_h}" stroke="{axis_color}" stroke-width="1.4"/>')
    lines.append(f'<line x1="{left}" y1="{top + chart_h}" x2="{left + chart_w}" y2="{top + chart_h}" stroke="{axis_color}" stroke-width="1.4"/>')

    label_offsets = {
        "log_2p0": (8, -10, "start"),
        "paper_old": (-8, -10, "end"),
        "fixed_5": (8, -10, "start"),
        "code_current": (8, 18, "start"),
        "fixed_10": (-8, 18, "end"),
    }

    for row in rows:
        x = x_runtime(row["runtime"])
        y = y_md(row["md"])
        color = COLORS[row["policy"]]
        radius = 8 if row["md"] == best_md or row["runtime"] == best_rt else 7
        stroke_width = 2.8 if row["md"] == best_md or row["runtime"] == best_rt else 1.8
        lines.append(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius}" fill="{color}" '
            f'stroke="white" stroke-width="{stroke_width}"/>'
        )
        dx, dy, anchor = label_offsets[row["policy"]]
        weight = "700" if row["md"] == best_md else "400"
        label = f'{row["label"]} ({fmt(row["runtime"])}, {fmt(row["md"])})'
        lines.append(svg_text(x + dx, y + dy, label, size=11, anchor=anchor, weight=weight, fill=color))

    lines.append("</svg>")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def tex_escape(text):
    return text.replace("_", r"\_")


def write_pgfplots(rows):
    path = TABLE / "isolation_study_figure.tex"

    lines = [
        r"\begin{figure}[t]",
        r"\centering",
        r"\begin{tikzpicture}",
        r"\begin{axis}[",
        r"  width=0.86\linewidth,",
        r"  height=0.50\linewidth,",
        r"  xmin=68, xmax=90,",
        r"  ymin=62, ymax=69,",
        r"  xlabel={Mean runtime (s)},",
        r"  ylabel={Mean MD-rate (\%)},",
        r"  grid=major,",
        r"  major grid style={draw=gray!20},",
        r"  legend style={at={(0.5,-0.23)}, anchor=north, legend columns=3},",
        r"]",
    ]
    for row in rows:
        color = TEX_COLORS[row["policy"]]
        anchor = TEX_LABEL_ANCHORS[row["policy"]]
        lines.append(
            rf"\addplot+[only marks, mark=*, mark size=2.7pt, color={color}] "
            rf"coordinates {{({fmt(row['runtime'])},{fmt(row['md'])})}};"
        )
        lines.append(rf"\addlegendentry{{{row['label']}}}")
        lines.append(
            rf"\node[anchor={anchor}, font=\scriptsize, text={color}] "
            rf"at (axis cs:{fmt(row['runtime'])},{fmt(row['md'])}) {{{row['label']}}};"
        )
    lines.extend([
        r"\end{axis}",
        r"\end{tikzpicture}",
        r"\caption{FMSD subset-policy isolation study on 22 non-LTL benchmarks. Each point reports a policy's mean runtime and mean MD-rate.}",
        r"\label{fig:fmsd-subset-policy}",
        r"\end{figure}",
        "",
    ])
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def main():
    rows = load_rows()
    TABLE.mkdir(parents=True, exist_ok=True)
    for path in [write_svg(rows), write_pgfplots(rows)]:
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
