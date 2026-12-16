# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 VR for Android: the GL-symbol gate (docs/fission180/quest-native/gl4es-proof.md,
# section 4, rule 4), run after every Android link of Fission180XR (CMakeLists.txt):
#   cmake -DNM=<llvm-nm> -DLIBRARY=<Fission180XR.so> -P android_gl_gate.cmake
# Fails when the library imports a plain gl* / glX* / glu* name: on the Quest such a call would
# reach Android's own OpenGL ES (or nothing) instead of gl4es, silently drawing wrong. Every GL
# call must be gl4es' f180_ name (f180_gl_names.h); the real OpenGL ES functions are looked up
# at run time (xr_android.cpp), never imported.
execute_process(COMMAND ${NM} -D --undefined-only ${LIBRARY}
                OUTPUT_VARIABLE _imports RESULT_VARIABLE _status)
if(NOT _status EQUAL 0)
    message(FATAL_ERROR "[Fission 180] GL gate: ${NM} could not read ${LIBRARY}")
endif()
string(REGEX MATCHALL "[ \t](gl[A-Z][A-Za-z0-9_]*|glX[A-Za-z0-9_]*|glu[A-Z][A-Za-z0-9_]*)" _plain "${_imports}")
if(_plain)
    string(REPLACE ";" "," _plain "${_plain}")
    message(FATAL_ERROR "[Fission 180] GL gate: ${LIBRARY} imports plain GL names (compile it with f180_gl_names.h):${_plain}")
endif()
string(REGEX MATCHALL "f180_gl[A-Za-z0-9_]*" _gl4es "${_imports}")
list(LENGTH _gl4es _count)
message(STATUS "[Fission 180] GL gate: ${LIBRARY}: no plain GL imports, ${_count} gl4es (f180_) imports")
