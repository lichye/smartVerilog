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
