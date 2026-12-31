# SPDX-License-Identifier: LGPL-2.1-or-later

add_subdirectory(App)
# FISSION180: not on Android (the Quest): FreeCAD's own simulator window draws with desktop OpenGL calls that
# gl4es' names clash with, and Fission 180 has a simulation of its own (core-patches.md #91).
if(NOT ANDROID)
    add_subdirectory(AppGL)
endif()
#if(BUILD_GUI)
#     add_subdirectory(Gui)
#endif(BUILD_GUI)

# install(
    # FILES
        # Gui/PathSimulator.py
    # DESTINATION
        # Mod/CAM
# )
