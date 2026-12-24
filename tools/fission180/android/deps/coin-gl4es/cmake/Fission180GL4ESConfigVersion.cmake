# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: version of the Fission180GL4ES package (the linking model's version, not
# gl4es'; gl4es has no releases: it is pinned by commit in tools/fission180/quest_spike/fetch_sources.sh).
# 1.0: libgl4es_f180.so + libGLU_f180.so, f180_gl_names.h (GL and GLU names), include/gl4es.
set(PACKAGE_VERSION "1.0")
if(PACKAGE_FIND_VERSION AND NOT PACKAGE_FIND_VERSION_MAJOR EQUAL 1)
    set(PACKAGE_VERSION_COMPATIBLE FALSE)
elseif(PACKAGE_FIND_VERSION VERSION_GREATER PACKAGE_VERSION)
    set(PACKAGE_VERSION_COMPATIBLE FALSE)
else()
    set(PACKAGE_VERSION_COMPATIBLE TRUE)
    if(PACKAGE_FIND_VERSION STREQUAL PACKAGE_VERSION)
        set(PACKAGE_VERSION_EXACT TRUE)
    endif()
endif()
# Built for Android arm64-v8a only: refuse any other target.
if(NOT CMAKE_SYSTEM_NAME STREQUAL "Android" OR NOT CMAKE_SIZEOF_VOID_P EQUAL 8)
    set(PACKAGE_VERSION "${PACKAGE_VERSION} (Android arm64-v8a)")
    set(PACKAGE_VERSION_UNSUITABLE TRUE)
endif()
