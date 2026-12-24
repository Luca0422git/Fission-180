# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: included by build.sh (CMAKE_PROJECT_INCLUDE) only while FreeCAD is
# configured with BUILD_GUI=OFF, the first stage of the Android build (no Coin/gl4es yet).
# FreeCAD's Base and every module call qt_add_translation() (cMake/FreeCAD_Helpers/SetupQt.cmake:95,
# src/Base/CMakeLists.txt:130), but SetupQt.cmake asks Qt 6 for LinguistTools, which defines it,
# only when BUILD_GUI is ON (SetupQt.cmake:18). Asking for it here gives the non-GUI stage the same
# translation steps as the full build, without changing FreeCAD's files.
find_package(Qt6 REQUIRED COMPONENTS LinguistTools)
