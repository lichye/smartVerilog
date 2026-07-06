# FMSD Negative Example Ablation Results

This directory archives the official clean-snapshot results for the FMSD
fresh-vs-fixed negative-example ablation.

## Provenance

- Experiment SHA: `4c3a65b78e76afbdb9784106c5f1aab2751d88f0`
- Clean snapshot: `/tmp/smartVerilog-negative-ablation-4c3a65b`
- Container engine: `podman`
- Container image: `localhost/mapminer`
- Container image ID: `21f2001ba0eb2b497acf2c4730fa0405464ab927a35877a72bb1119492c0da2f`
- Container image digest: `localhost/mapminer@sha256:1f701da98fef64c9e6f0f1f554cea934168469933730a57b2df5a426da9cb763`

Official data came from the clean snapshot above. Data generated before commit
`0c846d1` was not used.

## Contents

- `RawDataNegative/`: raw outputs for 44 runs (`fresh` and `fixed` across 22
  benchmarks).
- `Table/negative_ablation.csv`: machine-readable summary table.
- `Table/negative_ablation.md`: markdown summary table.
- `Table/negative_ablation.txt`: text summary table.
- `Reports/2026-07-06-fmsd-negative-ablation-experiment-report.md`: execution
  report.
- `Reports/2026-07-06-fmsd-negative-ablation-delta-md.svg`: quick result plot.

## Summary

- Valid benchmark comparisons: 22 / 22
- Fixed lower/equal/higher MD-rate: 15 / 1 / 6
- Mean fresh MD-rate: 66.72
- Mean fixed MD-rate: 55.19
- Mean delta MD-rate (fixed - fresh): -11.54
