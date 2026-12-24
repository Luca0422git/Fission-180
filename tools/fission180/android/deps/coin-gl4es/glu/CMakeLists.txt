# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: GLU as libGLU_f180.so, built by W1's linking model
# (docs/fission180/quest-native/gl4es-proof.md section 4). Driven by ../build.sh; not a standalone
# project. Source: ptitSeb's Android port of Mesa GLU 9.0.0 (SGI GLU 1.3: libutil, libtess,
# libnurbs), the same code family as the desktop's libglu 9.0.3 (pixi.lock).
#
# What makes it different from a normal GLU:
#   - every file is compiled with -include f180_gl_names.h, so each GL call GLU makes is one of gl4es'
#     f180_ functions (libgl4es_f180.so), never a name another library (Android's libGLESv2) could answer;
#   - the same header renames GLU's own API (gluNewTess -> f180_gluNewTess), and the version script
#     exports only f180_glu* names: Coin, FreeCAD and pivy, compiled with that header, call GLU only
#     through names nothing else in the process defines (the gate: no plain gl*/glX*/glu* imports);
#   - the GL headers are gl4es' (GLU's bundled copies of Mesa's gl.h and glext.h are not on the
#     include path: only gluos.h is taken from src/include).
#
# Inputs (from build.sh):
#   GLU_SOURCE_DIR       the GLU tree (include/GL/glu.h, src/...)
#   F180_GL_NAMES_H      the rename header (gl4es' GL names + GLU's names)
#   F180_GL4ES_INCLUDE   gl4es' installed headers (GL/gl.h, GL/glext.h, ...)
#   F180_GL4ES_LIBRARY   libgl4es_f180.so
cmake_minimum_required(VERSION 3.22)
project(Fission180GLU C CXX)

foreach(_v GLU_SOURCE_DIR F180_GL_NAMES_H F180_GL4ES_INCLUDE F180_GL4ES_LIBRARY)
    if(NOT EXISTS "${${_v}}")
        message(FATAL_ERROR "[Fission 180] GLU: ${_v} (${${_v}}) does not exist")
    endif()
endforeach()

set(S "${GLU_SOURCE_DIR}/src")
# The source list of GLU's own Makefile.am (libGLU_la_SOURCES), in its order.
set(GLU_SOURCES
    ${S}/libutil/error.c ${S}/libutil/glue.c ${S}/libutil/mipmap.c ${S}/libutil/project.c
    ${S}/libutil/quad.c ${S}/libutil/registry.c
    ${S}/libtess/dict.c ${S}/libtess/geom.c ${S}/libtess/memalloc.c ${S}/libtess/mesh.c
    ${S}/libtess/normal.c ${S}/libtess/priorityq.c ${S}/libtess/render.c ${S}/libtess/sweep.c
    ${S}/libtess/tess.c ${S}/libtess/tessmono.c
    ${S}/libnurbs/interface/bezierEval.cc ${S}/libnurbs/interface/bezierPatch.cc
    ${S}/libnurbs/interface/bezierPatchMesh.cc ${S}/libnurbs/interface/glcurveval.cc
    ${S}/libnurbs/interface/glinterface.cc ${S}/libnurbs/interface/glrenderer.cc
    ${S}/libnurbs/interface/glsurfeval.cc ${S}/libnurbs/interface/incurveeval.cc
    ${S}/libnurbs/interface/insurfeval.cc
    ${S}/libnurbs/internals/arc.cc ${S}/libnurbs/internals/arcsorter.cc
    ${S}/libnurbs/internals/arctess.cc ${S}/libnurbs/internals/backend.cc
    ${S}/libnurbs/internals/basiccrveval.cc ${S}/libnurbs/internals/basicsurfeval.cc
    ${S}/libnurbs/internals/bin.cc ${S}/libnurbs/internals/bufpool.cc
    ${S}/libnurbs/internals/cachingeval.cc ${S}/libnurbs/internals/ccw.cc
    ${S}/libnurbs/internals/coveandtiler.cc ${S}/libnurbs/internals/curve.cc
    ${S}/libnurbs/internals/curvelist.cc ${S}/libnurbs/internals/curvesub.cc
    ${S}/libnurbs/internals/dataTransform.cc ${S}/libnurbs/internals/displaylist.cc
    ${S}/libnurbs/internals/flist.cc ${S}/libnurbs/internals/flistsorter.cc
    ${S}/libnurbs/internals/hull.cc ${S}/libnurbs/internals/intersect.cc
    ${S}/libnurbs/internals/knotvector.cc ${S}/libnurbs/internals/mapdesc.cc
    ${S}/libnurbs/internals/mapdescv.cc ${S}/libnurbs/internals/maplist.cc
    ${S}/libnurbs/internals/mesher.cc ${S}/libnurbs/internals/monoTriangulationBackend.cc
    ${S}/libnurbs/internals/monotonizer.cc ${S}/libnurbs/internals/mycode.cc
    ${S}/libnurbs/internals/nurbsinterfac.cc ${S}/libnurbs/internals/nurbstess.cc
    ${S}/libnurbs/internals/patch.cc ${S}/libnurbs/internals/patchlist.cc
    ${S}/libnurbs/internals/quilt.cc ${S}/libnurbs/internals/reader.cc
    ${S}/libnurbs/internals/renderhints.cc ${S}/libnurbs/internals/slicer.cc
    ${S}/libnurbs/internals/sorter.cc ${S}/libnurbs/internals/splitarcs.cc
    ${S}/libnurbs/internals/subdivider.cc ${S}/libnurbs/internals/tobezier.cc
    ${S}/libnurbs/internals/trimline.cc ${S}/libnurbs/internals/trimregion.cc
    ${S}/libnurbs/internals/trimvertpool.cc ${S}/libnurbs/internals/uarray.cc
    ${S}/libnurbs/internals/varray.cc
    ${S}/libnurbs/nurbtess/directedLine.cc ${S}/libnurbs/nurbtess/gridWrap.cc
    ${S}/libnurbs/nurbtess/monoChain.cc ${S}/libnurbs/nurbtess/monoPolyPart.cc
    ${S}/libnurbs/nurbtess/monoTriangulation.cc ${S}/libnurbs/nurbtess/partitionX.cc
    ${S}/libnurbs/nurbtess/partitionY.cc ${S}/libnurbs/nurbtess/polyDBG.cc
    ${S}/libnurbs/nurbtess/polyUtil.cc ${S}/libnurbs/nurbtess/primitiveStream.cc
    ${S}/libnurbs/nurbtess/quicksort.cc ${S}/libnurbs/nurbtess/rectBlock.cc
    ${S}/libnurbs/nurbtess/sampleComp.cc ${S}/libnurbs/nurbtess/sampleCompBot.cc
    ${S}/libnurbs/nurbtess/sampleCompRight.cc ${S}/libnurbs/nurbtess/sampleCompTop.cc
    ${S}/libnurbs/nurbtess/sampleMonoPoly.cc ${S}/libnurbs/nurbtess/sampledLine.cc
    ${S}/libnurbs/nurbtess/searchTree.cc
)

# gluos.h alone (src/include also holds GLU's own copies of gl.h and glext.h, which must not be used).
configure_file("${S}/include/gluos.h" "${CMAKE_CURRENT_BINARY_DIR}/private/gluos.h" COPYONLY)

add_library(GLU_f180 SHARED ${GLU_SOURCES})
set_target_properties(GLU_f180 PROPERTIES
    OUTPUT_NAME GLU_f180          # libGLU_f180.so; no VERSION/SOVERSION: SONAME = file name (Android)
    C_STANDARD 99 C_EXTENSIONS ON
    # libnurbs is C++98 code (it uses `register`, an error from C++17 on)
    CXX_STANDARD 98 CXX_EXTENSIONS ON
    C_VISIBILITY_PRESET hidden CXX_VISIBILITY_PRESET hidden)
target_include_directories(GLU_f180 PRIVATE
    "${GLU_SOURCE_DIR}/include"
    "${CMAKE_CURRENT_BINARY_DIR}/private"
    "${S}/libnurbs/internals" "${S}/libnurbs/interface" "${S}/libnurbs/nurbtess")
# LIBRARYBUILD: as GLU's Makefile.am. -fsigned-char: as the Android port's Android.mk (ARM's plain
# char is unsigned; this code was written and tested where it is signed).
target_compile_definitions(GLU_f180 PRIVATE LIBRARYBUILD F180_GL4ES)
target_compile_options(GLU_f180 PRIVATE
    "SHELL:-include ${F180_GL_NAMES_H}" "SHELL:-idirafter ${F180_GL4ES_INCLUDE}" -fsigned-char)
target_link_libraries(GLU_f180 PRIVATE "${F180_GL4ES_LIBRARY}" m)
# Exports: only the renamed API (Mesa's libGLU does the same with -export-symbols-regex '^glu').
target_link_options(GLU_f180 PRIVATE
    "LINKER:--version-script=${CMAKE_CURRENT_SOURCE_DIR}/glu_f180.map" "LINKER:--no-undefined")
set_property(TARGET GLU_f180 APPEND PROPERTY LINK_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/glu_f180.map")

install(TARGETS GLU_f180 LIBRARY DESTINATION lib)
# Next to gl4es' GL/gl.h (glu.h includes <GL/gl.h>): one folder for every GL header.
install(FILES "${GLU_SOURCE_DIR}/include/GL/glu.h" "${GLU_SOURCE_DIR}/include/GL/glu_mangle.h"
        DESTINATION include/gl4es/GL)
