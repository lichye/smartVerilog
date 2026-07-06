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

# Forward Ctrl-C / TERM to all in-flight children so their containers are
# cleaned up (run_negative.sh removes its container via an EXIT trap when it
# receives SIGTERM).  Ignore INT/TERM in the driver first so the group-wide
# TERM from `kill -TERM 0` neither kills the driver nor re-enters this
# handler, letting `wait` block until the children finish their cleanup;
# then exit explicitly (the interrupted `wait -n` in run_many is otherwise
# treated as an ordinary child failure and the matrix would keep going).
trap 'trap "" INT TERM; kill -TERM 0 2>/dev/null; wait; exit 130' INT TERM

usage() {
    cat <<'EOF'
Usage:
  ./run_negative_subset.sh [-j N|--parallel N]

FMSD negative-example ablation subset:
  2 modes x 22 benchmarks = 44 experiments

Modes:
  fresh  current SMART behavior
  fixed  one fixed full-design negative projected to every variable subset

Each experiment may use up to 16 CPU cores, 32 GB memory, and 30 GB disk.
With -j 1 (default) you need at least 16 cores; -j 2 needs 32 cores, etc.

Environment:
  ENGINE=docker|podman
  IMAGE=mapminer
  IMAGE_ARCHIVE=/path/to/image.tar.gz
EOF
}

run_many() {
    local active=0
    local fail=0
    local pid
    for mode in "${MODES[@]}"; do
        for benchmark in "${BENCHMARKS[@]}"; do
            echo "=== negative subset: ${mode} / ${benchmark} ==="
            ENGINE="${ENGINE:-docker}" \
            IMAGE="${IMAGE:-mapminer}" \
            IMAGE_ARCHIVE="${IMAGE_ARCHIVE:-${SCRIPT_DIR}/image.tar.gz}" \
            "${SCRIPT_DIR}/run_negative.sh" "${mode}" "${benchmark}" &
            active=$((active + 1))
            if [ "$active" -ge "$PARALLEL" ]; then
                # Reap one child; record a failure instead of letting errexit
                # cancel the rest of the matrix (each failure is already
                # recorded in its result directory and handled downstream by
                # the analyzer).
                if ! wait -n; then
                    fail=1
                fi
                active=$((active - 1))
            fi
        done
    done
    # Drain remaining children one by one, accumulating failures into the
    # same flag (a bare `wait` would discard their exit statuses).
    for pid in $(jobs -p); do
        wait "$pid" || fail=1
    done
    return "$fail"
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

if ! [[ "$PARALLEL" =~ ^[1-9][0-9]*$ ]]; then
    echo "error: -j must be a positive integer (got: ${PARALLEL})" >&2
    exit 1
fi

echo "Running FMSD negative-example ablation subset (44 experiments) with parallelism ${PARALLEL}."
run_many

echo
echo "Negative ablation subset finished. Output root:"
echo "  ${SCRIPT_DIR}/RawDataNegative"
echo
echo "Next step:"
echo "  python3 ${SCRIPT_DIR}/AnalyzeNegativeAblation.py"
