// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 Quest spike (W1): see f180_gles.h. Compiled with f180_gl_names.h (gl4es' names).
#include "f180_gles.h"

#include <EGL/egl.h>
#include <GL/gl.h>  // gl4es' desktop GL header (glGetString is f180_glGetString here)
#include <dlfcn.h>

#include <cstring>

extern "C" {
#include <gl4esinit.h>
}

namespace f180
{

namespace
{
RealGles gReal;
int gMainWidth = 1, gMainHeight = 1;

void* glesLibrary()
{
    static void* handle = nullptr;
    static bool tried = false;
    if (!tried) {
        tried = true;
        // RTLD_LOCAL: these names never join the program's global symbols.
#ifdef __ANDROID__
        const char* names[] = {"libGLESv3.so", "libGLESv2.so", nullptr};
#else
        const char* names[] = {"libGLESv2.so.2", "libGLESv2.so", nullptr};
#endif
        for (int i = 0; names[i] != nullptr && handle == nullptr; ++i) {
            handle = dlopen(names[i], RTLD_NOW | RTLD_LOCAL);
        }
    }
    return handle;
}

void mainFramebufferSize(int* width, int* height)
{
    *width = gMainWidth;
    *height = gMainHeight;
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
    if (void* lib = glesLibrary()) {
        p = dlsym(lib, name);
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
    ok &= get(genTextures, "glGenTextures", missing);
    ok &= get(deleteTextures, "glDeleteTextures", missing);
    ok &= get(bindTexture, "glBindTexture", missing);
    ok &= get(texImage2D, "glTexImage2D", missing);
    ok &= get(texStorage2D, "glTexStorage2D", missing);
    ok &= get(framebufferTexture2D, "glFramebufferTexture2D", missing);
    ok &= get(checkFramebufferStatus, "glCheckFramebufferStatus", missing);
    ok &= get(bindFramebuffer, "glBindFramebuffer", missing);
    ok &= get(readPixels, "glReadPixels", missing);
    ok &= get(pixelStorei, "glPixelStorei", missing);
    ok &= get(getIntegerv, "glGetIntegerv", missing);
    ok &= get(getString, "glGetString", missing);
    ok &= get(getStringi, "glGetStringi", missing);
    ok &= get(enable, "glEnable", missing);
    ok &= get(disable, "glDisable", missing);
    ok &= get(finish, "glFinish", missing);
    ok &= get(getError, "glGetError", missing);
    if (!ok) {
        message = "OpenGL ES functions not found: " + missing;
    }
    return ok;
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

bool startGl4es(int width, int height, std::string& message)
{
    if (eglGetCurrentContext() == EGL_NO_CONTEXT) {
        message = "no current EGL context to start gl4es on";
        return false;
    }
    if (!gReal.load(message)) {
        return false;
    }
    gMainWidth = width;
    gMainHeight = height;
    static bool started = false;
    if (!started) {
        set_getprocaddress(&RealGles::lookup);
        set_getmainfbsize(&mainFramebufferSize);
        initialize_gl4es();
        started = true;
        // gl4es' probing of the context leaves an error behind (GL_INVALID_OPERATION, seen on
        // Mesa): cleared, so Coin starts on a clean context (it warns otherwise).
        for (int i = 0; i < 16 && glGetError() != GL_NO_ERROR; ++i) {
        }
        for (int i = 0; i < 16 && gReal.getError() != 0; ++i) {
        }
    }
    return true;
}

std::string gl4esVersion()
{
    const char* v = reinterpret_cast<const char*>(glGetString(GL_VERSION));
    const char* r = reinterpret_cast<const char*>(glGetString(GL_RENDERER));
    return std::string(v ? v : "?") + " / " + (r ? r : "?");
}

}  // namespace f180
