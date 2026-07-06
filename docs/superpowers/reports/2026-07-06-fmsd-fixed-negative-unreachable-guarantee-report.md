# FMSD Fixed Negative Unreachable Guarantee - Completion Report (2026-07-06)

## Commit range

Relevant range: `c07a869..be62043`

- `be62043` fix: guarantee fixed negative state is unreachable or fail the run
- `0137796` docs: describe fixed-negative unreachability guarantee
- `b196d6f` fix: leave log evidence while sampling fixed negative state
- `da5a3a2` fix: guarantee fixed negative state is unreachable or fail the run

## Files changed

- `artifact/fmsd_negative_ablation/smart_fixed_negative.cpp`
- `artifact/README.md`
- `docs/superpowers/plans/2026-07-06-fmsd-negative-example-ablation-implementation.md`
- `docs/superpowers/plans/2026-07-06-fmsd-fixed-negative-unreachable-guarantee.md` (this work's plan)
- `docs/superpowers/reports/2026-07-06-fmsd-fixed-negative-unreachable-guarantee-report.md`

## Exact behavior change

Before: the fixed arm obtained its global negative via `createNegativeStateFrom`
(which gives up after 4 retries and can return a reachable state), re-checked it
once, and on a reachable result wrote warnings to `runtime/fixed_negative.txt`
and `log.txt` but continued the run.

After: the fixed arm calls `createGuaranteedUnreachableState(&fullStateMaker, 100)`,
which samples full-design states (full signal list, before
`modifySignals(initVariables,1)`) and accepts only candidates for which
`checker->checkStateReachability(candidate)` returns false. If 100 attempts all
fail, it writes `ERROR: failed to find unreachable fixed negative state` to
`log.txt` and exits with code 2. The `fixedMayBeReachable` warning path was
removed entirely. Fresh mode (`createNegativeState` /
`createNegativeStateFrom`) is unchanged.

## Verification commands and outcomes

Structural helper check:

```text
$ grep -n "createGuaranteedUnreachableState" artifact/fmsd_negative_ablation/smart_fixed_negative.cpp
62:State* createGuaranteedUnreachableState(StateMaker* maker, int maxAttempts);
127:    fixedFullNegativeState = createGuaranteedUnreachableState(&fullStateMaker, 100);
371:State* createGuaranteedUnreachableState(StateMaker* maker, int maxAttempts){
```

No reachable-warning continuation path remains:

```text
$ grep -n "fixedMayBeReachable\|may be reachable" artifact/fmsd_negative_ablation/smart_fixed_negative.cpp; echo exit=$?
exit=1
```

Fresh-mode path remains present:

```text
$ grep -n "createNegativeState()" artifact/fmsd_negative_ablation/smart_fixed_negative.cpp
60:State* createNegativeState();
159:      negativeState = createNegativeState();
362:State* createNegativeState(){

$ git diff -U2 -- artifact/fmsd_negative_ablation/smart_fixed_negative.cpp | grep -E "^[-+].*createNegativeStateFrom\(StateMaker\* maker\)\{" || echo "createNegativeStateFrom body unchanged"
createNegativeStateFrom body unchanged
```

Whitespace checks:

```text
$ git diff --check -- artifact/fmsd_negative_ablation/smart_fixed_negative.cpp artifact/README.md docs/superpowers/plans/2026-07-06-fmsd-negative-example-ablation-implementation.md
```

No output; exit status 0.

Container image check and compile:

```text
$ podman image inspect localhost/mapminer >/dev/null && echo image-ok
image-ok

$ podman exec fmsd-fixedneg-compile bash -lc "cd /workspace/smartVerilog/smart && make compile"
g++ ... -std=c++17 -g -o smart.out ... src/smart.cpp
compile-status=0
```

Fixed-mode smoke run and artifact inspection:

```text
$ ENGINE=podman ./run_negative.sh fixed c17
Finished. Output directory:
  /home/magna/Projects/research/smartVerilog/artifact/RawDataNegative/smart_fixedneg_c17
smoke-exit=0

$ cat RawDataNegative/smart_fixedneg_c17/negative_metadata.txt
mode=fixed
benchmark=c17
config=smart_fixedneg
status=0

$ grep -rn "Fixed_negative=true" RawDataNegative/smart_fixedneg_c17/ | head -3
RawDataNegative/smart_fixedneg_c17/log.txt:1:Fixed_negative=true; using global full-state negative projected by signal name
RawDataNegative/smart_fixedneg_c17/log.txt:8:Fixed_negative=true; using global full-state negative projected by signal name
RawDataNegative/smart_fixedneg_c17/log.txt:15:Fixed_negative=true; using global full-state negative projected by signal name

$ grep -rn "WARNING.*reachable\|ERROR: failed to find unreachable" RawDataNegative/smart_fixedneg_c17/ || echo "no-warning-no-error"
no-warning-no-error

$ ls RawDataNegative/smart_fixedneg_c17/result_c17.txt
RawDataNegative/smart_fixedneg_c17/result_c17.txt
```

Clean committed-snapshot reproducibility check:

```text
$ git archive HEAD | tar -x -C /tmp/smartVerilog-head-clean
$ cd /tmp/smartVerilog-head-clean/artifact
$ ENGINE=podman ./run_negative.sh fixed c17
Finish running Smart Block, found 0 new assertions
Traceback (most recent call last):
  File "/workspace/smartVerilog/smart/checker.py", line 203, in <module>
    f.write("The Verified correctness(VC) rate is: "+str(verified_cnt/total_cnt*100)+"\n")
ZeroDivisionError: division by zero
warning: result directory not copied for smart_fixedneg_c17
error: container run failed for smart_fixedneg_c17
clean-smoke-exit=1

$ cat /tmp/smartVerilog-head-clean/artifact/RawDataNegative/smart_fixedneg_c17/negative_metadata.txt
mode=fixed
benchmark=c17
config=smart_fixedneg
status=1
```

Root cause found after final review: the passing smoke run above used
pre-existing dirty workspace changes in `artifact/run_negative.sh` and
`smart/src/helper/VerilogChecker.cpp`. The dirty checker fix changes the no-arg
`VerilogChecker::runEBMC()` command from `ebmc <formalFilePath>-D FORMAL` to
`ebmc <formalFilePath> -D FORMAL`. That no-arg overload is used by
`checkStateReachability`, so the committed overlay-only snapshot does not
reproduce the successful c17 smoke run without also applying that checker fix
inside the artifact container.

## Smoke experiments

Partially. `ENGINE=podman ./run_negative.sh fixed c17` completed with
`smoke-exit=0`, exported metadata with `status=0`, and produced
`RawDataNegative/smart_fixedneg_c17/result_c17.txt` in the original working
tree. A clean committed-snapshot rerun failed with `clean-smoke-exit=1`,
`status=1`, zero generated assertions, and no copied result directory because
the reachability checker command fix was not part of the committed plan scope.

No fresh smoke run was run. Fresh mode does not use the overlay path:
`run_negative.sh fresh <benchmark>` uses the container's unmodified
`smart/src/smart.cpp` and `Config/smart.json`, while the structural checks above
confirm the overlay's fresh-mode branch still calls `createNegativeState()`.

## Caveats before launching the full 44-run matrix

- The `exit(2)` path was verified by code inspection and compile only; it was
  not forced on c17 because c17 found an unreachable fixed state successfully.
- `artifact/RawDataNegative/smart_fixedneg_c17/` now contains the smoke output.
  Clear any existing fixed/fresh output directory before rerunning the same
  benchmark or launching scripts that refuse to overwrite outputs.
- The committed overlay-only snapshot does not reproduce the passing c17 smoke
  run. The pre-existing dirty fix to `VerilogChecker::runEBMC()` is required for
  `checkStateReachability` to invoke EBMC with the intended `-D FORMAL` flag.
  Before launching the full matrix, either commit that checker/container-runner
  fix explicitly or rerun verification from an otherwise clean tree after the
  equivalent image fix has been applied.
- Larger benchmarks may spend longer in the up-to-100-attempt reachability
  sampling loop than the previous 4-retry helper. This is expected, but watch
  the first large fixed-mode benchmark run for runtime impact.
