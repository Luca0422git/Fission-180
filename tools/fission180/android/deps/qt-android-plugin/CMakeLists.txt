# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on Android: Qt 6.8.3's Android platform plugin (libplugins_platforms_qtforandroid_
# arm64-v8a.so), rebuilt from qtbase's own source with one fix (touch-mapping.patch; build.sh says
# why). Run by build.sh only.
#
# How: this folder is a small Qt "repository" built against the installed Qt for Android, the way
# Qt builds its other repositories (qtsvg, qttools, ...) against an installed qtbase: Qt's internal
# build rules (Qt6BuildInternals, shipped in the Qt kit) compile qtbase's unchanged
# src/plugins/platforms/android/CMakeLists.txt. So the plugin gets exactly what Qt's own build
# gives it: the same source list and feature conditions (Vulkan, style assets), compile definitions
# (QT_LEAN_HEADERS from qtbase's .cmake.conf, QT_NO_DEBUG, QT_USE_QSTRINGBUILDER, ...), flags
# (-fvisibility=hidden, stack protector, -ftrivial-auto-var-init=pattern, libc++ hardening, -Werror),
# linker version script (NonQt / Qt_6_PRIVATE_API / Qt_6), -z relro -z now, and the plugin's
# metadata (android.json, embedded by moc as the .note.qt.metadata ELF note).
#
# F180_QTBASE_SRC: the extracted, patched qtbase-everywhere-src-6.8.3 (build.sh).
cmake_minimum_required(VERSION 3.16)

if(NOT F180_QTBASE_SRC OR NOT EXISTS "${F180_QTBASE_SRC}/src/plugins/platforms/android/CMakeLists.txt")
    message(FATAL_ERROR "[Fission 180] F180_QTBASE_SRC must name the extracted qtbase 6.8.3 source")
endif()

# qtbase's own settings for its internal targets: QT_REPO_MODULE_VERSION 6.8.3 and
# QT_EXTRA_INTERNAL_TARGET_DEFINES QT_LEAN_HEADERS=1 (as when Qt built the plugin).
include("${F180_QTBASE_SRC}/.cmake.conf")

project(Fission180QtAndroidPlugin
    VERSION "${QT_REPO_MODULE_VERSION}"
    DESCRIPTION "Qt 6.8.3 Android platform plugin, rebuilt with the touch mapping fix"
    LANGUAGES CXX C)

find_package(Qt6 ${PROJECT_VERSION} CONFIG REQUIRED COMPONENTS BuildInternals Core Gui)

qt_build_repo_begin()
add_subdirectory("${F180_QTBASE_SRC}/src/plugins/platforms/android" android)
# Two include folders Qt's own build finds differently:
# - the plugin's CMakeLists.txt adds ${QtBase_SOURCE_DIR}/src/3rdparty/android (extract.h). Setting
#   QtBase_SOURCE_DIR here would make Qt's build rules take this project for qtbase itself, so the
#   folder is added by name;
# - the installed private header QtGui/private/qoffscreensurface_p.h says
#   #include "qplatformoffscreensurface.h", which in qtbase's source tree is its neighbour
#   (src/gui/kernel/) but in an installed Qt lives in QtGui/qpa/. The qpa folder goes last on the
#   include path so that one name is found (the same Qt 6.8.3 header).
target_include_directories(QAndroidIntegrationPlugin PRIVATE "${F180_QTBASE_SRC}/src/3rdparty/android")
target_include_directories(QAndroidIntegrationPlugin AFTER PRIVATE
    "${QT6_INSTALL_PREFIX}/${QT6_INSTALL_HEADERS}/QtGui/${Qt6Gui_VERSION}/QtGui/qpa")
qt_build_repo_end()
