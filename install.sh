#!/usr/bin/env bash
# One-off local setup for SMART. No container, no root: everything lands under
# .deps/ and otherTools/, both of which are gitignored.
#
#   ./install.sh          # fetch + build everything, then verify
#   ./install.sh --check  # just report what is missing
#
# What gets installed:
#   .deps/hw-cbmc         EBMC (verification) + the Verilog frontend we link
#   .deps/include         header-only build dependencies
#   otherTools/oss-cad-suite  Verilator (default) + optional iverilog/vvp
#   otherTools/cvc5       libcvc5 (SyGuS + MSA/MUS), headers and static libs
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$here"

OSS_CAD_SUITE_DATE="${OSS_CAD_SUITE_DATE:-2023-05-20}"
HWCBMC_REPO="https://github.com/diffblue/hw-cbmc.git"
HWCBMC_REV="9b402aa7cfb1157b0399f9e684bdfc1b505ed50d"
NLOHMANN_JSON_VERSION="3.11.3"
export SMART_DEPS_ROOT="${SMART_DEPS_ROOT:-$here/.deps}"
export SMART_EXTERNAL_HWCBMC="${SMART_EXTERNAL_HWCBMC:-OFF}"
case "$SMART_EXTERNAL_HWCBMC" in
    ON|OFF) ;;
    *) echo "SMART_EXTERNAL_HWCBMC must be ON or OFF." >&2; exit 2 ;;
esac
jobs="${JOBS:-$(nproc)}"
if [[ "$SMART_EXTERNAL_HWCBMC" == ON ]]; then
    HWCBMC_DIR="${SMART_HWCBMC_DIR:?Set SMART_HWCBMC_DIR to the prebuilt Crisp hw-cbmc checkout}"
    cvc5_default="$SMART_DEPS_ROOT/cvc5-1.4.2"
else
    HWCBMC_DIR="$SMART_DEPS_ROOT/hw-cbmc"
    cvc5_default="$here/otherTools/cvc5"
fi
cvc5_dir="${CVC5_ROOT:-$cvc5_default}"
suite_bin="${OSS_CAD_BIN:-$here/otherTools/oss-cad-suite/bin}"
mode="${1:-}"
case "$mode" in
    ''|--check|--build-deps|--deps-only) ;;
    *) echo "Usage: $0 [--check|--build-deps|--deps-only]" >&2; exit 2 ;;
esac

missing=0
need() {
    if ! command -v "$1" >/dev/null 2>&1; then
        echo "[MISSING] $1 — $2"
        missing=1
    else
        echo "[ok]      $1"
    fi
}

echo "== host toolchain =="
need g++ "a C++17 compiler"
need make "GNU make"
need flex "flex"
need bison "bison"
need git "git"
need curl "curl (cvc5 and CBMC download dependencies)"
need cmake "cmake >= 3.16 — 'python3 -m pip install --user cmake' works"
need python3 "python3 (cvc5's build scripts)"

# cvc5's code generators need these two modules. We install them for the user
# and build cvc5 with --no-pyvenv, so the python3-venv package (a separate
# install on Debian/Ubuntu) is NOT required — see tools/build-cvc5.sh.
if command -v python3 >/dev/null 2>&1; then
    if python3 -m pip --version >/dev/null 2>&1; then
        echo "[ok]      python3-pip"
    else
        echo "[MISSING] python3-pip — needed to fetch cvc5's build-time modules"
        echo "          Debian/Ubuntu: apt-get install python3-pip"
        missing=1
    fi
fi

if [ "$missing" = 1 ] && [[ "$mode" != --check ]]; then
    echo
    echo "Install the missing tools above first; everything else is local."
    exit 2
fi

if [[ "$mode" == --check ]]; then
    for file in "$HWCBMC_DIR/src/ebmc/ebmc" "$suite_bin/verilator" \
                "$cvc5_dir/bin/cvc5" "$cvc5_dir/include/cvc5/cvc5.h" \
                "$SMART_DEPS_ROOT/include/nlohmann/json.hpp"; do
        if [[ -f "$file" ]]; then
            echo "[ok]      $file"
        else
            echo "[MISSING] $file"
            missing=1
        fi
    done
    exit "$missing"
fi

echo
echo "== header dependencies =="
json_header="$SMART_DEPS_ROOT/include/nlohmann/json.hpp"
if [ ! -e "$json_header" ]; then
    mkdir -p "$(dirname "$json_header")"
    curl --fail --location \
        --output "$json_header" \
        "https://github.com/nlohmann/json/releases/download/v${NLOHMANN_JSON_VERSION}/json.hpp"
else
    echo "already present: $json_header"
fi

echo
echo "== libcvc5 (SyGuS + MSA/MUS) =="
if [[ "$SMART_EXTERNAL_HWCBMC" == OFF && "$cvc5_dir" == "$cvc5_default" ]]; then
    ./tools/build-cvc5.sh "$jobs"
elif [[ ! -x "$cvc5_dir/bin/cvc5" || ! -f "$cvc5_dir/include/cvc5/cvc5.h" ]]; then
    echo "Missing cvc5 under $cvc5_dir. Build the pinned package or set CVC5_ROOT." >&2
    exit 2
fi
[[ "$mode" != --build-deps ]] || exit 0

if [[ "$SMART_EXTERNAL_HWCBMC" == ON ]]; then
    if [[ ! -x "$HWCBMC_DIR/src/ebmc/ebmc" ]]; then
        echo "Build the external EBMC checkout before installing MALT." >&2
        exit 2
    fi
else
    echo
    echo "== hw-cbmc (EBMC + Verilog frontend) =="
    mkdir -p "$SMART_DEPS_ROOT"
    if [ ! -e "$HWCBMC_DIR/.git" ]; then
        git init "$HWCBMC_DIR"
        git -C "$HWCBMC_DIR" remote add origin "$HWCBMC_REPO"
    fi
    if ! git -C "$HWCBMC_DIR" cat-file -e "${HWCBMC_REV}^{commit}" 2>/dev/null; then
        git -C "$HWCBMC_DIR" fetch --depth 1 origin "$HWCBMC_REV"
    fi
    git -C "$HWCBMC_DIR" checkout --detach "$HWCBMC_REV"
    git -C "$HWCBMC_DIR" submodule sync --recursive
    git -C "$HWCBMC_DIR" submodule update --init --recursive --depth 1
    ./tools/build-hw-cbmc.sh "$jobs"
fi

echo
echo "== simulators (Verilator default, Icarus optional) =="
mkdir -p otherTools
if [[ -z "${OSS_CAD_BIN:-}" && ! -x "$suite_bin/verilator" ]]; then
    stamp="$(printf '%s' "$OSS_CAD_SUITE_DATE" | tr -d '-')"
    tarball="oss-cad-suite-linux-x64-${stamp}.tgz"
    (cd otherTools && \
     curl -L -o "$tarball" \
       "https://github.com/YosysHQ/oss-cad-suite-build/releases/download/${OSS_CAD_SUITE_DATE}/${tarball}" && \
     tar -xzf "$tarball")
else
    echo "already present"
fi

if [[ ! -x "$suite_bin/verilator" ]]; then
    echo "Missing Verilator under $suite_bin." >&2
    exit 2
fi
[[ "$mode" != --deps-only ]] || exit 0

echo
echo "== build smart =="
cmake -B build -S . -DSMART_EXTERNAL_HWCBMC="$SMART_EXTERNAL_HWCBMC" \
    -DSMART_HWCBMC_DIR="${SMART_HWCBMC_DIR:-}" -DSMART_DEPS_ROOT="$SMART_DEPS_ROOT" \
    -DCVC5_ROOT="$cvc5_dir"
cmake --build build --target smart -j"$jobs"

echo
echo "== verify =="
PATH="$PATH:$suite_bin" ./build/smart --check-env
echo
echo "Done. Try:  ./build/smart Benchmark/user/tiny_and/tiny_and.sv"
