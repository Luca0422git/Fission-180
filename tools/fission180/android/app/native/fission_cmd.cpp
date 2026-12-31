// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 on the Quest: FreeCAD without a window as a program of its own (what freecadcmd is on the PC), so that
// a toolpath is made next to Fission and not in it: the picture keeps moving, Cancel stops it.
//
//   libfission180_cmd.so SCRIPT [ARGUMENT...]
//
// An Android app may only start programs that were installed with it, and only files named lib*.so are: this is a
// program (it has a main and an interpreter) under such a name, in the app's library folder (extractNativeLibs).
// Fission starts it (fission180/manufacture.py) with the app's own environment (F180_HOME, FREECAD_USER_*, which
// main_fission.cpp set) and LD_LIBRARY_PATH = the library folder. It loads libfission180_app.so, load group 1, as
// main_fission.cpp does; the modules follow as group 2 (python/sitecustomize.py).
//
// There is no Java in this process. Qt for Android asks Java for the user's folders and the time zone and crashes
// without it (found with qemu_check.sh, native/qemu_qtpaths.cpp): the two answers are here. The linker looks a
// symbol up in the program first (it is linked with -rdynamic), so FreeCAD gets these.
#include <QByteArray>
#include <QStandardPaths>
#include <QString>
#include <QTimeZone>

#include <dlfcn.h>

#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace
{

std::string env(const char* name)
{
    const char* value = std::getenv(name);
    return value ? value : "";
}

}  // namespace

QString QStandardPaths::writableLocation(QStandardPaths::StandardLocation type)
{
    std::string root = env("F180_USER");
    if (root.empty()) {
        root = "/data/local/tmp";
    }
    std::string cache = env("F180_CACHE");
    if (cache.empty()) {
        cache = root + "/cache";
    }
    switch (type) {
        case QStandardPaths::TempLocation:
        case QStandardPaths::GenericCacheLocation:
        case QStandardPaths::CacheLocation:
            return QString::fromStdString(cache);
        default:
            return QString::fromStdString(root);
    }
}

QTimeZone QTimeZone::systemTimeZone()
{
    return QTimeZone(QTimeZone::UTC);
}

QByteArray QTimeZone::systemTimeZoneId()
{
    return QByteArrayLiteral("UTC");
}

int main(int argc, char** argv)
{
    const std::string home = env("F180_HOME");
    if (home.empty() || argc < 2) {
        std::fprintf(stderr, "[Fission 180] command line: F180_HOME and a script are needed\n");
        return 64;
    }
    void* app = dlopen("libfission180_app.so", RTLD_NOW);
    if (!app) {
        std::fprintf(stderr, "[Fission 180] command line: loading FreeCAD failed: %s\n", dlerror());
        return 5;
    }
    using Console = int (*)(int, char**);
    const auto console = reinterpret_cast<Console>(dlsym(app, "fission180_app_console"));
    if (!console) {
        std::fprintf(stderr, "[Fission 180] command line: no fission180_app_console: %s\n", dlerror());
        return 6;
    }
    // argv[0]: FreeCAD's home and Python's landmark (main_fission.cpp says why)
    std::vector<std::string> storage {home + "/bin/Fission180"};
    for (int i = 1; i < argc; ++i) {
        storage.emplace_back(argv[i]);
    }
    std::vector<char*> args;
    for (std::string& s : storage) {
        args.push_back(s.data());
    }
    args.push_back(nullptr);
    return console(static_cast<int>(storage.size()), args.data());
}
