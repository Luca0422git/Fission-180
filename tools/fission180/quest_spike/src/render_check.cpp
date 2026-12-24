// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 Quest spike (W1): draws scenes offscreen and saves the pictures, to compare Coin
// through gl4es on OpenGL ES (F180_GL4ES) with Coin on desktop OpenGL (F180_DESKTOP_GL).
//
//   render_check OUT_DIR SIZE [--naive] SCENE.iv...
// Writes OUT_DIR/<scene>-<view>.png and OUT_DIR/results.json (GL strings, per picture: CPU ms of
// Coin's render action, ms including glFinish, pixels that are not background).
// gl4es: the colour picture is a texture made with real OpenGL ES calls, as OpenXR's swapchain
// images are, attached with the real glFramebufferTexture2D on an FBO gl4es made and bound.
// --naive attaches it through gl4es instead: the trap (gl4es draws into an empty texture of its
// own, the picture stays as cleared).
#include "spike_scene.h"

#include <EGL/egl.h>
#include <EGL/eglext.h>
#define GL_GLEXT_PROTOTYPES 1
#include <GL/gl.h>
#include <GL/glext.h>
#include <png.h>

#ifdef F180_GL4ES
#include "f180_gles.h"
#endif

#include <Inventor/elements/SoGLCacheContextElement.h>
#include <Inventor/nodes/SoSeparator.h>

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#ifndef GL_FRAMEBUFFER
#define GL_FRAMEBUFFER 0x8D40
#define GL_RENDERBUFFER 0x8D41
#define GL_COLOR_ATTACHMENT0 0x8CE0
#define GL_DEPTH_STENCIL_ATTACHMENT 0x821A
#define GL_DEPTH24_STENCIL8 0x88F0
#define GL_FRAMEBUFFER_COMPLETE 0x8CD5
#endif
#ifndef GL_DEPTH_ATTACHMENT
#define GL_DEPTH_ATTACHMENT 0x8D00
#endif
#ifndef GL_STENCIL_ATTACHMENT
#define GL_STENCIL_ATTACHMENT 0x8D20
#endif

namespace
{

using Clock = std::chrono::steady_clock;
const float kClear[4] = {0.18f, 0.20f, 0.24f, 1.0f};

bool writePng(const std::string& path, int w, int h, const std::vector<unsigned char>& rgba)
{
    FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) {
        return false;
    }
    png_structp png = png_create_write_struct(PNG_LIBPNG_VER_STRING, nullptr, nullptr, nullptr);
    png_infop info = png_create_info_struct(png);
    if (setjmp(png_jmpbuf(png))) {
        png_destroy_write_struct(&png, &info);
        std::fclose(f);
        return false;
    }
    png_init_io(png, f);
    png_set_IHDR(png, info, png_uint_32(w), png_uint_32(h), 8, PNG_COLOR_TYPE_RGBA, PNG_INTERLACE_NONE,
                 PNG_COMPRESSION_TYPE_DEFAULT, PNG_FILTER_TYPE_DEFAULT);
    png_write_info(png, info);
    for (int y = h - 1; y >= 0; --y) {  // (GL's first row is the bottom one)
        png_write_row(png, rgba.data() + size_t(y) * size_t(w) * 4);
    }
    png_write_end(png, nullptr);
    png_destroy_write_struct(&png, &info);
    std::fclose(f);
    return true;
}

// The framebuffer everything is drawn into.
struct Target
{
    unsigned int texture = 0, fbo = 0, depth = 0;
    int size = 0;
    bool ok = false;
    std::string message;
};

#ifdef F180_GL4ES
Target makeTarget(int size, bool naive)
{
    Target t;
    t.size = size;
    f180::RealGles& gl = f180::real();
    // The "swapchain image": made with real OpenGL ES calls (as OpenXR's runtime does); the
    // texture binding gl4es believes in is put back afterwards.
    f180::GLintR previous = 0;
    gl.getIntegerv(f180::kTextureBinding2D, &previous);
    gl.genTextures(1, &t.texture);
    gl.bindTexture(f180::kTexture2D, t.texture);
    gl.texStorage2D(f180::kTexture2D, 1, f180::kRgba8, size, size);
    gl.bindTexture(f180::kTexture2D, f180::GLuintR(previous));
    // The framebuffer and its depth buffer: gl4es' own (it tracks them).
    glGenFramebuffers(1, &t.fbo);
    glBindFramebuffer(GL_FRAMEBUFFER, t.fbo);
    if (naive) {
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, t.texture, 0);
    }
    else {
        gl.framebufferTexture2D(f180::kFramebuffer, f180::kColorAttachment0, f180::kTexture2D, t.texture, 0);
    }
    glGenRenderbuffers(1, &t.depth);
    glBindRenderbuffer(GL_RENDERBUFFER, t.depth);
    glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH24_STENCIL8, size, size);
    glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, t.depth);
    glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_STENCIL_ATTACHMENT, GL_RENDERBUFFER, t.depth);
    unsigned int status = gl.checkFramebufferStatus(f180::kFramebuffer);
    t.ok = status == f180::kFramebufferComplete;
    if (!t.ok) {
        char buf[64];
        std::snprintf(buf, sizeof(buf), "framebuffer incomplete: 0x%x", status);
        t.message = buf;
    }
    return t;
}

void readBack(const Target& t, std::vector<unsigned char>& rgba)
{
    // Read the real texture (whatever gl4es believes is attached): a second framebuffer of the real
    // GLES only, with the swapchain image attached, so the check sees what OpenXR would show.
    f180::RealGles& gl = f180::real();
    gl.finish();
    f180::GLintR previous = 0;
    gl.getIntegerv(f180::kFramebufferBinding, &previous);
    static unsigned int readFbo = 0;
    if (readFbo == 0) {
        auto gen = reinterpret_cast<void (*)(int, unsigned int*)>(f180::RealGles::lookup("glGenFramebuffers"));
        gen(1, &readFbo);
    }
    gl.bindFramebuffer(f180::kFramebuffer, readFbo);
    gl.framebufferTexture2D(f180::kFramebuffer, f180::kColorAttachment0, f180::kTexture2D, t.texture, 0);
    rgba.assign(size_t(t.size) * size_t(t.size) * 4, 0);
    gl.pixelStorei(f180::kPackAlignment, 1);
    gl.readPixels(0, 0, t.size, t.size, f180::kRgba, f180::kUnsignedByte, rgba.data());
    gl.bindFramebuffer(f180::kFramebuffer, f180::GLuintR(previous));
}

void finish()
{
    f180::real().finish();
}
#else
using GenFn = void (*)(int, unsigned int*);
using BindFn = void (*)(unsigned int, unsigned int);
using Tex2DFn = void (*)(unsigned int, unsigned int, unsigned int, unsigned int, int);
using StorageFn = void (*)(unsigned int, unsigned int, int, int);
using AttachRbFn = void (*)(unsigned int, unsigned int, unsigned int, unsigned int);
using StatusFn = unsigned int (*)(unsigned int);
template<typename F>
F proc(const char* name)
{
    return reinterpret_cast<F>(eglGetProcAddress(name));
}

Target makeTarget(int size, bool)
{
    Target t;
    t.size = size;
    glGenTextures(1, &t.texture);
    glBindTexture(GL_TEXTURE_2D, t.texture);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, size, size, 0, GL_RGBA, GL_UNSIGNED_BYTE, nullptr);
    glBindTexture(GL_TEXTURE_2D, 0);
    proc<GenFn>("glGenFramebuffers")(1, &t.fbo);
    proc<BindFn>("glBindFramebuffer")(GL_FRAMEBUFFER, t.fbo);
    proc<Tex2DFn>("glFramebufferTexture2D")(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, t.texture, 0);
    proc<GenFn>("glGenRenderbuffers")(1, &t.depth);
    proc<BindFn>("glBindRenderbuffer")(GL_RENDERBUFFER, t.depth);
    proc<StorageFn>("glRenderbufferStorage")(GL_RENDERBUFFER, GL_DEPTH24_STENCIL8, size, size);
    proc<AttachRbFn>("glFramebufferRenderbuffer")(GL_FRAMEBUFFER, GL_DEPTH_STENCIL_ATTACHMENT, GL_RENDERBUFFER,
                                                  t.depth);
    unsigned int status = proc<StatusFn>("glCheckFramebufferStatus")(GL_FRAMEBUFFER);
    t.ok = status == GL_FRAMEBUFFER_COMPLETE;
    if (!t.ok) {
        t.message = "framebuffer incomplete";
    }
    return t;
}

void readBack(const Target& t, std::vector<unsigned char>& rgba)
{
    glFinish();
    rgba.assign(size_t(t.size) * size_t(t.size) * 4, 0);
    glPixelStorei(GL_PACK_ALIGNMENT, 1);
    glReadPixels(0, 0, t.size, t.size, GL_RGBA, GL_UNSIGNED_BYTE, rgba.data());
}

void finish()
{
    glFinish();
}
#endif

bool startContext(std::string& message, std::string& glInfo)
{
    auto getPlatformDisplay =
        reinterpret_cast<PFNEGLGETPLATFORMDISPLAYEXTPROC>(eglGetProcAddress("eglGetPlatformDisplayEXT"));
    EGLDisplay dpy = getPlatformDisplay ? getPlatformDisplay(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, nullptr)
                                        : eglGetDisplay(EGL_DEFAULT_DISPLAY);
    EGLint major = 0, minor = 0;
    if (dpy == EGL_NO_DISPLAY || !eglInitialize(dpy, &major, &minor)) {
        message = "no EGL display";
        return false;
    }
#ifdef F180_GL4ES
    eglBindAPI(EGL_OPENGL_ES_API);
    const EGLint configAttribs[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT, EGL_NONE};
    const EGLint contextAttribs[] = {EGL_CONTEXT_MAJOR_VERSION, 3, EGL_NONE};
#else
    eglBindAPI(EGL_OPENGL_API);
    const EGLint configAttribs[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_BIT, EGL_NONE};
    const EGLint contextAttribs[] = {EGL_CONTEXT_OPENGL_PROFILE_MASK, EGL_CONTEXT_OPENGL_COMPATIBILITY_PROFILE_BIT,
                                     EGL_NONE};
#endif
    EGLConfig config = nullptr;
    EGLint found = 0;
    if (!eglChooseConfig(dpy, configAttribs, &config, 1, &found) || found == 0) {
        message = "no EGL config";
        return false;
    }
    EGLContext ctx = eglCreateContext(dpy, config, EGL_NO_CONTEXT, contextAttribs);
    if (ctx == EGL_NO_CONTEXT || !eglMakeCurrent(dpy, EGL_NO_SURFACE, EGL_NO_SURFACE, ctx)) {
        message = "cannot make an EGL context current";
        return false;
    }
#ifdef F180_GL4ES
    if (!f180::startGl4es(1, 1, message)) {
        return false;
    }
    glInfo = "gl4es: " + f180::gl4esVersion() + "; under it: "
        + reinterpret_cast<const char*>(f180::real().getString(f180::kVersion)) + " / "
        + reinterpret_cast<const char*>(f180::real().getString(f180::kRenderer));
#else
    glInfo = std::string("desktop: ") + reinterpret_cast<const char*>(glGetString(GL_VERSION)) + " / "
        + reinterpret_cast<const char*>(glGetString(GL_RENDERER));
#endif
    return true;
}

std::string jsonEscape(const std::string& s)
{
    std::string out;
    for (char c : s) {
        if (c == '"' || c == '\\') {
            out += '\\';
        }
        out += (c == '\n') ? ' ' : c;
    }
    return out;
}

}  // namespace

int main(int argc, char** argv)
{
    if (argc < 4) {
        std::fprintf(stderr, "usage: render_check OUT_DIR SIZE [--naive] SCENE.iv...\n");
        return 2;
    }
    std::string out = argv[1];
    int size = std::atoi(argv[2]);
    bool naive = false;
    std::vector<std::string> files;
    for (int i = 3; i < argc; ++i) {
        if (std::strcmp(argv[i], "--naive") == 0) {
            naive = true;
        }
        else {
            files.push_back(argv[i]);
        }
    }
    std::string message, glInfo;
    if (!startContext(message, glInfo)) {
        std::fprintf(stderr, "[Fission 180] render_check: %s\n", message.c_str());
        return 1;
    }
    std::printf("[Fission 180] render_check: %s\n", glInfo.c_str());
    f180::Scenes::initCoin();
    f180::Scenes scenes;
    for (const std::string& f : files) {
        if (!scenes.addFile(f, message)) {
            std::fprintf(stderr, "[Fission 180] render_check: %s\n", message.c_str());
            return 1;
        }
    }
    Target target = makeTarget(size, naive);
    if (!target.ok) {
        std::fprintf(stderr, "[Fission 180] render_check: %s\n", target.message.c_str());
        return 1;
    }
    f180::Renderer renderer(SoGLCacheContextElement::getUniqueCacheContext());
    struct View
    {
        const char* name;
        SbVec3f dir;
    };
    const View views[] = {{"iso", SbVec3f(-1, 1, -1)}, {"front", SbVec3f(0, 1, 0)}, {"top", SbVec3f(0, 0, -1)}};
    FILE* json = std::fopen((out + "/results.json").c_str(), "w");
    std::fprintf(json, "{\"gl\": \"%s\", \"naive\": %s, \"size\": %d, \"pictures\": [\n", jsonEscape(glInfo).c_str(),
                 naive ? "true" : "false", size);
    bool first = true;
    for (int s = 0; s < scenes.count(); ++s) {
        const f180::SceneInfo& info = scenes.info(s);
        for (const View& v : views) {
            renderer.drawView(scenes.scene(s), v.dir, size, size, kClear);  // (first draw builds caches)
            finish();
            std::vector<double> cpu, total;
            // (F180_DRAWS: how many timed draws after the first; the picture is the last one)
            const char* drawsEnv = std::getenv("F180_DRAWS");
            const int draws = drawsEnv ? std::max(0, std::atoi(drawsEnv)) : 10;
            for (int i = 0; i < draws; ++i) {
                auto t0 = Clock::now();
                renderer.drawView(scenes.scene(s), v.dir, size, size, kClear);
                auto t1 = Clock::now();
                finish();
                auto t2 = Clock::now();
                cpu.push_back(std::chrono::duration<double, std::milli>(t1 - t0).count());
                total.push_back(std::chrono::duration<double, std::milli>(t2 - t0).count());
            }
            if (cpu.empty()) {
                cpu.push_back(0);
                total.push_back(0);
            }
            std::sort(cpu.begin(), cpu.end());
            std::sort(total.begin(), total.end());
            const size_t mid = cpu.size() / 2, last = cpu.size() - 1;
            std::vector<unsigned char> rgba;
            readBack(target, rgba);
            long drawn = 0;
            for (size_t p = 0; p < rgba.size(); p += 4) {
                int dr = std::abs(int(rgba[p]) - int(kClear[0] * 255 + 0.5f));
                int dg = std::abs(int(rgba[p + 1]) - int(kClear[1] * 255 + 0.5f));
                int db = std::abs(int(rgba[p + 2]) - int(kClear[2] * 255 + 0.5f));
                drawn += (dr + dg + db) > 6 ? 1 : 0;
            }
            std::string base = info.name.substr(0, info.name.find_last_of('.'));
            std::string png = out + "/" + base + "-" + v.name + ".png";
            writePng(png, size, size, rgba);
            std::fprintf(json,
                         "%s {\"scene\": \"%s\", \"view\": \"%s\", \"triangles\": %d, \"lines\": %d, "
                         "\"cpu_ms_median\": %.3f, \"cpu_ms_min\": %.3f, \"cpu_ms_max\": %.3f, "
                         "\"finish_ms_median\": %.3f, \"drawn_pixels\": %ld, \"png\": \"%s\"}",
                         first ? "" : ",\n", base.c_str(), v.name, info.triangles, info.lines, cpu[mid], cpu[0], cpu[last],
                         total[mid], drawn, png.c_str());
            first = false;
            std::printf("[Fission 180] render_check: %s %s: %.2f ms (cpu), %.2f ms (finished), %ld pixels drawn\n",
                        base.c_str(), v.name, cpu[mid], total[mid], drawn);
        }
    }
    std::fprintf(json, "\n]}\n");
    std::fclose(json);
    return 0;
}
