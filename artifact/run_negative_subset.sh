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
