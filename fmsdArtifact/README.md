# FMSD SMART Subset Policy Calibration

This is an internal workspace for the FMSD revision experiments. It calibrates
the non-LTL SMART variable subset size policy `|V_i| = f(|V_Pi|)`.

The workspace does not package a public artifact. It is intended for internal
review and reproducible execution.

## Scope

- Use FMSD/SMART only.
- Use non-LTL mode only.
- Do not use blockified mode, MSA, minimizer, or MAPminer workflow features.
- The Mapminer log formula is included only as a candidate subset-size policy.

## Entry Point

Run:

```bash
./run.sh config.json
```

The scheduler config defines benchmarks, policies, repeats, Docker engine, image,
and the base SMART config.

## Output

Results are copied to:

```text
RawData/<policy>_<benchmark>_r<repeat>/
```

Summaries are written to:

```text
Table/results.csv
Table/results.md
Table/policy_summary.csv
Table/policy_summary.md
```

To regenerate the summary files and the paper-ready isolation-study table, run:

```bash
make table
```

This writes `Table/isolation_study.{csv,md,tex}` from the current `RawData/`
contents.

To also generate the isolation-study figure, run:

```bash
make figure
```

This writes `Table/isolation_study_figure.svg` for quick inspection and
`Table/isolation_study_figure.tex` for LaTeX/PGFPlots.

## Review Checklist

Before trusting the results, verify:

- The generated SMART config contains the intended `FMSD_subset_policy`.
- Container logs show the selected policy and computed subset size.
- Each benchmark result directory contains `result_<benchmark>.txt`.
- `Table/results.csv` includes MD-rate, runtime, assertion count, VC-rate, and status.

## Switching Between Stage 1 and Stage 2

Set `run_set` in `config.json`:

- `stage1`: uses `stage1_benchmarks` and the full exploratory policy set.
- `stage2`: uses `stage2_benchmarks`. Before running Stage 2, reduce `policies`
  to the 3-5 final policy candidates selected from Stage 1.

## Local Environment Adaptations

The scheduler targets the locally-available container image and injects host data
the image does not ship:

- `config.json` `image` is `magna2024/smart:latest` (the image present locally;
  the original plan named a `smartverilog-local` tag that does not exist here).
- `run.sh` copies the host base config (`Config/smart.json`) into the container at
  `/workspace/smartVerilog/Config/smart.json` before generating the per-policy
  config, because the image ships only `Config/default.json`.
- `run.sh` copies host `MutationBenchmark/<benchmark>` into the container when that
  directory exists; when it does not, the run continues and prints a warning.
- Each run's full container console is saved to `RawData/<name>/console.log`, so the
  selected policy and computed subset size are auditable per result directory
  (grep `FMSD subset policy is` / `FMSD subset size k is`).

## Mechanics-Only Smoke Status

A mechanics-only smoke run (`paper_old`, `fixed_5` x `c17`, `s27`) has been executed
and verified. It confirms ONLY the pipeline mechanics:

- per-policy config generation, policy selection in the overlay, and the
  `FMSD subset policy is ... / subset size k is ...` diagnostics (in each
  `RawData/<name>/console.log`);
- result directory creation with `result_<benchmark>.txt` and `fmsd_metadata.txt`;
- the collector producing `Table/results.{csv,md}` and `Table/policy_summary.{csv,md}`.

This smoke run does NOT constitute a completed subset-policy calibration. Do not
cite the smoke numbers.

## Stage 1 Status

Stage 1 has been run on 2026-06-06 using the `stage1` benchmark subset, 9 policies,
and 1 repeat per policy (90 runs total). All 90 runs completed with status 0 and
were parsed by `scripts/collect_results.py`. The Stage 1 outputs were archived to
`Stage1RawData/` and `Stage1Table/` before Stage 2 was run.

The Stage 1 summary is in `Stage1Table/policy_summary.csv`:

| policy | runs | parsed_runs | mean_md_rate | mean_runtime_s | mean_assertions | failed_runs |
| --- | --- | --- | --- | --- | --- | --- |
| code_current | 10 | 10 | 62.26 | 100.21 | 178.7 | 0 |
| fixed_10 | 10 | 10 | 62.97 | 121.23 | 193.8 | 0 |
| fixed_15 | 10 | 10 | 60.55 | 110.22 | 191.5 | 0 |
| fixed_3 | 10 | 10 | 47.03 | 67.2 | 121.5 | 0 |
| fixed_5 | 10 | 10 | 62.3 | 89.21 | 175.4 | 0 |
| fixed_8 | 10 | 10 | 59.89 | 117.23 | 203.3 | 0 |
| log_1p6 | 10 | 10 | 56.16 | 106.22 | 188.2 | 0 |
| log_2p0 | 10 | 10 | 59.78 | 111.23 | 204.5 | 0 |
| paper_old | 10 | 10 | 59.81 | 100.22 | 178.7 | 0 |

Recommended Stage 2 candidates from this sweep:

- `paper_old`: SMART policy baseline (`k=|V_P|-1/5/20`).
- `code_current`: SMART small-set variant (`k=|V_P|-3/5/20`) for checking
  sensitivity to the small-variable-set rule.
- `fixed_5`: best speed/MD-rate tradeoff in Stage 1.
- `fixed_10`: highest mean MD-rate in Stage 1.
- `log_2p0`: MAPminer-derived log-fit candidate.

Do not claim a final calibrated policy until Stage 2 has been run on the 22-benchmark
set and the policy table has been reviewed.

## Stage 2 Status

Stage 2 has been run on 2026-06-06 using the 22-benchmark non-LTL subset and the
5 Stage 1-selected policies (110 runs total). All 110 runs completed with status 0
and were parsed by `scripts/collect_results.py`.

The Stage 2 summary is in `Table/policy_summary.csv`:

| policy | runs | parsed_runs | mean_md_rate | mean_runtime_s | mean_assertions | failed_runs |
| --- | --- | --- | --- | --- | --- | --- |
| code_current | 22 | 22 | 64.59 | 76.55 | 196.5 | 0 |
| fixed_10 | 22 | 22 | 63.62 | 87.47 | 208.95 | 0 |
| fixed_5 | 22 | 22 | 64.96 | 70.63 | 209.95 | 0 |
| log_2p0 | 22 | 22 | 67.48 | 82.02 | 225.5 | 0 |
| paper_old | 22 | 22 | 66.21 | 76.14 | 196.5 | 0 |

Final calibration recommendation:

- Use `log_2p0` (the MAPminer-derived log-fit policy) when optimizing for mean
  MD-rate. It has the highest Stage 2 mean MD-rate (67.48), wins or ties the most
  benchmarks, and is on the MD/runtime Pareto frontier.
- Keep `fixed_5` in the ablation table as the fastest Pareto candidate (64.96 mean
  MD-rate, 70.63 s mean runtime).
- Keep `paper_old` in the ablation table as the SMART policy baseline and a strong
  Pareto point (66.21 mean MD-rate, 76.14 s mean runtime).
- `code_current` and `fixed_10` are useful controls, but they are dominated in the
  Stage 2 mean MD/runtime tradeoff and should not be selected as the final policy.

Policy provenance:

- The current manuscript text in Section "Identifying the Variable Sets: Verilog
  Analysis" describes the SMART policy: `k=|V_P|-1` for `|V_P|<=5`, `k=5` for
  `5<|V_P|<=400`, and `k=20` for larger sets.
- The `code_current` arm is retained only as a SMART-policy variant for checking
  sensitivity to the small-variable-set rule, not as the policy described in the
  manuscript.
- The final calibrated choice is the MAPminer-derived log-fit policy, represented
  by `log_2p0` in this workspace.

Observation worth noting for whoever runs the real stages: in this image the SMART
evaluater generates mutants on the fly (via `mutation.py`), so an MD-rate IS produced
even without a pre-supplied `MutationBenchmark/<benchmark>` directory (the smoke
benchmarks reported MD-rates around 88-100% on very small designs). Before trusting
Stage 1/Stage 2 MD-rates, confirm that this on-the-fly mutation set matches the
mutation methodology the paper intends; if a curated `MutationBenchmark` for the
small benchmarks (`c17` ... `s1488`) is required, provide it on the host (it is
injected automatically per the adaptation above) and re-run.
