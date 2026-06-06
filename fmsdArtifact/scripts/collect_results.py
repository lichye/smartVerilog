#!/usr/bin/env python3
import csv
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "RawData"
TABLE = ROOT / "Table"


PATTERNS = {
    "runtime_s": r"Total runtime:\s*([0-9]*\.?[0-9]+)",
    "assertions": r"The number of assertions is:\s*(\d+)",
    "found": r"We found\s+(\d+)\s+assertions",
    "verified": r"The number of verified assertions is:\s*(\d+)",
    "vc_rate": r"The Verified correctness\(VC\) rate is:\s*([0-9]*\.?[0-9]+)",
    "md_rate": r"The Mutation Detection\(MD\) rate:\s*([0-9]*\.?[0-9]+)"
}


def parse_metadata(path):
    metadata = {}
    if not path.exists():
        return metadata
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            metadata[key] = value
    return metadata


def parse_result_text(text):
    row = {}
    for key, pattern in PATTERNS.items():
        matches = re.findall(pattern, text, flags=re.MULTILINE)
        if matches:
            value = matches[-1]
            if key in {"assertions", "found", "verified"}:
                row[key] = int(value)
            else:
                row[key] = float(value)
    if "assertions" not in row and "found" in row:
        row["assertions"] = row["found"]
    return row


def find_result_file(exp_dir, benchmark):
    candidates = [
        exp_dir / f"result_{benchmark}.txt",
        exp_dir / "result.txt"
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def collect_rows():
    rows = []
    for exp_dir in sorted(RAW.iterdir()):
        if not exp_dir.is_dir():
            continue
        metadata = parse_metadata(exp_dir / "fmsd_metadata.txt")
        policy = metadata.get("policy", "")
        benchmark = metadata.get("benchmark", "")
        repeat = metadata.get("repeat", "")
        try:
            status = int(metadata.get("status", "999"))
        except ValueError:
            status = 999

        result_file = find_result_file(exp_dir, benchmark)
        metrics = {}
        if result_file is not None:
            metrics = parse_result_text(result_file.read_text(encoding="utf-8", errors="ignore"))

        row = {
            "policy": policy,
            "benchmark": benchmark,
            "repeat": repeat,
            "run_status": status,
            "parse_status": "ok" if metrics else "missing_or_unparsed",
            "md_rate": metrics.get("md_rate", ""),
            "runtime_s": metrics.get("runtime_s", ""),
            "assertions": metrics.get("assertions", ""),
            "found": metrics.get("found", ""),
            "verified": metrics.get("verified", ""),
            "vc_rate": metrics.get("vc_rate", "")
        }
        rows.append(row)
    return rows


def write_csv(path, rows, fieldnames):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_markdown(path, rows, fieldnames):
    with path.open("w", encoding="utf-8") as f:
        f.write("| " + " | ".join(fieldnames) + " |\n")
        f.write("| " + " | ".join(["---"] * len(fieldnames)) + " |\n")
        for row in rows:
            f.write("| " + " | ".join(str(row.get(key, "")).replace("|", "\\|") for key in fieldnames) + " |\n")


def policy_summary(rows):
    grouped = {}
    for row in rows:
        grouped.setdefault(row["policy"], []).append(row)

    summaries = []
    for policy, policy_rows in sorted(grouped.items()):
        parsed_rows = [r for r in policy_rows if r["parse_status"] == "ok"]
        md_values = [float(r["md_rate"]) for r in parsed_rows if r["md_rate"] != ""]
        runtime_values = [float(r["runtime_s"]) for r in parsed_rows if r["runtime_s"] != ""]
        assertion_values = [int(r["assertions"]) for r in parsed_rows if r["assertions"] != ""]
        summaries.append({
            "policy": policy,
            "runs": len(policy_rows),
            "parsed_runs": len(parsed_rows),
            "mean_md_rate": round(sum(md_values) / len(md_values), 2) if md_values else "",
            "mean_runtime_s": round(sum(runtime_values) / len(runtime_values), 2) if runtime_values else "",
            "mean_assertions": round(sum(assertion_values) / len(assertion_values), 2) if assertion_values else "",
            "failed_runs": sum(1 for r in policy_rows if int(r["run_status"]) != 0)
        })
    return summaries


def main():
    rows = collect_rows()
    result_fields = [
        "policy", "benchmark", "repeat", "run_status", "parse_status",
        "md_rate", "runtime_s", "assertions", "found", "verified", "vc_rate"
    ]
    summary_fields = [
        "policy", "runs", "parsed_runs", "mean_md_rate", "mean_runtime_s", "mean_assertions", "failed_runs"
    ]

    write_csv(TABLE / "results.csv", rows, result_fields)
    write_markdown(TABLE / "results.md", rows, result_fields)

    summaries = policy_summary(rows)
    write_csv(TABLE / "policy_summary.csv", summaries, summary_fields)
    write_markdown(TABLE / "policy_summary.md", summaries, summary_fields)
    print(f"wrote {TABLE / 'results.csv'}")
    print(f"wrote {TABLE / 'policy_summary.csv'}")


if __name__ == "__main__":
    main()
