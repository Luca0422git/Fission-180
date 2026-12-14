# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 VR view (experimental-vr branch): the compiled module Fission180XR.
#
# Why here and not in src/Mod/Fission180: Fission 180's quick update (patch releases) treats
# everything in src/Mod/Fission180 as Python that can be copied over an installed build, and
# tools/fission180/core_id.sh leaves that folder out of the "compiled part" id. This module is
# C++, so it lives beside it: a change here counts as a core change (a full build).
#
# Builds in two ways:
#  - inside FreeCAD's build (src/Mod/CMakeLists.txt, BUILD_FISSION180_XR): Coin, OpenGL and
#    Python come from FreeCAD's own CMake setup;
#  - standalone for the sandbox tests (tools/fission180/xr_check.sh): Coin and Python found here.
# The OpenXR loader is Khronos' (src/3rdParty/OpenXR-SDK), linked in statically.
#
# Android (the Quest, ANDROID set by the NDK's toolchain file): its own branch below, the desktop
# one unchanged. docs/fission180/quest-native/fission180xr-android.md. Inputs:
#   F180_GL4ES_DIR      gl4es' tree: include/ and lib/libgl4es_f180.so, built with F180_GL_NAMES
#                       (tools/fission180/quest_spike/build_apk.sh, step 1)
#   F180_GL_NAMES_H     the generated rename header (make_gl_names.sh), force-included everywhere
#   F180_OPENXR_ANDROID Khronos' OpenXR loader for Android: lib/libopenxr_loader.so (from its AAR)
#   Coin (compiled with the same rename header), Qt 6 Core for Android (the JavaVM and the
#   activity), Python (standalone: F180_PYTHON_INCLUDE_DIR and F180_PYTHON_LIBRARY_DIR).
# After the link, android_gl_gate.cmake fails the build if the module imports any plain
# gl* / glX* / glu* name (each GL call must be gl4es' f180_ one).

if(ANDROID)
    set(F180_GL4ES_DIR "" CACHE PATH "gl4es (include/, lib/libgl4es_f180.so) built with F180_GL_NAMES")
    set(F180_GL_NAMES_H "" CACHE FILEPATH "f180_gl_names.h for that gl4es (make_gl_names.sh)")
    set(F180_OPENXR_ANDROID "" CACHE PATH "Khronos' OpenXR loader for Android (lib/libopenxr_loader.so)")
    foreach(_f180_input F180_GL4ES_DIR F180_GL_NAMES_H F180_OPENXR_ANDROID)
        if(NOT ${_f180_input})
            message(FATAL_ERROR "Fission 180 VR for Android: set ${_f180_input} (see src/Mod/Fission180XR/CMakeLists.txt)")
        endif()
    endforeach()

    add_library(Fission180XR SHARED
        module.cpp
        xr_view.cpp
        xr_android.cpp
        xr_view.h
        xr_math.h
        xr_platform.h
        xr_android.h
    )
    set_target_properties(Fission180XR PROPERTIES CXX_STANDARD 17 CXX_STANDARD_REQUIRED ON)
    target_include_directories(Fission180XR PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/../../3rdParty/OpenXR-SDK/include)
    # Every GL name is gl4es' f180_ one; gl4es' headers last (its old EGL headers must not hide the
    # NDK's: only GL/gl.h and gl4esinit.h are wanted from it).
    target_compile_options(Fission180XR PRIVATE -include ${F180_GL_NAMES_H} -idirafter ${F180_GL4ES_DIR}/include)
    target_compile_definitions(Fission180XR PRIVATE F180_GL4ES)
    add_library(fission180_gl4es SHARED IMPORTED)
    set_target_properties(fission180_gl4es PROPERTIES IMPORTED_LOCATION ${F180_GL4ES_DIR}/lib/libgl4es_f180.so)
    add_library(fission180_openxr_loader_android SHARED IMPORTED)
    set_target_properties(fission180_openxr_loader_android PROPERTIES
        IMPORTED_LOCATION ${F180_OPENXR_ANDROID}/lib/libopenxr_loader.so)
    # (no libGLESv2/v3: the few real OpenGL ES functions are looked up privately at run time,
    #  xr_android.cpp, so a plain GL call that slipped through is a link error here)
    target_link_libraries(Fission180XR PRIVATE fission180_openxr_loader_android fission180_gl4es EGL log)
    if(NOT TARGET Qt6::Core)
        find_package(Qt6 REQUIRED COMPONENTS Core)
    endif()
    target_link_libraries(Fission180XR PRIVATE Qt6::Core)
    if(CMAKE_NM)
        add_custom_command(TARGET Fission180XR POST_BUILD
            COMMAND ${CMAKE_COMMAND} -DNM=${CMAKE_NM} -DLIBRARY=$<TARGET_FILE:Fission180XR>
                    -P ${CMAKE_CURRENT_SOURCE_DIR}/android_gl_gate.cmake
            VERBATIM)
    endif()
else()
if(NOT TARGET fission180_openxr_loader)
    add_subdirectory(${CMAKE_CURRENT_SOURCE_DIR}/../../3rdParty/OpenXR-SDK
                     ${CMAKE_CURRENT_BINARY_DIR}/OpenXR-SDK)
endif()

if(NOT TARGET OpenGL::GL)
    find_package(OpenGL REQUIRED)
endif()

add_library(Fission180XR SHARED
    module.cpp
    xr_view.cpp
    xr_view.h
    xr_math.h
    xr_platform.h
)
set_target_properties(Fission180XR PROPERTIES CXX_STANDARD 17 CXX_STANDARD_REQUIRED ON)
target_link_libraries(Fission180XR PRIVATE fission180_openxr_loader OpenGL::GL)
endif()  # ANDROID

# Coin: FreeCAD's target or variables, else (standalone) the system's.
if(TARGET Coin::Coin)
    target_link_libraries(Fission180XR PRIVATE Coin::Coin)
elseif(COIN3D_LIBRARIES)
    target_include_directories(Fission180XR SYSTEM PRIVATE ${COIN3D_INCLUDE_DIRS})
    target_link_directories(Fission180XR PRIVATE ${COIN3D_LIB_DIRS})
    target_link_libraries(Fission180XR PRIVATE ${COIN3D_LIBRARIES})
else()
    find_package(Coin REQUIRED)
    target_link_libraries(Fission180XR PRIVATE Coin::Coin)
endif()

# Linux: OpenXR's OpenGL binding goes through GLX (Xlib). Without GL/glx.h the module still
# builds and says VR is not available.
if(UNIX AND NOT APPLE AND NOT ANDROID)
    include(CheckIncludeFileCXX)
    set(CMAKE_REQUIRED_INCLUDES ${OPENGL_INCLUDE_DIR})
    check_include_file_cxx(GL/glx.h FISSION180_HAVE_GLX)
    find_package(X11 QUIET)
    if(FISSION180_HAVE_GLX AND X11_FOUND)
        target_compile_definitions(Fission180XR PRIVATE FISSION180_XR_XLIB)
        target_include_directories(Fission180XR SYSTEM PRIVATE ${X11_INCLUDE_DIR})
        target_link_libraries(Fission180XR PRIVATE ${X11_LIBRARIES})
        if(TARGET OpenGL::GLX)
            target_link_libraries(Fission180XR PRIVATE OpenGL::GLX)
        endif()
    else()
        message(STATUS "Fission 180 VR view: no GLX/X11 headers, built without VR support on this platform")
    endif()
endif()

if(FISSION180_XR_STANDALONE)
    if(ANDROID)
        # The Quest: Python 3.11 for Android's headers and libpython3.11.so. Linked by name
        # (-L, -l): Chaquopy's library has no SONAME, and linked by its path the module would
        # record the build machine's path (dependencies.md section 6.1). Android's extension
        # modules must link libpython (CPython's configure.ac; the NDK links with --no-undefined).
        set(F180_PYTHON_INCLUDE_DIR "" CACHE PATH "Python 3.11 for Android: include/python3.11")
        set(F180_PYTHON_LIBRARY_DIR "" CACHE PATH "the folder of libpython3.11.so for Android")
        set(F180_PYTHON_LIBRARY_NAME "python3.11" CACHE STRING "libpython's name (-l)")
        if(NOT F180_PYTHON_INCLUDE_DIR OR NOT F180_PYTHON_LIBRARY_DIR)
            message(FATAL_ERROR "Fission 180 VR for Android: set F180_PYTHON_INCLUDE_DIR and F180_PYTHON_LIBRARY_DIR")
        endif()
        target_include_directories(Fission180XR PRIVATE ${F180_PYTHON_INCLUDE_DIR})
        target_link_directories(Fission180XR PRIVATE ${F180_PYTHON_LIBRARY_DIR})
        target_link_libraries(Fission180XR PRIVATE ${F180_PYTHON_LIBRARY_NAME})
    else()
    # Sandbox tests: Python's stable ABI (3.11 and later) against whatever Python 3 is here.
    find_package(Python3 REQUIRED COMPONENTS Development.Module)
    target_include_directories(Fission180XR PRIVATE ${Python3_INCLUDE_DIRS})
    endif()
    target_compile_definitions(Fission180XR PRIVATE Py_LIMITED_API=0x030B0000)
    set_target_properties(Fission180XR PROPERTIES PREFIX "" SUFFIX ".so")
else()
    target_include_directories(Fission180XR PRIVATE ${Python3_INCLUDE_DIRS})
    # (Android: an extension module must link libpython there too; mind the SONAME, see above)
    if(BUILD_DYNAMIC_LINK_PYTHON OR WIN32 OR ANDROID)  # (as FreeCAD's own modules: src/Base/CMakeLists.txt)
        target_link_libraries(Fission180XR PRIVATE ${Python3_LIBRARIES})
    endif()
    if(MSVC)
        target_compile_options(Fission180XR PRIVATE /wd4251 /wd4273 /wd4275)
    endif()
    SET_BIN_DIR(Fission180XR Fission180XR)
    SET_PYTHON_PREFIX_SUFFIX(Fission180XR)
    INSTALL(TARGETS Fission180XR DESTINATION ${CMAKE_INSTALL_LIBDIR})
endif()
