# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: OpenGL for every library that calls GL (Coin, FreeCAD's GUI modules, pivy,
# Fission180XR), by W1's linking model (docs/fission180/quest-native/gl4es-proof.md section 4).
# Installed by tools/fission180/android/deps/coin-gl4es/build.sh into
# <prefix>/lib/cmake/Fission180GL4ES/; found with
#     find_package(Fission180GL4ES CONFIG REQUIRED)        (CMAKE_PREFIX_PATH = <prefix>)
#
# The rule, in short: every C/C++ file of a GL-calling library is compiled with
#     -include <prefix>/include/f180_gl_names.h -idirafter <prefix>/include/gl4es
# (each glFoo/gluFoo call becomes f180_glFoo/f180_gluFoo, which only libgl4es_f180.so /
# libGLU_f180.so define) and the library is linked to libgl4es_f180.so (and libGLU_f180.so if it
# calls GLU). Run-time lookups by name go to gl4es_GetProcAddress (gl4esinit.h) only.
# Gate on what you build: llvm-nm -D --undefined-only shows no plain gl*/glX*/glu* name.
#
# Provides
#   Fission180::gl4es   imported libgl4es_f180.so; its usage requirements are the compile options
#                       above and the definition F180_GL4ES (so linking it is all a target needs)
#   Fission180::GLU     imported libGLU_f180.so (links Fission180::gl4es)
#   fission180_use_gl4es(<target> [PRIVATE|PUBLIC|INTERFACE])
#                       links Fission180::GLU (and so gl4es) with that keyword; for targets that use
#                       the keyword-less target_link_libraries signature (FreeCAD's do), link
#                       Fission180::GLU yourself or use the variables below.
#   Fission180GL4ES_COMPILE_FLAGS  "-include ... -idirafter ... -DF180_GL4ES" (for CMAKE_C_FLAGS /
#                                  CMAKE_CXX_FLAGS of a whole GL-calling build, as W3's FreeCAD build)
#   Fission180GL4ES_GL_NAMES_H     <prefix>/include/f180_gl_names.h
#   Fission180GL4ES_INCLUDE_DIR    <prefix>/include/gl4es (GL/gl.h, GL/glext.h, GL/glu.h, gl4esinit.h)
#   Fission180GL4ES_LIBRARY        <prefix>/lib/libgl4es_f180.so
#   Fission180GL4ES_GLU_LIBRARY    <prefix>/lib/libGLU_f180.so
#   Fission180GL4ES_OPENGL_CACHE   the file to give `cmake -C` so FindOpenGL (FreeCAD's
#                                  SetupOpenGL.cmake, Coin) finds gl4es and this GLU
# Everything is computed from this file's location: the prefix can move.

get_filename_component(_f180_gl4es_prefix "${CMAKE_CURRENT_LIST_DIR}/../../.." ABSOLUTE)

set(Fission180GL4ES_GL_NAMES_H "${_f180_gl4es_prefix}/include/f180_gl_names.h")
set(Fission180GL4ES_INCLUDE_DIR "${_f180_gl4es_prefix}/include/gl4es")
set(Fission180GL4ES_LIBRARY "${_f180_gl4es_prefix}/lib/libgl4es_f180.so")
set(Fission180GL4ES_GLU_LIBRARY "${_f180_gl4es_prefix}/lib/libGLU_f180.so")
set(Fission180GL4ES_OPENGL_CACHE "${CMAKE_CURRENT_LIST_DIR}/Fission180GL4ES-OpenGL.cmake")
set(Fission180GL4ES_COMPILE_FLAGS
    "-include ${Fission180GL4ES_GL_NAMES_H} -idirafter ${Fission180GL4ES_INCLUDE_DIR} -DF180_GL4ES")

set(Fission180GL4ES_FOUND TRUE)
foreach(_f180_file "${Fission180GL4ES_GL_NAMES_H}" "${Fission180GL4ES_INCLUDE_DIR}/GL/gl.h"
        "${Fission180GL4ES_INCLUDE_DIR}/GL/glu.h" "${Fission180GL4ES_INCLUDE_DIR}/gl4esinit.h"
        "${Fission180GL4ES_LIBRARY}" "${Fission180GL4ES_GLU_LIBRARY}")
    if(NOT EXISTS "${_f180_file}")
        set(Fission180GL4ES_FOUND FALSE)
        set(Fission180GL4ES_NOT_FOUND_MESSAGE "[Fission 180] missing ${_f180_file} (run deps/coin-gl4es/build.sh)")
        break()
    endif()
endforeach()

if(Fission180GL4ES_FOUND)
    if(NOT TARGET Fission180::gl4es)
        add_library(Fission180::gl4es SHARED IMPORTED)
        set_target_properties(Fission180::gl4es PROPERTIES
            IMPORTED_LOCATION "${Fission180GL4ES_LIBRARY}"
            IMPORTED_SONAME "libgl4es_f180.so"
            # SHELL: keeps each option with its argument (CMake would otherwise de-duplicate a second
            # "-include" of another target away from its file)
            INTERFACE_COMPILE_OPTIONS
                "SHELL:-include ${Fission180GL4ES_GL_NAMES_H};SHELL:-idirafter ${Fission180GL4ES_INCLUDE_DIR}"
            INTERFACE_COMPILE_DEFINITIONS "F180_GL4ES")
    endif()
    if(NOT TARGET Fission180::GLU)
        add_library(Fission180::GLU SHARED IMPORTED)
        set_target_properties(Fission180::GLU PROPERTIES
            IMPORTED_LOCATION "${Fission180GL4ES_GLU_LIBRARY}"
            IMPORTED_SONAME "libGLU_f180.so"
            INTERFACE_LINK_LIBRARIES Fission180::gl4es)
    endif()
endif()

function(fission180_use_gl4es target)
    set(_scope PRIVATE)
    if(ARGC GREATER 1)
        set(_scope "${ARGV1}")
    endif()
    target_link_libraries(${target} ${_scope} Fission180::GLU)
endfunction()

unset(_f180_file)
unset(_f180_gl4es_prefix)
