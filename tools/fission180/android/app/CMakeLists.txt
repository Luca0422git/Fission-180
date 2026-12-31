# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest (W4b, app shell): the app's native entry, libFission180_arm64-v8a.so.
# Configured by build_apk.sh with Qt 6.8.3 for Android's qt-cmake (Qt's toolchain chained to the
# NDK's). Qt's loader (QtLoader.java) loads lib<android.app.lib_name>_<abi>.so and calls its main()
# on Qt's main thread, so the target is a Qt "executable" named Fission180.
#
#   F180_FLAVOR=python-qt  main() starts Python as FreeCAD does and runs python/f180_selftest.py
#   F180_FLAVOR=fission    main() dlopen()s libfission180_app.so (target fission180_app) and runs
#                          FreeCAD's own main() from it (src/Main/MainGui.cpp, compiled by build_apk.sh
#                          with FreeCAD's own flags, its main renamed) = FreeCAD + Fission. That library
#                          needs every FreeCAD / Fission180XR / pivy module (F180_PRELOAD_LIBS), so all
#                          of them load as one group (native/fission_app.cpp says why).
cmake_minimum_required(VERSION 3.22)
project(Fission180Quest LANGUAGES C CXX)

set(F180_FLAVOR "python-qt" CACHE STRING "python-qt (milestone check) or fission")
set(F180_PYTHON_INCLUDE "" CACHE PATH "Python 3.11 headers for Android (include/python3.11)")
set(F180_PYTHON_LIBDIR "" CACHE PATH "folder holding libpython3.11.so for Android")
set(F180_PACKAGE_DIR "" CACHE PATH "staged Android package sources (build_apk.sh)")
set(F180_VERSION_NAME "0" CACHE STRING "versionName")
set(F180_VERSION_CODE "1" CACHE STRING "versionCode")
# fission flavour only
set(F180_FREECAD_MAIN_OBJECT "" CACHE FILEPATH "MainGui.cpp compiled with FreeCAD's flags, main renamed")
set(F180_FREECAD_CMD_OBJECT "" CACHE FILEPATH "MainCmd.cpp compiled with FreeCAD's flags, main renamed (qemu check)")
set(F180_PRELOAD_LIBS "" CACHE STRING "libraries libfission180_app.so needs, in order (full paths; stage.py preload.txt)")
set(F180_CXX_SHARED "" CACHE FILEPATH "the NDK's libc++_shared.so (first in libfission180_app.so's NEEDED list)")
set(F180_FREECAD_LIBDIR "" CACHE PATH "FreeCAD's installed lib/ (libFreeCADBase/App/Gui.so)")
set(F180_FREECAD_EXTRA_LIBS "" CACHE STRING "libraries FreeCADBase/App/Gui link (fmt, boost, ...), full paths")

if(NOT F180_PYTHON_INCLUDE OR NOT EXISTS "${F180_PYTHON_INCLUDE}/Python.h")
    message(FATAL_ERROR "[Fission 180] F180_PYTHON_INCLUDE must hold Python.h (got '${F180_PYTHON_INCLUDE}')")
endif()

# The Qt modules FreeCAD's Gui and Fission's PySide6 use (dependencies.md 1.6, qt-on-quest.md 7.2).
# Linked here so androiddeployqt deploys them and their plugins (image formats, SVG icon engine)
# from the one Qt kit; nothing else in the APK may bring a second copy.
set(F180_QT_MODULES Core Gui Widgets OpenGL OpenGLWidgets Svg SvgWidgets Network Xml Concurrent
                    PrintSupport UiTools)
find_package(Qt6 6.8 REQUIRED COMPONENTS ${F180_QT_MODULES})

set(sources native/f180_android.cpp native/f180_android.h)
if(F180_FLAVOR STREQUAL "python-qt")
    list(APPEND sources native/main_python_qt.cpp)
elseif(F180_FLAVOR STREQUAL "fission")
    if(NOT EXISTS "${F180_FREECAD_MAIN_OBJECT}")
        message(FATAL_ERROR "[Fission 180] F180_FREECAD_MAIN_OBJECT not found: '${F180_FREECAD_MAIN_OBJECT}'")
    endif()
    if(NOT EXISTS "${F180_FREECAD_CMD_OBJECT}")
        message(FATAL_ERROR "[Fission 180] F180_FREECAD_CMD_OBJECT not found: '${F180_FREECAD_CMD_OBJECT}'")
    endif()
    list(APPEND sources native/main_fission.cpp)
    set_source_files_properties("${F180_FREECAD_MAIN_OBJECT}" "${F180_FREECAD_CMD_OBJECT}"
                                PROPERTIES EXTERNAL_OBJECT TRUE GENERATED TRUE)
else()
    message(FATAL_ERROR "[Fission 180] unknown F180_FLAVOR '${F180_FLAVOR}'")
endif()

qt_add_executable(Fission180 ${sources})
set_target_properties(Fission180 PROPERTIES CXX_STANDARD 17 CXX_STANDARD_REQUIRED ON)
target_include_directories(Fission180 PRIVATE "${F180_PYTHON_INCLUDE}")
# libpython3.11.so by name (-L dir -lpython3.11): the library records NEEDED libpython3.11.so,
# never a build-machine path (dependencies.md 6.1: Chaquopy's library has no SONAME).
target_link_directories(Fission180 PRIVATE "${F180_PYTHON_LIBDIR}")
target_link_libraries(Fission180 PRIVATE python3.11 log dl)
foreach(m IN LISTS F180_QT_MODULES)
    target_link_libraries(Fission180 PRIVATE Qt6::${m})
endforeach()
# Keep a NEEDED entry for every Qt module above even if this file does not call it (androiddeployqt
# follows the main library's NEEDED list to decide which Qt libraries and plugins go in).
target_link_options(Fission180 PRIVATE "LINKER:--no-as-needed")
if(F180_FLAVOR STREQUAL "fission")
    # libfission180_app.so: FreeCAD's main()s + native/fission_app.cpp; NEEDED, in this order, every
    # library of F180_PRELOAD_LIBS (FreeCAD's core libraries first), kept with --no-as-needed although
    # nothing here calls most of them: that is what makes them one load group.
    add_library(fission180_app SHARED native/fission_app.cpp "${F180_FREECAD_MAIN_OBJECT}"
                "${F180_FREECAD_CMD_OBJECT}")
    set_target_properties(fission180_app PROPERTIES CXX_STANDARD 17 CXX_STANDARD_REQUIRED ON)
    target_include_directories(fission180_app PRIVATE "${F180_PYTHON_INCLUDE}")
    target_link_directories(fission180_app PRIVATE "${F180_PYTHON_LIBDIR}" "${F180_FREECAD_LIBDIR}")
    target_link_options(fission180_app PRIVATE "LINKER:--no-as-needed")
    # NEEDED order = the order the linker searches group 1 (breadth first). The libraries Qt's
    # loader loaded before main() come first, in Qt's order (libc++_shared, then the qt_libs order of
    # res/values/libs.xml): those were bound in their own groups already, so a symbol they define
    # (std:: templates without a key function, e.g. typeinfo for std::basic_filebuf<char>) must
    # bind to their copy for FreeCAD too; with FreeCAD's libraries first, FreeCAD bound
    # libFreeCADBase's copy and libc++_shared kept its own (qemu_check's binding probe). Then
    # FreeCAD's core libraries (F180_PRELOAD_LIBS). MainGui.cpp / MainCmd.cpp call into those and
    # the F180_FREECAD_EXTRA_LIBS directly (fmt::format, boost); lld only resolves symbols from
    # libraries named on the command line.
    # (Qt's libraries by their files, in Qt's load order: CMake would move its imported targets
    #  behind their dependents; the targets follow for their include folders and definitions.)
    set(_f180_qt_first "")
    foreach(m Core Concurrent Gui Network OpenGL Widgets OpenGLWidgets PrintSupport Svg SvgWidgets UiTools Xml)
        list(APPEND _f180_qt_first "$<TARGET_FILE:Qt6::${m}>")
    endforeach()
    target_link_libraries(fission180_app PRIVATE "${F180_CXX_SHARED}" ${_f180_qt_first}
                          python3.11 ${F180_PRELOAD_LIBS} ${F180_FREECAD_EXTRA_LIBS}
                          Qt6::Core Qt6::Gui Qt6::Widgets log dl)
    # libfission180_cmd.so: a program under a library's name (native/fission_cmd.cpp says why): FreeCAD without a
    # window, which makes the toolpaths next to Fission. -rdynamic: its answers for Qt come before Qt's own.
    add_executable(fission180_cmd native/fission_cmd.cpp)
    set_target_properties(fission180_cmd PROPERTIES CXX_STANDARD 17 CXX_STANDARD_REQUIRED ON
                          OUTPUT_NAME "fission180_cmd" PREFIX "lib" SUFFIX ".so" SKIP_BUILD_RPATH ON)
    target_link_libraries(fission180_cmd PRIVATE Qt6::Core dl)
    target_link_options(fission180_cmd PRIVATE -rdynamic)
endif()

set_target_properties(Fission180 PROPERTIES
    QT_ANDROID_PACKAGE_SOURCE_DIR "${F180_PACKAGE_DIR}"
    QT_ANDROID_MIN_SDK_VERSION 34
    QT_ANDROID_TARGET_SDK_VERSION 34
    QT_ANDROID_VERSION_NAME "${F180_VERSION_NAME}"
    QT_ANDROID_VERSION_CODE "${F180_VERSION_CODE}"
    QT_ANDROID_SDK_BUILD_TOOLS_REVISION 34.0.0)
