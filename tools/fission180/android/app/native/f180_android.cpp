// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 on the Quest (W4b, app shell): shared helpers (see f180_android.h).
#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include "f180_android.h"

#include <cerrno>
#include <chrono>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <pthread.h>
#include <sys/stat.h>
#include <unistd.h>

#ifdef __ANDROID__
# include <android/log.h>
# include <QJniObject>
# include <QString>
#endif

namespace f180
{
namespace
{
const char* const kTag = "Fission180";

void vwrite(int priority, const char* fmt, va_list ap)
{
    char text[2048];
    vsnprintf(text, sizeof(text), fmt, ap);
#ifdef __ANDROID__
    __android_log_print(priority, kTag, "[Fission 180] %s", text);
#else
    (void)priority;
    fprintf(stderr, "[Fission 180] %s\n", text);
#endif
}

#ifdef __ANDROID__
constexpr int kInfo = ANDROID_LOG_INFO;
constexpr int kError = ANDROID_LOG_ERROR;
#else
constexpr int kInfo = 4;
constexpr int kError = 6;
#endif

// --- stdout / stderr -> logcat ------------------------------------------------------------------
int g_pipe[2] = {-1, -1};

void* pumpStdio(void*)
{
    // Reads the pipe that fds 1 and 2 now point at; one log line per text line.
    char buffer[4096];
    size_t used = 0;
    for (;;) {
        ssize_t n = read(g_pipe[0], buffer + used, sizeof(buffer) - 1 - used);
        if (n <= 0) {
            if (n < 0 && errno == EINTR) {
                continue;
            }
            break;
        }
        used += static_cast<size_t>(n);
        buffer[used] = '\0';
        char* start = buffer;
        char* newline;
        while ((newline = strchr(start, '\n')) != nullptr) {
            *newline = '\0';
#ifdef __ANDROID__
            __android_log_print(ANDROID_LOG_INFO, kTag, "[Fission 180] out: %s", start);
#endif
            start = newline + 1;
        }
        used = static_cast<size_t>(buffer + used - start);
        if (used == sizeof(buffer) - 1) {  // a very long line: flush it as it is
#ifdef __ANDROID__
            __android_log_print(ANDROID_LOG_INFO, kTag, "[Fission 180] out: %s", buffer);
#endif
            used = 0;
        }
        else if (used > 0) {
            memmove(buffer, start, used);
        }
    }
    return nullptr;
}
}  // namespace

void log(const char* fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vwrite(kInfo, fmt, ap);
    va_end(ap);
}

void logError(const char* fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vwrite(kError, fmt, ap);
    va_end(ap);
}

void redirectStdio()
{
#ifdef __ANDROID__
    static std::once_flag once;
    std::call_once(once, [] {
        // Line-buffered: a line appears in logcat as soon as it is complete.
        setvbuf(stdout, nullptr, _IOLBF, 0);
        setvbuf(stderr, nullptr, _IONBF, 0);
        if (pipe(g_pipe) != 0) {
            logError("stdout/stderr stay unrouted: pipe() failed (%s)", strerror(errno));
            return;
        }
        dup2(g_pipe[1], STDOUT_FILENO);
        dup2(g_pipe[1], STDERR_FILENO);
        pthread_t thread;
        if (pthread_create(&thread, nullptr, pumpStdio, nullptr) != 0) {
            logError("stdout/stderr stay unrouted: no thread");
            return;
        }
        pthread_detach(thread);
    });
#endif
}

std::string env(const char* name, const char* fallback)
{
    const char* value = getenv(name);
    return (value && *value) ? std::string(value) : std::string(fallback);
}

std::string waitForAppFiles()
{
#ifdef __ANDROID__
    // QJniObject finds the app's own classes through Qt's class loader (this thread is attached
    // to Java as "QtMainThread" by Qt); a Java exception is caught and cleared by QJniObject.
    const auto start = std::chrono::steady_clock::now();
    const QJniObject answer = QJniObject::callStaticObjectMethod(
        "org/fission180/FissionActivity", "waitForFiles", "()Ljava/lang/String;");
    const long long waited = std::chrono::duration_cast<std::chrono::milliseconds>(
                                 std::chrono::steady_clock::now() - start).count();
    if (!answer.isValid()) {
        logError("could not ask FissionActivity whether the app's files are ready (JNI)");
        return "could not ask FissionActivity whether the app's files are ready (JNI)";
    }
    const std::string error = answer.toString().toStdString();
    log("app files: %s after waiting %lld ms", error.empty() ? "ready" : "NOT ready", waited);
    return error;
#else
    return {};
#endif
}

bool showStatus(const std::string& text)
{
#ifdef __ANDROID__
    // (any thread Java knows: Python calls this on Qt's main thread, attached as "QtMainThread";
    // QJniObject clears a Java exception, and showStatus itself catches everything)
    const QJniObject jtext = QJniObject::fromString(QString::fromStdString(text));
    QJniObject::callStaticMethod<void>("org/fission180/FissionActivity", "showStatus",
                                       "(Ljava/lang/String;)V", jtext.object<jstring>());
    return true;
#else
    log("status screen (Android only): %s", text.empty() ? "(hidden)" : text.c_str());
    return false;
#endif
}

bool makeDirs(const std::string& path)
{
    if (path.empty()) {
        return false;
    }
    std::string partial;
    size_t pos = 0;
    while (pos != std::string::npos) {
        pos = path.find('/', pos + 1);
        partial = path.substr(0, pos);
        if (!partial.empty()) {
            mkdir(partial.c_str(), 0700);
        }
    }
    struct stat st {};
    return stat(path.c_str(), &st) == 0 && S_ISDIR(st.st_mode);
}

bool exists(const std::string& path)
{
    struct stat st {};
    return stat(path.c_str(), &st) == 0;
}

// --- the built-in Python module "_f180android" ---------------------------------------------------
namespace
{
PyObject* pyLog(PyObject*, PyObject* args)
{
    const char* text = nullptr;
    if (!PyArg_ParseTuple(args, "s", &text)) {
        return nullptr;
    }
    log("%s", text);
    Py_RETURN_NONE;
}

PyObject* pyLogError(PyObject*, PyObject* args)
{
    const char* text = nullptr;
    if (!PyArg_ParseTuple(args, "s", &text)) {
        return nullptr;
    }
    logError("%s", text);
    Py_RETURN_NONE;
}

// show_status(text) -> bool: the status screen (FissionActivity.showStatus); "" hides it.
PyObject* pyShowStatus(PyObject*, PyObject* args)
{
    const char* text = nullptr;
    if (!PyArg_ParseTuple(args, "s", &text)) {
        return nullptr;
    }
    const bool asked = showStatus(text);
    return PyBool_FromLong(asked ? 1 : 0);
}

PyMethodDef g_methods[] = {
    {"log", pyLog, METH_VARARGS, nullptr},
    {"log_error", pyLogError, METH_VARARGS, nullptr},
    {"show_status", pyShowStatus, METH_VARARGS, nullptr},
    {nullptr, nullptr, 0, nullptr},
};

PyModuleDef g_module = {PyModuleDef_HEAD_INIT, "_f180android", nullptr, -1, g_methods,
                        nullptr, nullptr, nullptr, nullptr};

PyObject* initModule()
{
    return PyModule_Create(&g_module);
}
}  // namespace

void registerPythonModule()
{
    if (PyImport_AppendInittab("_f180android", initModule) != 0) {
        logError("could not register the _f180android Python module");
    }
}

}  // namespace f180
