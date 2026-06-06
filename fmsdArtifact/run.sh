#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CONFIG_PATH="${1:-${SCRIPT_DIR}/config.json}"

if [ ! -f "$CONFIG_PATH" ]; then
  echo "error: scheduler config not found: $CONFIG_PATH" >&2
  exit 1
fi

python3 - "$CONFIG_PATH" "$SCRIPT_DIR" >"${SCRIPT_DIR}/.matrix.tsv" <<'PY'
import json
import sys
from pathlib import Path

config_path = Path(sys.argv[1])
script_dir = Path(sys.argv[2])
cfg = json.loads(config_path.read_text(encoding="utf-8"))

run_set = cfg.get("run_set", "stage1")
bench_key = f"{run_set}_benchmarks"
benchmarks = cfg[bench_key]
repeats = int(cfg.get("repeats", 1))
policies = cfg["policies"]

for policy in policies:
    policy_name = policy["name"]
    policy_json = json.dumps(policy, sort_keys=True)
    for benchmark in benchmarks:
        for repeat in range(1, repeats + 1):
            print(f"{policy_name}\t{benchmark}\t{repeat}\t{policy_json}")
PY

ENGINE="$(python3 - "$CONFIG_PATH" <<'PY'
import json, sys
print(json.load(open(sys.argv[1])).get("engine", "docker"))
PY
)"
IMAGE="$(python3 - "$CONFIG_PATH" <<'PY'
import json, sys
print(json.load(open(sys.argv[1])).get("image", "smartverilog-local"))
PY
)"
BASE_SMART_CONFIG="$(python3 - "$CONFIG_PATH" <<'PY'
import json, sys
print(json.load(open(sys.argv[1])).get("base_smart_config", "Config/smart.json"))
PY
)"

mkdir -p "${SCRIPT_DIR}/RawData"

while IFS=$'\t' read -r POLICY_NAME BENCHMARK REPEAT POLICY_JSON; do
  RESULT_NAME="${POLICY_NAME}_${BENCHMARK}_r${REPEAT}"
  OUT_DIR="${SCRIPT_DIR}/RawData/${RESULT_NAME}"
  if [ -f "${OUT_DIR}/fmsd_metadata.txt" ] && grep -q '^status=0$' "${OUT_DIR}/fmsd_metadata.txt"; then
    echo "skip existing successful result: ${RESULT_NAME}"
    continue
  fi
  rm -rf "$OUT_DIR"

  CONTAINER_NAME="fmsd-${RESULT_NAME//[^a-zA-Z0-9_.-]/-}-$$"
  echo "=== ${RESULT_NAME} ==="

  cleanup() {
    "$ENGINE" rm -f "$CONTAINER_NAME" >/dev/null 2>&1 || true
  }
  trap cleanup EXIT

  RUN_CONSOLE="$(mktemp)"
  RUN_STATUS=0
  set +e

  # Per-run container setup is isolated in a subshell: any failure here marks THIS
  # run failed (non-zero status, recorded in metadata and retried on a later run)
  # and the matrix continues to the next entry, instead of aborting the whole sweep.
  (
    set -e
    "$ENGINE" create --name "$CONTAINER_NAME" "$IMAGE" bash -lc "sleep infinity" >/dev/null
    "$ENGINE" start "$CONTAINER_NAME" >/dev/null

    "$ENGINE" cp "${SCRIPT_DIR}/overlay/." "${CONTAINER_NAME}:/workspace/smartVerilog/"

    # Inject the host base SMART config into the container (image lacks Config/smart.json).
    "$ENGINE" exec "$CONTAINER_NAME" bash -lc "mkdir -p /workspace/smartVerilog/Config"
    if [ ! -f "${REPO_ROOT}/${BASE_SMART_CONFIG}" ]; then
      echo "error: host base config not found: ${REPO_ROOT}/${BASE_SMART_CONFIG}" >&2
      exit 1
    fi
    "$ENGINE" cp "${REPO_ROOT}/${BASE_SMART_CONFIG}" "${CONTAINER_NAME}:/workspace/smartVerilog/${BASE_SMART_CONFIG}"

    # Inject per-benchmark mutation data when the host provides it; otherwise continue
    # mechanics-only (MD-rate may be empty/missing for that benchmark).
    if [ -d "${REPO_ROOT}/MutationBenchmark/${BENCHMARK}" ]; then
      "$ENGINE" exec "$CONTAINER_NAME" bash -lc "mkdir -p /workspace/smartVerilog/MutationBenchmark"
      "$ENGINE" cp "${REPO_ROOT}/MutationBenchmark/${BENCHMARK}" "${CONTAINER_NAME}:/workspace/smartVerilog/MutationBenchmark/"
      echo "injected mutation benchmark for ${BENCHMARK}"
    else
      echo "warning: no host mutation benchmark for ${BENCHMARK}; MD-rate may be empty (mechanics-only)" >&2
    fi

    "$ENGINE" exec "$CONTAINER_NAME" bash -lc "cd /workspace/smartVerilog && python3 - '${BASE_SMART_CONFIG}' 'Config/fmsd_${POLICY_NAME}.json' '${POLICY_JSON}' '${POLICY_NAME}' <<'PY'
import json
import sys
base_path, out_path, policy_json, policy_name = sys.argv[1:5]
with open(base_path, encoding='utf-8') as f:
    cfg = json.load(f)
policy = json.loads(policy_json)
cfg['FMSD_subset_policy'] = policy
cfg['Workflow']['Blockified'] = False
cfg['Workflow']['LTL'] = False
cfg['Workflow']['Minimizer'] = False
cfg['Workflow']['Checker'] = True
cfg['Workflow']['Evaluation'] = True
with open(out_path, 'w', encoding='utf-8') as f:
    json.dump(cfg, f, indent=2)
    f.write('\\n')
print('wrote', out_path, 'for', policy_name)
PY"
  )
  SETUP_STATUS=$?

  if [ "$SETUP_STATUS" -ne 0 ]; then
    echo "warning: container setup failed for ${RESULT_NAME} (status ${SETUP_STATUS}); skipping run" >&2
    RUN_STATUS="$SETUP_STATUS"
  else
    "$ENGINE" exec "$CONTAINER_NAME" bash -lc "cd /workspace/smartVerilog && python run.py '${BENCHMARK}' 'Config/fmsd_${POLICY_NAME}.json'" 2>&1 | tee "$RUN_CONSOLE"
    RUN_STATUS=${PIPESTATUS[0]}
  fi
  set -e

  mkdir -p "$OUT_DIR"
  mv "$RUN_CONSOLE" "${OUT_DIR}/console.log"
  if "$ENGINE" cp "${CONTAINER_NAME}:/workspace/smartVerilog/Results/fmsd_${POLICY_NAME}_${BENCHMARK}/." "$OUT_DIR/" >/dev/null 2>&1; then
    :
  else
    echo "warning: result directory not copied for ${RESULT_NAME}" | tee "${OUT_DIR}/run_status.txt"
  fi
  {
    echo "policy=${POLICY_NAME}"
    echo "benchmark=${BENCHMARK}"
    echo "repeat=${REPEAT}"
    echo "status=${RUN_STATUS}"
    echo "policy_json=${POLICY_JSON}"
  } > "${OUT_DIR}/fmsd_metadata.txt"

  cleanup
  trap - EXIT

  if [ "$RUN_STATUS" -ne 0 ]; then
    echo "warning: run failed for ${RESULT_NAME} with status ${RUN_STATUS}" >&2
  fi
done < "${SCRIPT_DIR}/.matrix.tsv"

rm -f "${SCRIPT_DIR}/.matrix.tsv"
echo "FMSD matrix run complete. Results: ${SCRIPT_DIR}/RawData"
