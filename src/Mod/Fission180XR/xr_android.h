// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR on the Quest (Android only): what the headset's Android needs beyond the PC
// code in xr_view.cpp. Ported from W1's working test app (tools/fission180/quest_spike/src:
// f180_gles.h, xr_app.cpp); why each piece is so: docs/fission180/quest-native/fission180xr-android.md.
//
//  - Java: Khronos' Android loader and XR_KHR_android_create_instance need the JavaVM and the
//    activity. This module is loaded by Python's import (dlopen), so no JNI_OnLoad of its own
//    runs; it asks Qt, which runs the activity (QJniEnvironment::javaVM(),
//    QNativeInterface::QAndroidApplication::context()).
//  - OpenGL ES: VR draws in ONE EGL context for the whole life of the app, made here once from
//    the display (and, when it fits, the configuration) of the context Python made current
//    (fission180/vr_view.py's QOpenGLContext). gl4es keeps a single picture of the GL state for
//    the whole process (it binds no state to a context it did not make itself), and Python makes
//    a new QOpenGLContext at every VR start: started on Python's context, gl4es would believe a
//    fresh context still had the previous one's bindings and switches. Every call that draws or
//    talks to OpenXR's OpenGL ES side runs inside a GlScope (this context current, Python's put
//    back afterwards).
//  - The real OpenGL ES (RealGles): the few calls that must go past gl4es. OpenXR's swapchain
//    images are attached with the REAL glFramebufferTexture2D on a framebuffer gl4es made (through
//    gl4es they are replaced by an empty texture of its own); sRGB encoding is switched off with
//    GL_EXT_sRGB_write_control (Coin's colours are already display colours); the test picture is
//    read back with the real glReadPixels. Their names have no "gl" prefix, so the rename header
//    leaves them alone; Android's GLES library is opened privately (RTLD_LOCAL) so its names never
//    join the program's.

#pragma once

#if defined(__ANDROID__)

#include <EGL/egl.h>

#include "xr_format.h"  // (the picture format, chosen from what the runtime offers)

#include <string>

namespace Fission180XR
{
namespace Android
{

// -- Java -----------------------------------------------------------------------------------------
// Khronos' loader started with the JavaVM and Qt's activity (once per process: the loader keeps
// them). False with message when Qt has no activity here or the loader refused.
bool startLoader(std::string& message);
void* javaVm();    // JavaVM* (after startLoader)
void* activity();  // the activity, a JNI global reference held for the app's life (after startLoader)

// -- the real OpenGL ES -----------------------------------------------------------------------------
using GLenumR = unsigned int;
using GLuintR = unsigned int;
using GLintR = int;

// The OpenGL ES enums used with RealGles (gl4es' desktop gl.h lacks some).
constexpr GLenumR kTexture2D = 0x0DE1;
constexpr GLenumR kFramebuffer = 0x8D40;
constexpr GLenumR kColorAttachment0 = 0x8CE0;
constexpr GLenumR kFramebufferComplete = 0x8CD5;
constexpr GLenumR kRgba = 0x1908;
constexpr GLenumR kUnsignedByte = 0x1401;
constexpr GLenumR kPackAlignment = 0x0D05;
constexpr GLenumR kFramebufferSrgb = 0x8DB9;  // GL_FRAMEBUFFER_SRGB_EXT (GL_EXT_sRGB_write_control)
constexpr GLenumR kExtensions = 0x1F03;
constexpr GLenumR kVersion = 0x1F02;
constexpr GLenumR kRenderer = 0x1F01;
constexpr GLenumR kNumExtensions = 0x821D;
constexpr GLenumR kDepthAttachment = 0x8D00;
constexpr GLenumR kStencilAttachment = 0x8D20;

struct RealGles
{
    void (*framebufferTexture2D)(GLenumR, GLenumR, GLenumR, GLuintR, int) = nullptr;
    GLenumR (*checkFramebufferStatus)(GLenumR) = nullptr;
    void (*readPixels)(int, int, int, int, GLenumR, GLenumR, void*) = nullptr;
    void (*pixelStorei)(GLenumR, int) = nullptr;
    void (*getIntegerv)(GLenumR, GLintR*) = nullptr;
    const unsigned char* (*getString)(GLenumR) = nullptr;
    const unsigned char* (*getStringi)(GLenumR, GLuintR) = nullptr;
    void (*enable)(GLenumR) = nullptr;
    void (*disable)(GLenumR) = nullptr;
    GLenumR (*getError)() = nullptr;
    // (OpenGL ES 3.0; when missing, invalidateDepthStencil() does nothing)
    void (*invalidateFramebuffer)(GLenumR, int, const GLenumR*) = nullptr;

    // True when every function above was found (Android's GLES library, then eglGetProcAddress),
    // invalidateFramebuffer apart.
    bool load(std::string& message);
    bool hasExtension(const char* name) const;
    // The bound framebuffer's depth and stencil values are not needed any more: a tile GPU (the
    // Quest's Adreno) then never writes them back to memory, provided nothing ended the render
    // pass before (a flush, a read-back, a detach: renderEye says the order). A hint; it changes
    // no picture.
    // depthToo false: only the stencil (the depth is read later: the kept picture).
    void invalidateDepthStencil(bool depthToo) const;
    // Also gl4es' "get proc address": every OpenGL ES function gl4es itself calls comes from here.
    static void* lookup(const char* name);
};

RealGles& real();

// -- VR's OpenGL ES context -------------------------------------------------------------------------
// The first call (Python's VR context current) makes VR's own context (OpenGL ES 3, a 16 x 16
// pbuffer it never draws to) and starts gl4es on it; later calls only say whether it exists.
// False with message when there is no current EGL context, no OpenGL ES 3, or gl4es lacks a
// function it needs.
bool startGl(std::string& message);
bool glStarted();
EGLDisplay display();
EGLConfig config();
EGLContext context();
// GL_EXT_sRGB_write_control (an sRGB swapchain only when its encoding can be switched off).
bool srgbWriteControl();
// "OpenGL ES 3.2 ... / Adreno ...; gl4es: 2.1 gl4es wrapper ..." (for the start message).
const std::string& glInfo();
// Coin's cache context for VR's context: the one of the first start, kept for every later
// start (the same GL context: Coin's display lists and buffers stay valid, and those of nodes
// freed since are deleted at the next drawing, not left behind as they would be under a new id).
unsigned int cacheContext(unsigned int fromPython);

// VR's context current while it lives (when it exists), what was current before put back after.
class GlScope
{
public:
    GlScope();
    ~GlScope();
    GlScope(const GlScope&) = delete;
    GlScope& operator=(const GlScope&) = delete;

private:
    bool _switched = false;
    EGLDisplay _display = EGL_NO_DISPLAY;
    EGLContext _context = EGL_NO_CONTEXT;
    EGLSurface _draw = EGL_NO_SURFACE;
    EGLSurface _read = EGL_NO_SURFACE;
};

// gl4es sends what it still holds back (the last glBegin / glEnd batch, glBitmap text and markers)
// to the real OpenGL ES, WITHOUT a real glFlush (gl4es' own glFlush sends it and then flushes).
void sendHeldDrawing();

// One line to Android's log (logcat tag Fission180), prefixed "[Fission 180]".
void log(const char* format, ...);

}  // namespace Android
}  // namespace Fission180XR

#endif  // __ANDROID__
