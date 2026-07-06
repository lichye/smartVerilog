#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path


BENCHMARKS = [
    "c17", "c432", "c499", "c880", "c1355",
    "s27", "s298", "s344", "s349", "s382", "s386", "s400",
    "s420", "s444", "s510", "s641", "s713", "s820", "s832", "s838", "s953", "s1488",
]

MODES = ["fresh", "fixed"]

PATTERNS = {
    "runtime_s": r"Total runtime:\s*([0-9]*\.?[0-9]+)",
    "assertions": r"We found\s+(\d+)\s+assertions",
    "verified": r"The number of verified assertions is:\s*(\d+)",
    "vc_rate": r"The Verified correctness\(VC\) rate is:\s*([0-9]*\.?[0-9]+)",
    "mut_found": r"^Found mutations:\s*(\d+)",
    "mut_total": r"Total mutations\(Without timeout file\):\s*(\d+)",
    "md_rate": r"The Mutation Detection\(MD\) rate:\s*([0-9]*\.?[0-9]+)",
}

INTEGER_KEYS = {"assertions", "verified", "mut_found", "mut_total"}


def parse_result(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="ignore")
    row = {}
    for key, pattern in PATTERNS.items():
        matches = re.findall(pattern, text, flags=re.MULTILINE)
        if not matches:
            continue
        value = matches[-1]
        row[key] = int(value) if key in INTEGER_KEYS else float(value)
    return row


def parse_metadata(path: Path) -> dict:
    metadata = {}
    if not path.exists():
        return metadata
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        metadata[key.strip()] = value.strip()
    return metadata


def find_result_file(exp_dir: Path, benchmark: str) -> Path | None:
    candidate = exp_dir / f"result_{benchmark}.txt"
    if candidate.exists():
        return candidate
    return None


def collect(raw_data: Path) -> dict[tuple[str, str], dict]:
    results = {}
    for mode in MODES:
        for benchmark in BENCHMARKS:
            exp_dir = raw_data / f"smart_{mode}neg_{benchmark}"
            metadata = parse_metadata(exp_dir / "negative_metadata.txt")
            result_file = find_result_file(exp_dir, benchmark)
            status = metadata.get("status")
            row = {
                "mode": mode,
                "benchmark": benchmark,
                "status": status if status is not None else "missing_metadata",
            }
            if status is None:
                # Interrupted run: metadata is the last thing run_negative.sh
                # writes, so its absence means the run never finished. A stale
                # result file must not contribute numbers. A fully missing
                # directory stays "missing_result".
                row["parse_status"] = (
                    "missing_metadata" if result_file is not None else "missing_result"
                )
            elif status != "0":
                # Failed run: partial results may have been copied, but they
                # must not contribute numbers.
                row["parse_status"] = "failed_run"
            elif result_file is None:
                row["parse_status"] = "missing_result"
            else:
                row.update(parse_result(result_file))
                row["parse_status"] = "ok" if "md_rate" in row else "unparsed_result"
            results[(mode, benchmark)] = row
    return results


def fmt(value, digits=2):
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def build_comparison_rows(results: dict[tuple[str, str], dict]) -> list[dict]:
    rows = []
    for benchmark in BENCHMARKS:
        fresh = results[("fresh", benchmark)]
        fixed = results[("fixed", benchmark)]
        fresh_md = fresh.get("md_rate")
        fixed_md = fixed.get("md_rate")
        delta_md = None
        if fresh_md is not None and fixed_md is not None:
            delta_md = fixed_md - fresh_md
        rows.append({
            "benchmark": benchmark,
            "fresh_assertions": fresh.get("assertions"),
            "fresh_md_rate": fresh_md,
            "fixed_assertions": fixed.get("assertions"),
            "fixed_md_rate": fixed_md,
            "delta_md_rate": delta_md,
            "fresh_runtime_s": fresh.get("runtime_s"),
            "fixed_runtime_s": fixed.get("runtime_s"),
            "fresh_vc_rate": fresh.get("vc_rate"),
            "fixed_vc_rate": fixed.get("vc_rate"),
            "fresh_status": fresh.get("parse_status"),
            "fixed_status": fixed.get("parse_status"),
        })
    return rows


def summarize(rows: list[dict]) -> dict:
    valid = [row for row in rows if row["delta_md_rate"] is not None]
    lower = sum(1 for row in valid if row["delta_md_rate"] < 0)
    equal = sum(1 for row in valid if row["delta_md_rate"] == 0)
    higher = sum(1 for row in valid if row["delta_md_rate"] > 0)

    def mean(key):
        values = [row[key] for row in valid if row[key] is not None]
        return sum(values) / len(values) if values else None

    return {
        "expected_rows": len(rows),
        "valid_rows": len(valid),
        "fixed_lower": lower,
        "fixed_equal": equal,
        "fixed_higher": higher,
        "mean_fresh_md_rate": mean("fresh_md_rate"),
        "mean_fixed_md_rate": mean("fixed_md_rate"),
        "mean_delta_md_rate": mean("delta_md_rate"),
        "mean_fresh_assertions": mean("fresh_assertions"),
        "mean_fixed_assertions": mean("fixed_assertions"),
        "mean_fresh_runtime_s": mean("fresh_runtime_s"),
        "mean_fixed_runtime_s": mean("fixed_runtime_s"),
    }


def write_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "benchmark",
        "fresh_assertions",
        "fresh_md_rate",
        "fixed_assertions",
        "fixed_md_rate",
        "delta_md_rate",
        "fresh_runtime_s",
        "fixed_runtime_s",
        "fresh_vc_rate",
        "fixed_vc_rate",
        "fresh_status",
        "fixed_status",
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_markdown(rows: list[dict], summary: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    lines.append("# FMSD Negative Example Ablation")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(f"- Valid benchmark comparisons: {summary['valid_rows']} / {summary['expected_rows']}")
    lines.append(f"- Fixed lower/equal/higher MD-rate: {summary['fixed_lower']} / {summary['fixed_equal']} / {summary['fixed_higher']}")
    lines.append(f"- Mean fresh MD-rate: {fmt(summary['mean_fresh_md_rate'])}")
    lines.append(f"- Mean fixed MD-rate: {fmt(summary['mean_fixed_md_rate'])}")
    lines.append(f"- Mean delta MD-rate (fixed - fresh): {fmt(summary['mean_delta_md_rate'])}")
    lines.append(f"- Mean fresh assertions: {fmt(summary['mean_fresh_assertions'])}")
    lines.append(f"- Mean fixed assertions: {fmt(summary['mean_fixed_assertions'])}")
    lines.append(f"- Mean fresh runtime (s): {fmt(summary['mean_fresh_runtime_s'])}")
    lines.append(f"- Mean fixed runtime (s): {fmt(summary['mean_fixed_runtime_s'])}")
    lines.append("")
    lines.append("## Per-Benchmark Results")
    lines.append("")
    lines.append("| Benchmark | Fresh #A | Fresh MD | Fixed #A | Fixed MD | Delta MD | Fresh s | Fixed s | Status |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for row in rows:
        status = f"{row['fresh_status']}/{row['fixed_status']}"
        lines.append(
            f"| {row['benchmark']} | {fmt(row['fresh_assertions'])} | {fmt(row['fresh_md_rate'])} | "
            f"{fmt(row['fixed_assertions'])} | {fmt(row['fixed_md_rate'])} | {fmt(row['delta_md_rate'])} | "
            f"{fmt(row['fresh_runtime_s'])} | {fmt(row['fixed_runtime_s'])} | {status} |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_text(rows: list[dict], summary: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    lines.append("FMSD Negative Example Ablation")
    lines.append("==============================")
    lines.append("")
    for key, value in summary.items():
        lines.append(f"{key}: {fmt(value)}")
    lines.append("")
    for row in rows:
        lines.append(
            f"{row['benchmark']}: fresh_md={fmt(row['fresh_md_rate'])}, "
            f"fixed_md={fmt(row['fixed_md_rate'])}, delta={fmt(row['delta_md_rate'])}, "
            f"fresh_A={fmt(row['fresh_assertions'])}, fixed_A={fmt(row['fixed_assertions'])}, "
            f"status={row['fresh_status']}/{row['fixed_status']}"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_args():
    artifact_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Analyze FMSD fresh-vs-fixed negative example ablation.")
    parser.add_argument("--raw-data", default=str(artifact_dir / "RawDataNegative"))
    parser.add_argument("--table-dir", default=str(artifact_dir / "Table"))
    return parser.parse_args()


def main():
    args = parse_args()
    raw_data = Path(args.raw_data).resolve()
    table_dir = Path(args.table_dir).resolve()
    if not raw_data.exists():
        raise SystemExit(f"RawDataNegative directory not found: {raw_data}")
    results = collect(raw_data)
    rows = build_comparison_rows(results)
    summary = summarize(rows)
    write_csv(rows, table_dir / "negative_ablation.csv")
    write_markdown(rows, summary, table_dir / "negative_ablation.md")
    write_text(rows, summary, table_dir / "negative_ablation.txt")
    print(f"Wrote {table_dir / 'negative_ablation.csv'}")
    print(f"Wrote {table_dir / 'negative_ablation.md'}")
    print(f"Wrote {table_dir / 'negative_ablation.txt'}")


if __name__ == "__main__":
    main()
