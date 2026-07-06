# FMSD Negative Ablation Experiment Execution Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run the FMSD SMART fresh-vs-fixed negative-example ablation from a clean committed snapshot and produce a paper-response-ready report.

**Architecture:** Treat the experiment as a reproducibility pipeline. First pin one committed SHA, export it to a clean `/tmp` snapshot, and run both smoke modes there. Then run the 44-run `run_negative_subset.sh` matrix from the same snapshot, analyze `RawDataNegative/`, validate the generated tables, and write a completion report under `docs/superpowers/reports/`.

**Tech Stack:** bash, podman or docker, prebuilt `mapminer` artifact image, Python 3 analyzer, SMART artifact scripts.

**Spec:** `docs/superpowers/specs/2026-07-06-fmsd-negative-ablation-experiment-execution-spec.md`

**Important scope rule:** Do not run the official experiment from the dirty working tree. Use `git archive` to create a clean snapshot from the exact experiment SHA. Do not use `artifact/run_subset.sh`; this plan is for `artifact/run_negative_subset.sh`.

---

### Task 1: Pin the experiment SHA and create a clean snapshot

**Files:**
- Read: repository metadata
- Create outside git: `/tmp/smartVerilog-negative-ablation-` followed by the current short commit SHA

- [ ] **Step 1: Confirm the committed baseline contains the required fixes**

Run:

```bash
cd /home/magna/Projects/research/smartVerilog
git log --oneline -6
git merge-base --is-ancestor 0c846d1 HEAD && echo has-reachability-fix
git merge-base --is-ancestor a2b2ed7 HEAD && echo has-clean-fixed-smoke-report
```

Expected:

```text
has-reachability-fix
has-clean-fixed-smoke-report
```

If either line is missing, stop. The official experiment must not use a commit
before the reachability command fix.

- [ ] **Step 2: Record the exact experiment SHA**

Run:

```bash
cd /home/magna/Projects/research/smartVerilog
EXPERIMENT_SHA="$(git rev-parse HEAD)"
printf 'EXPERIMENT_SHA=%s\n' "$EXPERIMENT_SHA"
```

Expected: one 40-character SHA. Use this same SHA for every later task.

- [ ] **Step 3: Create a clean snapshot from that SHA**

Run:

```bash
cd /home/magna/Projects/research/smartVerilog
EXPERIMENT_SHA="$(git rev-parse HEAD)"
SHORT_SHA="$(git rev-parse --short HEAD)"
CLEAN_DIR="/tmp/smartVerilog-negative-ablation-${SHORT_SHA}"
rm -rf "$CLEAN_DIR"
mkdir -p "$CLEAN_DIR"
git archive "$EXPERIMENT_SHA" | tar -x -C "$CLEAN_DIR"
printf 'CLEAN_DIR=%s\n' "$CLEAN_DIR"
```

Expected: `CLEAN_DIR=/tmp/smartVerilog-negative-ablation-` followed by the
short SHA printed by `git rev-parse --short HEAD`.

- [ ] **Step 4: Verify the clean snapshot contains the runner and analyzer**

Run:

```bash
cd "$CLEAN_DIR"
test -x artifact/run_negative.sh && echo run-negative-ok
test -x artifact/run_negative_subset.sh && echo subset-runner-ok
test -f artifact/AnalyzeNegativeAblation.py && echo analyzer-ok
grep -n 'command += " -D FORMAL ";' smart/src/helper/VerilogChecker.cpp
grep -n 'sed -i "s|command += \\"-D FORMAL \\";|command += \\" -D FORMAL \\";|"' artifact/run_negative.sh
```

Expected:

```text
run-negative-ok
subset-runner-ok
analyzer-ok
```

The two `grep` commands must each print at least one matching line. If either
grep fails, stop; the clean snapshot does not contain the required reachability
fix.

- [ ] **Step 5: Confirm the container image is available**

Run:

```bash
podman image inspect localhost/mapminer >/dev/null && echo image-ok
```

Expected:

```text
image-ok
```

If this machine uses docker instead of podman, run the equivalent check:

```bash
docker image inspect mapminer >/dev/null && echo image-ok
```

Record which engine and image were used.

---

### Task 2: Run clean smoke gates for both negative modes

**Files:**
- Create in clean snapshot:
  - `artifact/RawDataNegative/smart_freshneg_c17/`
  - `artifact/RawDataNegative/smart_fixedneg_c17/`

- [ ] **Step 1: Ensure smoke output directories are absent in the clean snapshot**

Run:

```bash
cd "$CLEAN_DIR/artifact"
rm -rf RawDataNegative/smart_freshneg_c17 RawDataNegative/smart_fixedneg_c17
```

Expected: no output.

- [ ] **Step 2: Run fresh `c17` smoke**

Run:

```bash
cd "$CLEAN_DIR/artifact"
ENGINE=podman IMAGE=localhost/mapminer ./run_negative.sh fresh c17
printf 'fresh-smoke-exit=%s\n' "$?"
```

Expected:

```text
fresh-smoke-exit=0
```

If using docker, replace the command with:

```bash
ENGINE=docker IMAGE=mapminer ./run_negative.sh fresh c17
printf 'fresh-smoke-exit=%s\n' "$?"
```

- [ ] **Step 3: Verify fresh smoke artifacts**

Run:

```bash
cd "$CLEAN_DIR/artifact"
cat RawDataNegative/smart_freshneg_c17/negative_metadata.txt
test -f RawDataNegative/smart_freshneg_c17/result_c17.txt && echo fresh-result-ok
```

Expected:

```text
mode=fresh
benchmark=c17
config=smart
status=0
fresh-result-ok
```

- [ ] **Step 4: Run fixed `c17` smoke**

Run:

```bash
cd "$CLEAN_DIR/artifact"
ENGINE=podman IMAGE=localhost/mapminer ./run_negative.sh fixed c17
printf 'fixed-smoke-exit=%s\n' "$?"
```

Expected:

```text
fixed-smoke-exit=0
```

If using docker, replace the command with:

```bash
ENGINE=docker IMAGE=mapminer ./run_negative.sh fixed c17
printf 'fixed-smoke-exit=%s\n' "$?"
```

- [ ] **Step 5: Verify fixed smoke artifacts and log invariants**

Run:

```bash
cd "$CLEAN_DIR/artifact"
cat RawDataNegative/smart_fixedneg_c17/negative_metadata.txt
test -f RawDataNegative/smart_fixedneg_c17/result_c17.txt && echo fixed-result-ok
grep -rn "Fixed_negative=true" RawDataNegative/smart_fixedneg_c17/ | head -3
grep -rn "WARNING.*reachable\|ERROR: failed to find unreachable" RawDataNegative/smart_fixedneg_c17/ || echo fixed-no-warning-no-error
```

Expected:

```text
mode=fixed
benchmark=c17
config=smart_fixedneg
status=0
fixed-result-ok
fixed-no-warning-no-error
```

The `Fixed_negative=true` grep must print at least one exported log line. If the
warning/error grep prints a real match, stop and report it.

---

### Task 3: Run the full 44-run negative ablation matrix

**Files:**
- Create in clean snapshot: `artifact/RawDataNegative/smart_freshneg_*`
- Create in clean snapshot: `artifact/RawDataNegative/smart_fixedneg_*`

- [ ] **Step 1: Remove smoke outputs before the official matrix**

Run:

```bash
cd "$CLEAN_DIR/artifact"
rm -rf RawDataNegative
mkdir -p RawDataNegative
```

Expected: no output. This prevents the smoke `c17` outputs from blocking the
matrix runner, because `run_negative.sh` refuses to overwrite existing result
directories.

- [ ] **Step 2: Start the matrix with conservative parallelism**

Run:

```bash
cd "$CLEAN_DIR/artifact"
date '+matrix-start=%Y-%m-%d %H:%M:%S %Z'
ENGINE=podman IMAGE=localhost/mapminer ./run_negative_subset.sh -j 1
MATRIX_STATUS="$?"
date '+matrix-end=%Y-%m-%d %H:%M:%S %Z'
printf 'matrix-status=%s\n' "$MATRIX_STATUS"
```

Expected for a complete successful matrix:

```text
matrix-status=0
```

If using docker, replace the matrix command with:

```bash
ENGINE=docker IMAGE=mapminer ./run_negative_subset.sh -j 1
```

If `-j 1` is too slow and the machine has enough CPU and memory, use `-j 2`.
Record the chosen parallelism in the report.

- [ ] **Step 3: If the matrix exits nonzero, inspect recorded failures before rerunning**

Run this only if `matrix-status` was not `0`:

```bash
cd "$CLEAN_DIR/artifact"
find RawDataNegative -name negative_metadata.txt -print -exec grep -H '^status=' {} \; | sort
grep -rn "ERROR: failed to find unreachable fixed negative state\|WARNING.*reachable\|ZeroDivisionError\|Traceback" RawDataNegative || true
```

Expected: every failed benchmark has a `negative_metadata.txt` file. Do not
delete and rerun failed benchmarks until the root cause is recorded in the final
report.

---

### Task 4: Analyze matrix outputs

**Files:**
- Create in clean snapshot:
  - `artifact/Table/negative_ablation.csv`
  - `artifact/Table/negative_ablation.md`
  - `artifact/Table/negative_ablation.txt`

- [ ] **Step 1: Run the analyzer**

Run:

```bash
cd "$CLEAN_DIR/artifact"
python3 AnalyzeNegativeAblation.py
```

Expected: three `Wrote` lines for `negative_ablation.csv`,
`negative_ablation.md`, and `negative_ablation.txt` under the clean snapshot's
`artifact/Table/` directory.

- [ ] **Step 2: Print the summary block**

Run:

```bash
cd "$CLEAN_DIR/artifact"
sed -n '1,30p' Table/negative_ablation.md
```

Expected: the summary includes:

```text
Valid benchmark comparisons: 22 / 22
Fixed lower/equal/higher MD-rate:
Mean fresh MD-rate:
Mean fixed MD-rate:
Mean delta MD-rate (fixed - fresh):
```

- [ ] **Step 3: Validate every row status**

Run:

```bash
cd "$CLEAN_DIR/artifact"
python3 - <<'PY'
import csv
from pathlib import Path
path = Path("Table/negative_ablation.csv")
bad = []
with path.open(newline="", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        if row["fresh_status"] != "ok" or row["fixed_status"] != "ok":
            bad.append((row["benchmark"], row["fresh_status"], row["fixed_status"]))
print(f"bad_status_rows={len(bad)}")
for item in bad:
    print(item)
raise SystemExit(1 if bad else 0)
PY
```

Expected:

```text
bad_status_rows=0
```

- [ ] **Step 4: Validate fixed logs contain no reachability warning or failure**

Run:

```bash
cd "$CLEAN_DIR/artifact"
grep -rn "WARNING.*reachable\|ERROR: failed to find unreachable" RawDataNegative/smart_fixedneg_* || echo fixed-logs-clean
```

Expected:

```text
fixed-logs-clean
```

---

### Task 5: Write the experiment completion report

**Files:**
- Create: `docs/superpowers/reports/2026-07-06-fmsd-negative-ablation-experiment-report.md`

- [ ] **Step 1: Create the report with concrete observed values**

Create `docs/superpowers/reports/2026-07-06-fmsd-negative-ablation-experiment-report.md` in the main repository, not inside the clean snapshot. Use this exact section structure and fill it with the actual command outputs from Tasks 1-4:

```markdown
# FMSD Negative Ablation Experiment Report (2026-07-06)

## Experiment Snapshot

- Experiment SHA: write the exact 40-character SHA printed in Task 1.
- Clean snapshot directory: write the `/tmp/smartVerilog-negative-ablation-` path with the actual short SHA suffix printed in Task 1.
- Container engine: write `podman` or `docker`.
- Container image: write `localhost/mapminer` or `mapminer`.
- Data policy: official data came from the clean snapshot; pre-`0c846d1` data was not used.

## Smoke Gate

Record the exact fresh and fixed `c17` smoke commands, exit statuses, metadata
contents, and result-file checks. State explicitly that fresh smoke was required
because the shared reachability checker fix affects both modes.

## Matrix Run

Record the exact `run_negative_subset.sh` command, parallelism, start timestamp,
end timestamp, and exit status. State whether all 44 runs finished successfully.

## Analysis Outputs

Record the `python3 AnalyzeNegativeAblation.py` output and the generated paths:

- `artifact/Table/negative_ablation.csv`
- `artifact/Table/negative_ablation.md`
- `artifact/Table/negative_ablation.txt`

Paste the complete Summary section from `artifact/Table/negative_ablation.md`.

## Validation

Record the row-status validator output and the fixed-log warning/error grep
output. State whether `Valid benchmark comparisons: 22 / 22` was achieved.

## FMSD Response Interpretation

Write a concise interpretation using the observed values:

- fixed lower/equal/higher MD-rate counts
- mean fresh MD-rate
- mean fixed MD-rate
- mean delta MD-rate
- whether fresh negative examples materially improve mutation detection in this subset

## Caveats

List only observed caveats. Include any failed benchmark, rerun, nonzero status,
or unexpectedly long fixed-negative sampling behavior. If none occurred, write
that no execution caveats were observed beyond normal runtime cost.
```

The final report must not contain placeholder markers or bracketed fill-in
markers.

- [ ] **Step 2: Check the report for placeholders**

Run:

```bash
cd /home/magna/Projects/research/smartVerilog
python3 - <<'PY'
from pathlib import Path
path = Path("docs/superpowers/reports/2026-07-06-fmsd-negative-ablation-experiment-report.md")
text = path.read_text(encoding="utf-8")
patterns = ["T" + "BD", "TO" + "DO", chr(60), "[fill", "[write", "[paste"]
bad = [p for p in patterns if p in text]
print(f"placeholder_pattern_count={len(bad)}")
for p in bad:
    print(p)
raise SystemExit(1 if bad else 0)
PY
```

Expected:

```text
placeholder_pattern_count=0
```

- [ ] **Step 3: Commit only the report**

Run:

```bash
cd /home/magna/Projects/research/smartVerilog
git add docs/superpowers/reports/2026-07-06-fmsd-negative-ablation-experiment-report.md
git commit -m "docs: report FMSD negative ablation experiment"
git show --stat --oneline HEAD
```

Expected: the commit contains only
`docs/superpowers/reports/2026-07-06-fmsd-negative-ablation-experiment-report.md`.

---

## Acceptance Checklist

- Clean snapshot was created from one exact SHA.
- Both `fresh c17` and `fixed c17` smoke runs passed from the clean snapshot.
- The official matrix used `artifact/run_negative_subset.sh`, not
  `artifact/run_subset.sh`.
- The official matrix used only post-`0c846d1` code.
- `artifact/Table/negative_ablation.md` reports `Valid benchmark comparisons:
  22 / 22`.
- All CSV row statuses are `ok/ok`.
- Fixed logs contain no reachability warning and no unreachable-state failure.
- Completion report exists under `docs/superpowers/reports/`.
- Generated raw data was not committed unless the user explicitly requested it.
