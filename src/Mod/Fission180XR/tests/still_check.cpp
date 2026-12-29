// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR: the kept picture (xr_still.h) against the truth, on OpenGL ES 3 without a window
// (EGL, surfaceless: Mesa's software renderer will do). Built and run by tools/fission180/xr_check.sh.
//
// A made-up room (a table with a part on it, thin rods, VR's panel, a controller, a handle drawn on
// top) is drawn truly by a small ray tracer, with its depth as VR stores it. The head then moves; the
// kept picture drawn from the old one is compared with the room drawn truly from the new place, and so
// is what a headset does by itself when no new picture comes: the old picture turned, not moved.
//
//   still_check [FOLDER]       FOLDER: the pictures are written there too (.ppm)
//   exit 1 when a number is worse than it has to be, or the OpenGL state was not put back

#include "../xr_still.h"

#include <EGL/egl.h>
#include <EGL/eglext.h>

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

using namespace Fission180XR;
using namespace Fission180XR::Gl3;
using Still::Fov;

namespace
{
int failures = 0;

void check(bool ok, const std::string& what)
{
    std::printf("%s %s\n", ok ? "ok  " : "FAIL", what.c_str());
    failures += ok ? 0 : 1;
}

void* lookup(const char* name)
{
    return reinterpret_cast<void*>(eglGetProcAddress(name));
}

bool openGl()
{
    auto getDisplay = reinterpret_cast<PFNEGLGETPLATFORMDISPLAYEXTPROC>(eglGetProcAddress("eglGetPlatformDisplayEXT"));
    EGLDisplay display = getDisplay != nullptr ? getDisplay(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, nullptr)
                                               : eglGetDisplay(EGL_DEFAULT_DISPLAY);
    if (!eglInitialize(display, nullptr, nullptr) || !eglBindAPI(EGL_OPENGL_ES_API)) {
        return false;
    }
    const EGLint wants[] = {EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT, EGL_SURFACE_TYPE, 0, EGL_NONE};
    EGLConfig config = nullptr;
    EGLint count = 0;
    if (!eglChooseConfig(display, wants, &config, 1, &count) || count < 1) {
        return false;
    }
    const EGLint version[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE};
    EGLContext context = eglCreateContext(display, config, EGL_NO_CONTEXT, version);
    return context != EGL_NO_CONTEXT && eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, context);
}

// -- the made-up room --------------------------------------------------------------------------------------
const char* RoomVertex = R"(#version 300 es
void main()
{
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
    gl_Position = vec4(2.0 * p - 1.0, 0.0, 1.0);
}
)";
const char* RoomFragment = R"(#version 300 es
precision highp float;
uniform vec4 uFov;
uniform vec2 uSize;
uniform vec3 uEye;
uniform mat3 uTurn;
uniform vec4 uVoid;
uniform int uThings;   // 1: the room; 2: VR's own things; 3: both
out vec4 result;
float best;
vec3 normal;
int what;
vec3 local;
void box(vec3 o, vec3 d, vec3 c, vec3 h, float turn, int id)
{
    float s = sin(turn), k = cos(turn);
    mat3 r = mat3(k, 0.0, -s, 0.0, 1.0, 0.0, s, 0.0, k);
    vec3 p = (o - c) * r, v = d * r;
    vec3 a = (-h - p) / v, b = (h - p) / v;
    vec3 lo = min(a, b), hi = max(a, b);
    float t0 = max(max(lo.x, lo.y), lo.z), t1 = min(min(hi.x, hi.y), hi.z);
    if (t0 < t1 && t0 > 0.02 && t0 < best) {
        best = t0;
        what = id;
        local = p + t0 * v;
        vec3 n = -sign(v) * vec3(equal(vec3(t0), lo));
        normal = r * n;
    }
}
void ball(vec3 o, vec3 d, vec3 c, float radius, int id)
{
    vec3 p = o - c;
    float a = dot(d, d), b = dot(p, d), q = b * b - a * (dot(p, p) - radius * radius);
    if (q > 0.0) {
        float t = (-b - sqrt(q)) / a;
        if (t > 0.02 && t < best) {
            best = t;
            what = id;
            local = p + t * d;
            normal = normalize(local);
        }
    }
}
void pipe(vec3 o, vec3 d, vec3 c, float radius, float h, int id)   // upright
{
    vec2 p = o.xz - c.xz;
    float a = dot(d.xz, d.xz), b = dot(p, d.xz), q = b * b - a * (dot(p, p) - radius * radius);
    if (q > 0.0) {
        float t = (-b - sqrt(q)) / a;
        float y = o.y + t * d.y - c.y;
        if (t > 0.02 && t < best && abs(y) < h) {
            best = t;
            what = id;
            local = vec3(p + t * d.xz, y).xzy;
            normal = normalize(vec3(p.x + t * d.x, 0.0, p.y + t * d.z));
        }
        float cap = (c.y + h - o.y) / d.y;
        vec2 e = p + cap * d.xz;
        if (cap > 0.02 && cap < best && dot(e, e) < radius * radius) {
            best = cap;
            what = id;
            local = vec3(e.x, h, e.y);
            normal = vec3(0.0, 1.0, 0.0);
        }
    }
}
void main()
{
    vec2 at = gl_FragCoord.xy / uSize;
    vec3 ray = vec3(mix(uFov.x, uFov.y, at.x), mix(uFov.z, uFov.w, at.y), -1.0);
    vec3 d = uTurn * ray;
    best = 1.0e6;
    what = 0;
    float band = 2.0;
    if ((uThings & 1) != 0) {
        box(uEye, d, vec3(0.0, 0.72, -0.75), vec3(0.75, 0.02, 0.42), 0.0, 1);          // the table
        box(uEye, d, vec3(-0.05, 0.80, -0.62), vec3(0.16, 0.06, 0.10), 0.5, 2);        // the part
        box(uEye, d, vec3(-0.09, 0.90, -0.64), vec3(0.05, 0.04, 0.05), 0.5, 3);
        pipe(uEye, d, vec3(0.03, 0.90, -0.60), 0.03, 0.05, 4);
        for (int i = 0; i < 5; ++i) {                                                    // thin rods
            pipe(uEye, d, vec3(0.22 + 0.05 * float(i), 0.87, -0.55 - 0.03 * float(i)), 0.004, 0.13, 5);
        }
        box(uEye, d, vec3(0.32, 1.005, -0.61), vec3(0.14, 0.006, 0.05), -0.5, 6);
        ball(uEye, d, vec3(0.42, 0.80, -0.95), 0.06, 7);
        box(uEye, d, vec3(-0.55, 0.95, -1.25), vec3(0.10, 0.40, 0.03), 0.3, 8);
        box(uEye, d, vec3(0.6, 1.2, -2.6), vec3(0.5, 0.7, 0.05), -0.2, 8);
        if (d.y < 0.0) {                                                                 // the floor's lines
            float t = -uEye.y / d.y;
            vec3 p = uEye + t * d;
            if (t < best && length(p.xz) < 6.0) {
                vec2 g = abs(fract(p.xz * 2.0 + 0.5) - 0.5) / 2.0;
                if (min(g.x, g.y) < 0.006 + 0.0012 * t) {
                    best = t;
                    what = 9;
                    normal = vec3(0.0, 1.0, 0.0);
                    local = p;
                }
            }
        }
        // a handle drawn on top of the part
        float keep = best;
        int kept = what;
        vec3 keptNormal = normal, keptLocal = local;
        best = 1.0e6;
        box(uEye, d, vec3(-0.05, 0.84, -0.48), vec3(0.012, 0.012, 0.05), 0.5, 10);
        if (best < 1.0e5) {
            band = 1.0;
        }
        else {
            best = keep;
            what = kept;
            normal = keptNormal;
            local = keptLocal;
        }
    }
    if ((uThings & 2) != 0) {
        float keep = best;
        int kept = what;
        vec3 keptNormal = normal, keptLocal = local;
        best = 1.0e6;
        box(uEye, d, vec3(-0.42, 1.12, -0.52), vec3(0.17, 0.12, 0.002), 0.6, 11);   // a panel
        box(uEye, d, vec3(0.20, 1.02, -0.38), vec3(0.018, 0.012, 0.055), -0.2, 12); // a controller
        pipe(uEye, d, vec3(0.20, 0.99, -0.35), 0.014, 0.035, 12);
        if (best < 1.0e5) {
            band = 0.0;
        }
        else {
            best = keep;
            what = kept;
            normal = keptNormal;
            local = keptLocal;
        }
    }
    if (what == 0) {
        result = uVoid;
        gl_FragDepth = 1.0;
        return;
    }
    vec3 c = vec3(0.7);
    if (what == 1) c = mix(vec3(0.45, 0.36, 0.28), vec3(0.52, 0.42, 0.33), step(0.5, fract(local.x * 8.0)));
    if (what == 2) c = vec3(0.55, 0.62, 0.72);
    if (what == 3) c = vec3(0.75, 0.45, 0.25);
    if (what == 4) c = vec3(0.35, 0.65, 0.45);
    if (what == 5) c = vec3(0.80, 0.80, 0.82);
    if (what == 6) c = vec3(0.60, 0.30, 0.35);
    if (what == 7) c = vec3(0.30, 0.45, 0.80);
    if (what == 8) c = mix(vec3(0.5, 0.52, 0.56), vec3(0.62, 0.64, 0.68), step(0.5, fract(local.y * 6.0)));
    if (what == 9) c = vec3(0.36, 0.40, 0.46);
    if (what == 10) c = vec3(1.0, 0.75, 0.15);
    if (what == 12) c = vec3(0.24, 0.25, 0.28);
    if (what == 11) {   // rows as of writing
        vec2 cell = local.xy * vec2(160.0, 55.0);
        float letter = step(0.35, fract(cell.x)) * step(0.45, fract(cell.y))
            * step(0.25, fract(sin(dot(floor(cell), vec2(12.9, 78.2))) * 43758.5));
        c = mix(vec3(0.13, 0.15, 0.18), vec3(0.92, 0.94, 0.96), letter * step(abs(local.x), 0.15) * step(abs(local.y), 0.10));
    }
    else {
        c *= 0.45 + 0.55 * max(dot(normal, normalize(vec3(0.4, 0.8, 0.5))), 0.0);
    }
    float whole = (1.0 / 0.02 - 1.0 / best) / (1.0 / 0.02 - 1.0 / 1000.0);
    gl_FragDepth = band < 0.5 ? 0.5 * whole : (band < 1.5 ? 0.5 + 0.25 * whole : whole);
    result = vec4(c, 1.0);
}
)";

struct Target
{
    Uint colour = 0, depth = 0, framebuffer = 0;
};

struct Pictures
{
    int width, height;
    std::vector<unsigned char> rgba;
};

struct Room
{
    const Functions& gl;
    Uint program = 0, array = 0;

    explicit Room(const Functions& functions)
        : gl(functions)
    {
        program = gl.createProgram();
        for (int i = 0; i < 2; ++i) {
            const Uint s = gl.createShader(i == 0 ? kVertexShader : kFragmentShader);
            const char* text = i == 0 ? RoomVertex : RoomFragment;
            gl.shaderSource(s, 1, &text, nullptr);
            gl.compileShader(s);
            gl.attachShader(program, s);
            char log[600] = {0};
            gl.getShaderInfoLog(s, 599, nullptr, log);
            if (log[0] != 0) {
                std::printf("     %s\n", log);
            }
        }
        gl.linkProgram(program);
        gl.genVertexArrays(1, &array);
    }

    Target target(int w, int h, bool srgb = false) const
    {
        Target t;
        gl.genTextures(1, &t.colour);
        gl.bindTexture(kTexture2D, t.colour);
        gl.texImage2D(kTexture2D, 0, Int(srgb ? kSrgb8Alpha8 : kRgba8), w, h, 0, kRgba, kUnsignedByte, nullptr);
        gl.texParameteri(kTexture2D, kMinFilter, Int(kLinear));
        gl.genTextures(1, &t.depth);
        gl.bindTexture(kTexture2D, t.depth);
        gl.texImage2D(kTexture2D, 0, Int(kDepth24Stencil8), w, h, 0, kDepthStencil, kUnsignedInt248, nullptr);
        gl.texParameteri(kTexture2D, kMinFilter, Int(kNearest));
        gl.texParameteri(kTexture2D, kMagFilter, Int(kNearest));
        gl.genFramebuffers(1, &t.framebuffer);
        gl.bindFramebuffer(kFramebuffer, t.framebuffer);
        gl.framebufferTexture2D(kFramebuffer, kColorAttachment0, kTexture2D, t.colour, 0);
        gl.framebufferTexture2D(kFramebuffer, kDepthStencilAttachment, kTexture2D, t.depth, 0);
        if (gl.checkFramebufferStatus(kFramebuffer) != kFramebufferComplete) {
            std::printf("     a picture to draw into is not complete\n");
        }
        return t;
    }

    void draw(const Target& t, int w, int h, const Pose& eye, const Fov& fov, const float background[4], int things) const
    {
        plainState(gl);
        gl.bindFramebuffer(kFramebuffer, t.framebuffer);
        gl.viewport(0, 0, w, h);
        gl.enable(kDepthTest);
        gl.depthFunc(kAlways);
        gl.useProgram(program);
        gl.uniform4f(gl.getUniformLocation(program, "uFov"), float(fov.left), float(fov.right), float(fov.down), float(fov.up));
        gl.uniform2f(gl.getUniformLocation(program, "uSize"), float(w), float(h));
        gl.uniform4f(gl.getUniformLocation(program, "uVoid"), background[0], background[1], background[2], background[3]);
        gl.uniform1i(gl.getUniformLocation(program, "uThings"), things);
        static auto uniform3f = reinterpret_cast<void (*)(Int, float, float, float)>(lookup("glUniform3f"));
        uniform3f(gl.getUniformLocation(program, "uEye"), float(eye.position.x), float(eye.position.y), float(eye.position.z));
        float turn[9];
        Still::backMatrix(Pose(), eye, turn);
        gl.uniformMatrix3fv(gl.getUniformLocation(program, "uTurn"), 1, 0, turn);
        gl.bindVertexArray(array);
        gl.drawArrays(kTriangles, 0, 3);
    }

    Pictures read(const Target& t, int w, int h) const
    {
        Pictures p {w, h, std::vector<unsigned char>(size_t(w) * size_t(h) * 4)};
        gl.bindFramebuffer(kFramebuffer, t.framebuffer);
        gl.readPixels(0, 0, w, h, kRgba, kUnsignedByte, p.rgba.data());
        return p;
    }
};

void save(const Pictures& p, const std::string& file)
{
    std::FILE* f = std::fopen(file.c_str(), "wb");
    if (f == nullptr) {
        return;
    }
    std::fprintf(f, "P6\n%d %d\n255\n", p.width, p.height);
    for (int y = p.height - 1; y >= 0; --y) {
        for (int x = 0; x < p.width; ++x) {
            const unsigned char* c = &p.rgba[4 * (size_t(y) * size_t(p.width) + size_t(x))];
            // (what is see-through is shown on a plain grey green, as a room would be)
            unsigned char out[3];
            const int room[3] = {120, 135, 120};
            for (int k = 0; k < 3; ++k) {
                out[k] = static_cast<unsigned char>(std::min(255, c[k] + room[k] * (255 - c[3]) / 255));
            }
            std::fwrite(out, 1, 3, f);
        }
    }
    std::fclose(f);
}

// What a headset does with the last picture by itself: turned, not moved; black where it ends.
Pictures turnedOnly(const Pictures& old, const Pose& then, const Pose& now, const Fov& fov)
{
    Pictures out {old.width, old.height, std::vector<unsigned char>(old.rgba.size(), 0)};
    float m[9];
    Still::backMatrix(then, now, m);
    for (int y = 0; y < old.height; ++y) {
        for (int x = 0; x < old.width; ++x) {
            const double rx = fov.left + (fov.right - fov.left) * (x + 0.5) / old.width;
            const double ry = fov.down + (fov.up - fov.down) * (y + 0.5) / old.height;
            const double vx = m[0] * rx + m[3] * ry - m[6], vy = m[1] * rx + m[4] * ry - m[7], vz = m[2] * rx + m[5] * ry - m[8];
            unsigned char* to = &out.rgba[4 * (size_t(y) * size_t(old.width) + size_t(x))];
            to[3] = 255;
            if (vz > -1e-3) {
                continue;
            }
            const double ox = (vx / -vz - fov.left) / (fov.right - fov.left) * old.width - 0.5;
            const double oy = (vy / -vz - fov.down) / (fov.up - fov.down) * old.height - 0.5;
            if (ox < -0.5 || oy < -0.5 || ox > old.width - 0.5 || oy > old.height - 0.5) {
                continue;
            }
            const int ix = int(std::floor(ox)), iy = int(std::floor(oy));
            const double fx = ox - ix, fy = oy - iy;
            for (int k = 0; k < 4; ++k) {  // (smoothed, as a headset does and the kept picture too)
                double sum = 0;
                for (int j = 0; j < 4; ++j) {
                    const int px = std::min(std::max(ix + (j & 1), 0), old.width - 1);
                    const int py = std::min(std::max(iy + (j >> 1), 0), old.height - 1);
                    sum += ((j & 1) != 0 ? fx : 1 - fx) * (j > 1 ? fy : 1 - fy)
                        * old.rgba[4 * (size_t(py) * size_t(old.width) + size_t(px)) + size_t(k)];
                }
                to[k] = static_cast<unsigned char>(sum + 0.5);
            }
        }
    }
    return out;
}

struct Score
{
    double wrong = 0;  // percent of the pixels that look different from every one within two pixels of the truth
    double psnr = 0;
};

// Only where the old picture showed something can be judged (what lies beyond its edge nobody can know).
Score compare(const Pictures& truth, const Pictures& mine, const Pose& then, const Pose& now, const Fov& fov, double& known)
{
    float m[9];
    Still::backMatrix(then, now, m);
    size_t count = 0, wrong = 0;
    double sum = 0;
    const int w = truth.width, h = truth.height;
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const double rx = fov.left + (fov.right - fov.left) * (x + 0.5) / w;
            const double ry = fov.down + (fov.up - fov.down) * (y + 0.5) / h;
            const double vx = m[0] * rx + m[3] * ry - m[6], vy = m[1] * rx + m[4] * ry - m[7], vz = m[2] * rx + m[5] * ry - m[8];
            if (vz > -1e-3 || vx / -vz < fov.left || vx / -vz > fov.right || vy / -vz < fov.down || vy / -vz > fov.up) {
                continue;
            }
            ++count;
            const unsigned char* a = &mine.rgba[4 * (size_t(y) * size_t(w) + size_t(x))];
            const unsigned char* b = &truth.rgba[4 * (size_t(y) * size_t(w) + size_t(x))];
            for (int k = 0; k < 3; ++k) {
                sum += (a[k] - b[k]) * (a[k] - b[k]);
            }
            bool found = false;
            for (int dy = -2; dy <= 2 && !found; ++dy) {
                for (int dx = -2; dx <= 2 && !found; ++dx) {
                    const int px = std::min(std::max(x + dx, 0), w - 1), py = std::min(std::max(y + dy, 0), h - 1);
                    const unsigned char* c = &truth.rgba[4 * (size_t(py) * size_t(w) + size_t(px))];
                    found = std::abs(a[0] - c[0]) < 32 && std::abs(a[1] - c[1]) < 32 && std::abs(a[2] - c[2]) < 32
                        && std::abs(a[3] - c[3]) < 64;
                }
            }
            wrong += found ? 0 : 1;
        }
    }
    known = double(count) / (double(w) * h);
    Score s;
    s.wrong = count > 0 ? 100.0 * double(wrong) / double(count) : 0;
    s.psnr = count > 0 ? 10 * std::log10(255.0 * 255.0 / std::max(sum / (3.0 * double(count)), 1e-6)) : 0;
    return s;
}

Pose eyeOf(const Pose& head, int eye)
{
    Pose p = head;
    p.position = head.position + rotate(head.orientation, {eye == 0 ? -0.032 : 0.032, 0, 0});
    return p;
}
}  // namespace

int main(int argc, char** argv)
{
    const std::string folder = argc > 1 ? argv[1] : "";
    const bool big = std::getenv("STILL_BIG") != nullptr;  // (the Quest's own size: slow on a processor)
    if (!openGl()) {
        std::printf("FAIL no OpenGL ES 3 without a window here\n");
        return 1;
    }
    Still::Picture picture;
    std::string why;
    const bool made = picture.start(lookup, why);
    check(made, "the shaders of the kept picture are made" + (made ? "" : ": " + why));
    if (!picture.started()) {
        return 1;
    }
    const Functions& gl = picture.gl();
    std::printf("     %s\n", gl.version.c_str());

    const int w = big ? 1680 : 840, h = big ? 1760 : 880;
    // (a Quest 3's eyes, about)
    const Fov fovs[2] = {{-1.38, 0.84, -1.43, 0.97}, {-0.84, 1.38, -1.43, 0.97}};
    const double pi = 3.14159265358979323846;
    Pose head;
    head.position = {0, 1.30, 0};
    head.orientation = axisAngle({1, 0, 0}, -28 * pi / 180);

    Room room(gl);
    Target old[2], truth, mine;
    for (int through = 0; through < 2; ++through) {
        // (the second time with sRGB pictures that hold display values, their encoding off: the
        //  usual ones of a headset)
        const bool srgb = through == 1 && gl.srgbSwitch;
        for (Target* t : {&old[0], &old[1], &truth, &mine}) {
            *t = room.target(w, h, srgb);
        }
        Still::Look look;
        look.srgb = srgb;
        look.seeThrough = through == 1;
        const float plain[4] = {0.16f, 0.18f, 0.21f, 1.0f}, nothing[4] = {0, 0, 0, 0};
        std::copy(through ? nothing : plain, (through ? nothing : plain) + 4, look.background);
        Still::EyePicture eyes[2];
        for (int e = 0; e < 2; ++e) {
            room.draw(old[e], w, h, eyeOf(head, e), fovs[e], look.background, 3);
            eyes[e].colour = old[e].colour;
            eyes[e].depth = old[e].depth;
            eyes[e].width = w;
            eyes[e].height = h;
            eyes[e].pose = eyeOf(head, e);
            eyes[e].fov = fovs[e];
        }
        static auto finish = reinterpret_cast<void (*)()>(lookup("glFinish"));
        finish();
        const auto t0 = std::chrono::steady_clock::now();
        const bool taken = picture.take(eyes, look, why);
        finish();
        const double took = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
        check(taken, std::string("the picture is taken") + (taken ? "" : ": " + why));
        std::printf("     %s%s, %d x %d an eye, %d and %d squares, taken in %.0f ms on this processor\n",
                    through ? "the real room behind" : "a plain background", srgb ? ", sRGB pictures" : "", w, h, picture.quads(0), picture.quads(1), took);
        if (!picture.taken()) {
            return 1;
        }
        const Pictures before = room.read(old[0], w, h);
        if (!folder.empty()) {
            save(before, folder + (through ? "/through_old.ppm" : "/plain_old.ppm"));
        }

        struct Move
        {
            const char* name;
            Vec3 by;
            double yaw, pitch;
            double most;       // percent wrong that is allowed
        };
        const Move moves[] = {
            {"still", {0, 0, 0}, 0, 0, 0.3},
            {"2 cm right", {0.02, 0, 0}, 0, 0, 1.0},
            {"5 cm right", {0.05, 0, 0}, 0, 0, 2.0},
            {"5 cm up", {0, 0.05, 0}, 0, 0, 2.0},
            {"5 cm forward", {0, 0, -0.05}, 0, 0, 2.0},
            {"10 cm right", {0.10, 0, 0}, 0, 0, 3.5},
            {"10 cm left", {-0.10, 0, 0}, 0, 0, 3.5},
            {"10 cm back", {0, 0, 0.10}, 0, 0, 3.5},
            {"20 cm right", {0.20, 0, 0}, 0, 0, 7.0},
            {"5 deg turn", {0, 0, 0}, 5, 0, 2.2},
            {"15 deg turn", {0, 0, 0}, 15, 0, 2.2},
            {"30 deg turn", {0, 0, 0}, -30, 0, 2.2},
            {"15 deg up", {0, 0, 0}, 0, 15, 2.6},
            {"a look aside", {0.08, 0.02, -0.03}, -12, 5, 3.5},
        };
        std::printf("     %-14s %28s   %28s\n", "the head", "kept picture", "today (turned, not moved)");
        for (const Move& m : moves) {
            Pose now = head;
            now.position = head.position + m.by;
            now.orientation = axisAngle({0, 1, 0}, m.yaw * pi / 180) * head.orientation * axisAngle({1, 0, 0}, m.pitch * pi / 180);
            const Pose eye = eyeOf(now, 0);
            room.draw(truth, w, h, eye, fovs[0], look.background, 3);
            const Pictures right = room.read(truth, w, h);
            const bool drawn = picture.draw(0, mine.colour, w, h, eye, fovs[0], nullptr, now, why);
            if (!drawn) {
                check(false, "drawn: " + why);
                return 1;
            }
            const Pictures got = room.read(mine, w, h);
            const Pictures flat = turnedOnly(before, eyes[0].pose, eye, fovs[0]);
            double known = 0;
            const Score a = compare(right, got, eyes[0].pose, eye, fovs[0], known);
            const Score b = compare(right, flat, eyes[0].pose, eye, fovs[0], known);
            char line[220];
            std::snprintf(line, sizeof(line), "%-14s %6.2f %% wrong, %5.1f dB      %6.2f %% wrong, %5.1f dB   (of %3.0f %%)", m.name,
                          a.wrong, a.psnr, b.wrong, b.psnr, 100 * known);
            // (what turning alone gets wrong too is the smoothing of fine writing)
            check(a.wrong <= m.most && a.wrong <= b.wrong + 0.3, line);
            if (!folder.empty()) {
                std::string name = m.name;
                std::replace(name.begin(), name.end(), ' ', '_');
                const std::string start = folder + (through ? "/through_" : "/plain_") + name;
                save(right, start + "_true.ppm");
                save(got, start + "_kept.ppm");
                save(flat, start + "_today.ppm");
            }
        }
        // the ring
        if (!folder.empty()) {
            Still::Sign sign;
            for (int i = 0; i < 80; ++i) {
                Still::moveSign(sign, head, 0.6 + i / 72.0, 1 / 72.0);
            }
            picture.draw(0, mine.colour, w, h, eyes[0].pose, fovs[0], &sign, head, why);
            save(room.read(mine, w, h), folder + (through ? "/through_ring.ppm" : "/plain_ring.ppm"));
        }
    }

    // The context's state is put back: all that can be asked for, before and after.
    {
        const Enum numbers[] = {kCurrentProgram, kVertexArrayBinding, kArrayBufferBinding, kDrawFramebufferBinding,
                                kReadFramebufferBinding, kRenderbufferBinding, kActiveTexture, kDepthFunc, kBlendSrcRgb,
                                kBlendDstRgb, kBlendSrcAlpha, kBlendDstAlpha, kBlendEquationRgb, kBlendEquationAlpha,
                                kPixelPackBufferBinding, kPixelUnpackBufferBinding, kUnpackAlignment, kUnpackRowLength,
                                kPackAlignment, kPackRowLength, kDepthWritemask, kBlend, kDepthTest, kScissorTest,
                                kStencilTest, kCullFace, kPolygonOffsetFill, kDither, kRasterizerDiscard,
                                0x0B94 /* stencil fail */, 0x0B92 /* stencil func */, 0x0B45 /* cull face */, 0x0B46 /* front */};
        auto all = [&] {
            std::vector<Int> out;
            for (Enum n : numbers) {
                Int v[4] = {0};
                gl.getIntegerv(n, v);
                out.push_back(v[0]);
            }
            for (Enum n : {kViewport, kColorWritemask, kColorClearValue, kDepthRange, Enum(0x0C10) /* scissor box */}) {
                Int v[4] = {0};
                gl.getIntegerv(n, v);
                out.insert(out.end(), v, v + 4);
            }
            for (int unit = 0; unit < 4; ++unit) {
                Int active = 0, v = 0;
                gl.getIntegerv(kActiveTexture, &active);
                gl.activeTexture(kTexture0 + Enum(unit));
                gl.getIntegerv(kTextureBinding2D, &v);
                out.push_back(v);
                gl.getIntegerv(kSamplerBinding, &v);
                out.push_back(v);
                gl.activeTexture(Enum(active));
            }
            return out;
        };
        Uint names[6] = {0}, sampler = 0, buffer[2] = {0}, array = 0;
        gl.genTextures(3, names);
        gl.genSamplers(1, &sampler);
        gl.genBuffers(2, buffer);
        gl.genVertexArrays(1, &array);
        for (int i = 0; i < 3; ++i) {
            gl.activeTexture(kTexture0 + Enum(i));
            gl.bindTexture(kTexture2D, names[i]);
        }
        gl.bindSampler(1, sampler);
        gl.bindVertexArray(array);
        gl.bindBuffer(kArrayBuffer, buffer[0]);
        gl.bindBuffer(kPixelUnpackBuffer, buffer[1]);
        gl.useProgram(room.program);
        gl.bindFramebuffer(kFramebuffer, truth.framebuffer);
        gl.viewport(3, 4, 50, 60);
        gl.enable(kCullFace);
        gl.enable(kBlend);
        gl.enable(kScissorTest);
        gl.disable(kDither);
        gl.blendFuncSeparate(0x0302, 0x0303, 1, 0);
        gl.depthMask(0);
        gl.depthFunc(0x0201);
        gl.colorMask(1, 0, 1, 0);
        gl.clearColor(0, 1, 1, 0);
        gl.pixelStorei(kUnpackAlignment, 1);
        gl.pixelStorei(kPackAlignment, 2);
        const std::vector<Int> was = all();
        {
            StateKeeper state(gl);
            Still::Picture second;
            check(second.start(lookup, why), "a second picture can be made");
            Still::EyePicture eyes[2];
            for (int e = 0; e < 2; ++e) {
                eyes[e].colour = old[e].colour;
                eyes[e].depth = old[e].depth;
                eyes[e].width = w;
                eyes[e].height = h;
                eyes[e].pose = eyeOf(head, e);
                eyes[e].fov = fovs[e];
            }
            Still::Look look;
            second.take(eyes, look, why);
            Still::Sign sign;
            sign.placed = true;
            sign.shown = 1;
            sign.at = {0, 1, -1};
            const bool drawn = second.draw(1, mine.colour, w, h, eyes[1].pose, fovs[1], &sign, head, why);
            check(drawn, "and drawn, with the ring" + (drawn ? std::string() : ": " + why));
            second.destroy(true);
        }
        const std::vector<Int> is = all();
        size_t different = 0;
        for (size_t i = 0; i < was.size(); ++i) {
            if (was[i] != is[i]) {
                ++different;
                std::printf("     value %d was %d and is %d\n", int(i), was[i], is[i]);
            }
        }
        check(different == 0, "the state of OpenGL is as it was (" + std::to_string(was.size()) + " values)");
        check(gl.getError() == 0, "no OpenGL error is left");
    }
    picture.destroy(true);
    std::printf(failures == 0 ? "ALL OK\n" : "%d FAILED\n", failures);
    return failures == 0 ? 0 : 1;
}
