# FMSD Negative Example Ablation Design

## Goal

Measure the effect of SMART's fresh random negative example on mutation-detection
performance for the FMSD journal revision. The experiment answers Reviewer 2's
specific hypothesis: reusing the same negative example for all SyGuS calls may
reduce assertion diversity and lower MD-rate.

This is a SMART/FMSD experiment only. MAPminer configurations such as
`block_msa`, `block_msa_rand`, and `block_msa_mini` are out of scope.

## Scope

Use the 22-benchmark subset from `artifact/run_subset.sh`:

```text
c17 c432 c499 c880 c1355
s27 s298 s344 s349 s382 s386 s400
s420 s444 s510 s641 s713 s820 s832 s838 s953 s1488
```

Run two SMART modes on that benchmark set:

1. `smart_freshneg`: current SMART behavior. Each synthesis call samples a fresh
   random negative example after the variable set has been restricted to the
   current subset.
2. `smart_fixedneg`: experimental variant. The run reuses one global full-design
   negative state and projects it onto each current variable subset before adding
   the SyGuS false constraint.

If existing `smart` baseline results are not trusted for exact comparison, rerun
both modes in the same artifact image. The preferred matrix is therefore
`2 modes x 22 benchmarks = 44 runs`.

## Architecture

The fixed-negative implementation is delivered as an artifact overlay rather than
as a permanent change to the default artifact workflow. The overlay contains an
experimental replacement for `smart/src/smart.cpp`; the experiment runner copies
that file into the container before invoking `python run.py`.

This is safe because `smart/setup.py` compiles `smart.out` with `make compile`
on each `run.py` invocation. Replacing `smart/src/smart.cpp` before the run is
sufficient; no new Docker image is required.

## Files

Create:

- `artifact/fmsd_negative_ablation/smart_fixed_negative.cpp`
- `artifact/run_negative.sh`
- `artifact/run_negative_subset.sh`
- `artifact/AnalyzeNegativeAblation.py`

Create generated outputs:

- `artifact/RawDataNegative/`
- `artifact/Table/negative_ablation.txt`
- `artifact/Table/negative_ablation.csv`
- `artifact/Table/negative_ablation.md`

Modify only if needed:

- `artifact/README.md`, to document the internal FMSD negative-example ablation.

Do not modify:

- `artifact/run_subset.sh`
- `artifact/run.sh`
- default `Config/smart.json`
- MAPminer configs or tables.

## Fixed-Negative Semantics

The experiment must not be implemented by changing only the random seed. In the
current SMART flow, each `smart.out` process first restricts `signals` to the
current variable-subset file via `modifySignals(initVariables, 1)`, and only then
calls `createNegativeState()`. The same seed can still produce different negative
constraints because each process sees a different signal set.

The fixed variant must instead:

1. Preserve a full-design signal list before `modifySignals(initVariables, 1)`.
2. Generate one global full-design random state.
3. Check that this full state is unreachable using the same reachability checker
   used by `createNegativeState()`.
4. Serialize the full state to `runtime/fixed_negative.txt`.
5. In each `smart.out` process, read `runtime/fixed_negative.txt`.
6. Project the full state to the current subset by matching signal names.
7. Add the projected state as the SyGuS negative constraint.

The projected subset assignment is not required to be unreachable by itself. This
is intentional: it models the reviewer-suggested degenerate policy of reusing one
negative example as the target for every synthesis call.

Concurrent `smart.out` processes may start at the same time. The implementation
must guard `runtime/fixed_negative.txt` creation with a lock or atomic create so
all processes share the same full negative state.

## Configuration

The fixed variant reads a new optional flag:

```json
{
  "SMART_settings": {
    "Fixed_negative": true
  }
}
```

The experimental runner creates `Config/smart_fixedneg.json` inside the container
from the container's `Config/smart.json` and sets only this flag. Missing
`Fixed_negative` must default to `false`, so fresh-negative behavior remains
unchanged.

## Runner Design

`artifact/run_negative.sh` mirrors the shape of `artifact/run.sh`, but writes to
`artifact/RawDataNegative/` and accepts a mode:

```bash
./run_negative.sh fresh c17
./run_negative.sh fixed c17
```

For `fresh`, it runs the default SMART config without copying the C++ overlay.
For `fixed`, it copies:

```text
artifact/fmsd_negative_ablation/smart_fixed_negative.cpp
```

to:

```text
/workspace/smartVerilog/smart/src/smart.cpp
```

before invoking:

```bash
python run.py "$benchmark" Config/smart_fixedneg.json
```

`artifact/run_negative_subset.sh` runs both modes across the 22-benchmark subset
with optional `-j N` parallelism. It must skip an already successful output
directory unless the user explicitly removes it, matching the artifact style of
avoiding accidental result overwrites.

## Analysis

`artifact/AnalyzeNegativeAblation.py` reads `artifact/RawDataNegative/` and
produces:

- per-benchmark rows with fresh and fixed values side by side;
- summary counts for fixed lower/equal/higher MD-rate;
- mean fresh MD-rate, mean fixed MD-rate, and mean delta;
- mean assertion count and runtime deltas.

Primary table columns:

```text
Benchmark
Fresh assertions
Fresh MD-rate
Fixed assertions
Fixed MD-rate
Delta MD-rate
Fresh runtime
Fixed runtime
```

Secondary parsed metrics:

- VC-rate
- run status
- missing result file flag

The parser should treat missing or unparsable result files as failed rows rather
than silently omitting them from the summary.

## Interpretation

If fixed negative lowers MD-rate on most benchmarks, the response can state that
the ablation confirms Reviewer 2's hypothesis: re-sampling negative examples
contributes to assertion diversity and mutation-detection effectiveness.

If fixed negative does not consistently lower MD-rate, the response should say
that the ablation indicates randomized variable subsets are the dominant
diversity source, while fresh negative examples provide a secondary targeting
mechanism. This still answers the review because the effect was isolated and
measured.

## Verification

Before launching the full 44-run matrix:

1. Compile the fixed overlay in one container run.
2. Run a smoke pair on `c17`:
   - `./run_negative.sh fresh c17`
   - `./run_negative.sh fixed c17`
3. Confirm both result directories contain `result_c17.txt`.
4. Confirm fixed-mode console or logs mention `Fixed_negative=true`.
5. Confirm `runtime/fixed_negative.txt` is created during fixed mode.
6. Run the analyzer and inspect the `c17` row.

After the full matrix:

1. Run `python3 artifact/AnalyzeNegativeAblation.py`.
2. Confirm all 44 expected runs are present or explicitly marked failed.
3. Review `artifact/Table/negative_ablation.md`.
4. Use the summary to update `review_response.tex` and the revised paper.

