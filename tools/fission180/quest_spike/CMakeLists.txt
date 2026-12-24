# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 Quest spike (W1). Built by build_linux.sh (F180_SPIKE_PLATFORM=linux: the pixel check
# in two variants and the headset app for Monado) and build_apk.sh (android: the headset app as the
# NativeActivity library of the APK). Inputs come from those scripts:
#   F180_GL4ES_DIR      gl4es' tree (include/, lib/libgl4es_f180.so), built with F180_GL_NAMES
#   F180_GL_NAMES_H     the generated rename header (force-included where gl4es is used)
#   F180_COIN_GL4ES     Coin installed, compiled with that header (include/, lib/)
#   F180_COIN_DESKTOP   Coin installed for desktop OpenGL (linux only: the reference)
#   F180_OPENXR_SDK     src/3rdParty/OpenXR-SDK (headers; on linux also Khronos' loader, static)
#   F180_OPENXR_ANDROID the Android loader (lib/libopenxr_loader.so from Khronos' AAR; android only)
cmake_minimum_required(VERSION 3.22)
project(Fission180QuestSpike CXX C)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(F180_SPIKE_PLATFORM "linux" CACHE STRING "linux or android")

add_library(f180_gl4es SHARED IMPORTED)
set_target_properties(f180_gl4es PROPERTIES IMPORTED_LOCATION "${F180_GL4ES_DIR}/lib/libgl4es_f180.so")
add_library(f180_coin_gl4es SHARED IMPORTED)
file(GLOB F180_COIN_GL4ES_LIB "${F180_COIN_GL4ES}/lib/libCoin.so")
set_target_properties(f180_coin_gl4es PROPERTIES IMPORTED_LOCATION "${F180_COIN_GL4ES_LIB}")

# Everything compiled against gl4es: the rename header first, gl4es' headers last (its own old
# EGL headers must not hide the system's or the NDK's; only GL/gl.h is wanted from it).
function(f180_use_gl4es target)
    target_compile_options(${target} PRIVATE -include "${F180_GL_NAMES_H}" -idirafter "${F180_GL4ES_DIR}/include")
    target_compile_definitions(${target} PRIVATE F180_GL4ES)
    target_include_directories(${target} PRIVATE "${F180_COIN_GL4ES}/include" "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(${target} PRIVATE f180_coin_gl4es f180_gl4es)
endfunction()

set(F180_XR_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../../../src/Mod/Fission180XR")

if(F180_SPIKE_PLATFORM STREQUAL "linux")
    find_package(PNG REQUIRED)
    # Coin through gl4es on OpenGL ES (Mesa)
    add_executable(render_check_gl4es src/render_check.cpp src/spike_scene.cpp src/f180_gles.cpp)
    f180_use_gl4es(render_check_gl4es)
    target_link_libraries(render_check_gl4es PRIVATE EGL PNG::PNG dl)
    set_target_properties(render_check_gl4es PROPERTIES BUILD_RPATH "${F180_GL4ES_DIR}/lib;${F180_COIN_GL4ES}/lib")

    # The reference: Coin on desktop OpenGL (Mesa through glvnd)
    add_library(f180_coin_desktop SHARED IMPORTED)
    set_target_properties(f180_coin_desktop PROPERTIES IMPORTED_LOCATION "${F180_COIN_DESKTOP}/lib/libCoin.so")
    add_executable(render_check_desktop src/render_check.cpp src/spike_scene.cpp)
    target_compile_definitions(render_check_desktop PRIVATE F180_DESKTOP_GL)
    target_include_directories(render_check_desktop PRIVATE "${F180_COIN_DESKTOP}/include" src)
    target_link_libraries(render_check_desktop PRIVATE f180_coin_desktop OpenGL EGL PNG::PNG)
    set_target_properties(render_check_desktop PROPERTIES BUILD_RPATH "${F180_COIN_DESKTOP}/lib")

    # The headset app on Monado (XR_MNDX_egl_enable), with Khronos' loader built static
    if(EXISTS "${F180_OPENXR_SDK}/CMakeLists.txt" AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/xr_app.cpp")
        add_subdirectory("${F180_OPENXR_SDK}" openxr)
        add_executable(fission180quest src/main_linux.cpp src/xr_app.cpp src/spike_scene.cpp src/f180_gles.cpp)
        f180_use_gl4es(fission180quest)
        target_include_directories(fission180quest PRIVATE "${F180_OPENXR_SDK}/include" "${F180_XR_DIR}")
        target_link_libraries(fission180quest PRIVATE fission180_openxr_loader EGL PNG::PNG dl)
        set_target_properties(fission180quest PROPERTIES BUILD_RPATH "${F180_GL4ES_DIR}/lib;${F180_COIN_GL4ES}/lib")
    endif()
elseif(F180_SPIKE_PLATFORM STREQUAL "android")
    # The NativeActivity library. NDK's native_app_glue drives the activity's events.
    set(GLUE "${ANDROID_NDK}/sources/android/native_app_glue")
    add_library(fission180quest SHARED src/main_android.cpp src/xr_app.cpp src/spike_scene.cpp src/f180_gles.cpp
                "${GLUE}/android_native_app_glue.c")
    f180_use_gl4es(fission180quest)
    target_include_directories(fission180quest PRIVATE "${GLUE}" "${F180_OPENXR_SDK}/include" "${F180_XR_DIR}")
    add_library(f180_openxr_loader SHARED IMPORTED)
    set_target_properties(f180_openxr_loader PROPERTIES IMPORTED_LOCATION "${F180_OPENXR_ANDROID}/lib/libopenxr_loader.so")
    target_link_libraries(fission180quest PRIVATE f180_openxr_loader android log EGL)
    # (the glue's entry point must stay in the library)
    target_link_options(fission180quest PRIVATE "-u" "ANativeActivity_onCreate" "-Wl,--no-undefined")
else()
    message(FATAL_ERROR "F180_SPIKE_PLATFORM must be linux or android")
endif()
