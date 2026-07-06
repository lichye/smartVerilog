# FMSD Negative Ablation Experiment Report (2026-07-06)

## Experiment Snapshot

- Experiment SHA: `4c3a65b78e76afbdb9784106c5f1aab2751d88f0`
- Clean snapshot directory: `/tmp/smartVerilog-negative-ablation-4c3a65b`
- Container engine: `podman`
- Container image: `localhost/mapminer`
- Container image ID: `21f2001ba0eb2b497acf2c4730fa0405464ab927a35877a72bb1119492c0da2f`
- Container image digest: `localhost/mapminer@sha256:1f701da98fef64c9e6f0f1f554cea934168469933730a57b2df5a426da9cb763`
- Container image created: `2026-04-28 08:06:15.72541486 +0000 UTC`
- Data policy: official data came from the clean snapshot; pre-`0c846d1` data was not used.

The clean snapshot was created with `git archive` from the exact experiment SHA above. It contained the committed reachability dependency fix in `smart/src/helper/VerilogChecker.cpp` and the matching artifact-container patch in `artifact/run_negative.sh`.

## Smoke Gate

Fresh smoke command:

```text
cd /tmp/smartVerilog-negative-ablation-4c3a65b/artifact
ENGINE=podman IMAGE=localhost/mapminer ./run_negative.sh fresh c17
fresh-smoke-exit=0
```

Fresh smoke metadata and result check:

```text
mode=fresh
benchmark=c17
config=smart
status=0
fresh-result-ok
```

Fixed smoke command:

```text
cd /tmp/smartVerilog-negative-ablation-4c3a65b/artifact
ENGINE=podman IMAGE=localhost/mapminer ./run_negative.sh fixed c17
fixed-smoke-exit=0
```

Fixed smoke metadata and result check:

```text
mode=fixed
benchmark=c17
config=smart_fixedneg
status=0
fixed-result-ok
```

Fixed smoke log check:

```text
RawDataNegative/smart_fixedneg_c17/log.txt:1:Fixed_negative=true; using global full-state negative projected by signal name
RawDataNegative/smart_fixedneg_c17/log.txt:8:Fixed_negative=true; using global full-state negative projected by signal name
RawDataNegative/smart_fixedneg_c17/log.txt:15:Fixed_negative=true; using global full-state negative projected by signal name
fixed-no-warning-no-error
```

Fresh smoke was required because the shared reachability checker dependency fix affects both modes at the committed source level and the clean snapshot needed to prove that neither arm depended on dirty checkout state.

## Matrix Run

Before the official matrix, the smoke output directory was removed in the clean snapshot:

```text
cd /tmp/smartVerilog-negative-ablation-4c3a65b/artifact
rm -rf RawDataNegative
mkdir -p RawDataNegative
```

Matrix command:

```text
cd /tmp/smartVerilog-negative-ablation-4c3a65b/artifact
date '+matrix-start=%Y-%m-%d %H:%M:%S %Z'
ENGINE=podman IMAGE=localhost/mapminer ./run_negative_subset.sh -j 1
MATRIX_STATUS="$?"
date '+matrix-end=%Y-%m-%d %H:%M:%S %Z'
printf 'matrix-status=%s\n' "$MATRIX_STATUS"
```

Matrix result:

```text
matrix-start=2026-07-06 14:42:29 BST
matrix-end=2026-07-06 16:21:43 BST
matrix-status=0
```

Parallelism was `-j 1`. All 44 runs finished successfully: 22 `smart_freshneg_*` result directories and 22 `smart_fixedneg_*` result directories were produced under `/tmp/smartVerilog-negative-ablation-4c3a65b/artifact/RawDataNegative`. All 44 `negative_metadata.txt` files reported `status=0`.

## Analysis Outputs

Analyzer command:

```text
cd /tmp/smartVerilog-negative-ablation-4c3a65b/artifact
python3 AnalyzeNegativeAblation.py
```

Analyzer output:

```text
Wrote /tmp/smartVerilog-negative-ablation-4c3a65b/artifact/Table/negative_ablation.csv
Wrote /tmp/smartVerilog-negative-ablation-4c3a65b/artifact/Table/negative_ablation.md
Wrote /tmp/smartVerilog-negative-ablation-4c3a65b/artifact/Table/negative_ablation.txt
```

Generated paths:

- `artifact/Table/negative_ablation.csv`
- `artifact/Table/negative_ablation.md`
- `artifact/Table/negative_ablation.txt`

Complete Summary section from `artifact/Table/negative_ablation.md`:

```text
## Summary

- Valid benchmark comparisons: 22 / 22
- Fixed lower/equal/higher MD-rate: 15 / 1 / 6
- Mean fresh MD-rate: 66.72
- Mean fixed MD-rate: 55.19
- Mean delta MD-rate (fixed - fresh): -11.54
- Mean fresh assertions: 219.50
- Mean fixed assertions: 163.05
- Mean fresh runtime (s): 82.02
- Mean fixed runtime (s): 92.93
```

## Validation

Row-status validator:

```text
bad_status_rows=0
```

Fixed-log warning and error grep:

```text
fixed-logs-clean
```

The matrix achieved `Valid benchmark comparisons: 22 / 22`. A broader failure scan over `RawDataNegative` found no matches for unreachable fixed-negative errors, reachable warnings, `ZeroDivisionError`, or `Traceback`. All 22 fixed-mode result directories contained a `Fixed_negative=true` log marker.

The Markdown table status value `ok/ok` denotes fresh parse status followed by fixed parse status.

## FMSD Response Interpretation

The fixed-negative overlay remains a fixed-negative guarantee: fixed mode samples a global full-state negative and requires the reachability checker to prove the candidate unreachable before using it. The scope expanded because the clean committed-snapshot smoke initially failed due to a dependency bug in the no-argument `VerilogChecker::runEBMC()` command: it built `ebmc formalFilePath-D FORMAL` instead of `ebmc formalFilePath -D FORMAL`. That command-spacing dependency fix was formally committed in `0c846d1` for both `smart/src/helper/VerilogChecker.cpp` and the artifact-container path in `artifact/run_negative.sh`; after the dependency fix, the clean committed-snapshot rerun passed.

On the 22-benchmark subset, fixed mode had lower, equal, and higher MD-rate counts of 15, 1, and 6 respectively. Mean fresh MD-rate was 66.72, mean fixed MD-rate was 55.19, and mean delta MD-rate was -11.54. The per-benchmark effect is mixed rather than universal, but in this subset fresh negative examples materially improved mutation detection on average relative to the fixed unreachable negative baseline. Fixed mode remained useful for isolating the effect of reusing one guaranteed-unreachable negative state.

## Caveats

- No benchmark failed, no rerun was needed, and no matrix status was nonzero.
- The local image tag `localhost/mapminer` is mutable, so the image ID and digest above should be treated as part of the reproducibility record.
- The main checkout was dirty and contained stale smoke data at `/home/magna/Projects/research/smartVerilog/artifact/RawDataNegative/smart_fixedneg_c17` timestamped before the matrix. Official smoke, matrix, analysis, and report data used only `/tmp/smartVerilog-negative-ablation-4c3a65b/artifact`.
- `negative_metadata.txt` records only mode, benchmark, config, and status; command, timestamp, engine, image ID, and image digest are therefore recorded in this report rather than in per-run metadata.
- Fixed-negative sampling increased runtime cost on average: mean fixed runtime was 92.93 seconds versus 82.02 seconds for fresh mode, and fixed runtime was higher on 17 of 22 benchmarks. No unexpected long-running failure behavior was observed.
