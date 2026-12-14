#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180: the PC builds (Windows, Linux) ship pivy with Fission 180's two pivy fixes.
#
# What and why, in plain words: pivy is the library that lets Python (FreeCAD's and Fission 180's
# code) talk to Coin, the 3D scene library. Two faults in pivy 0.6.9, the version the PC builds get
# from conda-forge, cost every Fission 180 user memory and time: each time Python looked up a scene
# field by its name (node.getField("translation"), node.translation: Fission does it all the time,
# in every view, sketch, the VR view each frame) pivy lost 44 bytes for good and spent about 28
# microseconds searching all of its ~1,400 types. pivy-typemaps-leak.patch and
# pivy-cast-type-cache.patch fix both (lost bytes 44 -> 0, the look-up 28 -> 1.1 microseconds); the
# Quest build has had them since 2026-12-14 (tools/fission180/android/deps/pivy, the same files;
# docs/fission180/quest-native/efficiency/vr-frame.md, E3-02, on experimental-vr). Luca's decision
# (2026-12-14): every optimization also goes to the PC version; nothing is offered to the pivy project.
#
# How (the build workflow's step "pivy with Fission 180's two fixes", after FreeCAD is compiled and
# pixi has made FreeCAD's environment, before the bundle is made from that environment):
#   1. pins: the exact builds of Python, Coin, Qt and SoQt in that environment (its conda-meta) and
#      the SWIG range of FreeCAD's own recipe (package/rattler-build/recipe.yaml: swig>=4.3,<4.4),
#      written as a rattler-build variant file;
#   2. rattler-build builds recipe.yaml here (conda-forge's pivy recipe at 0.6.9, the same source
#      and CMake call, plus the two patches) against exactly those, checks the generated wrapper
#      (check_wrapper.py), and tests the package in a fresh environment of the same builds: pivy's
#      own tests (94) and check_pivy.py;
#   3. pivy_into_env.py install puts the package into the environment in place of conda-forge's pivy
#      (checked: same version, made for those exact builds, only pivy's own files, sha256s), with
#      pivy's licence text as site-packages/pivy/LICENSE (conda never installs a package's licence);
#   4. check_pivy.py --installed with the environment's own Python (the fixes and the licence text);
#      if it fails, conda-forge's pivy is put back (pivy_into_env.py undo) and this script fails.
# The bundle scripts' list of packages (packages.txt, from pixi's lock file) is made to name this
# pivy by pivy_into_env.py package-list (docs/fission180/core-patches.md #27).
# A failure anywhere leaves the environment with conda-forge's pivy, as before this change, so the
# build workflow runs this step with continue-on-error: the build is never lost; its last step
# (check_pivy.py on what was packed) turns the run red when the fixes are not in.
# FreeCAD's own recipe, pixi.toml and pixi.lock are not changed.
#
# Usage: tools/fission180/pivy/build_pc_pivy.sh [--env DIR] [--target PLATFORM] [--out DIR]
#   --env     FreeCAD's environment (default package/rattler-build/.pixi/envs/default)
#   --target  linux-64 or win-64 (default: this machine's: TARGET_PLATFORM, else linux-64 / win-64)
#   --out     rattler-build's work and output folder (default $RUNNER_TEMP/fission180-pivy, else
#             .fission180-cache/pivy-pc); short on Windows on purpose (paths past 260 characters)
# rattler-build: `pixi exec --spec rattler-build==RATTLER_BUILD_VERSION` (pixi comes with the build
# workflow), or F180_RATTLER_BUILD=/path/to/rattler-build.
# F180_PIVY_SOURCE_URL: where to get pivy's source tarball instead of GitHub (a mirror, or file:///...
# for a machine that cannot reach GitHub, such as the Claude sandbox); rattler-build still checks it
# has the recipe's sha256, so it can only be the same file (`git archive --prefix=pivy-0.6.9/ 0.6.9
# | gzip -n` of pivy's tag gives it).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../../.." && pwd)"
RATTLER_BUILD_VERSION="0.81.0"

ENV_DIR="${REPO}/package/rattler-build/.pixi/envs/default"
TARGET="${TARGET_PLATFORM:-}"
OUT="${RUNNER_TEMP:+${RUNNER_TEMP}/fission180-pivy}"
OUT="${OUT:-${REPO}/.fission180-cache/pivy-pc}"
while [ $# -gt 0 ]; do
    case "$1" in
        --env) ENV_DIR="$2"; shift 2 ;;
        --target) TARGET="$2"; shift 2 ;;
        --out) OUT="$2"; shift 2 ;;
        *) echo "[Fission 180] pivy: unknown argument: $1" >&2; exit 2 ;;
    esac
done
if [ -z "${TARGET}" ]; then
    case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) TARGET="win-64" ;; *) TARGET="linux-64" ;; esac
fi
# Git Bash on Windows: RUNNER_TEMP is D:\a\_temp; one path style (/d/a/_temp) for bash's globs below
# (Git Bash hands such paths to Windows programs as D:\a\_temp\...)
if command -v cygpath >/dev/null 2>&1; then OUT="$(cygpath -u "${OUT}")"; fi

log() { echo "[Fission 180] pivy: $*"; }
fail() { log "FAILED: $*"; exit 1; }

[ -d "${ENV_DIR}/conda-meta" ] || fail "no FreeCAD environment at ${ENV_DIR} (pixi install first)"
ENV_DIR="$(cd "${ENV_DIR}" && pwd)"
if [ -x "${ENV_DIR}/python.exe" ]; then ENV_PY="${ENV_DIR}/python.exe"; else ENV_PY="${ENV_DIR}/bin/python"; fi
[ -x "${ENV_PY}" ] || fail "no Python in ${ENV_DIR}"
if [ -n "${F180_RATTLER_BUILD:-}" ]; then
    RB=("${F180_RATTLER_BUILD}")
else
    command -v pixi >/dev/null || fail "pixi is not on the PATH (or set F180_RATTLER_BUILD)"
    RB=(pixi exec --spec "rattler-build==${RATTLER_BUILD_VERSION}" -- rattler-build)
fi
mkdir -p "${OUT}"
t0="$(date +%s)"

# 1. pins
"${ENV_PY}" -I "${HERE}/pivy_into_env.py" pins --env "${ENV_DIR}" \
    --freecad-recipe "${REPO}/package/rattler-build/recipe.yaml" > "${OUT}/pins.yaml" || fail "pins"
log "built against the FreeCAD environment's own builds (${OUT}/pins.yaml):"
grep -v '^#' "${OUT}/pins.yaml" | paste -sd' ' | sed 's/^/    /'

# 2. build and test (a fresh output folder: rattler-build would skip nothing, but the package found
# below must be this build's)
rm -rf "${OUT}/output" "${OUT}/recipe"
RECIPE="${HERE}/recipe.yaml"
if [ -n "${F180_PIVY_SOURCE_URL:-}" ]; then
    cp -R "${HERE}" "${OUT}/recipe"
    sed -i.orig "s|^  url: https://github.com/.*|  url: ${F180_PIVY_SOURCE_URL}|" "${OUT}/recipe/recipe.yaml"
    grep -q "^  url: ${F180_PIVY_SOURCE_URL}$" "${OUT}/recipe/recipe.yaml" || fail "could not set the source URL"
    RECIPE="${OUT}/recipe/recipe.yaml"
    log "source: ${F180_PIVY_SOURCE_URL} (F180_PIVY_SOURCE_URL; the sha256 is still the recipe's)"
fi
log "rattler-build ${RATTLER_BUILD_VERSION}: pivy 0.6.9 + the two fixes for ${TARGET} (about 5-15 minutes)"
"${RB[@]}" build --recipe "${RECIPE}" --variant-config "${OUT}/pins.yaml" \
    --channel conda-forge --target-platform "${TARGET}" --output-dir "${OUT}/output" \
    --package-format tar-bz2 --test native --log-style plain \
    || fail "rattler-build (the log above says where); the build keeps conda-forge's pivy"
shopt -s nullglob
pkgs=("${OUT}/output/${TARGET}"/pivy-0.6.9-*_fission180.tar.bz2)
shopt -u nullglob
[ "${#pkgs[@]}" = 1 ] || fail "expected one pivy package in ${OUT}/output/${TARGET}, found ${#pkgs[@]}"
log "package: ${pkgs[0]} ($(wc -c < "${pkgs[0]}") bytes)"

# 3. into FreeCAD's environment
"${ENV_PY}" -I "${HERE}/pivy_into_env.py" install --env "${ENV_DIR}" --package "${pkgs[0]}" \
    || fail "putting it into ${ENV_DIR}; the build keeps conda-forge's pivy"

# 4. checked with the environment's own Python; conda-forge's pivy back if not right
if "${ENV_PY}" -I "${HERE}/check_pivy.py" --installed; then
    "${ENV_PY}" -I "${HERE}/pivy_into_env.py" finish --env "${ENV_DIR}"
else
    "${ENV_PY}" -I "${HERE}/pivy_into_env.py" undo --env "${ENV_DIR}" || true
    fail "check_pivy.py in ${ENV_DIR}; conda-forge's pivy is back"
fi
log "done in $(( $(date +%s) - t0 )) s: FreeCAD's environment has pivy with Fission 180's two fixes"
