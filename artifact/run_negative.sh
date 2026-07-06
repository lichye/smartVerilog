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

# The prebuilt image's VerilogChecker::runEBMC() (no-arg overload, used only by
# checkStateReachability) is missing a space before "-D FORMAL", so every
# reachability check invokes ebmc on a nonexistent file and reports the state
# "reachable". Patch it in both arms; run.py recompiles smart.out itself.
"$ENGINE" exec "$CONTAINER_NAME" bash -lc '
    cd /workspace/smartVerilog/smart &&
    sed -i "s|command += \"-D FORMAL \";|command += \" -D FORMAL \";|" src/helper/VerilogChecker.cpp &&
    ! grep -q "command += \"-D FORMAL \";" src/helper/VerilogChecker.cpp
'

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
COPY_OK=1
if "$ENGINE" cp "${CONTAINER_NAME}:/workspace/smartVerilog/Results/${CONFIG}_${BENCHMARK}/." "${RAW_DATA_DIR}/${RESULT_NAME}/" >/dev/null; then
    :
else
    COPY_OK=0
    echo "warning: result directory not copied for ${RESULT_NAME}" >&2
fi

MISSING_RESULT=0
if [ "$RUN_STATUS" -eq 0 ]; then
    if [ "$COPY_OK" -ne 1 ] || [ ! -f "${RAW_DATA_DIR}/${RESULT_NAME}/result_${BENCHMARK}.txt" ]; then
        MISSING_RESULT=1
        RUN_STATUS=90
        echo "error: run completed but no result directory/file was found for ${RESULT_NAME}." >&2
    fi
fi

{
    echo "mode=${MODE}"
    echo "benchmark=${BENCHMARK}"
    echo "config=${CONFIG}"
    echo "status=${RUN_STATUS}"
    if [ "$MISSING_RESULT" -eq 1 ]; then
        echo "error=missing_result"
    fi
} > "${RAW_DATA_DIR}/${RESULT_NAME}/negative_metadata.txt"

if [ "$RUN_STATUS" -ne 0 ]; then
    echo "error: container run failed for ${RESULT_NAME}" >&2
    exit "$RUN_STATUS"
fi

echo
echo "Finished. Output directory:"
echo "  ${RAW_DATA_DIR}/${RESULT_NAME}"
