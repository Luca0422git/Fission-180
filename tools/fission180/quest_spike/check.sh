#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 Quest spike (W1): the checks that run here (no headset).
#   tools/fission180/quest_spike/check.sh [--build]
# 1. Coin through gl4es on OpenGL ES (Mesa) draws the test designs like Coin on desktop OpenGL:
#    every picture's drawn area the same (overlap >= 0.999) and at most 0.1 % of its pixels off by
#    more than 32 levels, except the known design z-fight below
# 2. the trap stays a trap: attaching an outside texture through gl4es fails (so nobody "simplifies"
#    the real attach away)
# 3. no plain GL name is imported by the gl4es-built libraries and programs
# 4. the headset app on Monado (simulated headset, null compositor): frames drawn, the left eye shows
#    the design
# --build first runs make_scenes.sh (if needed) and build_linux.sh. The APK: build_apk.sh / check_apk.sh.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../../.." && pwd)"
CACHE="${REPO}/.fission180-cache/quest-spike"
B="${CACHE}/build/linux"
OUT="${CACHE}/check"
FAILED=()
if [ "${1:-}" = "--build" ]; then
    ls "${CACHE}"/scenes/*.iv >/dev/null 2>&1 || "${HERE}/make_scenes.sh" || exit 1
    "${HERE}/build_linux.sh" || exit 1
fi
SCENES=("${CACHE}"/scenes/*.iv)
rm -rf "${OUT}" && mkdir -p "${OUT}/desktop" "${OUT}/gl4es" "${OUT}/naive"

echo "[Fission 180] quest check: 1. pictures, desktop OpenGL against gl4es"
"${B}/spike/render_check_desktop" "${OUT}/desktop" 768 "${SCENES[@]}" > "${OUT}/desktop.log" 2>&1 || FAILED+=("render_check_desktop")
"${B}/spike/render_check_gl4es" "${OUT}/gl4es" 768 "${SCENES[@]}" > "${OUT}/gl4es.log" 2>&1 || FAILED+=("render_check_gl4es")
python3 "${HERE}/compare.py" "${OUT}/desktop" "${OUT}/gl4es" "${OUT}/compare" > "${OUT}/compare.log"
python3 - "${OUT}/compare/compare.json" <<'PY' || FAILED+=("pictures differ")
import json, sys
# EngineBlock seen from the top: two different objects have faces at exactly z = 110 mm with the
# same polygon offset; which one shows is undefined in OpenGL (FreeCAD can flicker between them
# too). Lifted or lowered 0.5 mm, both renderers agree (docs/fission180/quest-native/gl4es-proof.md).
KNOWN = {"EngineBlock-top.png"}
bad = []
for r in json.load(open(sys.argv[1])):
    if r.get("missing"):
        bad.append(r["picture"] + " missing")
        continue
    share = r["pixels_over_32"] / r["pixels"]
    ok = r["drawn_iou"] >= 0.999 and (share <= 0.001 or r["picture"] in KNOWN)
    print("    %-30s overlap %.5f, off by >32: %5d pixels (%.3f %%) %s" % (
        r["picture"], r["drawn_iou"], r["pixels_over_32"], 100 * share,
        "ok" if ok else "DIFFERENT") + ("  (known: coplanar faces in the design)" if r["picture"] in KNOWN else ""))
    if not ok:
        bad.append(r["picture"])
sys.exit(1 if bad else 0)
PY

echo "[Fission 180] quest check: 2. the trap (attaching through gl4es) still fails"
if "${B}/spike/render_check_gl4es" "${OUT}/naive" 128 --naive "${SCENES[0]}" > "${OUT}/naive.log" 2>&1; then
    FAILED+=("the naive attach worked: re-check f180_gles.h's reasoning")
else
    grep -ao "framebuffer incomplete.*" "${OUT}/naive.log" | sed 's/^/    /'
fi

echo "[Fission 180] quest check: 3. no plain GL names imported"
for f in "${B}/prefix-gl4es/lib/libCoin.so" "${B}/spike/render_check_gl4es" "${B}/spike/fission180quest" "${B}/gl4es/src/lib/libgl4es_f180.so"; do
    plain="$(nm -D --undefined-only "${f}" 2>/dev/null | awk '{print $NF}' | grep -E '^(gl|glX|glu)[A-Z]' | tr '\n' ' ')"
    echo "    $(basename "${f}"): ${plain:-none}"
    [ -z "${plain}" ] || FAILED+=("$(basename "${f}") imports ${plain}")
done

echo "[Fission 180] quest check: 4. the headset app on Monado"
export XDG_RUNTIME_DIR="${OUT}/run"
mkdir -p "${XDG_RUNTIME_DIR}" && chmod 700 "${XDG_RUNTIME_DIR}"
mkfifo "${XDG_RUNTIME_DIR}/monado-stdin"
XRT_COMPOSITOR_NULL=1 SIMULATED_ENABLE=1 XRT_LOG=warning monado-service < "${XDG_RUNTIME_DIR}/monado-stdin" \
    > "${OUT}/monado.log" 2>&1 &
MONADO=$!
exec 9> "${XDG_RUNTIME_DIR}/monado-stdin"  # (held open: no end of input for Monado)
for _ in $(seq 1 100); do  # (until its socket is there, at most 20 s)
    [ -S "${XDG_RUNTIME_DIR}/monado_comp_ipc" ] && break
    timeout 0.2 tail -f /dev/null 2>/dev/null
done
mkdir -p "${OUT}/xr"
if XR_RUNTIME_JSON="${XR_RUNTIME_JSON:-/usr/share/openxr/1/openxr_monado.json}" OXR_VIEWPORT_SCALE_PERCENTAGE=200 \
    timeout 180 "${B}/spike/fission180quest" "${OUT}/xr" 90 4 "${SCENES[@]}" > "${OUT}/xr.log" 2>&1; then
    grep -a "\[Fission 180\]" "${OUT}/xr.log" | grep -v "session state" | sed 's/^/    /'
    python3 - "${OUT}/xr/left-eye.png" <<'PY' || FAILED+=("the left eye shows no design")
import sys
import numpy as np
from PIL import Image
a = np.asarray(Image.open(sys.argv[1]).convert("RGB")).astype(int)
bg = np.array([round(0.10 * 255), round(0.11 * 255), round(0.13 * 255)])
drawn = (np.abs(a - bg).sum(axis=2) > 12).mean()
print("    left eye: %.1f %% of the picture drawn" % (100 * drawn))
sys.exit(0 if drawn > 0.02 else 1)
PY
else
    tail -20 "${OUT}/xr.log"
    FAILED+=("the headset app on Monado")
fi
exec 9>&-
kill "${MONADO}" 2>/dev/null
wait "${MONADO}" 2>/dev/null

if [ ${#FAILED[@]} -eq 0 ]; then
    echo "[Fission 180] quest check: passed"
else
    printf '[Fission 180] quest check: FAILED: %s\n' "${FAILED[@]}"
    exit 1
fi
