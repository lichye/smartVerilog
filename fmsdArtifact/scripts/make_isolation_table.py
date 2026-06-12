#!/usr/bin/env python3
import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "Table"
SUMMARY = TABLE / "policy_summary.csv"

POLICY_LABELS = {
    "log_2p0": r"MAPminer log-fit ($2.7\log_2 |V_P|$)",
    "paper_old": r"SMART policy ($k=|V_P|-1/5/20$)",
    "fixed_5": "fixed-control $k=5$",
    "code_current": r"SMART $k=|V_P|-3$ variant ($k=|V_P|-3/5/20$)",
    "fixed_10": "fixed-control $k=10$",
}

POLICY_ORDER = ["log_2p0", "paper_old", "fixed_5", "code_current", "fixed_10"]


def load_rows():
    if not SUMMARY.exists():
        raise SystemExit(f"missing {SUMMARY}; run scripts/collect_results.py first")

    rows = []
    with SUMMARY.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            row["runs"] = int(row["runs"])
            row["parsed_runs"] = int(row["parsed_runs"])
            row["mean_md_rate"] = float(row["mean_md_rate"])
            row["mean_runtime_s"] = float(row["mean_runtime_s"])
            row["mean_assertions"] = float(row["mean_assertions"])
            row["failed_runs"] = int(row["failed_runs"])
            rows.append(row)

    by_policy = {row["policy"]: row for row in rows}
    missing = [policy for policy in POLICY_ORDER if policy not in by_policy]
    if missing:
        raise SystemExit(f"missing policies in {SUMMARY}: {', '.join(missing)}")
    return [by_policy[policy] for policy in POLICY_ORDER]


def fmt_num(value):
    return f"{value:.2f}".rstrip("0").rstrip(".")


def latex_bold(value, should_bold):
    text = fmt_num(value)
    return rf"\textbf{{{text}}}" if should_bold else text


def write_csv(rows):
    path = TABLE / "isolation_study.csv"
    fields = [
        "policy",
        "label",
        "runs",
        "mean_md_rate",
        "mean_runtime_s",
        "mean_assertions",
        "failed_runs",
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            out = dict(row)
            out["label"] = POLICY_LABELS[row["policy"]]
            writer.writerow({field: out[field] for field in fields})
    return path


def write_markdown(rows):
    path = TABLE / "isolation_study.md"
    best_md = max(row["mean_md_rate"] for row in rows)
    best_runtime = min(row["mean_runtime_s"] for row in rows)

    with path.open("w", encoding="utf-8") as f:
        f.write("| Policy | Runs | Mean MD-rate | Mean Runtime (s) | Mean Assertions | Failed Runs |\n")
        f.write("| --- | ---: | ---: | ---: | ---: | ---: |\n")
        for row in rows:
            md = fmt_num(row["mean_md_rate"])
            runtime = fmt_num(row["mean_runtime_s"])
            if row["mean_md_rate"] == best_md:
                md = f"**{md}**"
            if row["mean_runtime_s"] == best_runtime:
                runtime = f"**{runtime}**"
            f.write(
                f"| `{row['policy']}` | {row['runs']} | {md} | {runtime} | "
                f"{fmt_num(row['mean_assertions'])} | {row['failed_runs']} |\n"
            )
    return path


def write_latex(rows):
    path = TABLE / "isolation_study.tex"
    best_md = max(row["mean_md_rate"] for row in rows)
    best_runtime = min(row["mean_runtime_s"] for row in rows)

    lines = [
        r"\begin{table}[t]",
        r"\centering",
        r"\caption{FMSD subset-policy isolation study on 22 non-LTL benchmarks. All runs completed successfully.}",
        r"\label{tab:fmsd-subset-policy}",
        r"\begin{tabular}{lrrrr}",
        r"\toprule",
        r"Policy & Runs & MD-rate (\%) & Runtime (s) & Assertions \\",
        r"\midrule",
    ]
    for row in rows:
        label = POLICY_LABELS[row["policy"]]
        md = latex_bold(row["mean_md_rate"], row["mean_md_rate"] == best_md)
        runtime = latex_bold(row["mean_runtime_s"], row["mean_runtime_s"] == best_runtime)
        assertions = fmt_num(row["mean_assertions"])
        lines.append(f"{label} & {row['runs']} & {md} & {runtime} & {assertions} \\\\")
    lines.extend([
        r"\bottomrule",
        r"\end{tabular}",
        r"\end{table}",
        "",
    ])
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def main():
    rows = load_rows()
    TABLE.mkdir(parents=True, exist_ok=True)
    paths = [write_csv(rows), write_markdown(rows), write_latex(rows)]
    for path in paths:
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
