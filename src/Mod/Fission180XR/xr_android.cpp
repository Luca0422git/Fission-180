// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR on the Quest (Android only): see xr_android.h. Compiled, like every file of this
// module on Android, with f180_gl_names.h force-included (glGetString here is gl4es').

#include "xr_platform.h"  // (first: EGL, gl4es' GL/gl.h, OpenXR's Android platform header)

#include "xr_android.h"

#if defined(__ANDROID__)

#include <QtCore/QCoreApplication>
#include <QtCore/QJniEnvironment>
#include <QtCore/QJniObject>
#include <QtCore/qcoreapplication_platform.h>

#include <android/log.h>
#include <dlfcn.h>

#include <cstdarg>
#include <cstdio>
#include <cstring>

#ifndef EGL_OPENGL_ES3_BIT
#define EGL_OPENGL_ES3_BIT 0x00000040
#endif

namespace Fission180XR
{
namespace Android
{

void log(const char* format, ...)
{
    char text[1024];
    va_list args;
    va_start(args, format);
    std::vsnprintf(text, sizeof(text), format, args);
    va_end(args);
    __android_log_print(ANDROID_LOG_INFO, "Fission180", "[Fission 180] %s", text);
}

// -- Java -----------------------------------------------------------------------------------------
namespace
{
JavaVM* gVm = nullptr;
QJniObject* gActivity = nullptr;  // (never freed: the loader keeps using it, and the JVM may be gone at exit)
bool gLoaderStarted = false;
}  // namespace

bool startLoader(std::string& message)
{
    if (gLoaderStarted) {
        return true;
    }
    if (QCoreApplication::instance() == nullptr) {
        message = "VR on Android needs Qt's application (none is running)";
        return false;
    }
    JavaVM* vm = QJniEnvironment::javaVM();
    QJniObject context = QNativeInterface::QAndroidApplication::context();
    if (vm == nullptr || !context.isValid()) {
        message = "Qt gave no Java VM or Android context (VR needs both)";
        return false;
    }
    if (!QNativeInterface::QAndroidApplication::isActivityContext()) {
        message = "Qt runs without an activity here: the headset's VR runtime needs Fission's activity";
        return false;
    }
    PFN_xrInitializeLoaderKHR initialize = nullptr;
    XrResult r = xrGetInstanceProcAddr(XR_NULL_HANDLE, "xrInitializeLoaderKHR",
                                       reinterpret_cast<PFN_xrVoidFunction*>(&initialize));
    if (XR_FAILED(r) || initialize == nullptr) {
        message = "the OpenXR loader has no xrInitializeLoaderKHR (not Khronos' Android loader?)";
        return false;
    }
    if (gActivity == nullptr) {
        gActivity = new QJniObject(context);  // (a global reference, as long as the app runs)
    }
    XrLoaderInitInfoAndroidKHR info {XR_TYPE_LOADER_INIT_INFO_ANDROID_KHR};
    info.applicationVM = vm;
    info.applicationContext = gActivity->object();
    r = initialize(reinterpret_cast<const XrLoaderInitInfoBaseHeaderKHR*>(&info));
    if (XR_FAILED(r)) {
        message = "the OpenXR loader would not start (xrInitializeLoaderKHR: XrResult " + std::to_string(int(r)) + ")";
        return false;
    }
    gVm = vm;
    gLoaderStarted = true;
    return true;
}

void* javaVm()
{
    return gVm;
}

void* activity()
{
    return gActivity != nullptr ? static_cast<void*>(gActivity->object()) : nullptr;
}

// -- the real OpenGL ES -----------------------------------------------------------------------------
namespace
{
RealGles gReal;

void* glesLibrary()
{
    static void* handle = nullptr;
    static bool tried = false;
    if (!tried) {
        tried = true;
        // RTLD_LOCAL: these names never join the program's global symbols.
        const char* names[] = {"libGLESv3.so", "libGLESv2.so", nullptr};
        for (int i = 0; names[i] != nullptr && handle == nullptr; ++i) {
            handle = dlopen(names[i], RTLD_NOW | RTLD_LOCAL);
        }
    }
    return handle;
}

template<typename F>
bool get(F& out, const char* name, std::string& missing)
{
    out = reinterpret_cast<F>(RealGles::lookup(name));
    if (out == nullptr) {
        missing += missing.empty() ? name : std::string(", ") + name;
        return false;
    }
    return true;
}
}  // namespace

RealGles& real()
{
    return gReal;
}

void* RealGles::lookup(const char* name)
{
    void* p = nullptr;
    if (void* library = glesLibrary()) {
        p = dlsym(library, name);
    }
    if (p == nullptr) {
        p = reinterpret_cast<void*>(eglGetProcAddress(name));
    }
    return p;
}

bool RealGles::load(std::string& message)
{
    std::string missing;
    bool ok = true;
    ok &= get(framebufferTexture2D, "glFramebufferTexture2D", missing);
    ok &= get(checkFramebufferStatus, "glCheckFramebufferStatus", missing);
    ok &= get(readPixels, "glReadPixels", missing);
    ok &= get(pixelStorei, "glPixelStorei", missing);
    ok &= get(getIntegerv, "glGetIntegerv", missing);
    ok &= get(getString, "glGetString", missing);
    ok &= get(getStringi, "glGetStringi", missing);
    ok &= get(enable, "glEnable", missing);
    ok &= get(disable, "glDisable", missing);
    ok &= get(getError, "glGetError", missing);
    if (!ok) {
        message = "OpenGL ES functions not found: " + missing;
    }
    invalidateFramebuffer = reinterpret_cast<decltype(invalidateFramebuffer)>(lookup("glInvalidateFramebuffer"));
    return ok;
}

// gl4es' "before swapping buffers" hook (exported by gl4es built with NOEGL, not in gl4esinit.h):
// it draws gl4es' pending glBegin / glEnd list and its glBitmap batch, and calls no real glFlush
// (gl4es/src/gl/gl4es.c, gl4es_pre_swap). Its only other work is gl4es' own main framebuffer,
// which exists only when gl4es makes the EGL surfaces itself (glx/glx.c, not built for Android:
// gl4es/src/CMakeLists.txt): here nothing.
extern "C" void gl4es_pre_swap(void);

void sendHeldDrawing()
{
    gl4es_pre_swap();
}

void RealGles::invalidateDepthStencil(bool depthToo) const
{
    if (invalidateFramebuffer != nullptr) {
        const GLenumR attachments[2] = {kStencilAttachment, kDepthAttachment};
        invalidateFramebuffer(kFramebuffer, depthToo ? 2 : 1, attachments);
    }
}

bool RealGles::hasExtension(const char* name) const
{
    GLintR count = 0;
    getIntegerv(kNumExtensions, &count);
    for (GLintR i = 0; i < count; ++i) {
        const char* e = reinterpret_cast<const char*>(getStringi(kExtensions, GLuintR(i)));
        if (e != nullptr && std::strcmp(e, name) == 0) {
            return true;
        }
    }
    return false;
}

// -- VR's OpenGL ES context -------------------------------------------------------------------------
namespace
{
struct VrGl
{
    EGLDisplay display = EGL_NO_DISPLAY;
    EGLConfig config = nullptr;
    EGLContext context = EGL_NO_CONTEXT;
    EGLSurface surface = EGL_NO_SURFACE;
    bool srgbWriteControl = false;
    std::string info;
    bool haveCacheContext = false;
    unsigned int cacheContext = 0;
};
VrGl gGl;

void mainFramebufferSize(int* width, int* height)
{
    *width = 16;  // (the pbuffer's: gl4es never draws to it, every picture goes to OpenXR's)
    *height = 16;
}

// The configuration of the context Python made current when it can make an OpenGL ES 3 pbuffer
// context, else one chosen as W1's test app does.
EGLConfig chooseConfig(EGLDisplay display, EGLContext current)
{
    EGLint id = 0;
    EGLConfig config = nullptr;
    EGLint found = 0;
    if (eglQueryContext(display, current, EGL_CONFIG_ID, &id) == EGL_TRUE) {
        const EGLint byId[] = {EGL_CONFIG_ID, id, EGL_NONE};
        if (eglChooseConfig(display, byId, &config, 1, &found) == EGL_TRUE && found == 1) {
            EGLint renderable = 0, surfaces = 0;
            eglGetConfigAttrib(display, config, EGL_RENDERABLE_TYPE, &renderable);
            eglGetConfigAttrib(display, config, EGL_SURFACE_TYPE, &surfaces);
            if ((renderable & EGL_OPENGL_ES3_BIT) != 0 && (surfaces & EGL_PBUFFER_BIT) != 0) {
                return config;
            }
        }
    }
    const EGLint wanted[] = {EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT, EGL_SURFACE_TYPE, EGL_PBUFFER_BIT,
                             EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8, EGL_NONE};
    found = 0;
    if (eglChooseConfig(display, wanted, &config, 1, &found) == EGL_TRUE && found == 1) {
        return config;
    }
    return nullptr;
}

void forget()
{
    if (gGl.display != EGL_NO_DISPLAY) {
        if (gGl.surface != EGL_NO_SURFACE) {
            eglDestroySurface(gGl.display, gGl.surface);
        }
        if (gGl.context != EGL_NO_CONTEXT) {
            eglDestroyContext(gGl.display, gGl.context);
        }
    }
    gGl = VrGl();
}
}  // namespace

bool startGl(std::string& message)
{
    if (gGl.context != EGL_NO_CONTEXT) {
        return true;
    }
    EGLDisplay display = eglGetCurrentDisplay();
    EGLContext current = eglGetCurrentContext();
    if (display == EGL_NO_DISPLAY || current == EGL_NO_CONTEXT) {
        message = "VR's OpenGL ES context is not current (no EGL context)";
        return false;
    }
    EGLConfig config = chooseConfig(display, current);
    if (config == nullptr) {
        message = "no EGL configuration for OpenGL ES 3 (the headset's VR runtime needs it)";
        return false;
    }
    const EGLint contextAttributes[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE};
    EGLContext context = eglCreateContext(display, config, EGL_NO_CONTEXT, contextAttributes);
    if (context == EGL_NO_CONTEXT) {
        char error[16];
        std::snprintf(error, sizeof(error), "0x%x", unsigned(eglGetError()));
        message = std::string("cannot make an OpenGL ES 3 context for VR (EGL error ") + error + ")";
        return false;
    }
    // (a tiny pbuffer, never drawn to: every picture goes to OpenXR's images; with
    //  EGL_KHR_surfaceless_context no surface at all if the pbuffer is refused)
    const EGLint pbufferAttributes[] = {EGL_WIDTH, 16, EGL_HEIGHT, 16, EGL_NONE};
    EGLSurface surface = eglCreatePbufferSurface(display, config, pbufferAttributes);
    if (surface == EGL_NO_SURFACE) {
        const char* extensions = eglQueryString(display, EGL_EXTENSIONS);
        if (extensions == nullptr || std::strstr(extensions, "EGL_KHR_surfaceless_context") == nullptr) {
            eglDestroyContext(display, context);
            message = "cannot make a surface for VR's OpenGL ES context";
            return false;
        }
    }
    gGl.display = display;
    gGl.config = config;
    gGl.context = context;
    gGl.surface = surface;

    GlScope scope;  // (VR's context current from here; Python's put back at the end)
    if (eglGetCurrentContext() != context) {
        forget();
        message = "cannot make VR's OpenGL ES context current";
        return false;
    }
    if (!gReal.load(message)) {
        forget();
        return false;
    }
    static bool gl4esStarted = false;  // (gl4es starts once per process: initialize_gl4es only runs once)
    if (!gl4esStarted) {
        set_getprocaddress(&RealGles::lookup);
        set_getmainfbsize(&mainFramebufferSize);
        initialize_gl4es();
        gl4esStarted = true;
        // gl4es' probing of the context leaves an error behind (GL_INVALID_OPERATION, seen on
        // Mesa by W1): cleared, so Coin starts on a clean context.
        for (int i = 0; i < 16 && glGetError() != GL_NO_ERROR; ++i) {
        }
        for (int i = 0; i < 16 && gReal.getError() != 0; ++i) {
        }
    }
    auto text = [](const unsigned char* s) { return std::string(s != nullptr ? reinterpret_cast<const char*>(s) : "?"); };
    gGl.srgbWriteControl = gReal.hasExtension("GL_EXT_sRGB_write_control");
    gGl.info = text(gReal.getString(kVersion)) + " / " + text(gReal.getString(kRenderer)) + "; gl4es "
        + text(glGetString(GL_VERSION)) + "; sRGB write control " + (gGl.srgbWriteControl ? "yes" : "no");
    log("VR's OpenGL ES context: %s", gGl.info.c_str());
    return true;
}

bool glStarted()
{
    return gGl.context != EGL_NO_CONTEXT;
}

EGLDisplay display()
{
    return gGl.display;
}

EGLConfig config()
{
    return gGl.config;
}

EGLContext context()
{
    return gGl.context;
}

bool srgbWriteControl()
{
    return gGl.srgbWriteControl;
}

const std::string& glInfo()
{
    return gGl.info;
}

unsigned int cacheContext(unsigned int fromPython)
{
    if (!gGl.haveCacheContext) {
        gGl.cacheContext = fromPython;
        gGl.haveCacheContext = true;
    }
    return gGl.cacheContext;
}

GlScope::GlScope()
{
    if (gGl.context == EGL_NO_CONTEXT) {
        return;
    }
    EGLContext current = eglGetCurrentContext();
    if (current == gGl.context) {
        return;  // (already current: a scope inside a scope)
    }
    _display = eglGetCurrentDisplay();
    _context = current;
    _draw = eglGetCurrentSurface(EGL_DRAW);
    _read = eglGetCurrentSurface(EGL_READ);
    _switched = eglMakeCurrent(gGl.display, gGl.surface, gGl.surface, gGl.context) == EGL_TRUE;
    if (!_switched) {
        static bool told = false;
        if (!told) {
            told = true;
            log("cannot make VR's OpenGL ES context current (EGL error 0x%x)", unsigned(eglGetError()));
        }
    }
}

GlScope::~GlScope()
{
    if (!_switched) {
        return;
    }
    if (_display == EGL_NO_DISPLAY || _context == EGL_NO_CONTEXT) {
        eglMakeCurrent(gGl.display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
    }
    else {
        eglMakeCurrent(_display, _draw, _read, _context);
    }
}

}  // namespace Android
}  // namespace Fission180XR

#endif  // __ANDROID__
