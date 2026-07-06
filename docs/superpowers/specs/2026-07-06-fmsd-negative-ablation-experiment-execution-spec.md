# FMSD Negative Ablation Experiment Execution Spec

## Purpose

Produce the FMSD journal-response experiment data for the SMART negative-example
ablation after the fixed-negative unreachable guarantee and reachability command
fixes have landed.

The experiment compares:

- `fresh`: current SMART behavior, using freshly sampled negative examples.
- `fixed`: the FMSD overlay, using one full-design negative state that is
  guaranteed unreachable and projected by signal name into every SyGuS call.

The result must answer whether reusing one fixed negative example changes
mutation detection relative to fresh negative examples.

## Required Baseline

All official experiment runs must come from a clean committed snapshot that
includes these commits or their descendants:

- `0c846d1` fixes the no-argument `VerilogChecker::runEBMC()` EBMC command
  spacing and patches the prebuilt artifact container through
  `artifact/run_negative.sh`.
- `a2b2ed7` records the clean fixed-negative smoke pass after the reachability
  command fix.

Data generated before `0c846d1` must not be mixed with official post-fix data.
The earlier dirty-checkout smoke data is useful only as debugging history.

## Experiment Scope

Run the SMART-only negative-example ablation subset:

- Script: `artifact/run_negative_subset.sh`
- Modes: `fresh`, `fixed`
- Benchmarks:
  - `c17`, `c432`, `c499`, `c880`, `c1355`
  - `s27`, `s298`, `s344`, `s349`, `s382`, `s386`, `s400`
  - `s420`, `s444`, `s510`, `s641`, `s713`, `s820`, `s832`, `s838`,
    `s953`, `s1488`
- Total runs: 44
- Output root: `artifact/RawDataNegative/`
- Summary outputs:
  - `artifact/Table/negative_ablation.csv`
  - `artifact/Table/negative_ablation.md`
  - `artifact/Table/negative_ablation.txt`

`artifact/run_subset.sh` is out of scope for this experiment. It is the main
MAPminer comparison subset and includes `block_msa`, which is not part of this
FMSD negative-example ablation.

## Required Execution Model

Official smoke and subset runs must be executed from a clean snapshot created
with `git archive "$EXPERIMENT_SHA"`, not from the dirty working tree. This is
required because the current repository may contain unrelated generated outputs
and local changes under `fmsdArtifact/`, `Benchmark/user/`, and `scripts/`.

The executor must record the exact experiment SHA with:

```bash
git rev-parse HEAD
```

The same SHA must be used for:

1. Clean fresh smoke.
2. Clean fixed smoke.
3. The 44-run negative ablation subset.
4. The analysis tables.
5. The final completion report.

## Smoke Gate

Before the 44-run matrix, the executor must run both smoke modes on `c17` from
the clean snapshot:

```bash
ENGINE=podman IMAGE=localhost/mapminer ./run_negative.sh fresh c17
ENGINE=podman IMAGE=localhost/mapminer ./run_negative.sh fixed c17
```

Both smoke runs must complete with `status=0` in their
`negative_metadata.txt` files and must produce:

- `artifact/RawDataNegative/smart_freshneg_c17/result_c17.txt`
- `artifact/RawDataNegative/smart_fixedneg_c17/result_c17.txt`

The fixed smoke must also satisfy:

- exported logs contain `Fixed_negative=true; using global full-state negative
  projected by signal name`
- exported logs do not contain `WARNING.*reachable`
- exported logs do not contain `ERROR: failed to find unreachable fixed negative
  state`

Fresh smoke is required because the scope expanded beyond the overlay:
`artifact/run_negative.sh` now patches the shared reachability checker inside
the prebuilt container before both modes run.

## Full Matrix Acceptance Criteria

The 44-run matrix is acceptable only if:

1. `artifact/run_negative_subset.sh -j 1` completes, or if the executor chooses
   another positive parallelism value and it exits nonzero,
   every nonzero run is represented by a `negative_metadata.txt` file and is
   explained in the final report.
2. `python3 artifact/AnalyzeNegativeAblation.py` writes all three summary files.
3. `artifact/Table/negative_ablation.md` reports `Valid benchmark comparisons:
   22 / 22`.
4. Every expected pair has `fresh_status=fixed_status=ok` in
   `artifact/Table/negative_ablation.csv`.
5. No fixed run log contains `WARNING.*reachable`.
6. No fixed run log contains `ERROR: failed to find unreachable fixed negative
   state`.

If any run fails because the fixed mode cannot find an unreachable state within
100 attempts, that is a legitimate implementation outcome but not a complete
paper-ready matrix. The executor must stop, preserve the output, and report the
benchmark and log excerpt instead of silently rerunning until success.

## Reporting Requirements

After execution, the executor must write:

```text
docs/superpowers/reports/2026-07-06-fmsd-negative-ablation-experiment-report.md
```

The report must include:

- exact experiment SHA
- clean snapshot directory
- container engine and image name
- fresh and fixed smoke commands and outcomes
- full matrix command, exit status, start/end timestamps, and parallelism
- analysis command and generated table paths
- the complete summary block from `artifact/Table/negative_ablation.md`
- per-benchmark rows or a link/path to the generated markdown table
- explicit statement that pre-`0c846d1` data was not used
- explicit statement whether every comparison is valid
- interpretation for the FMSD response:
  - fixed lower/equal/higher MD-rate counts
  - mean fresh MD-rate
  - mean fixed MD-rate
  - mean delta MD-rate
  - concise conclusion about whether fresh negative examples materially help

The report must not leave placeholder markers or bracketed fill-ins.

## Non-Goals

- Do not modify `smart/src/smart.cpp`.
- Do not modify MAPminer/blockified experiment configs.
- Do not use `artifact/run_subset.sh` to answer the negative-example question.
- Do not commit generated `RawDataNegative/` directories unless the user
  explicitly requests archiving generated data in git.
- Do not mix dirty working-tree smoke output with clean snapshot official data.
