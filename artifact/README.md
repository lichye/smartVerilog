# MAPminer Artifact

This is the artifact for the paper *Massively Parallel Mining of Specifications for Hardware Designs*.

**MAPminer** is a parallel framework for synthesis-based hardware specification mining. It automatically synthesizes SystemVerilog Assertions (SVA) — including LTL temporal properties — from simulation traces of hardware designs. MAPminer exploits a novel algorithm based on the Maximum Universal Subset to partition the synthesis problem into efficient sub-problems, which are automatically scheduled across multiple threads for parallel synthesis. MAPminer is built on top of the **SMART** (Specification Mining with Automated Reasoning Tools) framework.

All experiments run inside a Docker container. Reviewers interact only with the host-side scripts described below.

The public source repository is:

```text
https://github.com/lichye/smartVerilog
```

## Requirements

- Linux (x86_64)
- Docker (recommended) or Podman
- Python 3

## Quick Start

```bash
# 1. Load the container image
docker load -i image.tar.gz

# 2. Run a smoke test (6 experiments, ~minutes)
./run_smoke.sh

# 3. Generate result tables
make table
```

If you are using the no-image package, build the image from source first; see
[Building the Docker Image From Source](#building-the-docker-image-from-source).

## Running Experiments

### Single experiment

```bash
./run.sh <config> <benchmark>
```

For example:

```bash
./run.sh smart c17
./run.sh block_msa s27
```

Results are written to `RawData/<config>_<benchmark>/`. The script will skip a run if that directory already exists.

### Batch scripts

| Script | Configs | Benchmarks | Total runs | Est. time (`-j 1`) | Purpose |
|--------|---------|------------|------------|---------------------|---------|
| `run_smoke.sh` | 3 | 2 | 6 | ~2 minutes | Quick sanity check |
| `run_suggested.sh` | 2 | 22 | 44 | ~7 hours | Recommended for reviewers |
| `run_subset.sh` | 4 | 22 | 88 | longer than `run_suggested.sh` | AE subset covering the main comparison data, including Figure 6 |
| `run_caseStudy.sh` | case study | NRU/PLRU | optional | case-study dependent | Section 6 / Table 2 case-study entry point |
| `run_all.sh` | 11 | 40 | 440 | ~300 hours | Full evaluation |

> **Tip:** The full evaluation (`run_all.sh`) takes a very long time. We recommend `run_suggested.sh` for a shorter independent run of the baseline (`smart`) and MAPminer (`block_msa`) configurations on all ISCAS-85 and small ISCAS-89 benchmarks. For artifact evaluation of the main comparison figures, use `run_subset.sh`; it adds `block_msa_rand` and `block_msa_mini`, so reviewers can independently regenerate the mSA/random comparison and the mSA vs. mSA+Minimizer assertion-count ratio used by Figure 6. Precomputed results are included so reviewers can also inspect the tables directly via `make table` without running any experiments.

All batch scripts accept `-j N` (or `--parallel N`) to run N experiments concurrently:

```bash
./run_smoke.sh -j 2
./run_suggested.sh -j 2
./run_subset.sh -j 2
./run_all.sh -j 2
```

> **Resource warning:** Each experiment may use up to **16 CPU cores**, **32 GB memory**, and **30 GB disk**. The total resource requirement scales linearly with `-j`: `-j 1` (default) needs 16 cores, `-j 2` needs 32 cores, and so on. Choose `-j N` carefully based on your machine's capacity.

## Configurations

| Config | Parallel | Blockified | Minimizer | Notes |
|--------|----------|------------|-----------|-------|
| `smart` | no | no | no | Baseline (single-threaded) |
| `parallel` | 16 threads | no | no | Parallelism without blockification |
| `block_msa` | 16 threads | yes | no | Blockified + MSA |
| `block_msa_rand` | 16 threads | yes (random) | no | Random blockification variant |
| `block_msa_mini` | 16 threads | yes | yes | Full pipeline |
| `Cores-{2,4,8,16,32,64}` | N threads | yes | yes | Scalability study |

Configuration files live in `Config/<name>.json` inside the container.

## Benchmarks

40 circuits from standard suites:

- **ISCAS-85** (combinational): c17, c432, c499, c880, c1355, c2670, c3540, c6288, c7552
- **ISCAS-89** (sequential): s27, s298, s344, s349, s382, s386, s400, s420, s444, s510, s641, s713, s820, s832, s838, s953, s1238, s1488, s5378
- **ISCAS-89** (large): s9234, s13207, s15850, s35932, s38417, s38584
- **RISC-V IBex**: ibex\_controller, ibex\_decoder, ibex\_id\_stage, ibex\_multdiv\_slow
- **Other**: arb2, max3

## Using MAPminer on a New Hardware Design

MAPminer can be run on a design that is not one of the paper benchmarks by
adding a benchmark directory to the source tree and then invoking `run.py` or
the artifact wrapper script with that benchmark name.

### Expected input format

Create one directory under `Benchmark/`, for example:

```text
Benchmark/user/my_design/
  my_design.sv      # SystemVerilog design under test
  sim.py            # cocotb simulation that drives the design
  Makefile          # optional cleanup/build helper
  *.sv              # optional dependency modules/packages
```

The benchmark directory must contain:

- the target RTL, normally one or more `.sv` files;
- a `sim.py` cocotb test that instantiates the top module and drives
  representative input traces;
- any local dependency files needed by the design, such as packages or helper
  modules.

In `sim.py`, set `hdl_toplevel` to the top module name and include all local
RTL sources. The included `Benchmark/user/tiny_and/` directory is a minimal
smoke-test example with one SystemVerilog file and one cocotb simulation. The
existing `Benchmark/fmcad2025/max3/` and `Benchmark/fmcad2025/ibex_decoder/`
directories are larger examples of the expected layout.

### Pipeline steps

For a benchmark named `my_design`, MAPminer runs the following pipeline:

1. `run.py` finds `Benchmark/**/my_design/`.
2. The benchmark files are copied into `smart/user/`.
3. `sim.py` is run through cocotb/Verilator to collect traces.
4. SMART/MAPminer synthesizes candidate SVA from those traces according to the
   selected JSON configuration.
5. The checker formally verifies generated assertions on the original design.
6. If mutation data is available, the evaluator computes mutation-detection
   metrics.
7. Results are written to `Results/<config>_my_design/` inside the container
   and copied by the artifact wrapper to `RawData/<config>_my_design/`.

### Running a new design

From a source checkout:

```bash
python run.py my_design Config/block_msa.json
```

For a quick smoke test of the input format:

```bash
python run.py tiny_and Config/smart.json
```

From this artifact package, after loading or building the container image:

```bash
./run.sh block_msa my_design
```

To use the artifact wrapper for a new design, the image must contain the new
`Benchmark/user/my_design/` directory. The usual workflow is to add the design
to the public source checkout, rebuild the image with the Dockerfile below,
and then run the wrapper script.

Mutation benchmarks are optional for bring-up. If no matching directory exists
under `MutationBenchmark/`, MAPminer still generates and verifies assertions,
but mutation-detection metrics will be unavailable for that design.

The output directory contains the main files used for inspection:

```text
RawData/block_msa_my_design/
  assertions.txt    # final verified assertions
  invariants.txt    # mined invariants / intermediate assertions
  log.txt           # pipeline log
  result_*.txt      # summarized metrics for this benchmark
  smartCore.txt     # SMART/MAPminer core timing/log data
  *.sv, sim.py      # copied benchmark inputs
```

### Large benchmarks

The six large ISCAS-89 circuits require additional mutation data. By default, `run.sh` fetches this automatically from stable branches in the MutationBenchmark repository (e.g., `s38417` from branch `large-s38417`). To disable:

```bash
HUGE_STABLE=false ./run.sh block_msa s38417
```

## Data and Tables

```
artifact/
  PrecomputedRawData/   Precomputed results (included, read-only reference)
  RawData/              New experiment results (generated by run scripts)
  Table/                Analysis tables (generated by make table)
  Figures/              Figure reproduction CSV/SVG files (generated by make figures)
  CaseStudy/            Section 6 / Table 2 NRU/PLRU case-study files
```

Generate tables:

```bash
make table
```

If `RawData/` is empty (i.e., no experiments have been run), `make table` will use the precomputed results from `PrecomputedRawData/` instead, so reviewers can inspect the tables without running any experiments.

Each file in `Table/` (e.g., `Table/smart.txt`, `Table/block_msa.txt`) summarizes one configuration's results across all benchmarks. All figures and tables in the paper are derived directly from these tables.

Generate reproduction artifacts for the main evaluation figures:

```bash
make figures
```

This writes CSV and SVG files under `Figures/`:

| File | Paper figure | Source tables |
|------|--------------|---------------|
| `Figures/figure4_mdrate.csv` / `.svg` | Figure 4, MD-rate comparison | `block_msa`, `smart`, `harm` |
| `Figures/figure5_msa.csv` / `.svg` | Figure 5, variable-selection ablation | `block_msa`, `block_msa_rand`, `smart` |
| `Figures/figure6_minimizer_ratio.csv` / `.svg` | Figure 6, minimizer assertion-count ratio | `block_msa_mini`, `block_msa` |

The camera-ready paper uses polished PDF versions of these plots. The artifact
script regenerates the same underlying comparisons from `Table/*.txt` using only
the Python standard library, so reviewers can inspect both the plotted SVGs and
the exact CSV values. If `RawData/` contains only the `run_subset.sh` outputs,
`make figures` regenerates the missing HARM comparison table from the included
`PrecomputedRawData/` directory, since the subset script focuses on rerunning
MAPminer/SMART configurations rather than the external HARM baseline.

Clean generated data:

```bash
make clean       # removes RawData/*, Table/*, Figures/*, __pycache__, and CaseStudy/Generated/*
make case-study-clean  # removes only the Section 6 case-study outputs
```

## Section 6 Case Study

The Section 6 / Table 2 NRU and PLRU case study is under `CaseStudy/`. To
regenerate the invariants, prove the base security property, and rewrite the
case-study table files, run:

```bash
./run_caseStudy.sh
```

This writes the generated invariants, proof harnesses, and EBMC logs to:

```text
CaseStudy/Generated/nru/
CaseStudy/Generated/plru/
Table/case_study_table2.csv
Table/case_study_table2.md
```

The final proof logs are:

```text
CaseStudy/Generated/nru/ebmc_report.txt
CaseStudy/Generated/plru/ebmc_report.txt
```

Equivalent Make targets are available if needed:

```bash
make case-study        # full case-study run
make case-study-clean  # remove only case-study generated outputs
```

### Metrics

Each experiment produces a result directory containing assertions, invariants, and logs. `AnalysisRawData.py` extracts the following metrics into per-configuration tables:

| Metric | Description |
|--------|-------------|
| `runtime_s` | Total wall-clock time |
| `smart_s` | Core synthesis time |
| `mus_s` | Minimal Unsatisfiable Subset computation time |
| `minimizer_s` | Assertion minimization time |
| `assertions` | Final assertion count |
| `found` / `verified` | Assertions found vs. formally verified |
| `vc_rate` | Verified correctness rate (verified / found) |
| `fm_calls` / `fm_s` | Formal model checker calls and time |
| `cvc5_calls` / `cvc5_s` | CVC5 SMT solver calls and time |
| `mut_found` / `mut_total` | Mutations detected vs. total |
| `md_rate` | Mutation detection rate |

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `ENGINE` | `docker` | Container runtime (`docker` or `podman`) |
| `IMAGE` | `mapminer` | Container image tag. Podman may load it as `localhost/mapminer:latest`; the scripts handle this automatically. |
| `IMAGE_ARCHIVE` | `artifact/image.tar.gz` | Path to image tarball |
| `HUGE_STABLE` | `true` | Auto-fetch large mutation benchmarks |
| `MB_CACHE_DIR` | `artifact/MutationBenchmark/` | Cache directory for fetched benchmarks |

## Building the Docker Image From Source

The artifact includes `image.tar.gz` for reproducibility, but the image can
also be rebuilt from source. The Dockerfile used for this source build is
included as `Dockerfile` in this artifact directory.

Build the image:

```bash
docker build -f Dockerfile -t mapminer .
```

or with Podman:

```bash
podman build -f Dockerfile -t mapminer .
```

By default, the Dockerfile clones the public source repository:

```text
https://github.com/lichye/smartVerilog
```

To build a specific source revision, pass `SMARTVERILOG_REF`:

```bash
docker build \
  -f Dockerfile \
  --build-arg SMARTVERILOG_REF=<commit-or-tag> \
  -t mapminer .
```

After building, run the normal artifact commands:

```bash
./run_smoke.sh
make table
```

This source-build path downloads Ubuntu packages, Python packages,
oss-cad-suite, EBMC, and CVC5 during `docker build`, so it requires network
access and may take substantially longer than loading `image.tar.gz`.

## Internal FMSD Negative-Example Ablation

For the FMSD journal revision, `run_negative_subset.sh` runs a SMART-only
fresh-vs-fixed negative-example ablation on the same 22-benchmark subset used by
`run_subset.sh`.

```bash
./run_negative_subset.sh -j 1
python3 AnalyzeNegativeAblation.py
```

The fixed mode uses `fmsd_negative_ablation/smart_fixed_negative.cpp` as an
overlay replacement for `smart/src/smart.cpp` inside the container. The fixed
arm guarantees its global negative state is unreachable: it samples full-design
states until the model checker confirms unreachability (up to 100 attempts) and
otherwise fails the run with `ERROR: failed to find unreachable fixed negative
state` in `log.txt`. Results are written to `RawDataNegative/` and summarized
in `Table/negative_ablation.*`.
This script is for the FMSD response experiment and is separate from the
MAPminer artifact tables.
