# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: initial cache for a GL-calling Android build (FreeCAD, pivy, Fission180XR):
#     cmake -C <prefix>/lib/cmake/Fission180GL4ES/Fission180GL4ES-OpenGL.cmake ...
# CMake's FindOpenGL (FreeCAD's cMake/FreeCAD_Helpers/SetupOpenGL.cmake, which stops without GLU;
# Coin) then takes gl4es as "the OpenGL library" and libGLU_f180.so as GLU, instead of searching
# (the NDK has no desktop GL and no GLU). Installed by tools/fission180/android/deps/coin-gl4es/build.sh.
#
# It does not touch CMAKE_C_FLAGS / CMAKE_CXX_FLAGS (a -D on the command line would replace them):
# add ${FISSION180_GL4ES_FLAGS} to them yourself, or link Fission180::gl4es
# (find_package(Fission180GL4ES)), whose usage requirements carry the same flags.
# Paths are computed from this file's location (the prefix can move).

get_filename_component(_f180_p "${CMAKE_CURRENT_LIST_DIR}/../../.." ABSOLUTE)

set(OpenGL_GL_PREFERENCE "LEGACY" CACHE STRING
    "[Fission 180] one legacy libGL: gl4es (libgl4es_f180.so)")
set(OPENGL_INCLUDE_DIR "${_f180_p}/include/gl4es" CACHE PATH
    "[Fission 180] gl4es' GL headers (GL/gl.h, GL/glext.h, GL/glu.h)")
set(OPENGL_gl_LIBRARY "${_f180_p}/lib/libgl4es_f180.so" CACHE FILEPATH
    "[Fission 180] gl4es, exporting only f180_gl* names")
set(OPENGL_glu_LIBRARY "${_f180_p}/lib/libGLU_f180.so" CACHE FILEPATH
    "[Fission 180] GLU on gl4es, exporting only f180_glu* names")
# CMake 3.29 and later count GLU as found only with its header folder too (FindOpenGL: GLU needs
# OPENGL_GLU_INCLUDE_DIR; it cannot search for it under the Android toolchain): without this line
# FreeCAD's SetupOpenGL stops with "GLU library not found" (the home server's CMake 3.31, 2026-12-17).
set(OPENGL_GLU_INCLUDE_DIR "${_f180_p}/include/gl4es" CACHE PATH
    "[Fission 180] gl4es' GL/glu.h")
set(FISSION180_GL4ES_FLAGS
    "-include ${_f180_p}/include/f180_gl_names.h -idirafter ${_f180_p}/include/gl4es -DF180_GL4ES"
    CACHE STRING "[Fission 180] compile flags every file of a GL-calling library needs")
set(Fission180GL4ES_DIR "${CMAKE_CURRENT_LIST_DIR}" CACHE PATH "[Fission 180] find_package(Fission180GL4ES)")

unset(_f180_p)
