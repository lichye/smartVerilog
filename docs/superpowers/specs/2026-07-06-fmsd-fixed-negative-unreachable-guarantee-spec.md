# FMSD Fixed Negative Unreachable Guarantee Spec

## Goal

Fix the FMSD negative-example ablation implementation so the `fixed` arm always
uses a genuine unreachable full-design negative state. A fixed run must never
continue after selecting a state that the model checker reports as reachable.

This spec is a correction to the fixed-negative overlay used by:

```text
artifact/fmsd_negative_ablation/smart_fixed_negative.cpp
```

It does not change the broader experiment design: the experiment remains
SMART-only, compares fresh negatives against one fixed global negative projected
to each variable subset, and writes results under `artifact/RawDataNegative/`.

## Problem

The current fixed-negative overlay re-checks the selected full state:

```cpp
bool fixedMayBeReachable = checker->checkStateReachability(fixedFullNegativeState);
```

but if the state is reachable, it only writes a warning and continues. That is
not acceptable for the FMSD response experiment. If the fixed arm injects a
reachable state as a false SyGuS constraint, the run no longer measures the
effect of reusing one negative example; it measures the effect of a bad
constraint.

The fixed arm must instead guarantee this invariant:

```text
Every full-design fixed negative state used by the fixed arm is unreachable.
```

## Required Behavior

Implement a fixed-mode-only helper that samples until it finds an unreachable
full-design state, or fails the current `smart.out` process with a clear error.

Required semantics:

1. Generate candidate full-design states using the full signal list, before
   `modifySignals(initVariables, 1)` restricts the signal set.
2. Check each candidate with `checker->checkStateReachability(candidate)`.
3. Accept only candidates for which `checkStateReachability(candidate)` returns
   `false`.
4. If no unreachable candidate is found within a finite retry budget, write an
   error to `log.txt` and exit nonzero.
5. Do not add a warning-only path that continues with a reachable state.
6. Keep fresh-negative behavior unchanged.

Recommended helper shape:

```cpp
State* createGuaranteedUnreachableState(StateMaker* maker, int maxAttempts) {
  for (int attempt = 0; attempt < maxAttempts; attempt++) {
    State* candidate = maker->makeRandomState();
    if (!checker->checkStateReachability(candidate)) {
      return candidate;
    }
    delete candidate;
  }

  writeStringToFile(
      "log.txt",
      "ERROR: failed to find unreachable fixed negative state\n",
      std::ios::out | std::ios::app);
  exit(2);
}
```

The exact retry budget can be conservative, for example `100`. It should be
large enough for the 22-benchmark FMSD subset and finite so broken cases fail
clearly.

## Files To Modify

Expected implementation file:

```text
artifact/fmsd_negative_ablation/smart_fixed_negative.cpp
```

Optional supporting changes:

```text
artifact/README.md
docs/superpowers/plans/2026-07-06-fmsd-negative-example-ablation-implementation.md
```

Do not modify the default SMART source for this correction unless the user
explicitly asks:

```text
smart/src/smart.cpp
```

Do not modify MAPminer/blockified configs or scripts.

## Acceptance Criteria

Before running the full experiment, the executor must verify:

1. The fixed overlay compiles in the artifact container.
2. The fixed overlay has no path that continues after detecting the fixed full
   state is reachable.
3. `artifact/run_negative.sh fixed c17` either:
   - completes with `status=0` and uses an unreachable fixed negative, or
   - exits nonzero with a clear `ERROR: failed to find unreachable fixed negative
     state` message in the exported logs.
4. Fresh mode remains unchanged and still uses the original `createNegativeState`
   path.
5. `git diff --check` passes for files touched by this correction.

## Required Completion Report

After completing the implementation and any smoke verification, write a report
under:

```text
docs/superpowers/reports/
```

Use this filename unless there is a good reason to choose a more specific one:

```text
docs/superpowers/reports/2026-07-06-fmsd-fixed-negative-unreachable-guarantee-report.md
```

The report must include:

1. Commit range reviewed or implemented.
2. Files changed.
3. Exact behavior change.
4. Verification commands run and their outcomes.
5. Whether smoke experiments were run.
6. Any remaining caveats before launching the full 44-run matrix.
