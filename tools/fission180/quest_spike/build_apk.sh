#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 Quest spike (W1): the graphics test app for the Quest, built here with the NDK.
#   tools/fission180/quest_spike/build_apk.sh
# -> .fission180-cache/quest-spike/fission180-quest-graphics-test.apk (arm64-v8a, API 29+, debug-signed)
#
# 1. gl4es for Android (NOEGL, NO_INIT_CONSTRUCTOR, F180_GL_NAMES, logcat) -> libgl4es_f180.so and its
#    f180_gl_names.h (must equal the Linux build's: the same pinned source and patch)
# 2. Coin 4.0.9 + patch, compiled with that header -> libCoin.so
# 3. the app (NativeActivity: xr_app.cpp, spike_scene.cpp, f180_gles.cpp, main_android.cpp)
# 4. Khronos' OpenXR loader for Android 1.1.49 (Maven Central AAR, sha256 pinned)
# 5. APK: aapt2 (manifest + assets/scenes/*.iv), the five libraries, zipalign, apksigner (a debug key
#    kept in .fission180-cache/quest-spike/debug.keystore), then checked (check_apk below)
# Designs: .fission180-cache/quest-spike/scenes/*.iv (export_scenes.py); more can be pushed to the
# headset later (adb push X.iv /sdcard/Android/data/org.fission180.questspike/files/scenes/).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../../.." && pwd)"
# shellcheck source=../android/deps/common.sh
source "${REPO}/tools/fission180/android/deps/common.sh"
CACHE="${REPO}/.fission180-cache/quest-spike"
OUT="${CACHE}/build/android"
LOCK="${F180_ANDROID}/build.lock"
BUILD_TOOLS="${ANDROID_HOME}/build-tools/34.0.0"
ANDROID_JAR="${ANDROID_HOME}/platforms/android-32/android.jar"
NM="${F180_LLVM}/bin/llvm-nm"
READELF="${F180_LLVM}/bin/llvm-readelf"
STRIP="${F180_LLVM}/bin/llvm-strip"
APK="${CACHE}/fission180-quest-graphics-test.apk"
mkdir -p "${OUT}"
"${HERE}/fetch_sources.sh"

f180_log "gl4es (Android arm64)"
rm -rf "${OUT}/gl4es" && mkdir -p "${OUT}/gl4es"
cp -r "${CACHE}/src/gl4es" "${OUT}/gl4es/src"
cmake -S "${OUT}/gl4es/src" -B "${OUT}/gl4es/b" "${F180_CMAKE_ARGS[@]}" -DCMAKE_INSTALL_PREFIX="${OUT}/prefix" \
    -DNOX11=ON -DNOEGL=ON -DNO_INIT_CONSTRUCTOR=ON -DF180_GL_NAMES=ON -DUSE_ANDROID_LOG=ON \
    > "${OUT}/gl4es.cmake.log"
f180_locked ninja -C "${OUT}/gl4es/b" -j"${F180_JOBS}" > "${OUT}/gl4es.build.log"
GL4ES_LIB="${OUT}/gl4es/src/lib/libgl4es_f180.so"
"${HERE}/make_gl_names.sh" "${GL4ES_LIB}" "${NM}" "${OUT}/f180_gl_names.h"
LINUX_NAMES="${CACHE}/build/linux/f180_gl_names.h"
if [ -f "${LINUX_NAMES}" ] && ! cmp -s "${LINUX_NAMES}" "${OUT}/f180_gl_names.h"; then
    f180_log "note: the Android and Linux gl4es export different GL names:"
    diff "${LINUX_NAMES}" "${OUT}/f180_gl_names.h" | head -20 || true
fi

f180_log "Coin (Android arm64)"
cmake -S "${CACHE}/src/coin" -B "${OUT}/coin" "${F180_CMAKE_ARGS[@]}" -DCMAKE_INSTALL_PREFIX="${OUT}/prefix" \
    -DCOIN_BUILD_TESTS=OFF -DCOIN_BUILD_DOCUMENTATION=OFF -DCOIN_BUILD_GLX=OFF -DCOIN_BUILD_EGL=OFF \
    -DGLU_RUNTIME_LINKING=OFF -DHAVE_SOUND=OFF -DCOIN_HAVE_JAVASCRIPT=OFF \
    -DOpenGL_GL_PREFERENCE=LEGACY -DOPENGL_INCLUDE_DIR="${OUT}/gl4es/src/include" -DOPENGL_gl_LIBRARY="${GL4ES_LIB}" \
    -DCMAKE_C_FLAGS="-include ${OUT}/f180_gl_names.h -idirafter ${OUT}/gl4es/src/include -DCOIN_GL4ES" \
    -DCMAKE_CXX_FLAGS="-include ${OUT}/f180_gl_names.h -idirafter ${OUT}/gl4es/src/include -DCOIN_GL4ES" \
    > "${OUT}/coin.cmake.log"
# (-idirafter: the NDK has no GL/gl.h, so Coin's configure check must find gl4es' one; last, so
#  gl4es' own old EGL headers never hide the NDK's)
f180_locked ninja -C "${OUT}/coin" -j"${F180_JOBS}" install > "${OUT}/coin.build.log"

f180_log "OpenXR loader for Android 1.1.49"
AAR="${CACHE}/dl/openxr_loader_for_android-1.1.49.aar"
f180_fetch "https://repo1.maven.org/maven2/org/khronos/openxr/openxr_loader_for_android/1.1.49/openxr_loader_for_android-1.1.49.aar" \
    "${AAR}" 9a731db8a21bfc5c4be47c8862a508a2e4db3d7167062dc65683cedf7563f0cd
rm -rf "${OUT}/openxr" && mkdir -p "${OUT}/openxr/lib"
unzip -q -o -j "${AAR}" "jni/arm64-v8a/libopenxr_loader.so" -d "${OUT}/openxr/lib"

f180_log "the app (Android arm64)"
cmake -S "${HERE}" -B "${OUT}/spike" "${F180_CMAKE_ARGS[@]}" -DF180_SPIKE_PLATFORM=android \
    -DF180_GL4ES_DIR="${OUT}/gl4es/src" -DF180_GL_NAMES_H="${OUT}/f180_gl_names.h" -DF180_COIN_GL4ES="${OUT}/prefix" \
    -DF180_OPENXR_SDK="${REPO}/src/3rdParty/OpenXR-SDK" -DF180_OPENXR_ANDROID="${OUT}/openxr" > "${OUT}/spike.cmake.log"
ninja -C "${OUT}/spike" -j"${F180_JOBS}" > "${OUT}/spike.build.log"

f180_log "the APK"
STAGE="${OUT}/apk"
rm -rf "${STAGE}" && mkdir -p "${STAGE}/lib/arm64-v8a" "${STAGE}/assets/scenes"
for lib in "${OUT}/spike/libfission180quest.so" "${OUT}/prefix/lib/libCoin.so" "${GL4ES_LIB}" \
    "${OUT}/openxr/lib/libopenxr_loader.so" "${F180_LLVM}/sysroot/usr/lib/aarch64-linux-android/libc++_shared.so"; do
    cp "${lib}" "${STAGE}/lib/arm64-v8a/"
done
"${STRIP}" --strip-unneeded "${STAGE}"/lib/arm64-v8a/*.so
cp "${CACHE}"/scenes/*.iv "${STAGE}/assets/scenes/" 2>/dev/null || f180_log "no designs in ${CACHE}/scenes (export_scenes.py)"
"${BUILD_TOOLS}/aapt2" link -o "${STAGE}/base.apk" --manifest "${HERE}/android/AndroidManifest.xml" \
    -I "${ANDROID_JAR}" -A "${STAGE}/assets" --min-sdk-version 29 --target-sdk-version 32
(cd "${STAGE}" && zip -q -r base.apk lib)
"${BUILD_TOOLS}/zipalign" -p -f 4 "${STAGE}/base.apk" "${STAGE}/aligned.apk"
KEYSTORE="${CACHE}/debug.keystore"
if [ ! -f "${KEYSTORE}" ]; then
    keytool -genkeypair -keystore "${KEYSTORE}" -storepass android -keypass android -alias fission180debug \
        -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=Fission 180 debug" >/dev/null 2>&1
fi
"${BUILD_TOOLS}/apksigner" sign --ks "${KEYSTORE}" --ks-pass pass:android --key-pass pass:android \
    --out "${APK}" "${STAGE}/aligned.apk"
f180_log "built ${APK} ($(du -h "${APK}" | cut -f1))"
"${HERE}/check_apk.sh" "${APK}"
