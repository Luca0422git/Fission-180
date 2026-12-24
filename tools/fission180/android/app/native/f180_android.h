// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 on the Quest (W4b, app shell): what both entry points share.
//
// - log(): Android's log (logcat), tag "Fission180", every line starts "[Fission 180]".
//   Built for Linux (the shell's own smoke test) it writes to stderr instead.
// - redirectStdio(): file descriptors 1 and 2 go nowhere in an Android app; this sends every line
//   written to them (Python's own error output, Py_FatalError, FreeCAD's console) to logcat.
// - env(): the environment FissionActivity.java sets before Qt calls main().
// - waitForAppFiles(): the activity unpacks the app's files on its own thread (never Android's UI
//   thread); main() calls this first and gets "" once they are ready, or what went wrong.
// - showStatus(): Fission's status screen (plain Android text over Qt's view, FissionActivity.java:
//   for when VR cannot start); "" hides it.
// - progress(): one line in <F180_RESULTS_DIR>/native-progress.txt per start-up milestone (files
//   ready, FreeCAD's libraries, Python, FreeCAD's modules), which the activity's start screen
//   shows on a phone while the start runs, and adb pull can read afterwards.
// - registerPythonModule(): a tiny built-in module "_f180android" (log(), log_error(),
//   show_status(), progress()) so Python code can write to logcat, fill the status screen and
//   add a milestone; call it before Python starts.
#pragma once

#include <string>

namespace f180
{

void log(const char* fmt, ...) __attribute__((format(printf, 1, 2)));
void logError(const char* fmt, ...) __attribute__((format(printf, 1, 2)));

// Starts a thread that copies whatever is written to stdout / stderr into logcat, line by line.
// Safe to call more than once (only the first call does anything).
void redirectStdio();

// Value of an environment variable, or fallback when it is unset or empty.
std::string env(const char* name, const char* fallback = "");

// Waits until FissionActivity's unpack thread is done (JNI: FissionActivity.waitForFiles(), on this,
// Qt's main thread; Android's UI thread stays free). Returns "" when the app's files are ready,
// otherwise the reason they are not (also when the activity could not be asked). Off Android
// (the Linux smoke test) it returns "" at once.
std::string waitForAppFiles();

// mkdir -p; true if the folder exists afterwards.
bool makeDirs(const std::string& path);

// True if the path exists and is a regular file or a folder.
bool exists(const std::string& path);

// Shows TEXT on the status screen ("" hides it): FissionActivity.showStatus through JNI, which
// changes the views on Android's UI thread (never waits for it). True when the activity was asked;
// off Android (the Linux smoke test) it only logs and returns false.
bool showStatus(const std::string& text);

// The start's milestones, for FissionActivity's start screen (a phone) and for adb pull: appends
// "<local time> | <seconds since the activity started> s | STEP" to
// <F180_RESULTS_DIR>/native-progress.txt (the activity deletes it at each start and sets
// F180_START_MS, its SystemClock.elapsedRealtime(), which is CLOCK_BOOTTIME; "?" without it) and
// logs "start: STEP". Plain C file I/O: never throws, waits for nothing but that one small write;
// a failure is logged once. Nothing is written without F180_RESULTS_DIR.
void progress(const char* step) noexcept;

// Registers the built-in Python module "_f180android". Must run before Python is initialised.
void registerPythonModule();

}  // namespace f180
