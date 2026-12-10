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
if(UNIX AND NOT APPLE)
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
    # Sandbox tests: Python's stable ABI (3.11 and later) against whatever Python 3 is here.
    find_package(Python3 REQUIRED COMPONENTS Development.Module)
    target_include_directories(Fission180XR PRIVATE ${Python3_INCLUDE_DIRS})
    target_compile_definitions(Fission180XR PRIVATE Py_LIMITED_API=0x030B0000)
    set_target_properties(Fission180XR PROPERTIES PREFIX "" SUFFIX ".so")
else()
    target_include_directories(Fission180XR PRIVATE ${Python3_INCLUDE_DIRS})
    if(BUILD_DYNAMIC_LINK_PYTHON OR WIN32)  # (as FreeCAD's own modules: src/Base/CMakeLists.txt)
        target_link_libraries(Fission180XR PRIVATE ${Python3_LIBRARIES})
    endif()
    if(MSVC)
        target_compile_options(Fission180XR PRIVATE /wd4251 /wd4273 /wd4275)
    endif()
    SET_BIN_DIR(Fission180XR Fission180XR)
    SET_PYTHON_PREFIX_SUFFIX(Fission180XR)
    INSTALL(TARGETS Fission180XR DESTINATION ${CMAKE_INSTALL_LIBDIR})
endif()
