// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 on the Quest (W4b, app shell), milestone APK "python-qt".
//
// The same shell as the Fission APK (FissionActivity, the files it extracts, Python 3.11, one Qt,
// PySide6, numpy, pivy), but main() runs a check instead of FreeCAD: python/f180_selftest.py
// imports PySide6.QtWidgets, numpy and pivy.coin, exercises them, writes
//   <external files>/results-python-qt.json and .txt   (adb pull /sdcard/Android/data/<package>/files/)
// and logs every step to logcat (tag Fission180). Then main() returns and Qt closes the app.
//
// Python is started exactly the way FreeCAD starts it (src/Base/Interpreter.cpp, initInterpreter():
// PyConfig_InitIsolatedConfig, isolated = 0, user_site_directory = 1, argv from the caller), with
// argv[0] = <F180_HOME>/bin/Fission180. Python then finds its files from that path alone
// (CPython 3.11 Modules/getpath.py: <F180_HOME>/lib/python311.zip, lib/python3.11/lib-dynload,
// lib/python3.11/site-packages), which is how the Fission APK's FreeCAD will find them too. So
// this check proves the layout the Fission APK relies on.
//
// Order as in FreeCAD: Python first (App::Application::init), then the QApplication
// (Gui::Application::runApplication), then Python code using PySide6 on that application.
// Shutdown as in FreeCAD: the QApplication goes first, Python is finalised after it.
#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <QApplication>
#include <QString>

#include <cstdio>
#include <string>

#include "f180_android.h"

namespace
{
// Writes a short results file when the Python check cannot even start.
void writeEarlyFailure(const std::string& dir, const std::string& reason)
{
    if (dir.empty()) {
        return;
    }
    const std::string path = dir + "/results-python-qt.txt";
    if (FILE* f = fopen(path.c_str(), "w")) {
        fprintf(f, "python-qt check: FAILED before Python ran\n%s\n", reason.c_str());
        fclose(f);
    }
}

bool startPython(const std::string& argv0)
{
    PyStatus status;
    PyConfig config;
    PyConfig_InitIsolatedConfig(&config);
    config.isolated = 0;
    config.user_site_directory = 1;
    char* pyArgv[] = {const_cast<char*>(argv0.c_str()), nullptr};
    status = PyConfig_SetBytesArgv(&config, 1, pyArgv);
    if (!PyStatus_Exception(status)) {
        status = Py_InitializeFromConfig(&config);
    }
    PyConfig_Clear(&config);
    if (PyStatus_Exception(status)) {
        f180::logError("Python did not start: %s%s%s", status.func ? status.func : "",
                       status.func ? ": " : "", status.err_msg ? status.err_msg : "?");
        return false;
    }
    return true;
}

// import f180_selftest; return f180_selftest.main()  (0 = every required check passed)
int runSelfTest()
{
    PyObject* module = PyImport_ImportModule("f180_selftest");
    if (!module) {
        f180::logError("cannot import f180_selftest:");
        PyErr_Print();  // goes to stderr, which redirectStdio() sends to logcat
        return 10;
    }
    PyObject* result = PyObject_CallMethod(module, "main", nullptr);
    Py_DECREF(module);
    if (!result) {
        f180::logError("f180_selftest.main() raised:");
        PyErr_Print();
        return 11;
    }
    long rc = PyLong_Check(result) ? PyLong_AsLong(result) : 12;
    Py_DECREF(result);
    return static_cast<int>(rc);
}
}  // namespace

int main(int argc, char** argv)
{
    f180::redirectStdio();
    const std::string home = f180::env("F180_HOME");
    const std::string resultsDir = f180::env("F180_RESULTS_DIR", home.c_str());
    f180::log("python-qt check: start (home %s, results %s)", home.c_str(), resultsDir.c_str());
    // The activity unpacks the files on its own thread on the first start after an install or
    // update; wait for it here (Qt's main thread), never on Android's UI thread.
    std::string installError = f180::waitForAppFiles();
    if (installError.empty()) {
        installError = f180::env("F180_INSTALL_ERROR");
    }
    if (!installError.empty()) {
        const std::string reason = "the activity could not prepare the app's files: " + installError;
        f180::logError("%s", reason.c_str());
        writeEarlyFailure(resultsDir, reason + " (install-status.txt next to this file has the details)");
        return 4;
    }
    if (home.empty() || !f180::exists(home + "/lib/python311.zip")) {
        const std::string reason = "no Python standard library under F180_HOME='" + home + "'";
        f180::logError("%s", reason.c_str());
        writeEarlyFailure(resultsDir, reason);
        return 2;
    }

    f180::registerPythonModule();
    const std::string argv0 = home + "/bin/Fission180";
    if (!startPython(argv0)) {
        writeEarlyFailure(resultsDir, "Python did not start (see logcat, tag Fission180)");
        return 3;
    }
    PyThreadState* mainThread = PyEval_SaveThread();  // as FreeCAD does after its init

    int rc = 0;
    {
        QApplication app(argc, argv);
        f180::log("QApplication up: platform '%s'", qPrintable(QApplication::platformName()));
        PyGILState_STATE gil = PyGILState_Ensure();
        rc = runSelfTest();
        PyGILState_Release(gil);
    }  // the QApplication goes before Python, as in FreeCAD

    PyEval_RestoreThread(mainThread);
    const int finalized = Py_FinalizeEx();
    f180::log("python-qt check: %s (exit code %d; Python finalised %s)",
              rc == 0 ? "PASSED" : "FAILED", rc, finalized == 0 ? "cleanly" : "with errors");
    return rc;
}
