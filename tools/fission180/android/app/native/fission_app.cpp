// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 on the Quest (app shell): libfission180_app.so, the app's FreeCAD library.
//
// main() (native/main_fission.cpp, in libFission180_arm64-v8a.so, which Qt loads on Android's UI
// thread) dlopen()s this library on Qt's main thread and calls fission180_app_main(). build_apk.sh
// links it with:
//   - FreeCAD's own main() from src/Main/MainGui.cpp, compiled with the exact flags of W3's build,
//     `main` renamed to fission180_freecad_main (and MainCmd.cpp's to fission180_freecad_cmd_main,
//     which only the qemu check calls: FreeCAD without a window, on Android's C library);
//   - NEEDED on every native library and Python module of FreeCAD, Fission180XR and pivy
//     (stage.py's preload.txt, linked --no-as-needed), so ONE dlopen() loads them all as ONE load
//     group before Python starts. Why (app-shell.md section 6.3; fission-apk.md):
//       * Android's libc++ compares type_info by address, and the Android linker resolves a
//         library's symbols within the group of the dlopen() that loaded it: a type without a key
//         function (Xerces' DOM interfaces, Boost's exception wrappers, ...) would get one type_info
//         per group, and dynamic_cast / catch would fail between FreeCAD's libraries and a module
//         Python imported later (its own dlopen()). In one group every library binds the same copy.
//       * PartGui.so needs "Part.so", a name Android never installs: in the group the linker
//         matches it against the SONAME of the library already loaded (libpym.lib.Part.so).
//     Python's later import of a module finds the same file already loaded and reuses it.
//   - two definitions that take precedence, in this group only, over the ones FreeCAD would get
//     (the group's root is searched first: bionic linker.cpp soinfo_do_lookup, local group in
//     breadth-first order). Both exist because FreeCAD's own code assumes a desktop:
//       * readlink("/proc/self/exe"): FreeCAD finds its home folder (Mod/, lib/, Ext/) from it
//         (src/App/ApplicationDirectories.cpp findHomePath, Linux branch). On Android that is the
//         system's /system/bin/app_process64 (every app is forked from the zygote), so FreeCAD
//         would look in /system/. Answered here with <F180_HOME>/bin/Fission180 (the empty file
//         the activity makes; FreeCAD's home = bin/..). Every other path: the real system call.
//       * QSurfaceFormat::setDefaultFormat(): FreeCAD asks Qt for desktop OpenGL, compatibility
//         profile (src/Gui/Application.cpp runApplication). The Quest has only OpenGL ES (EGL
//         offers no desktop OpenGL config there), so Qt's shared context and VR's context
//         (fission180/vr_view.py, which takes the shared context's format) could not be made.
//         Here a desktop-OpenGL request becomes OpenGL ES 3.2 (the manifest's level); FreeCAD's
//         Coin keeps its desktop calls, translated by gl4es inside VR's context.
//     A FreeCAD patch (FISSION180:, core-patches.md) can replace either; this file then changes
//     nothing (the readlink answer equals the patch's, and a format already OpenGL ES is passed on
//     as it is). Every substitution is logged once ("[Fission 180] ...", logcat tag Fission180).
// (no FORTIFY wrappers: this file defines readlink itself)
#undef _FORTIFY_SOURCE
#include <QSurfaceFormat>

#include <android/log.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <sys/syscall.h>
#include <unistd.h>

#include <atomic>
#include <cerrno>
#include <cstdlib>
#include <cstring>

extern "C" int fission180_freecad_main(int argc, char** argv);
extern "C" int fission180_freecad_cmd_main(int argc, char** argv);

namespace {

void logOnce(std::atomic<bool>& done, const char* fmt, const char* a = "", const char* b = "")
{
    bool expected = false;
    if (done.compare_exchange_strong(expected, true)) {
        __android_log_print(ANDROID_LOG_INFO, "Fission180", fmt, a, b);
    }
}

std::atomic<bool> s_readlinkLogged {false};
std::atomic<bool> s_formatLogged {false};

}  // namespace

// --- readlink ---------------------------------------------------------------------------------
extern "C" __attribute__((visibility("default"))) ssize_t readlink(const char* path, char* buf,
                                                                    size_t size)
{
    const char* home = getenv("F180_HOME");
    if (path && home && *home && std::strcmp(path, "/proc/self/exe") == 0) {
        char exe[4096];
        const int n = snprintf(exe, sizeof(exe), "%s/bin/Fission180", home);
        if (n > 0 && static_cast<size_t>(n) < sizeof(exe)) {
            // readlink() semantics: no terminating zero, truncated to the buffer
            const size_t len = static_cast<size_t>(n) < size ? static_cast<size_t>(n) : size;
            std::memcpy(buf, exe, len);
            logOnce(s_readlinkLogged,
                    "[Fission 180] FreeCAD's home: /proc/self/exe answered with %s (the app's "
                    "files; Android's own value is the system's app_process64)%s",
                    exe);
            return static_cast<ssize_t>(len);
        }
    }
    // The system call itself (aarch64 has readlinkat only), never libc's readlink: that name
    // may resolve back to this function.
    return static_cast<ssize_t>(syscall(__NR_readlinkat, AT_FDCWD, path, buf, size));
}

// --- QSurfaceFormat::setDefaultFormat -------------------------------------------------------------
void QSurfaceFormat::setDefaultFormat(const QSurfaceFormat& format)
{
    using SetDefault = void (*)(const QSurfaceFormat&);
    static SetDefault real = [] {
        void* qtGui = dlopen("libQt6Gui_arm64-v8a.so", RTLD_NOW | RTLD_NOLOAD);
        void* f = qtGui ? dlsym(qtGui, "_ZN14QSurfaceFormat16setDefaultFormatERKS_") : nullptr;
        return reinterpret_cast<SetDefault>(f);
    }();
    if (!real) {
        __android_log_print(ANDROID_LOG_ERROR, "Fission180",
                            "[Fission 180] Qt's QSurfaceFormat::setDefaultFormat not found: %s",
                            dlerror());
        return;
    }
    if (format.renderableType() == QSurfaceFormat::OpenGLES) {
        real(format);
        return;
    }
    QSurfaceFormat es(format);
    es.setRenderableType(QSurfaceFormat::OpenGLES);
    es.setProfile(QSurfaceFormat::NoProfile);
    es.setVersion(3, 2);
    es.setOption(QSurfaceFormat::DeprecatedFunctions, false);
    if (es.depthBufferSize() < 24) {
        es.setDepthBufferSize(24);
    }
    if (es.stencilBufferSize() < 8) {
        es.setStencilBufferSize(8);
    }
    logOnce(s_formatLogged,
            "[Fission 180] FreeCAD asked Qt for %s; on the Quest it gets OpenGL ES 3.2%s",
            format.renderableType() == QSurfaceFormat::OpenGL ? "desktop OpenGL" : "a default OpenGL");
    real(es);
}

// --- entries ------------------------------------------------------------------------------------
extern "C" __attribute__((visibility("default"))) int fission180_app_main(int argc, char** argv)
{
    return fission180_freecad_main(argc, argv);
}

// FreeCAD without a window (FreeCAD's own MainCmd.cpp): only tools/fission180/android/app/
// qemu_check.sh calls it, to run FreeCAD + Fission on Android's C library under qemu.
extern "C" __attribute__((visibility("default"))) int fission180_app_console(int argc, char** argv)
{
    return fission180_freecad_cmd_main(argc, argv);
}
