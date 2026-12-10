# SPDX-License-Identifier: LGPL-2.1-or-later
# FISSION180: the OpenXR loader for Fission 180's VR view (experimental-vr branch).
#
# The files here are a trimmed copy of Khronos' OpenXR-SDK release-1.1.49 (Apache-2.0, see
# LICENSE and LICENSES/): its public headers, the loader, the loader's generated sources (made
# by Khronos, so no Python is needed here) and the bundled jsoncpp (MIT). Android files and the
# SDK's own CMake files were left out: this file builds the loader as a STATIC library, so
# nothing is installed (no extra DLL, no headers in the installer) and Fission180XR carries
# the loader inside itself. At run time the loader finds the headset's runtime the standard way
# (Windows: the registry's ActiveRuntime, set by Virtual Desktop, SteamVR or Meta's app;
# Linux: /etc/xdg/openxr/1/active_runtime.json or XR_RUNTIME_JSON).
# One change to Khronos' files: jsoncpp's include/json/config.h is renamed json_config.h (its 4
# includes are marked FISSION180). The repo's .gitignore skips every config.h and the build recipe
# copies the source with use_gitignore, so a file named config.h never reaches the build, and
# FreeCAD's own generated config.h gets included in its place. Redo this when updating the SDK.
# docs/fission180/core-patches.md lists it.

set(F180_OPENXR_DIR ${CMAKE_CURRENT_SOURCE_DIR})

include(CheckFunctionExists)
check_function_exists(secure_getenv HAVE_SECURE_GETENV)
check_function_exists(__secure_getenv HAVE___SECURE_GETENV)
configure_file(${F180_OPENXR_DIR}/src/common_config.h.in
               ${CMAKE_CURRENT_BINARY_DIR}/common_config.h)

find_package(Threads REQUIRED)

add_library(fission180_openxr_loader STATIC
    src/loader/api_layer_interface.cpp
    src/loader/loader_core.cpp
    src/loader/loader_init_data.cpp
    src/loader/loader_instance.cpp
    src/loader/loader_logger.cpp
    src/loader/loader_logger_recorders.cpp
    src/loader/manifest_file.cpp
    src/loader/runtime_interface.cpp
    src/loader/xr_generated_loader.cpp
    src/common/object_info.cpp
    src/common/filesystem_utils.cpp
    src/xr_generated_dispatch_table_core.c
    src/external/jsoncpp/src/lib_json/json_reader.cpp
    src/external/jsoncpp/src/lib_json/json_value.cpp
    src/external/jsoncpp/src/lib_json/json_writer.cpp
)
set_target_properties(fission180_openxr_loader PROPERTIES
    POSITION_INDEPENDENT_CODE ON
    CXX_STANDARD 17
    CXX_STANDARD_REQUIRED ON
    C_VISIBILITY_PRESET hidden
    CXX_VISIBILITY_PRESET hidden
)
target_include_directories(fission180_openxr_loader
    PUBLIC ${F180_OPENXR_DIR}/include
    PRIVATE
        ${F180_OPENXR_DIR}/src
        ${F180_OPENXR_DIR}/src/common
        ${F180_OPENXR_DIR}/src/loader
        ${F180_OPENXR_DIR}/src/external/jsoncpp/include
        ${CMAKE_CURRENT_BINARY_DIR}
)
target_link_libraries(fission180_openxr_loader PUBLIC Threads::Threads PRIVATE ${CMAKE_DL_LIBS})
target_compile_definitions(fission180_openxr_loader PRIVATE OPENXR_HAVE_COMMON_CONFIG)  # (common_config.h above)

if(WIN32)
    target_compile_definitions(fission180_openxr_loader PRIVATE
        XR_OS_WINDOWS XR_USE_PLATFORM_WIN32 NOMINMAX WIN32_LEAN_AND_MEAN _CRT_SECURE_NO_WARNINGS
        XR_CURRENT_API_MAJOR_VERSION=1 XR_CURRENT_API_MINOR_VERSION=1 XR_CURRENT_API_PATCH_VERSION=49)
    target_link_libraries(fission180_openxr_loader PUBLIC advapi32)
elseif(APPLE)
    target_compile_definitions(fission180_openxr_loader PRIVATE XR_OS_APPLE)
else()
    target_compile_definitions(fission180_openxr_loader PRIVATE
        XR_OS_LINUX
        FALLBACK_CONFIG_DIRS="/etc/xdg"
        FALLBACK_DATA_DIRS="/usr/local/share:/usr/share"
        SYSCONFDIR="/etc")
endif()
if(MSVC)
    target_compile_options(fission180_openxr_loader PRIVATE /w)
else()
    target_compile_options(fission180_openxr_loader PRIVATE -w)
endif()
