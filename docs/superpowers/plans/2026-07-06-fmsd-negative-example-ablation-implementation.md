# FMSD Negative Example Ablation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an artifact-only SMART experiment that compares fresh negative examples against a fixed global negative example on the FMSD 22-benchmark subset.

**Architecture:** The default artifact and source workflow remain unchanged. The fixed-negative variant is implemented as an overlay replacement for `smart/src/smart.cpp`; `artifact/run_negative.sh` copies that overlay into a per-run container before `python run.py` triggers `make compile`. Analysis reads a separate `artifact/RawDataNegative/` tree and writes paper-ready summary tables under `artifact/Table/`.

**Tech Stack:** Bash artifact runners, Docker/Podman container workflow, Python 3 result parser, C++17 SMART core.

---

## File Structure

- Create `artifact/fmsd_negative_ablation/smart_fixed_negative.cpp`.
  - Responsibility: experimental replacement for `smart/src/smart.cpp`.
  - It preserves default behavior unless `SMART_settings.Fixed_negative` is true.
  - It implements fixed-global-negative generation and subset projection inside this single file.
- Create `artifact/run_negative.sh`.
  - Responsibility: run one fresh/fixed SMART experiment in a container and copy results to `artifact/RawDataNegative/`.
- Create `artifact/run_negative_subset.sh`.
  - Responsibility: run the two-mode SMART matrix over the 22 FMSD benchmarks from `artifact/run_subset.sh`.
- Create `artifact/AnalyzeNegativeAblation.py`.
  - Responsibility: parse `RawDataNegative`, compare fresh vs fixed rows, and write `.csv`, `.md`, and `.txt` tables.
- Optionally modify `artifact/README.md`.
  - Responsibility: brief internal note only; do not change the public MAPminer artifact instructions unless the user asks.

Generated output directories, not committed unless explicitly requested:

- `artifact/RawDataNegative/`
- `artifact/Table/negative_ablation.csv`
- `artifact/Table/negative_ablation.md`
- `artifact/Table/negative_ablation.txt`

Do not modify:

- `artifact/run.sh`
- `artifact/run_subset.sh`
- `Config/smart.json`
- MAPminer/blockified configs or tables.

## Important Implementation Decision

The approved design mentions serializing a full fixed negative state to `runtime/fixed_negative.txt`. Since this plan keeps the fixed variant isolated to one overlay file, do not add a `Value` parser in `Value.cpp`.

Instead:

1. Each `smart.out` process computes the same full-design fixed negative state from the same full signal list and seed.
2. Each process projects that in-memory full state to its current variable subset.
3. `runtime/fixed_negative.txt` is still written under lock as an audit artifact, so logs/results can show which full negative state was used.

This is semantically equivalent for the experiment: every SyGuS call targets the same full negative state projection, without touching shared core classes.

## Task 1: Create Fixed-Negative SMART Overlay

**Files:**
- Create: `artifact/fmsd_negative_ablation/smart_fixed_negative.cpp`
- Reference: `smart/src/smart.cpp`

- [ ] **Step 1: Copy the current SMART core into the overlay**

Run:

```bash
mkdir -p artifact/fmsd_negative_ablation
cp smart/src/smart.cpp artifact/fmsd_negative_ablation/smart_fixed_negative.cpp
```

Expected: `artifact/fmsd_negative_ablation/smart_fixed_negative.cpp` exists and initially matches `smart/src/smart.cpp`.

- [ ] **Step 2: Add required includes**

In `artifact/fmsd_negative_ablation/smart_fixed_negative.cpp`, add these includes near the existing standard-library includes:

```cpp
#include <unordered_map>
#include <sstream>
```

Expected: The file still compiles with C++17.

- [ ] **Step 3: Add fixed-negative helper declarations**

Near the existing helper declarations:

```cpp
State* createNegativeState();
```

add:

```cpp
State* createNegativeStateFrom(StateMaker* maker);
State* projectStateBySignalName(State* fullState,
                                const std::vector<Signal>& fullSignals,
                                std::vector<Signal>* subsetSignals);
void writeFixedNegativeAudit(const std::vector<Signal>& fullSignals,
                             State* fixedState,
                             const std::string& path);
bool isFixedNegativeEnabled(const json& configJson);
```

Expected: No duplicate declarations.

- [ ] **Step 4: Read `SMART_settings.Fixed_negative` safely**

After:

```cpp
int boundedDepth = configJson["SMART_settings"]["bounded_depth"];
```

add:

```cpp
bool fixedNegative = isFixedNegativeEnabled(configJson);
```

Expected: Old configs without `Fixed_negative` still work.

- [ ] **Step 5: Preserve the full signal list before subset restriction**

Replace the current trace/signal setup block:

```cpp
signals = module->getAllSignals();
modifySignals(initVariables,1);
std::sort(signals->begin(),signals->end());
sygus->setSignals(signals);
checker->setSignals(signals);
stateMaker = new StateMaker(signals);
```

with this structure:

```cpp
signals = module->getAllSignals();
std::vector<Signal> fullSignals = *signals;
std::sort(fullSignals.begin(), fullSignals.end());

State* fixedFullNegativeState = nullptr;
if(fixedNegative){
  checker->setSignals(&fullSignals);
  StateMaker fullStateMaker(&fullSignals);
  fixedFullNegativeState = createNegativeStateFrom(&fullStateMaker);
  writeFixedNegativeAudit(fullSignals, fixedFullNegativeState, "runtime/fixed_negative.txt");
  writeStringToFile(
      "log.txt",
      "Fixed_negative=true; using global full-state negative projected by signal name\n",
      std::ios::out | std::ios::app);
}

modifySignals(initVariables,1);
std::sort(signals->begin(),signals->end());
sygus->setSignals(signals);
checker->setSignals(signals);
stateMaker = new StateMaker(signals);
```

Expected:
- Fresh mode follows the original path except for harmless local variables.
- Fixed mode checks reachability over the full signal list, then resets checker signals to the current subset before normal assertion verification.

- [ ] **Step 6: Select fresh or projected negative constraints**

Replace:

```cpp
for(int i=0;i<configJson["SMART_settings"]["Nagative_state_number"];i++){
  State* negativeState = createNegativeState();
  sygus->addConstraints(negativeState,false);
}
```

with:

```cpp
for(int i=0;i<configJson["SMART_settings"]["Nagative_state_number"];i++){
  State* negativeState = nullptr;
  if(fixedNegative){
    negativeState = projectStateBySignalName(fixedFullNegativeState, fullSignals, signals);
    sygus->addConstraintComments("Getting constraints from fixed global negative state", false);
  }
  else{
    negativeState = createNegativeState();
  }
  sygus->addConstraints(negativeState,false);
}
```

Expected: Fixed mode adds one projected negative state per configured negative count.

- [ ] **Step 7: Implement `isFixedNegativeEnabled`**

Add this near the helper implementations:

```cpp
bool isFixedNegativeEnabled(const json& configJson){
  if(!configJson.contains("SMART_settings")){
    return false;
  }
  const json& smartSettings = configJson["SMART_settings"];
  if(!smartSettings.contains("Fixed_negative")){
    return false;
  }
  return smartSettings["Fixed_negative"].get<bool>();
}
```

Expected: Missing flag defaults to `false`.

- [ ] **Step 8: Refactor negative creation into a maker-parameter helper**

Replace:

```cpp
State* createNegativeState(){
  State* negativeState = stateMaker->makeRandomState();
  int loopTime = 0;
  while(checker->checkStateReachability(negativeState)){
    sygus->addConstraintComments("Getting constraints from the random state",true);
    negativeState = stateMaker->makeRandomState();
    if(loopTime++>3){
      break;
    }
  }
  return negativeState;
}
```

with:

```cpp
State* createNegativeStateFrom(StateMaker* maker){
  State* negativeState = maker->makeRandomState();
  int loopTime = 0;
  while(checker->checkStateReachability(negativeState)){
    sygus->addConstraintComments("Getting constraints from the random state", true);
    negativeState = maker->makeRandomState();
    if(loopTime++>3){
      break;
    }
  }
  return negativeState;
}

State* createNegativeState(){
  return createNegativeStateFrom(stateMaker);
}
```

Expected: Fresh mode behavior remains the same.

- [ ] **Step 9: Implement projection by signal name**

Add:

```cpp
State* projectStateBySignalName(State* fullState,
                                const std::vector<Signal>& fullSignals,
                                std::vector<Signal>* subsetSignals){
  std::vector<Value*> fullValues = fullState->getValues();
  std::unordered_map<std::string, Value*> valuesByName;
  for(size_t i = 0; i < fullSignals.size(); i++){
    valuesByName[fullSignals[i].name] = fullValues[i];
  }

  State* projectedState = new State();
  projectedState->setSignals(subsetSignals);
  for(const auto& signal : *subsetSignals){
    auto it = valuesByName.find(signal.name);
    if(it == valuesByName.end()){
      std::cerr << "Error: fixed negative missing signal " << signal.name << std::endl;
      exit(1);
    }
    projectedState->addValue(it->second);
  }

  for(auto value : fullValues){
    delete value;
  }
  return projectedState;
}
```

Expected: The projected state has exactly the current subset signals in current subset order.

- [ ] **Step 10: Implement locked audit writing**

Add:

```cpp
void writeFixedNegativeAudit(const std::vector<Signal>& fullSignals,
                             State* fixedState,
                             const std::string& path){
  std::string lockPath = path + ".lock";
  int fd = ::open(lockPath.c_str(), O_WRONLY | O_CREAT | O_CLOEXEC, 0666);
  if(fd == -1){
    std::cerr << "Error: unable to open fixed negative lock " << lockPath << std::endl;
    return;
  }
  if(::flock(fd, LOCK_EX) != 0){
    ::close(fd);
    std::cerr << "Error: unable to lock fixed negative audit file" << std::endl;
    return;
  }

  if(!fs::exists(path)){
    std::ofstream out(path);
    out << "# Fixed negative audit generated by FMSD ablation overlay\n";
    out << "# core_id=" << core_id << "\n";
    out << "# full_signal_count=" << fullSignals.size() << "\n";
    out << fixedState->toString();
  }

  ::flock(fd, LOCK_UN);
  ::close(fd);
}
```

Expected:
- `runtime/fixed_negative.txt` is created once per container run.
- Parallel processes do not interleave audit writes.

- [ ] **Step 11: Compile-check the overlay in source tree only**

Do not run experiments. The executor should later compile by copying the overlay into place. For now, inspect the overlay:

```bash
rg -n "Fixed_negative|projectStateBySignalName|writeFixedNegativeAudit|createNegativeStateFrom" artifact/fmsd_negative_ablation/smart_fixed_negative.cpp
```

Expected: All helper names are present.

- [ ] **Step 12: Commit overlay**

```bash
git add artifact/fmsd_negative_ablation/smart_fixed_negative.cpp
git commit -m "feat: add fixed-negative SMART overlay"
```

Expected: Commit contains only the overlay C++ file.

## Task 2: Add Single-Run Negative Ablation Runner

**Files:**
- Create: `artifact/run_negative.sh`
- Reference: `artifact/run.sh`

- [ ] **Step 1: Create the runner file**

Create `artifact/run_negative.sh` with:

```bash
#!/usr/bin/env bash
set -euo pipefail

ARTIFACT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENGINE="${ENGINE:-docker}"
IMAGE="${IMAGE:-mapminer}"
IMAGE_ARCHIVE="${IMAGE_ARCHIVE:-${ARTIFACT_DIR}/image.tar.gz}"
RAW_DATA_DIR="${ARTIFACT_DIR}/RawDataNegative"
MB_CACHE_DIR="${MB_CACHE_DIR:-${ARTIFACT_DIR}/MutationBenchmark}"
MB_REPO_URL="${MB_REPO_URL:-https://github.com/lichye/MutationBenchmark.git}"
HUGE_STABLE="${HUGE_STABLE:-true}"

declare -A LARGE_BENCHMARK_BRANCHES=(
    [s13207]="large-s13207"
    [s35932]="large-s35932"
    [s38417]="large-s38417"
    [s38584]="large-s38584"
    [s15850]="large-s15850"
    [s9234]="large-s9234"
)

usage() {
    cat <<'EOF'
Usage:
  ./run_negative.sh <fresh|fixed> <benchmark>

Examples:
  ./run_negative.sh fresh c17
  ./run_negative.sh fixed c17

Environment:
  ENGINE=docker|podman
  IMAGE=mapminer
  IMAGE_ARCHIVE=/path/to/image.tar.gz
  HUGE_STABLE=true|false
  MB_CACHE_DIR=/path/to/mutation-benchmark-cache
  MB_REPO_URL=https://github.com/lichye/MutationBenchmark.git
EOF
}

require_command() {
    if ! command -v "$1" >/dev/null 2>&1; then
        echo "error: required command not found: $1" >&2
        exit 1
    fi
}

resolve_loaded_image_name() {
    local candidate
    for candidate in \
        "$IMAGE" \
        "${IMAGE}:latest" \
        "localhost/${IMAGE}" \
        "localhost/${IMAGE}:latest"
    do
        if "$ENGINE" image inspect "$candidate" >/dev/null 2>&1; then
            IMAGE="$candidate"
            return 0
        fi
    done
    return 1
}

ensure_image() {
    require_command "$ENGINE"
    if resolve_loaded_image_name; then
        return
    fi
    if [ ! -f "$IMAGE_ARCHIVE" ]; then
        echo "error: image '$IMAGE' is not available and '$IMAGE_ARCHIVE' was not found." >&2
        exit 1
    fi
    echo "Loading container image from $IMAGE_ARCHIVE ..."
    "$ENGINE" load -i "$IMAGE_ARCHIVE"
    if ! resolve_loaded_image_name; then
        echo "error: image archive was loaded, but the image tag could not be resolved." >&2
        exit 1
    fi
}

large_branch_for_benchmark() {
    local benchmark="$1"
    if [[ -n "${LARGE_BENCHMARK_BRANCHES[$benchmark]:-}" ]]; then
        printf '%s\n' "${LARGE_BENCHMARK_BRANCHES[$benchmark]}"
    fi
}

has_cached_large_benchmark() {
    local benchmark="$1"
    [ -d "${MB_CACHE_DIR}/${benchmark}/benchmarks" ]
}

fetch_large_benchmark() {
    local benchmark="$1"
    local branch="$2"
    local temp_dir
    mkdir -p "$MB_CACHE_DIR"
    require_command git
    temp_dir="$(mktemp -d)"
    echo "Fetching large benchmark '${benchmark}' from branch '${branch}' ..."
    git clone --depth 1 --single-branch --branch "$branch" "$MB_REPO_URL" "${temp_dir}/MutationBenchmark"
    rm -rf "${MB_CACHE_DIR:?}/${benchmark}"
    cp -a "${temp_dir}/MutationBenchmark/${benchmark}" "$MB_CACHE_DIR/"
    rm -rf "$temp_dir"
}

maybe_prepare_large_benchmark() {
    local benchmark="$1"
    local branch
    branch="$(large_branch_for_benchmark "$benchmark")"
    if [ -z "$branch" ]; then
        return
    fi
    if has_cached_large_benchmark "$benchmark"; then
        return
    fi
    if [ "$HUGE_STABLE" = "true" ]; then
        fetch_large_benchmark "$benchmark" "$branch"
    fi
}

if [ "$#" -ne 2 ]; then
    usage >&2
    exit 1
fi

MODE="$1"
BENCHMARK="$2"

case "$MODE" in
    fresh)
        CONFIG="smart"
        RESULT_NAME="smart_freshneg_${BENCHMARK}"
        ;;
    fixed)
        CONFIG="smart_fixedneg"
        RESULT_NAME="smart_fixedneg_${BENCHMARK}"
        ;;
    -h|--help)
        usage
        exit 0
        ;;
    *)
        echo "error: unknown mode: $MODE" >&2
        usage >&2
        exit 1
        ;;
esac

CONTAINER_NAME="fmsd-neg-${RESULT_NAME//[^a-zA-Z0-9_.-]/-}-$$"
RUN_STATUS=0

ensure_image
mkdir -p "$RAW_DATA_DIR"
mkdir -p "$MB_CACHE_DIR"
maybe_prepare_large_benchmark "$BENCHMARK"

if [ -e "${RAW_DATA_DIR}/${RESULT_NAME}" ]; then
    echo "error: output directory already exists: ${RAW_DATA_DIR}/${RESULT_NAME}" >&2
    echo "remove it first before rerunning this mode/benchmark pair." >&2
    exit 1
fi

cleanup() {
    "$ENGINE" rm -f "$CONTAINER_NAME" >/dev/null 2>&1 || true
}
trap cleanup EXIT

"$ENGINE" create --name "$CONTAINER_NAME" "$IMAGE" bash -lc "sleep infinity" >/dev/null
"$ENGINE" start "$CONTAINER_NAME" >/dev/null

if [ -d "${MB_CACHE_DIR}/${BENCHMARK}" ]; then
    echo "Copying mutation benchmark data for ${BENCHMARK} into the container ..."
    "$ENGINE" cp "${MB_CACHE_DIR}/${BENCHMARK}" "${CONTAINER_NAME}:/tmp/"
fi

if [ "$MODE" = "fixed" ]; then
    "$ENGINE" cp \
        "${ARTIFACT_DIR}/fmsd_negative_ablation/smart_fixed_negative.cpp" \
        "${CONTAINER_NAME}:/workspace/smartVerilog/smart/src/smart.cpp"
    "$ENGINE" exec "$CONTAINER_NAME" bash -lc "cd /workspace/smartVerilog && python3 - <<'PY'
import json
from pathlib import Path
src = Path('Config/smart.json')
dst = Path('Config/smart_fixedneg.json')
cfg = json.loads(src.read_text(encoding='utf-8'))
cfg.setdefault('SMART_settings', {})['Fixed_negative'] = True
dst.write_text(json.dumps(cfg, indent=2) + '\\n', encoding='utf-8')
print('wrote Config/smart_fixedneg.json with SMART_settings.Fixed_negative=true')
PY"
fi

echo "Running mode=${MODE}, benchmark=${BENCHMARK}"

set +e
"$ENGINE" exec "$CONTAINER_NAME" bash -lc "
    set -euo pipefail
    cd /workspace/smartVerilog
    if [ -d '/tmp/${BENCHMARK}' ] && [ ! -d 'MutationBenchmark/${BENCHMARK}' ]; then
        mkdir -p MutationBenchmark
        mv '/tmp/${BENCHMARK}' MutationBenchmark/
    fi
    python run.py '${BENCHMARK}' 'Config/${CONFIG}.json'
"
RUN_STATUS=$?
set -e

mkdir -p "${RAW_DATA_DIR}/${RESULT_NAME}"
if "$ENGINE" cp "${CONTAINER_NAME}:/workspace/smartVerilog/Results/${CONFIG}_${BENCHMARK}/." "${RAW_DATA_DIR}/${RESULT_NAME}/" >/dev/null 2>&1; then
    :
else
    echo "warning: result directory not copied for ${RESULT_NAME}" >&2
fi

{
    echo "mode=${MODE}"
    echo "benchmark=${BENCHMARK}"
    echo "config=${CONFIG}"
    echo "status=${RUN_STATUS}"
} > "${RAW_DATA_DIR}/${RESULT_NAME}/negative_metadata.txt"

if [ "$RUN_STATUS" -ne 0 ]; then
    echo "error: container run failed for ${RESULT_NAME}" >&2
    exit "$RUN_STATUS"
fi

echo
echo "Finished. Output directory:"
echo "  ${RAW_DATA_DIR}/${RESULT_NAME}"
```

Expected: The runner supports `fresh` and `fixed` without changing `artifact/run.sh`.

- [ ] **Step 2: Make the runner executable**

```bash
chmod +x artifact/run_negative.sh
```

Expected: `test -x artifact/run_negative.sh` succeeds.

- [ ] **Step 3: Shell syntax check**

```bash
bash -n artifact/run_negative.sh
```

Expected: no output and exit code 0.

- [ ] **Step 4: Commit the single-run runner**

```bash
git add artifact/run_negative.sh
git commit -m "feat: add FMSD negative ablation runner"
```

Expected: Commit contains only `artifact/run_negative.sh`.

## Task 3: Add 22-Benchmark Matrix Runner

**Files:**
- Create: `artifact/run_negative_subset.sh`
- Reference: `artifact/run_subset.sh`

- [ ] **Step 1: Create matrix runner**

Create `artifact/run_negative_subset.sh` with:

```bash
#!/usr/bin/env bash
set -euo pipefail

MODES=(
    fresh
    fixed
)

BENCHMARKS=(
    c17 c432 c499 c880 c1355
    s27 s298 s344 s349 s382 s386 s400
    s420 s444 s510 s641 s713 s820 s832 s838 s953 s1488
)

PARALLEL="${PARALLEL:-1}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
    cat <<'EOF'
Usage:
  ./run_negative_subset.sh [-j N|--parallel N]

FMSD negative-example ablation subset:
  2 modes x 22 benchmarks = 44 experiments

Modes:
  fresh  current SMART behavior
  fixed  one fixed full-design negative projected to every variable subset

Environment:
  ENGINE=docker|podman
  IMAGE=mapminer
  IMAGE_ARCHIVE=/path/to/image.tar.gz
EOF
}

run_many() {
    local active=0
    for mode in "${MODES[@]}"; do
        for benchmark in "${BENCHMARKS[@]}"; do
            echo "=== negative subset: ${mode} / ${benchmark} ==="
            ENGINE="${ENGINE:-docker}" \
            IMAGE="${IMAGE:-mapminer}" \
            IMAGE_ARCHIVE="${IMAGE_ARCHIVE:-${SCRIPT_DIR}/image.tar.gz}" \
            "${SCRIPT_DIR}/run_negative.sh" "${mode}" "${benchmark}" &
            active=$((active + 1))
            if [ "$active" -ge "$PARALLEL" ]; then
                wait -n
                active=$((active - 1))
            fi
        done
    done
    wait
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        -j|--parallel)
            PARALLEL="${2:?missing value for $1}"
            shift 2
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "error: unknown argument: $1" >&2
            usage >&2
            exit 1
            ;;
    esac
done

echo "Running FMSD negative-example ablation subset (44 experiments) with parallelism ${PARALLEL}."
run_many

echo
echo "Negative ablation subset finished. Output root:"
echo "  ${SCRIPT_DIR}/RawDataNegative"
echo
echo "Next step:"
echo "  python3 ${SCRIPT_DIR}/AnalyzeNegativeAblation.py"
```

Expected: The benchmark list matches the SMART subset from `artifact/run_subset.sh`.

- [ ] **Step 2: Make executable and syntax-check**

```bash
chmod +x artifact/run_negative_subset.sh
bash -n artifact/run_negative_subset.sh
```

Expected: no syntax errors.

- [ ] **Step 3: Commit matrix runner**

```bash
git add artifact/run_negative_subset.sh
git commit -m "feat: add FMSD negative subset matrix"
```

Expected: Commit contains only `artifact/run_negative_subset.sh`.

## Task 4: Add Negative Ablation Analyzer

**Files:**
- Create: `artifact/AnalyzeNegativeAblation.py`
- Reference: `artifact/AnalysisRawData.py`

- [ ] **Step 1: Create analyzer**

Create `artifact/AnalyzeNegativeAblation.py` with:

```python
#!/usr/bin/env python3
import argparse
import csv
import re
from pathlib import Path


BENCHMARKS = [
    "c17", "c432", "c499", "c880", "c1355",
    "s27", "s298", "s344", "s349", "s382", "s386", "s400",
    "s420", "s444", "s510", "s641", "s713", "s820", "s832", "s838", "s953", "s1488",
]

MODES = ["fresh", "fixed"]

PATTERNS = {
    "runtime_s": r"Total runtime:\s*([0-9]*\.?[0-9]+)",
    "assertions": r"We found\s+(\d+)\s+assertions",
    "verified": r"The number of verified assertions is:\s*(\d+)",
    "vc_rate": r"The Verified correctness\(VC\) rate is:\s*([0-9]*\.?[0-9]+)",
    "mut_found": r"^Found mutations:\s*(\d+)",
    "mut_total": r"Total mutations\(Without timeout file\):\s*(\d+)",
    "md_rate": r"The Mutation Detection\(MD\) rate:\s*([0-9]*\.?[0-9]+)",
}

INTEGER_KEYS = {"assertions", "verified", "mut_found", "mut_total"}


def parse_result(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="ignore")
    row = {}
    for key, pattern in PATTERNS.items():
        matches = re.findall(pattern, text, flags=re.MULTILINE)
        if not matches:
            continue
        value = matches[-1]
        row[key] = int(value) if key in INTEGER_KEYS else float(value)
    return row


def parse_metadata(path: Path) -> dict:
    metadata = {}
    if not path.exists():
        return metadata
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        metadata[key.strip()] = value.strip()
    return metadata


def find_result_file(exp_dir: Path, benchmark: str) -> Path | None:
    candidate = exp_dir / f"result_{benchmark}.txt"
    if candidate.exists():
        return candidate
    return None


def collect(raw_data: Path) -> dict[tuple[str, str], dict]:
    results = {}
    for mode in MODES:
        for benchmark in BENCHMARKS:
            exp_dir = raw_data / f"smart_{mode}neg_{benchmark}"
            metadata = parse_metadata(exp_dir / "negative_metadata.txt")
            result_file = find_result_file(exp_dir, benchmark)
            row = {
                "mode": mode,
                "benchmark": benchmark,
                "status": metadata.get("status", "missing_metadata"),
            }
            if result_file is None:
                row["parse_status"] = "missing_result"
            else:
                row.update(parse_result(result_file))
                row["parse_status"] = "ok" if "md_rate" in row else "unparsed_result"
            results[(mode, benchmark)] = row
    return results


def fmt(value, digits=2):
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def build_comparison_rows(results: dict[tuple[str, str], dict]) -> list[dict]:
    rows = []
    for benchmark in BENCHMARKS:
        fresh = results[("fresh", benchmark)]
        fixed = results[("fixed", benchmark)]
        fresh_md = fresh.get("md_rate")
        fixed_md = fixed.get("md_rate")
        delta_md = None
        if fresh_md is not None and fixed_md is not None:
            delta_md = fixed_md - fresh_md
        rows.append({
            "benchmark": benchmark,
            "fresh_assertions": fresh.get("assertions"),
            "fresh_md_rate": fresh_md,
            "fixed_assertions": fixed.get("assertions"),
            "fixed_md_rate": fixed_md,
            "delta_md_rate": delta_md,
            "fresh_runtime_s": fresh.get("runtime_s"),
            "fixed_runtime_s": fixed.get("runtime_s"),
            "fresh_vc_rate": fresh.get("vc_rate"),
            "fixed_vc_rate": fixed.get("vc_rate"),
            "fresh_status": fresh.get("parse_status"),
            "fixed_status": fixed.get("parse_status"),
        })
    return rows


def summarize(rows: list[dict]) -> dict:
    valid = [row for row in rows if row["delta_md_rate"] is not None]
    lower = sum(1 for row in valid if row["delta_md_rate"] < 0)
    equal = sum(1 for row in valid if row["delta_md_rate"] == 0)
    higher = sum(1 for row in valid if row["delta_md_rate"] > 0)

    def mean(key):
        values = [row[key] for row in valid if row[key] is not None]
        return sum(values) / len(values) if values else None

    return {
        "expected_rows": len(rows),
        "valid_rows": len(valid),
        "fixed_lower": lower,
        "fixed_equal": equal,
        "fixed_higher": higher,
        "mean_fresh_md_rate": mean("fresh_md_rate"),
        "mean_fixed_md_rate": mean("fixed_md_rate"),
        "mean_delta_md_rate": mean("delta_md_rate"),
        "mean_fresh_assertions": mean("fresh_assertions"),
        "mean_fixed_assertions": mean("fixed_assertions"),
        "mean_fresh_runtime_s": mean("fresh_runtime_s"),
        "mean_fixed_runtime_s": mean("fixed_runtime_s"),
    }


def write_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "benchmark",
        "fresh_assertions",
        "fresh_md_rate",
        "fixed_assertions",
        "fixed_md_rate",
        "delta_md_rate",
        "fresh_runtime_s",
        "fixed_runtime_s",
        "fresh_vc_rate",
        "fixed_vc_rate",
        "fresh_status",
        "fixed_status",
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_markdown(rows: list[dict], summary: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    lines.append("# FMSD Negative Example Ablation")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(f"- Valid benchmark comparisons: {summary['valid_rows']} / {summary['expected_rows']}")
    lines.append(f"- Fixed lower/equal/higher MD-rate: {summary['fixed_lower']} / {summary['fixed_equal']} / {summary['fixed_higher']}")
    lines.append(f"- Mean fresh MD-rate: {fmt(summary['mean_fresh_md_rate'])}")
    lines.append(f"- Mean fixed MD-rate: {fmt(summary['mean_fixed_md_rate'])}")
    lines.append(f"- Mean delta MD-rate (fixed - fresh): {fmt(summary['mean_delta_md_rate'])}")
    lines.append(f"- Mean fresh assertions: {fmt(summary['mean_fresh_assertions'])}")
    lines.append(f"- Mean fixed assertions: {fmt(summary['mean_fixed_assertions'])}")
    lines.append(f"- Mean fresh runtime (s): {fmt(summary['mean_fresh_runtime_s'])}")
    lines.append(f"- Mean fixed runtime (s): {fmt(summary['mean_fixed_runtime_s'])}")
    lines.append("")
    lines.append("## Per-Benchmark Results")
    lines.append("")
    lines.append("| Benchmark | Fresh #A | Fresh MD | Fixed #A | Fixed MD | Delta MD | Fresh s | Fixed s | Status |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for row in rows:
        status = f"{row['fresh_status']}/{row['fixed_status']}"
        lines.append(
            f"| {row['benchmark']} | {fmt(row['fresh_assertions'])} | {fmt(row['fresh_md_rate'])} | "
            f"{fmt(row['fixed_assertions'])} | {fmt(row['fixed_md_rate'])} | {fmt(row['delta_md_rate'])} | "
            f"{fmt(row['fresh_runtime_s'])} | {fmt(row['fixed_runtime_s'])} | {status} |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_text(rows: list[dict], summary: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    lines.append("FMSD Negative Example Ablation")
    lines.append("==============================")
    lines.append("")
    for key, value in summary.items():
        lines.append(f"{key}: {fmt(value)}")
    lines.append("")
    for row in rows:
        lines.append(
            f"{row['benchmark']}: fresh_md={fmt(row['fresh_md_rate'])}, "
            f"fixed_md={fmt(row['fixed_md_rate'])}, delta={fmt(row['delta_md_rate'])}, "
            f"fresh_A={fmt(row['fresh_assertions'])}, fixed_A={fmt(row['fixed_assertions'])}, "
            f"status={row['fresh_status']}/{row['fixed_status']}"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_args():
    artifact_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Analyze FMSD fresh-vs-fixed negative example ablation.")
    parser.add_argument("--raw-data", default=str(artifact_dir / "RawDataNegative"))
    parser.add_argument("--table-dir", default=str(artifact_dir / "Table"))
    return parser.parse_args()


def main():
    args = parse_args()
    raw_data = Path(args.raw_data).resolve()
    table_dir = Path(args.table_dir).resolve()
    if not raw_data.exists():
        raise SystemExit(f"RawDataNegative directory not found: {raw_data}")
    results = collect(raw_data)
    rows = build_comparison_rows(results)
    summary = summarize(rows)
    write_csv(rows, table_dir / "negative_ablation.csv")
    write_markdown(rows, summary, table_dir / "negative_ablation.md")
    write_text(rows, summary, table_dir / "negative_ablation.txt")
    print(f"Wrote {table_dir / 'negative_ablation.csv'}")
    print(f"Wrote {table_dir / 'negative_ablation.md'}")
    print(f"Wrote {table_dir / 'negative_ablation.txt'}")


if __name__ == "__main__":
    main()
```

Expected: Analyzer has no dependency outside the Python standard library.

- [ ] **Step 2: Make executable and syntax-check**

```bash
chmod +x artifact/AnalyzeNegativeAblation.py
python3 -m py_compile artifact/AnalyzeNegativeAblation.py
```

Expected: no syntax errors.

- [ ] **Step 3: Run analyzer against absent data to verify clear failure**

Run only if the user permits a local non-experiment check:

```bash
python3 artifact/AnalyzeNegativeAblation.py --raw-data /tmp/nonexistent-negative-data
```

Expected: exits non-zero with `RawDataNegative directory not found`.

- [ ] **Step 4: Commit analyzer**

```bash
git add artifact/AnalyzeNegativeAblation.py
git commit -m "feat: add FMSD negative ablation analyzer"
```

Expected: Commit contains only `artifact/AnalyzeNegativeAblation.py`.

## Task 5: Document the Internal Experiment Entry Point

**Files:**
- Modify: `artifact/README.md`

- [ ] **Step 1: Add a short internal note**

Append this section near the experiment script descriptions:

```markdown
## Internal FMSD Negative-Example Ablation

For the FMSD journal revision, `run_negative_subset.sh` runs a SMART-only
fresh-vs-fixed negative-example ablation on the same 22-benchmark subset used by
`run_subset.sh`.

```bash
./run_negative_subset.sh -j 1
python3 AnalyzeNegativeAblation.py
```

The fixed mode uses `fmsd_negative_ablation/smart_fixed_negative.cpp` as an
overlay replacement for `smart/src/smart.cpp` inside the container. Results are
written to `RawDataNegative/` and summarized in `Table/negative_ablation.*`.
This script is for the FMSD response experiment and is separate from the
MAPminer artifact tables.
```

Expected: The note clearly states SMART-only and FMSD-specific scope.

- [ ] **Step 2: Commit README note**

```bash
git add artifact/README.md
git commit -m "docs: document FMSD negative ablation entry point"
```

Expected: Commit contains only the README change.

## Task 6: Smoke Verification Plan for the Executor

**Files:**
- Uses: `artifact/run_negative.sh`
- Uses: `artifact/AnalyzeNegativeAblation.py`

Do not run this task unless explicitly authorized to execute experiments.

- [ ] **Step 1: Remove any previous c17 smoke outputs**

```bash
rm -rf artifact/RawDataNegative/smart_freshneg_c17
rm -rf artifact/RawDataNegative/smart_fixedneg_c17
```

Expected: No stale c17 smoke directories remain.

- [ ] **Step 2: Run fresh c17 smoke**

```bash
cd artifact
./run_negative.sh fresh c17
```

Expected:
- `artifact/RawDataNegative/smart_freshneg_c17/result_c17.txt` exists.
- `artifact/RawDataNegative/smart_freshneg_c17/negative_metadata.txt` contains `status=0`.

- [ ] **Step 3: Run fixed c17 smoke**

```bash
cd artifact
./run_negative.sh fixed c17
```

Expected:
- `artifact/RawDataNegative/smart_fixedneg_c17/result_c17.txt` exists.
- `artifact/RawDataNegative/smart_fixedneg_c17/negative_metadata.txt` contains `status=0`.
- `artifact/RawDataNegative/smart_fixedneg_c17/log.txt` contains `Fixed_negative=true`.

- [ ] **Step 4: Analyze smoke output**

```bash
cd artifact
python3 AnalyzeNegativeAblation.py
```

Expected:
- `artifact/Table/negative_ablation.csv` exists.
- `artifact/Table/negative_ablation.md` exists.
- `c17` row is parsed with fresh and fixed MD-rate values.
- Other benchmarks are marked as missing until the full matrix is run.

- [ ] **Step 5: Commit smoke-compatible fixes only if needed**

If smoke exposes bugs, fix the smallest affected file and commit:

```bash
git add artifact/fmsd_negative_ablation/smart_fixed_negative.cpp artifact/run_negative.sh artifact/AnalyzeNegativeAblation.py
git commit -m "fix: repair FMSD negative ablation smoke"
```

Expected: Commit only contains necessary fixes.

## Task 7: Full Matrix Execution Plan for the Executor

**Files:**
- Uses: `artifact/run_negative_subset.sh`
- Uses: `artifact/AnalyzeNegativeAblation.py`

Do not run this task unless explicitly authorized to execute the full experiment.

- [ ] **Step 1: Choose parallelism**

Use `-j 1` unless the machine has enough spare CPU/RAM for concurrent container
runs:

```bash
cd artifact
./run_negative_subset.sh -j 1
```

Expected:
- 44 experiment directories are created under `artifact/RawDataNegative/`.
- Each successful directory has `negative_metadata.txt` with `status=0`.

- [ ] **Step 2: Generate summary tables**

```bash
cd artifact
python3 AnalyzeNegativeAblation.py
```

Expected:
- `artifact/Table/negative_ablation.csv`
- `artifact/Table/negative_ablation.md`
- `artifact/Table/negative_ablation.txt`

- [ ] **Step 3: Inspect completion**

```bash
rg -n "missing_result|unparsed_result|missing_metadata" artifact/Table/negative_ablation.md
```

Expected: no output for a complete run. If there is output, rerun only the failed mode/benchmark after removing its output directory.

- [ ] **Step 4: Record final data status**

Append a short note to `artifact/Table/negative_ablation.md` manually or in a separate log stating:

```text
All 44 expected fresh/fixed SMART runs completed with status=0.
```

Expected: The table can be used directly for `review_response.tex`.

## Task 8: Handoff Notes After Data Exists

**Files:**
- Read: `artifact/Table/negative_ablation.md`
- Read: latest paper response source extracted from `/home/magna/Projects/papers/2026FMSD_SMART/2026FMSD_SMART.zip`

Do not edit paper or response files in this implementation plan. Once the final
negative ablation table exists, create a separate writing/editing task for
`review_response.tex` and the revised paper source. That later task needs the
actual measured values, so it should not be templated before the data exists.

- [ ] **Step 1: Summarize result trend**

Read:

```bash
sed -n '1,80p' artifact/Table/negative_ablation.md
```

Expected: Summary includes valid row count, fixed lower/equal/higher count, and mean MD-rate delta.

- [ ] **Step 2: Decide the writing branch**

Use the sign and benchmark count in the summary:

- If fixed negative is lower on most valid rows, the response should say the
  experiment supports Reviewer 2's hypothesis that fresh negative examples
  contribute to assertion-set diversity.
- If fixed negative is not lower on most valid rows, the response should say the
  experiment shows randomized variable subsets are the dominant diversity source
  in this setting, while fresh negative examples are a secondary targeting
  mechanism.

Expected: The executor records which branch applies in their handoff message.

- [ ] **Step 3: Request a separate paper-editing task**

Ask the user for the exact paper/response source directory to edit. The latest
zip has `review_response.tex`, but the repository also has multiple latexdiff
work directories, so the executor must not guess the final editing target.

Expected: No paper files are edited until the user confirms the target.

## Final Self-Review Checklist

- [ ] The plan never asks the executor to modify MAPminer/blockified configs.
- [ ] The plan keeps default artifact scripts unchanged.
- [ ] The fixed mode is SMART-only and uses `Config/smart_fixedneg.json`.
- [ ] The analyzer treats missing/unparsed rows explicitly.
- [ ] Experiment-running tasks are clearly marked as requiring explicit authorization.
- [ ] Generated data directories are not committed unless the user explicitly asks.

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
