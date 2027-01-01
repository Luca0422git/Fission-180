// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 on the Quest (W4b, app shell): main() of the Fission APK.
//
// It runs FreeCAD's own main() from src/Main/MainGui.cpp, unchanged: build_apk.sh compiles that
// file with the exact flags FreeCAD's build uses for it (from W3's build tree) and renames its
// `main` to `fission180_freecad_main` (llvm-objcopy --redefine-sym). So the Quest starts FreeCAD +
// Fission through the same code as the PC: branding, App::Application::init (Python, modules),
// Gui::Application::initApplication, Gui::Application::runApplication, App::Application::destruct.
// That code lives in libfission180_app.so (native/fission_app.cpp), which this main() dlopen()s
// once: it loads FreeCAD's core libraries with Coin, Qt's and Python's as load group 1, here on
// Qt's main thread (not on Android's UI thread, where Qt loads this library). FreeCAD's modules,
// Fission180XR and pivy follow as group 2 at their first import (python/sitecustomize.py).
// fission_app.cpp says why groups.
//
// What this wrapper adds, for Android only:
//  - stdout / stderr to logcat (FreeCAD's console observer and Python write there);
//  - waiting for FissionActivity's unpack thread on the first start after an install or update
//    (f180::waitForAppFiles: Qt's main thread waits, Android's UI thread stays free);
//  - argv[0] = <F180_HOME>/bin/Fission180 (an empty file FissionActivity creates). FreeCAD derives
//    its home folder from argv[0] (bin/.. = <F180_HOME>: Mod/, lib/, Ext/, share/) and Python
//    finds its standard library from the same path (CPython 3.11 Modules/getpath.py: it looks up
//    from the executable's folder for lib/python311.zip and lib/python3.11/lib-dynload). FreeCAD
//    starts Python with PyConfig_InitIsolatedConfig (src/Base/Interpreter.cpp), which ignores
//    PYTHONHOME / PYTHONPATH, so the layout, not the environment, is what makes Python work.
//    One FreeCAD change is needed for the home folder: on Linux FreeCAD reads /proc/self/exe,
//    which on Android is the system's app_process64 (app-shell.md section 6, patch request);
//  - FreeCAD's user folders inside the app's private storage (FREECAD_USER_HOME/_DATA/_TEMP,
//    read by src/App/ApplicationDirectories.cpp getCustomPaths), kept across app updates;
//  - the built-in Python module _f180android (logcat from Python);
//  - the start's milestones in F180_RESULTS_DIR/native-progress.txt (f180::progress): files ready,
//    loading FreeCAD's libraries (group 1), loaded, Python starting; python/sitecustomize.py adds
//    group 2's. On a phone the activity's start screen shows the last one while the start runs.
#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <dlfcn.h>

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

#include "f180_android.h"

int main(int argc, char** argv)
{
    f180::redirectStdio();
    const std::string home = f180::env("F180_HOME");
    const std::string user = f180::env("F180_USER");
    f180::log("Fission: start (home %s, build %s)", home.c_str(), f180::env("F180_BUILD_ID").c_str());
    // The activity unpacks the files on its own thread on the first start after an install or
    // update (thousands of files); wait for it here (Qt's main thread), never on Android's UI thread.
    std::string installError = f180::waitForAppFiles();
    if (installError.empty()) {
        installError = f180::env("F180_INSTALL_ERROR");
    }
    if (!installError.empty()) {
        f180::logError("the activity could not prepare the app's files: %s (details: %s/install-status.txt)",
                       installError.c_str(), f180::env("F180_RESULTS_DIR").c_str());
        f180::progress("STOPPED: the app's files could not be prepared (install-status.txt)");
        return 4;
    }
    const std::string argv0 = home + "/bin/Fission180";
    for (const char* needed : {"/bin/Fission180", "/lib/python311.zip", "/lib/python3.11/lib-dynload",
                               "/Mod/Fission180"}) {
        if (home.empty() || !f180::exists(home + needed)) {
            f180::logError("missing %s%s: the app's files are incomplete", home.c_str(), needed);
            f180::progress("STOPPED: the app's files are incomplete");
            return 2;
        }
    }

    // FreeCAD's user folders (settings, macros, recovery files, temp) in private storage.
    if (!user.empty() && !getenv("FREECAD_USER_HOME")) {
        const std::string data = user + "/freecad";
        const std::string temp = f180::env("F180_CACHE", (user + "/temp").c_str()) + "/freecad";
        if (f180::makeDirs(data) && f180::makeDirs(temp)) {
            setenv("FREECAD_USER_HOME", data.c_str(), 1);
            setenv("FREECAD_USER_DATA", data.c_str(), 1);
            setenv("FREECAD_USER_TEMP", temp.c_str(), 1);
        }
    }

    // Python's temporary files (tempfile): Android has no /tmp, and not every version sets TMPDIR for an app.
    setenv("TMPDIR", f180::env("F180_CACHE", user.c_str()).c_str(), 0);

    f180::registerPythonModule();
    f180::progress("app files ready");

    // argv for FreeCAD: our argv[0], then whatever Qt passed after its own (the main library's
    // path; the manifest's android.app.arguments follow it).
    std::vector<std::string> storage;
    storage.push_back(argv0);
    for (int i = 1; i < argc; ++i) {
        storage.emplace_back(argv[i]);
    }
    std::vector<char*> args;
    for (std::string& s : storage) {
        args.push_back(s.data());
    }
    args.push_back(nullptr);

    // FreeCAD's core libraries: one dlopen(), load group 1 (fission_app.cpp).
    f180::progress("loading FreeCAD's libraries (group 1)");
    const auto t0 = std::chrono::steady_clock::now();
    void* app = dlopen("libfission180_app.so", RTLD_NOW);
    if (!app) {
        f180::logError("loading FreeCAD (libfission180_app.so) failed: %s", dlerror());
        f180::progress("STOPPED: loading FreeCAD's libraries (group 1) failed (logcat)");
        return 5;
    }
    using AppMain = int (*)(int, char**);
    auto appMain = reinterpret_cast<AppMain>(dlsym(app, "fission180_app_main"));
    if (!appMain) {
        f180::logError("libfission180_app.so has no fission180_app_main: %s", dlerror());
        f180::progress("STOPPED: FreeCAD's libraries have no start function (logcat)");
        return 5;
    }
    const long long loadMs = static_cast<long long>(std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now() - t0).count());
    f180::log("Fission: FreeCAD's core libraries loaded in %lld ms (load group 1)", loadMs);
    char step[128];
    snprintf(step, sizeof(step), "FreeCAD's libraries loaded (group 1, %lld s)", loadMs / 1000);
    f180::progress(step);
    f180::progress("Python starting (FreeCAD's main)");
    const int rc = appMain(static_cast<int>(storage.size()), args.data());
    f180::log("Fission: FreeCAD's main() returned %d", rc);
    return rc;
}
