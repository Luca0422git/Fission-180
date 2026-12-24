/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Fission 180 on the Quest (W4b): starts the APK's Python on Android's own C library and linker
 * (qemu_check.sh runs it under qemu-aarch64 with an Android system image), the way the app does:
 * FreeCAD's configuration (PyConfig_InitIsolatedConfig, isolated = 0, user site on) and
 * argv[0] = <F180_HOME>/bin/Fission180, so Python must find itself from the layout alone. Then it
 * runs the given script.
 *   qemu_pyprobe <F180_HOME>/bin/Fission180 probe.py
 */
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <stdio.h>

int main(int argc, char** argv)
{
    if (argc < 3) {
        fprintf(stderr, "usage: %s ARGV0 SCRIPT\n", argv[0]);
        return 64;
    }
    PyConfig config;
    PyConfig_InitIsolatedConfig(&config);
    config.isolated = 0;
    config.user_site_directory = 1;
    char* pyArgv[] = {argv[1], NULL};
    PyStatus status = PyConfig_SetBytesArgv(&config, 1, pyArgv);
    if (!PyStatus_Exception(status)) {
        status = Py_InitializeFromConfig(&config);
    }
    PyConfig_Clear(&config);
    if (PyStatus_Exception(status)) {
        fprintf(stderr, "[Fission 180] Python did not start: %s\n", status.err_msg ? status.err_msg : "?");
        return 3;
    }
    FILE* f = fopen(argv[2], "r");
    if (!f) {
        fprintf(stderr, "[Fission 180] cannot open %s\n", argv[2]);
        return 4;
    }
    int rc = PyRun_SimpleFileEx(f, argv[2], 1);
    int fin = Py_FinalizeEx();
    printf("[Fission 180] probe: script %s, Python finalised %s\n", rc == 0 ? "ok" : "FAILED",
           fin == 0 ? "cleanly" : "with errors");
    return rc == 0 && fin == 0 ? 0 : 1;
}
