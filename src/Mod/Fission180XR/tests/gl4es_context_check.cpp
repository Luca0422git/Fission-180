// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR on the Quest: a Linux check of two things Fission180XR's Android code rests on
// (docs/fission180/quest-native/fission180xr-android.md, section 2.3 and 2.5). Runs on Mesa's EGL
// (surfaceless, OpenGL ES 3) with W1's Linux gl4es (tools/fission180/quest_spike/build_linux.sh):
//   stale    gl4es started on a context A that is then replaced by a new one, B (as Python's VR
//            context is at every VR start): gl4es' single state no longer matches the driver's
//            (expected; this is why the module draws in a context of its own)
//   noflush  the module's way without gl4es sending what it holds before the real read / detach:
//            the last glBegin / glEnd batch never reaches the picture (expected; why renderEye
//            calls sendHeldDrawing)
//   own      the module's way: VR's own context V, gl4es on it, Python's context P1 replaced by P2
//            between two VR starts; each start draws into an image made outside gl4es (as OpenXR's)
//            attached with the real glFramebufferTexture2D and read back with the real glReadPixels;
//            the end of each eye as renderEye on Android: gl4es_pre_swap (gl4es sends what it
//            holds, no real flush), the real glInvalidateFramebuffer(depth, stencil), the
//            read-back, gl4es' glFlush. The real calls gl4es makes are recorded (its "get proc
//            address" hands it recording wrappers), so the order is checked: every real draw of the
//            eye before the invalidation, no real glFlush before it, one after it.
// Build and run (each mode in its own process: gl4es starts once per process):
//   L=.fission180-cache/quest-spike/build/linux
//   g++ -std=c++17 -include $L/f180_gl_names.h -idirafter $L/gl4es/src/include (continued)
//       src/Mod/Fission180XR/tests/gl4es_context_check.cpp -o /tmp/gl4es_context_check (continued)
//       -L$L/gl4es/src/lib -lgl4es_f180 -lEGL -ldl -Wl,-rpath,$PWD/$L/gl4es/src/lib
//   for m in stale noflush own; do LIBGL_NOBANNER=1 /tmp/gl4es_context_check $m; done
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GL/gl.h>
#include <dlfcn.h>
extern "C" {
#include <gl4esinit.h>
}
#include <cstdio>
#include <cstring>
#include <string>

extern "C" void gl4es_pre_swap(void);  // (exported by gl4es built with NOEGL; the module's sendHeldDrawing)

static void* gles()
{
    static void* h = dlopen("libGLESv2.so.2", RTLD_NOW | RTLD_LOCAL);
    return h;
}
static void* realLookup(const char* name)
{
    void* p = dlsym(gles(), name);
    return p ? p : reinterpret_cast<void*>(eglGetProcAddress(name));
}

// The real calls that matter for the end of an eye, recorded in order while `recording`:
// 'D' a draw (glDrawArrays / glDrawElements), 'I' glInvalidateFramebuffer, 'F' glFlush; the test
// itself adds 'P' where it calls gl4es_pre_swap.
static std::string calls;
static bool recording = false;
typedef void (*DrawArraysFn)(unsigned, int, int);
typedef void (*DrawElementsFn)(unsigned, int, unsigned, const void*);
typedef void (*InvalidateFn)(unsigned, int, const unsigned*);
typedef void (*FlushFn)();
static DrawArraysFn realDrawArrays;
static DrawElementsFn realDrawElements;
static InvalidateFn realInvalidate;
static FlushFn realFlush;
static void recDrawArrays(unsigned m, int f, int c)
{
    if (recording) calls += 'D';
    realDrawArrays(m, f, c);
}
static void recDrawElements(unsigned m, int c, unsigned t, const void* i)
{
    if (recording) calls += 'D';
    realDrawElements(m, c, t, i);
}
static void recInvalidate(unsigned t, int n, const unsigned* a)
{
    if (recording) calls += 'I';
    realInvalidate(t, n, a);
}
static void recFlush()
{
    if (recording) calls += 'F';
    realFlush();
}
// gl4es' "get proc address" and the module's RealGles: the recording wrappers for those four.
static void* lookup(const char* name)
{
    void* p = realLookup(name);
    if (p == nullptr) {
        return nullptr;
    }
    if (std::strcmp(name, "glDrawArrays") == 0) {
        realDrawArrays = (DrawArraysFn)p;
        return (void*)&recDrawArrays;
    }
    if (std::strcmp(name, "glDrawElements") == 0) {
        realDrawElements = (DrawElementsFn)p;
        return (void*)&recDrawElements;
    }
    if (std::strcmp(name, "glInvalidateFramebuffer") == 0) {
        realInvalidate = (InvalidateFn)p;
        return (void*)&recInvalidate;
    }
    if (std::strcmp(name, "glFlush") == 0) {
        realFlush = (FlushFn)p;
        return (void*)&recFlush;
    }
    return p;
}
static void fbSize(int* w, int* h) { *w = 16; *h = 16; }

typedef unsigned char (*IsEnabledFn)(unsigned);
typedef void (*GenTexFn)(int, unsigned*);
typedef void (*BindTexFn)(unsigned, unsigned);
typedef void (*TexStorageFn)(unsigned, int, unsigned, int, int);
typedef void (*FbTexFn)(unsigned, unsigned, unsigned, unsigned, int);
typedef unsigned (*StatusFn)(unsigned);
typedef void (*ReadFn)(int, int, int, int, unsigned, unsigned, void*);
typedef void (*PixelStoreFn)(unsigned, int);
typedef void (*GetIntFn)(unsigned, int*);

static EGLDisplay display;
static EGLConfig config;

static EGLContext makeContext()
{
    const EGLint attrs[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE};
    return eglCreateContext(display, config, EGL_NO_CONTEXT, attrs);
}

static int fails = 0;
static void check(bool ok, const char* what)
{
    std::printf("%s: %s\n", ok ? "PASS" : "FAIL", what);
    if (!ok) {
        ++fails;
    }
}


// The module's GLFunctions on Android: gl4es' FBO functions by name (gl4es_GetProcAddress).
struct G
{
    void (*genFramebuffers)(int, unsigned*);
    void (*deleteFramebuffers)(int, const unsigned*);
    void (*bindFramebuffer)(unsigned, unsigned);
    void (*genRenderbuffers)(int, unsigned*);
    void (*deleteRenderbuffers)(int, const unsigned*);
    void (*bindRenderbuffer)(unsigned, unsigned);
    void (*renderbufferStorage)(unsigned, unsigned, int, int);
    void (*framebufferRenderbuffer)(unsigned, unsigned, unsigned, unsigned);
    void load()
    {
        genFramebuffers = (decltype(genFramebuffers))gl4es_GetProcAddress("glGenFramebuffers");
        deleteFramebuffers = (decltype(deleteFramebuffers))gl4es_GetProcAddress("glDeleteFramebuffers");
        bindFramebuffer = (decltype(bindFramebuffer))gl4es_GetProcAddress("glBindFramebuffer");
        genRenderbuffers = (decltype(genRenderbuffers))gl4es_GetProcAddress("glGenRenderbuffers");
        deleteRenderbuffers = (decltype(deleteRenderbuffers))gl4es_GetProcAddress("glDeleteRenderbuffers");
        bindRenderbuffer = (decltype(bindRenderbuffer))gl4es_GetProcAddress("glBindRenderbuffer");
        renderbufferStorage = (decltype(renderbufferStorage))gl4es_GetProcAddress("glRenderbufferStorage");
        framebufferRenderbuffer = (decltype(framebufferRenderbuffer))gl4es_GetProcAddress("glFramebufferRenderbuffer");
    }
} g;

static void startGl4es()
{
    set_getprocaddress(&lookup);
    set_getmainfbsize(&fbSize);
    initialize_gl4es();
    while (glGetError() != GL_NO_ERROR) {
    }
    g.load();
}

// One "VR start" in the current context: an image made outside gl4es (real calls), gl4es' FBO with
// a gl4es depth buffer, the image attached with the real call, gl4es draws, real readback.
static bool flush = true;  // false: no sendHeldDrawing / invalidation / flush at the end of the eye

static bool drawOnce(float clearR, float quadG, const char* label)
{
    auto genTex = (GenTexFn)lookup("glGenTextures");
    auto bindTex = (BindTexFn)lookup("glBindTexture");
    auto storage = (TexStorageFn)lookup("glTexStorage2D");
    auto attach = (FbTexFn)lookup("glFramebufferTexture2D");
    auto status = (StatusFn)lookup("glCheckFramebufferStatus");
    auto readPixels = (ReadFn)lookup("glReadPixels");
    auto pixelStore = (PixelStoreFn)lookup("glPixelStorei");
    auto getInt = (GetIntFn)lookup("glGetIntegerv");
    auto invalidate = (InvalidateFn)lookup("glInvalidateFramebuffer");
    // the "swapchain image": made with the real GLES, the real 2D binding put back as gl4es had it
    int oldTex = 0;
    getInt(0x8069, &oldTex);
    unsigned image = 0;
    genTex(1, &image);
    bindTex(0x0DE1, image);
    storage(0x0DE1, 1, 0x8058, 64, 64);
    bindTex(0x0DE1, unsigned(oldTex));
    // gl4es' framebuffer and depth buffer (as createSwapchains on Android)
    GLuint fbo = 0, depth = 0;
    g.genFramebuffers(1, &fbo);
    g.genRenderbuffers(1, &depth);
    g.bindRenderbuffer(GL_RENDERBUFFER, depth);
    g.renderbufferStorage(GL_RENDERBUFFER, GL_DEPTH24_STENCIL8, 64, 64);
    g.bindRenderbuffer(GL_RENDERBUFFER, 0);
    GLint previous = 0;
    glGetIntegerv(GL_FRAMEBUFFER_BINDING, &previous);
    g.bindFramebuffer(GL_FRAMEBUFFER, fbo);
    g.framebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_STENCIL_ATTACHMENT, GL_RENDERBUFFER, depth);
    g.bindFramebuffer(GL_FRAMEBUFFER, GLuint(previous));
    // renderEye on Android
    glGetIntegerv(GL_FRAMEBUFFER_BINDING, &previous);
    g.bindFramebuffer(GL_FRAMEBUFFER, fbo);
    attach(0x8D40, 0x8CE0, 0x0DE1, image, 0);
    bool complete = status(0x8D40) == 0x8CD5;
    unsigned char px[64 * 64 * 4] = {0};
    if (complete) {
        glViewport(0, 0, 64, 64);
        glDisable(GL_SCISSOR_TEST);
        glEnable(GL_DEPTH_TEST);
        glDepthFunc(GL_LEQUAL);
        glDepthMask(GL_TRUE);
        glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
        glClearColor(clearR, 0, 0, 1);
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT | GL_STENCIL_BUFFER_BIT);
        glMatrixMode(GL_PROJECTION);
        glLoadIdentity();
        glMatrixMode(GL_MODELVIEW);
        glLoadIdentity();
        calls.clear();
        recording = true;
        glColor3f(0, quadG, 0);
        glBegin(GL_QUADS);
        glVertex3f(-0.5f, -0.5f, 0);
        glVertex3f(0.5f, -0.5f, 0);
        glVertex3f(0.5f, 0.5f, 0);
        glVertex3f(-0.5f, 0.5f, 0);
        glEnd();
        if (flush) {
            // renderEye's end of the eye on Android (xr_view.cpp): 1. gl4es sends what it holds,
            // no real flush; 2. depth and stencil invalidated with the real call
            calls += 'P';
            gl4es_pre_swap();
            const unsigned attachments[2] = {0x8D00, 0x8D20};  // GL_DEPTH_ATTACHMENT, GL_STENCIL_ATTACHMENT
            invalidate(0x8D40, 2, attachments);
        }
        // 3. the read-back
        int alignment = 4;
        getInt(0x0D05, &alignment);
        pixelStore(0x0D05, 1);
        readPixels(0, 0, 64, 64, 0x1908, 0x1401, px);
        pixelStore(0x0D05, alignment);
        if (flush) {
            glFlush();  // 4. gl4es' glFlush: nothing left in gl4es, the real flush
        }
        recording = false;
    }
    attach(0x8D40, 0x8CE0, 0x0DE1, 0, 0);
    g.bindFramebuffer(GL_FRAMEBUFFER, GLuint(previous));
    const unsigned char* corner = &px[0];
    const unsigned char* centre = &px[(32 * 64 + 32) * 4];
    char text[400];
    std::snprintf(text, sizeof(text), "%s: framebuffer complete", label);
    check(complete, text);
    std::snprintf(text, sizeof(text), "%s: corner is the clear colour (%d,%d,%d), centre the quad (%d,%d,%d)", label,
                  corner[0], corner[1], corner[2], centre[0], centre[1], centre[2]);
    bool ok = corner[0] > 200 * clearR - 5 && corner[0] < 255 * clearR + 5 && corner[1] < 5 && centre[0] < 5
        && centre[1] > 250 * quadG - 5 && centre[1] < 255 * quadG + 5;
    check(ok, text);
    if (flush) {
        // the order of the real calls from glBegin on: draws, then the invalidation, then the flush
        size_t i = calls.find('I');
        bool heldUntilPreSwap = calls.find('P') != std::string::npos && calls.find('D') > calls.find('P');
        bool drawsBefore = i != std::string::npos && calls.find('D') < i;
        bool noDrawAfter = i != std::string::npos && calls.find('D', i) == std::string::npos;
        bool noFlushBefore = i != std::string::npos && calls.find('F') > i;
        bool oneFlushAfter = i != std::string::npos && calls.find('F', i) != std::string::npos
            && calls.find('F', calls.find('F', i) + 1) == std::string::npos;
        std::snprintf(text, sizeof(text), "%s: real calls in order \"%s\" (P gl4es_pre_swap, D draw, I invalidate, "
                      "F flush): gl4es held the quad until P, drew it before the invalidation, no flush before it, one after",
                      label, calls.c_str());
        check(heldUntilPreSwap && drawsBefore && noDrawAfter && noFlushBefore && oneFlushAfter, text);
    }
    g.deleteFramebuffers(1, &fbo);
    g.deleteRenderbuffers(1, &depth);
    return ok;
}

// The module's GlScope.
struct Scope
{
    EGLContext own;
    EGLDisplay d;
    EGLContext c;
    EGLSurface dr, rd;
    explicit Scope(EGLContext v) : own(v)
    {
        d = eglGetCurrentDisplay();
        c = eglGetCurrentContext();
        dr = eglGetCurrentSurface(EGL_DRAW);
        rd = eglGetCurrentSurface(EGL_READ);
        eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, own);
    }
    ~Scope()
    {
        eglMakeCurrent(d, dr, rd, c);
    }
};

int main(int argc, char** argv)
{
    auto getPlatformDisplay = (PFNEGLGETPLATFORMDISPLAYEXTPROC)eglGetProcAddress("eglGetPlatformDisplayEXT");
    display = getPlatformDisplay(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, nullptr);
    eglInitialize(display, nullptr, nullptr);
    eglBindAPI(EGL_OPENGL_ES_API);
    const EGLint want[] = {EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT, EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8,
                           EGL_ALPHA_SIZE, 8, EGL_NONE};
    EGLint n = 0;
    eglChooseConfig(display, want, &config, 1, &n);
    auto isEnabled = (IsEnabledFn)lookup("glIsEnabled");
    std::string mode = argc > 1 ? argv[1] : "own";
    if (mode == "noflush") {
        // (the module's way without the flush: only the first start, expected to lose the quad)
        flush = false;
        EGLContext v = makeContext();
        eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, v);
        startGl4es();
        bool drawn = drawOnce(1.0f, 1.0f, "(expected to fail) no gl4es flush");
        fails = 0;
        check(!drawn, "(expected) without gl4es' flush the last glBegin/glEnd batch is not in the picture");
        std::printf("%s (%d failures)\n", fails == 0 ? "passed" : "FAILED", fails);
        return fails == 0 ? 0 : 1;
    }
    if (mode == "stale") {
        EGLContext a = makeContext();
        eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, a);
        startGl4es();
        glEnable(GL_BLEND);
        check(isEnabled(GL_BLEND) == 1, "context A: gl4es glEnable(GL_BLEND) reaches the driver");
        eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
        eglDestroyContext(display, a);
        EGLContext b = makeContext();  // (Python's QOpenGLContext at the next VR start)
        eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, b);
        glEnable(GL_BLEND);
        std::printf("context B after gl4es glEnable(GL_BLEND): gl4es says %d, the driver says %d\n",
                    int(glIsEnabled(GL_BLEND)), int(isEnabled(GL_BLEND)));
        check(isEnabled(GL_BLEND) == 0, "(expected) context B: gl4es skipped the call, its state no longer matches the driver's");
    }
    else {
        EGLContext p1 = makeContext();  // Python's first QOpenGLContext
        eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, p1);
        EGLContext v = makeContext();  // VR's own (startGl: from the current display/config)
        {
            Scope s(v);
            startGl4es();
            glEnable(GL_BLEND);
            glDisable(GL_BLEND);
            drawOnce(1.0f, 1.0f, "start 1 (Python's context P1)");
        }
        check(eglGetCurrentContext() == p1, "after start 1, Python's P1 is current again");
        eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
        eglDestroyContext(display, p1);  // VR stopped: Python's gl.destroy()
        EGLContext p2 = makeContext();  // the next VR start: a new QOpenGLContext
        eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, p2);
        {
            Scope s(v);
            glEnable(GL_BLEND);
            check(isEnabled(GL_BLEND) == 1, "start 2: gl4es' state still matches the driver (same context V)");
            glDisable(GL_BLEND);
            drawOnce(0.5f, 0.5f, "start 2 (Python's new context P2)");
        }
        check(eglGetCurrentContext() == p2, "after start 2, Python's P2 is current again");
    }
    std::printf("%s (%d failures)\n", fails == 0 ? "passed" : "FAILED", fails);
    return fails == 0 ? 0 : 1;
}
