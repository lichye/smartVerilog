# FMSD Fixed Negative Unreachable Guarantee Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the FMSD fixed-negative overlay guarantee that its single global negative state is genuinely unreachable — sample until the model checker confirms unreachability, or fail the `smart.out` process with a clear error. No warning-and-continue path may remain.

**Architecture:** All code changes live in one file, `artifact/fmsd_negative_ablation/smart_fixed_negative.cpp` — an overlay that `artifact/run_negative.sh` copies over `smart/src/smart.cpp` inside the `mapminer` container before `python run.py` triggers `make compile`. A new fixed-mode-only helper `createGuaranteedUnreachableState` replaces the current pattern of calling `createNegativeStateFrom` (which can give up after 4 retries and return a reachable state) followed by a re-check that only logs a warning. Fresh mode keeps using the untouched `createNegativeState` / `createNegativeStateFrom` path. Verification is a container compile plus a `run_negative.sh fixed c17` smoke run.

**Tech Stack:** C++17 (compiled inside the container via `make compile`), bash runner scripts, podman with image `localhost/mapminer`.

**Spec:** `docs/superpowers/specs/2026-07-06-fmsd-fixed-negative-unreachable-guarantee-spec.md`

**Testing note:** This overlay has no unit-test harness — it only compiles inside the artifact container, linked against the container's object files. The TDD loop is therefore adapted: each task pairs its edit with concrete verification commands (grep-based structural checks, an in-container compile, and a smoke run) with stated expected output. Do not skip the verification steps.

**Constraints from the spec (do not violate):**
- Do NOT modify `smart/src/smart.cpp` (the default SMART source).
- Do NOT modify MAPminer/blockified configs or scripts.
- Fresh-negative behavior must remain byte-identical.
- The repo working tree has unrelated dirty/untracked files (`fmsdArtifact/`, `scripts/`, `Benchmark/user/`). Every commit must `git add` only the specific files named in that step — never `git add -A` or `git add .`.

**All paths below are relative to the repo root:** `/home/magna/Projects/research/smartVerilog`

---

### Task 1: Add the `createGuaranteedUnreachableState` helper

**Files:**
- Modify: `artifact/fmsd_negative_ablation/smart_fixed_negative.cpp` (declaration near line 61, implementation after `createNegativeState` near line 379)

- [ ] **Step 1: Add the forward declaration**

In `artifact/fmsd_negative_ablation/smart_fixed_negative.cpp`, find the existing declaration block:

```cpp
State* createNegativeState();
State* createNegativeStateFrom(StateMaker* maker);
```

and change it to:

```cpp
State* createNegativeState();
State* createNegativeStateFrom(StateMaker* maker);
State* createGuaranteedUnreachableState(StateMaker* maker, int maxAttempts);
```

- [ ] **Step 2: Add the implementation**

In the same file, find the existing definition:

```cpp
State* createNegativeState(){
  return createNegativeStateFrom(stateMaker);
}
```

and immediately after it (before `bool isFixedNegativeEnabled(...)`), add:

```cpp
// Fixed-mode only: the fixed arm injects one full-design negative state into
// every subset's SyGuS query for the whole run, so it must be genuinely
// unreachable. Unlike createNegativeStateFrom, this never returns a state the
// model checker reported as reachable: it retries up to maxAttempts and then
// fails the process.
State* createGuaranteedUnreachableState(StateMaker* maker, int maxAttempts){
  for(int attempt = 0; attempt < maxAttempts; attempt++){
    State* candidate = maker->makeRandomState();
    if(!checker->checkStateReachability(candidate)){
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

Notes for the implementer (do not change the code above based on these — they explain why it is safe as written):
- `delete candidate` is safe: `State::~State()` (in `smart/src/tracer/State.cpp`) deletes only the `Value*` objects the state owns; it does not delete the shared signals vector the maker points it at.
- `checker`, `writeStringToFile`, and `exit` are already used in this file; no new includes are needed (`<cstdlib>` semantics for `exit` already come in via the existing includes — verify in the compile task).
- The existing `createNegativeStateFrom` must NOT be modified — fresh mode depends on its current behavior.

- [ ] **Step 3: Verify the helper is structurally present**

Run:

```bash
cd /home/magna/Projects/research/smartVerilog
grep -n "createGuaranteedUnreachableState" artifact/fmsd_negative_ablation/smart_fixed_negative.cpp
```

Expected: exactly 2 matches — one declaration (`State* createGuaranteedUnreachableState(StateMaker* maker, int maxAttempts);`) and one definition. (A third match appears after Task 2 adds the call site.)

---

### Task 2: Rewire the fixed-mode call site and delete the warning-only path

**Files:**
- Modify: `artifact/fmsd_negative_ablation/smart_fixed_negative.cpp:122-148` (the `if(fixedNegative)` block in `main`)

- [ ] **Step 1: Replace the fixed-negative acquisition block**

In `main`, find this entire block (currently lines 122–148):

```cpp
  State* fixedFullNegativeState = nullptr;
  if(fixedNegative){
    checker->setSignals(&fullSignals);
    StateMaker fullStateMaker(&fullSignals);
    fixedFullNegativeState = createNegativeStateFrom(&fullStateMaker);
    // The retry loop in createNegativeStateFrom can exhaust its retry limit
    // and return a state whose reachability was never (re)checked. In fixed
    // mode that single state is injected into every subset's SyGuS query for
    // the whole run, so re-check it once here and record a warning, making an
    // invalid experimental arm detectable post-hoc.
    bool fixedMayBeReachable = checker->checkStateReachability(fixedFullNegativeState);
    writeFixedNegativeAudit(fullSignals, fixedFullNegativeState, "runtime/fixed_negative.txt");
    if(fixedMayBeReachable){
      append_with_lock_posix(
          "runtime/fixed_negative.txt",
          "# WARNING: core_id=" + core_id +
          " fixed negative state may be reachable (retry limit hit)\n");
      writeStringToFile(
          "log.txt",
          "WARNING: fixed negative state may be reachable (retry limit hit)\n",
          std::ios::out | std::ios::app);
    }
    writeStringToFile(
        "log.txt",
        "Fixed_negative=true; using global full-state negative projected by signal name\n",
        std::ios::out | std::ios::app);
  }
```

and replace it with:

```cpp
  State* fixedFullNegativeState = nullptr;
  if(fixedNegative){
    checker->setSignals(&fullSignals);
    StateMaker fullStateMaker(&fullSignals);
    fixedFullNegativeState = createGuaranteedUnreachableState(&fullStateMaker, 100);
    writeFixedNegativeAudit(fullSignals, fixedFullNegativeState, "runtime/fixed_negative.txt");
    writeStringToFile(
        "log.txt",
        "Fixed_negative=true; using global full-state negative projected by signal name\n",
        std::ios::out | std::ios::app);
  }
```

The retry budget is `100` per the spec's recommendation: large enough for the 22-benchmark FMSD subset, finite so broken cases fail clearly.

Note that this block runs BEFORE `modifySignals(initVariables,1);` and uses `fullStateMaker` built from `fullSignals` — this satisfies spec requirement 1 (candidates are generated from the full signal list before the signal set is restricted). Do not move the block.

- [ ] **Step 2: Verify no reachable-continue path remains (spec acceptance criterion 2)**

Run:

```bash
cd /home/magna/Projects/research/smartVerilog
grep -n "fixedMayBeReachable\|may be reachable" artifact/fmsd_negative_ablation/smart_fixed_negative.cpp
```

Expected: no output (exit code 1). The warning-only path is gone entirely.

- [ ] **Step 3: Verify fresh mode is untouched (spec acceptance criterion 4)**

Run:

```bash
cd /home/magna/Projects/research/smartVerilog
grep -n "createNegativeState()" artifact/fmsd_negative_ablation/smart_fixed_negative.cpp
git diff -U2 -- artifact/fmsd_negative_ablation/smart_fixed_negative.cpp | grep -E "^[-+].*createNegativeStateFrom\(StateMaker\* maker\)\{" || echo "createNegativeStateFrom body unchanged"
```

Expected:
- `createNegativeState()` still appears in the fresh-mode `else` branch inside the negative-states loop (`negativeState = createNegativeState();`) and in its own definition.
- The second command prints `createNegativeStateFrom body unchanged` (the diff must not touch that function's body).

- [ ] **Step 4: Whitespace check (spec acceptance criterion 5)**

Run:

```bash
cd /home/magna/Projects/research/smartVerilog
git diff --check
```

Expected: no output for `artifact/fmsd_negative_ablation/smart_fixed_negative.cpp`. (Pre-existing whitespace complaints in unrelated dirty files — `fmsdArtifact/scripts/*` — are out of scope; only the overlay file must be clean.)

- [ ] **Step 5: Commit the code change**

```bash
cd /home/magna/Projects/research/smartVerilog
git add artifact/fmsd_negative_ablation/smart_fixed_negative.cpp
git commit -m "fix: guarantee fixed negative state is unreachable or fail the run"
```

Expected: commit contains only `artifact/fmsd_negative_ablation/smart_fixed_negative.cpp`. Verify with `git show --stat HEAD`.

---

### Task 3: Compile the overlay in the artifact container (spec acceptance criterion 1)

**Files:** none modified — verification only.

The overlay only compiles inside the container (it links against the container's build tree). Compile it there without running an experiment.

- [ ] **Step 1: Confirm the image is available**

```bash
podman image inspect localhost/mapminer >/dev/null && echo image-ok
```

Expected: `image-ok`. (If missing, load it: `podman load -i /home/magna/Projects/research/smartVerilog/artifact/image.tar.gz`.)

- [ ] **Step 2: Compile the overlay in a throwaway container**

```bash
cd /home/magna/Projects/research/smartVerilog/artifact
podman rm -f fmsd-fixedneg-compile 2>/dev/null || true
podman create --name fmsd-fixedneg-compile localhost/mapminer bash -lc "sleep infinity"
podman start fmsd-fixedneg-compile
podman cp fmsd_negative_ablation/smart_fixed_negative.cpp \
  fmsd-fixedneg-compile:/workspace/smartVerilog/smart/src/smart.cpp
podman exec fmsd-fixedneg-compile bash -lc \
  "cd /workspace/smartVerilog/smart && make compile"
echo "compile-status=$?"
podman rm -f fmsd-fixedneg-compile
```

Expected: `make compile` finishes with a `g++ ... -o smart.out ...` link line, no errors, and `compile-status=0`.

If `make compile` fails with "No such file or directory" for the Makefile, inspect the container layout first (`podman exec fmsd-fixedneg-compile bash -lc "ls /workspace/smartVerilog"`) — the smart tree must match the host repo's `smart/` layout. If it fails with a genuine C++ error, stop and use superpowers:systematic-debugging; do not patch blind.

---

### Task 4: Smoke run `run_negative.sh fixed c17` (spec acceptance criterion 3)

**Files:** none modified — verification only. Produces `artifact/RawDataNegative/smart_fixedneg_c17/`.

- [ ] **Step 1: Clear any prior smoke output**

```bash
cd /home/magna/Projects/research/smartVerilog/artifact
rm -rf RawDataNegative/smart_fixedneg_c17
```

(`run_negative.sh` refuses to run if the output directory exists.)

- [ ] **Step 2: Run the fixed-mode smoke on c17**

```bash
cd /home/magna/Projects/research/smartVerilog/artifact
ENGINE=podman ./run_negative.sh fixed c17
echo "smoke-exit=$?"
```

Expected (either outcome satisfies the spec, but for c17 the first is overwhelmingly likely):
- **Pass:** script prints `Finished. Output directory: .../RawDataNegative/smart_fixedneg_c17` and `smoke-exit=0`.
- **Legitimate failure:** nonzero exit AND the exported logs contain `ERROR: failed to find unreachable fixed negative state`. Any other failure shape (e.g. compile error, missing result with no ERROR line) is a bug — stop and debug.

This can take several minutes (container start + full c17 run).

- [ ] **Step 3: Verify the run outcome from the exported artifacts**

```bash
cd /home/magna/Projects/research/smartVerilog/artifact
cat RawDataNegative/smart_fixedneg_c17/negative_metadata.txt
grep -rn "Fixed_negative=true" RawDataNegative/smart_fixedneg_c17/ | head -3
grep -rn "WARNING.*reachable\|ERROR: failed to find unreachable" RawDataNegative/smart_fixedneg_c17/ || echo "no-warning-no-error"
ls RawDataNegative/smart_fixedneg_c17/result_c17.txt
```

Expected for the pass outcome:
- `negative_metadata.txt` contains `mode=fixed`, `benchmark=c17`, `config=smart_fixedneg`, `status=0`.
- At least one exported log line contains `Fixed_negative=true; using global full-state negative projected by signal name` (proves the fixed path ran).
- The third command prints `no-warning-no-error` (no reachability warning can exist anymore, and the ERROR path did not fire).
- `result_c17.txt` exists.

If instead the run exited nonzero, the ERROR line must be present in the exported logs — then record that outcome; it still satisfies the spec, but flag it as a caveat for the full matrix (c17 failing to find an unreachable state in 100 attempts would be surprising).

- [ ] **Step 4: Confirm fresh mode was not exercised through changed code**

Fresh mode never touches the overlay: `run_negative.sh fresh <b>` uses the container's own unmodified `smart/src/smart.cpp` and `Config/smart.json` (no `docker cp`, no `Fixed_negative` key). The Task 2 Step 3 grep plus this script-level fact satisfy criterion 4 — no fresh smoke run is required. Record this reasoning in the completion report. (If the user wants belt-and-braces, `rm -rf RawDataNegative/smart_freshneg_c17 && ENGINE=podman ./run_negative.sh fresh c17` is the optional check.)

---

### Task 5: Documentation updates (optional supporting files from the spec)

**Files:**
- Modify: `artifact/README.md` (the "Internal FMSD Negative-Example Ablation" section, near line 362)
- Modify: `docs/superpowers/plans/2026-07-06-fmsd-negative-example-ablation-implementation.md` (append a correction note at the end)

- [ ] **Step 1: Document the guarantee in the artifact README**

In `artifact/README.md`, find:

```markdown
The fixed mode uses `fmsd_negative_ablation/smart_fixed_negative.cpp` as an
overlay replacement for `smart/src/smart.cpp` inside the container. Results are
written to `RawDataNegative/` and summarized in `Table/negative_ablation.*`.
```

and change it to:

```markdown
The fixed mode uses `fmsd_negative_ablation/smart_fixed_negative.cpp` as an
overlay replacement for `smart/src/smart.cpp` inside the container. The fixed
arm guarantees its global negative state is unreachable: it samples full-design
states until the model checker confirms unreachability (up to 100 attempts) and
otherwise fails the run with `ERROR: failed to find unreachable fixed negative
state` in `log.txt`. Results are written to `RawDataNegative/` and summarized
in `Table/negative_ablation.*`.
```

- [ ] **Step 2: Append a correction note to the original implementation plan**

At the very end of `docs/superpowers/plans/2026-07-06-fmsd-negative-example-ablation-implementation.md`, append:

```markdown

---

## Correction (2026-07-06): fixed negative must be unreachable

The warning-only reachability re-check this plan specified for the fixed arm
(Task 1) was superseded by
`docs/superpowers/specs/2026-07-06-fmsd-fixed-negative-unreachable-guarantee-spec.md`.
The overlay now uses `createGuaranteedUnreachableState(&fullStateMaker, 100)`,
which retries sampling until `checkStateReachability` returns false and
otherwise writes `ERROR: failed to find unreachable fixed negative state` to
`log.txt` and exits with code 2. There is no path that continues with a
reachable fixed negative state. See
`docs/superpowers/plans/2026-07-06-fmsd-fixed-negative-unreachable-guarantee.md`.
```

- [ ] **Step 3: Whitespace check and commit**

```bash
cd /home/magna/Projects/research/smartVerilog
git diff --check -- artifact/README.md docs/superpowers/plans/2026-07-06-fmsd-negative-example-ablation-implementation.md
git add artifact/README.md docs/superpowers/plans/2026-07-06-fmsd-negative-example-ablation-implementation.md
git commit -m "docs: describe fixed-negative unreachability guarantee"
```

Expected: `git diff --check` prints nothing for these two files; commit contains only these two files.

---

### Task 6: Write the completion report (required by the spec)

**Files:**
- Create: `docs/superpowers/reports/2026-07-06-fmsd-fixed-negative-unreachable-guarantee-report.md`

- [ ] **Step 1: Write the report**

Create the file with this structure, filling every bracketed placeholder with the actual values observed during Tasks 1–5 (commit hashes from `git log --oneline`, real command output). Do not leave placeholders in the committed report:

```markdown
# FMSD Fixed Negative Unreachable Guarantee — Completion Report (2026-07-06)

## Commit range

[<first-commit-sha>..<last-commit-sha>, from `git log --oneline`, plus one line
per commit]

## Files changed

- `artifact/fmsd_negative_ablation/smart_fixed_negative.cpp`
- `artifact/README.md`
- `docs/superpowers/plans/2026-07-06-fmsd-negative-example-ablation-implementation.md`
- `docs/superpowers/plans/2026-07-06-fmsd-fixed-negative-unreachable-guarantee.md` (this work's plan)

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

[One entry per verification: the grep checks from Tasks 1–2, `git diff --check`,
the container `make compile` (Task 3), and the smoke run + artifact inspection
(Task 4). Paste actual key output lines, e.g. the negative_metadata.txt
contents.]

## Smoke experiments

[Yes/no; `ENGINE=podman ./run_negative.sh fixed c17` outcome, status value,
and whether `result_c17.txt` was produced. State explicitly that no fresh smoke
was run and why (fresh mode does not use the overlay).]

## Caveats before launching the full 44-run matrix

[List anything observed. At minimum consider: (1) the exit(2) path was verified
by code inspection only — it cannot be forced on c17; (2) any pre-existing
`RawDataNegative` contents that must be cleared before the matrix; (3) larger
benchmarks may spend noticeably longer in the up-to-100-attempt reachability
sampling than the old 4-retry loop — expected, but worth watching on the first
large-benchmark run.]
```

- [ ] **Step 2: Commit the report and this plan**

```bash
cd /home/magna/Projects/research/smartVerilog
git add docs/superpowers/reports/2026-07-06-fmsd-fixed-negative-unreachable-guarantee-report.md \
        docs/superpowers/plans/2026-07-06-fmsd-fixed-negative-unreachable-guarantee.md
git commit -m "docs: fixed-negative unreachable guarantee completion report"
```

Expected: commit contains only the report and this plan file.

---

## Spec acceptance criteria → plan coverage

| Spec criterion | Covered by |
|---|---|
| 1. Overlay compiles in the artifact container | Task 3 |
| 2. No path continues after detecting the fixed state is reachable | Task 2 Steps 1–2 |
| 3. `run_negative.sh fixed c17` passes with status=0 or fails with the ERROR message | Task 4 |
| 4. Fresh mode unchanged, still uses original `createNegativeState` path | Task 2 Step 3, Task 4 Step 4 |
| 5. `git diff --check` passes for touched files | Task 2 Step 4, Task 5 Step 3 |
| Required semantics 1 (full signal list before `modifySignals`) | Task 2 Step 1 (block position preserved) |
| Required semantics 4 (finite budget, log + nonzero exit) | Task 1 Step 2 (`maxAttempts=100`, `exit(2)`) |
| Required completion report | Task 6 |
