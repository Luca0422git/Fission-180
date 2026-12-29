// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR: see xr_still.h.

#include "xr_still.h"

#include <algorithm>
#include <cstdio>

namespace Fission180XR
{
namespace Still
{

using namespace Gl3;

// -- the shaders ------------------------------------------------------------------------------------------
namespace
{
const char* EsHead = "#version 300 es\n"
                     "precision highp float;\nprecision highp int;\nprecision highp sampler2D;\n";
const char* DesktopHead = "#version 130\n";

// Three points that cover the picture.
const char* FullVertex = R"(
void main()
{
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
    gl_Position = vec4(2.0 * p - 1.0, 0.0, 1.0);
}
)";

// The picture's copy. An sRGB texture is always read as light (linear): put back to display values.
const char* CopyFragment = R"(
uniform sampler2D uColour;
uniform int uSrgb;
out vec4 result;
void main()
{
    vec4 c = texelFetch(uColour, ivec2(gl_FragCoord.xy), 0);
    if (uSrgb != 0) {
        vec3 low = 12.92 * c.rgb;
        vec3 high = 1.055 * pow(max(c.rgb, vec3(0.0031308)), vec3(1.0 / 2.4)) - 0.055;
        c.rgb = mix(high, low, vec3(lessThanEqual(c.rgb, vec3(0.0031308))));
    }
    result = c;
}
)";

// A stored depth -> (q, band): xr_still_math.h's three parts of the depth buffer.
const char* DepthReader = R"(
uniform vec2 uQ;       // 1/near, 1/near - 1/far
uniform vec2 uParts;   // where the first and the second part of the depth buffer end
vec2 real(float d)
{
    float whole = d, band = 2.0;
    if (d <= uParts.x) {
        whole = d / uParts.x;
        band = 0.0;
    }
    else if (d <= uParts.y) {
        whole = (d - uParts.x) / (uParts.y - uParts.x);
        band = 1.0;
    }
    return vec2(max(uQ.x - whole * uQ.y, 0.0), band);
}
)";

// One cell measured: CellTexel.
const char* CellFragment = R"(
const int N = 8;
uniform sampler2D uDepth;
uniform sampler2D uColour;
uniform ivec2 uSize;
uniform vec4 uVoid;
uniform float uSplit;
out uvec4 result;
uint fixed24(float q)
{
    return uint(clamp(q / uQ.x, 0.0, 1.0) * 16777215.0 + 0.5);
}
void main()
{
    ivec2 p0 = min(ivec2(gl_FragCoord.xy) * N, uSize - 1);
    ivec2 p1 = min(p0 + N, uSize - 1);
    vec2 k00 = real(texelFetch(uDepth, p0, 0).r);
    float k10 = real(texelFetch(uDepth, ivec2(p1.x, p0.y), 0).r).x;
    float k01 = real(texelFetch(uDepth, ivec2(p0.x, p1.y), 0).r).x;
    float k11 = real(texelFetch(uDepth, p1, 0).r).x;
    vec2 size = max(vec2(p1 - p0), vec2(1.0));
    float lo = 1.0e9, hi = -1.0, off = 0.0;
    for (int y = 0; y <= N; ++y) {
        for (int x = 0; x <= N; ++x) {
            ivec2 p = min(p0 + ivec2(x, y), p1);
            float q = real(texelFetch(uDepth, p, 0).r).x;
            vec2 t = vec2(p - p0) / size;
            lo = min(lo, q);
            hi = max(hi, q);
            off = max(off, abs(q - mix(mix(k00.x, k10, t.x), mix(k01, k11, t.x), t.y)));
        }
    }
    bool two = off > uSplit && hi - lo > uSplit;
    float middle = 0.5 * (lo + hi);
    float nearSum = 0.0, nearCount = 0.0, farSum = 0.0, farCount = 0.0, nearBand = 2.0, farBand = 2.0;
    float faint = 0.0, plain = 0.0, pixels = 0.0;
    vec4 colour = vec4(0.0);
    for (int y = 0; y <= N; ++y) {
        for (int x = 0; x <= N; ++x) {
            ivec2 p = min(p0 + ivec2(x, y), p1);
            float d = texelFetch(uDepth, p, 0).r;
            vec2 r = real(d);
            vec4 c = texelFetch(uColour, p, 0);
            bool same = all(lessThanEqual(abs(c - uVoid), vec4(0.0199)));
            pixels += 1.0;
            plain += d >= 1.0 && all(lessThanEqual(abs(c - uVoid), vec4(0.0059))) ? 1.0 : 0.0;
            if (two && r.x >= middle) {
                nearSum += r.x;
                nearCount += 1.0;
                nearBand = min(nearBand, r.y);
            }
            else {
                farSum += r.x;
                farCount += 1.0;
                farBand = min(farBand, r.y);
                colour += c;
                faint += d >= 1.0 && !same ? 1.0 : 0.0;
            }
        }
    }
    farCount = max(farCount, 1.0);
    colour = clamp(colour / farCount, 0.0, 1.0);
    uvec4 bytes = uvec4(colour * 255.0 + 0.5);
    result.r = fixed24(k00.x) | (uint(k00.y) << 24u);
    result.g = two ? fixed24(nearSum / max(nearCount, 1.0)) | (uint(nearBand) << 24u) | (1u << 26u) : 0u;
    result.b = fixed24(farSum / farCount) | (uint(farBand) << 24u) | (2.0 * faint > farCount ? 1u << 26u : 0u)
        | (plain == pixels ? 1u << 27u : 0u);
    result.a = bytes.r | (bytes.g << 8u) | (bytes.b << 16u) | (bytes.a << 24u);
}
)";

// The surface, seen from where the eye is now; each thing in its own part of the depth buffer (VR's
// panels stay in front of the design).
const char* SurfaceVertex = R"(
in vec4 aPoint;   // u, v, q, keep
in float aBand;
uniform vec4 uThen;  // the old eye's tangents: left, right, down, up
uniform mat4 uMove;
uniform vec2 uParts;
out vec2 vAt;
flat out float vKeep;
void main()
{
    vec3 ray = vec3(mix(uThen.x, uThen.y, aPoint.x), mix(uThen.z, uThen.w, aPoint.y), -1.0);
    vec4 c = uMove * vec4(ray, aPoint.z);
    float lo = aBand < 0.5 ? 0.0 : (aBand < 1.5 ? uParts.x : 0.0);
    float hi = aBand < 0.5 ? uParts.x : (aBand < 1.5 ? uParts.y : 1.0);
    c.z = c.w * (2.0 * lo - 1.0) + (hi - lo) * (c.z + c.w);
    gl_Position = c;
    vAt = aPoint.xy;
    vKeep = aPoint.w;
}
)";

const char* SurfaceFragment = R"(
uniform sampler2D uColour;
uniform sampler2D uDepth;
uniform ivec2 uSize;
uniform vec2 uScale;  // from the old picture's place to the texture's
uniform vec4 uVoid;
uniform float uRim;
in vec2 vAt;
flat in float vKeep;
out vec4 result;
void main()
{
    if (vKeep != 0.0) {
        ivec2 p = clamp(ivec2(vAt * vec2(uSize)), ivec2(0), uSize - 1);
        float q = real(texelFetch(uDepth, p, 0).r).x;
        if ((vKeep > 0.0) != (q >= abs(vKeep))) {
            discard;
        }
    }
    result = textureLod(uColour, clamp(vAt, 0.0, 1.0) * uScale, 0.0);
    vec2 past = max(max(-vAt, vAt - 1.0), 0.0);  // (the rim: dimmer the farther out)
    result = mix(result, uVoid, smoothstep(0.0, uRim, length(past)));
}
)";

// Behind everything: what is farthest away of the old picture, coarse; past its edges its last colours,
// giving way to the plain background (the real room, where that shows).
const char* BehindFragment = R"(
uniform sampler2D uColour;
uniform vec4 uThen;
uniform vec4 uNow;
uniform vec2 uTarget;
uniform vec2 uScale;
uniform mat3 uBack;
uniform vec4 uVoid;
out vec4 result;
void main()
{
    vec2 at = gl_FragCoord.xy / uTarget;
    vec3 ray = normalize(uBack * vec3(mix(uNow.x, uNow.y, at.x), mix(uNow.z, uNow.w, at.y), -1.0));
    vec2 middle = 0.5 * (uThen.xz + uThen.yw), half_ = 0.5 * (uThen.yw - uThen.xz);
    vec2 p = ray.z < -0.001 ? ray.xy / -ray.z : 1000.0 * normalize(ray.xy + vec2(1.0e-6));
    vec2 from = (p - middle) / half_;
    float out_ = max(max(abs(from.x), abs(from.y)), 1.0);
    from /= out_;
    vec3 edge = normalize(vec3(middle + from * half_, -1.0));
    float angle = out_ > 1.0 ? acos(clamp(dot(edge, ray), -1.0, 1.0)) : 0.0;
    vec4 c = textureLod(uColour, (0.5 * from + 0.5) * uScale, 0.0);
    result = mix(c, uVoid, smoothstep(0.0, 0.45, angle));
}
)";

// The ring: a square that faces the head.
const char* SignVertex = R"(
uniform mat4 uSee;
uniform vec4 uAt;       // its middle (room metres), its half size
uniform vec4 uRight;
uniform vec4 uUp;
out vec2 vPlace;
void main()
{
    vec2 p = vec2(float(gl_VertexID & 1), float((gl_VertexID >> 1) & 1)) * 2.0 - 1.0;
    if (gl_VertexID > 2) {
        p = vec2(gl_VertexID == 4 ? 1.0 : -1.0, gl_VertexID == 3 ? -1.0 : 1.0);
        p = gl_VertexID == 3 ? vec2(1.0, -1.0) : (gl_VertexID == 4 ? vec2(1.0, 1.0) : vec2(-1.0, 1.0));
    }
    vPlace = 1.5 * p;
    gl_Position = uSee * vec4(uAt.xyz + uAt.w * 1.5 * (p.x * uRight.xyz + p.y * uUp.xyz), 1.0);
}
)";

const char* SignFragment = R"(
uniform float uShown;
uniform float uTurn;
in vec2 vPlace;
out vec4 result;
void main()
{
    float r = length(vPlace);
    float soft = max(fwidth(r), 0.0001);
    float ring = 1.0 - smoothstep(0.13 - soft, 0.13 + soft, abs(r - 0.86));
    float shade = (1.0 - smoothstep(1.0, 1.45, r)) * 0.45;
    float turn = fract(uTurn + atan(vPlace.y, vPlace.x) / 6.2831853);
    float light = 0.22 + 0.78 * turn * turn;
    vec3 colour = vec3(0.80, 0.90, 1.0) * light * ring;
    float a = max(shade, ring);
    result = vec4(colour, a) * uShown;
}
)";

const Int PointAttribute = 0, BandAttribute = 1;
}  // namespace

// -- making it ------------------------------------------------------------------------------------------------
bool Picture::program(Uint& out, const char* vertex, const char* fragment, const char* what, std::string& why)
{
    const Functions& gl = _gl;
    const char* head = gl.es ? EsHead : DesktopHead;
    Uint shaders[2] = {0, 0};
    bool ok = true;
    for (int i = 0; i < 2 && ok; ++i) {
        const bool reads = i == 1 && std::string(fragment).find("real(") != std::string::npos;
        const char* source[3] = {head, reads ? DepthReader : "", i == 0 ? vertex : fragment};
        shaders[i] = gl.createShader(i == 0 ? kVertexShader : kFragmentShader);
        gl.shaderSource(shaders[i], 3, source, nullptr);
        gl.compileShader(shaders[i]);
        Int done = 0;
        gl.getShaderiv(shaders[i], kCompileStatus, &done);
        if (done == 0) {
            char text[400] = {0};
            gl.getShaderInfoLog(shaders[i], Int(sizeof(text)) - 1, nullptr, text);
            why = std::string("the shader of ") + what + ": " + text;
            ok = false;
        }
    }
    if (ok) {
        out = gl.createProgram();
        gl.attachShader(out, shaders[0]);
        gl.attachShader(out, shaders[1]);
        gl.bindAttribLocation(out, Uint(PointAttribute), "aPoint");
        gl.bindAttribLocation(out, Uint(BandAttribute), "aBand");
        gl.linkProgram(out);
        Int done = 0;
        gl.getProgramiv(out, kLinkStatus, &done);
        if (done == 0) {
            char text[400] = {0};
            gl.getProgramInfoLog(out, Int(sizeof(text)) - 1, nullptr, text);
            why = std::string("the shaders of ") + what + ": " + text;
            ok = false;
        }
    }
    for (Uint s : shaders) {
        if (s != 0) {
            gl.deleteShader(s);
        }
    }
    return ok;
}

bool Picture::start(Lookup lookup, std::string& why)
{
    if (_started) {
        return true;
    }
    std::string missing;
    if (!_gl.load(lookup, missing)) {
        why = "OpenGL functions not found: " + missing;
        return false;
    }
    StateKeeper state(_gl);
    if (!program(_copyProgram, FullVertex, CopyFragment, "the copy", why)
        || !program(_cellProgram, FullVertex, CellFragment, "the cells", why)
        || !program(_surfaceProgram, SurfaceVertex, SurfaceFragment, "the surface", why)
        || !program(_behindProgram, FullVertex, BehindFragment, "what is behind", why)
        || !program(_signProgram, SignVertex, SignFragment, "the ring", why)) {
        destroy(true);
        return false;
    }
    _gl.genSamplers(1, &_nearestSampler);
    _gl.genSamplers(1, &_linearSampler);
    for (Uint s : {_nearestSampler, _linearSampler}) {
        const Int filter = Int(s == _linearSampler ? kLinear : kNearest);
        _gl.samplerParameteri(s, kMinFilter, filter);
        _gl.samplerParameteri(s, kMagFilter, filter);
        _gl.samplerParameteri(s, kWrapS, Int(kClampToEdge));
        _gl.samplerParameteri(s, kWrapT, Int(kClampToEdge));
        _gl.samplerParameteri(s, kCompareMode, Int(kNone));
    }
    _gl.genVertexArrays(1, &_emptyArray);
    _gl.genFramebuffers(1, &_framebuffer);
    _started = true;
    return true;
}

bool Picture::complete(const char* what, std::string& why)
{
    const Enum status = _gl.checkFramebufferStatus(kFramebuffer);
    if (status == kFramebufferComplete) {
        return true;
    }
    char text[24];
    std::snprintf(text, sizeof(text), "0x%x", status);
    why = std::string("cannot draw into ") + what + " (" + text + ")";
    return false;
}

void Picture::bindTexture(int unit, Uint texture, Uint sampler)
{
    _gl.activeTexture(kTexture0 + Enum(unit));
    _gl.bindTexture(kTexture2D, texture);
    _gl.bindSampler(Uint(unit), sampler);
}

void Picture::upload(Uint& array, Uint& vertices, Uint& index, const std::vector<Vertex>& points,
                     const std::vector<uint32_t>& order)
{
    const Functions& gl = _gl;
    if (array == 0) {
        gl.genVertexArrays(1, &array);
        gl.genBuffers(1, &vertices);
        gl.genBuffers(1, &index);
    }
    gl.bindVertexArray(array);
    gl.bindBuffer(kArrayBuffer, vertices);
    gl.bufferData(kArrayBuffer, std::ptrdiff_t(points.size() * sizeof(Vertex)), points.data(), kStaticDraw);
    gl.enableVertexAttribArray(Uint(PointAttribute));
    gl.vertexAttribPointer(Uint(PointAttribute), 4, kFloat, 0, Int(sizeof(Vertex)), nullptr);
    gl.enableVertexAttribArray(Uint(BandAttribute));
    gl.vertexAttribPointer(Uint(BandAttribute), 1, kFloat, 0, Int(sizeof(Vertex)),
                           reinterpret_cast<const void*>(offsetof(Vertex, band)));
    gl.bindBuffer(kElementArrayBuffer, index);
    gl.bufferData(kElementArrayBuffer, std::ptrdiff_t(order.size() * sizeof(uint32_t)), order.data(), kStaticDraw);
    gl.bindVertexArray(_emptyArray);
}

// -- taking a picture --------------------------------------------------------------------------------------------
bool Picture::takeEye(int eye, const EyePicture& from, std::string& why)
{
    const Functions& gl = _gl;
    Eye& e = _eyes[eye];
    e.from = from;
    gl.bindVertexArray(_emptyArray);
    gl.bindFramebuffer(kFramebuffer, _framebuffer);
    gl.framebufferRenderbuffer(kFramebuffer, kDepthStencilAttachment, kRenderbuffer, 0);
    auto texture = [&](Uint& name, Enum inside, int w, int h, Enum format, Enum type, const void* data) {
        if (name == 0) {
            gl.genTextures(1, &name);
        }
        gl.activeTexture(kTexture0 + 2);
        gl.bindTexture(kTexture2D, name);
        gl.texImage2D(kTexture2D, 0, Int(inside), w, h, 0, format, type, data);
        gl.texParameteri(kTexture2D, kMinFilter, Int(kNearest));  // (no smaller copies: complete as it is)
        gl.texParameteri(kTexture2D, kMagFilter, Int(kNearest));
    };

    // its colours
    texture(e.copy, kRgba8, from.width, from.height, kRgba, kUnsignedByte, nullptr);
    gl.framebufferTexture2D(kFramebuffer, kColorAttachment0, kTexture2D, e.copy, 0);
    if (!complete("the picture's copy", why)) {
        return false;
    }
    gl.viewport(0, 0, from.width, from.height);
    gl.useProgram(_copyProgram);
    gl.uniform1i(at(_copyProgram, "uColour"), 0);
    gl.uniform1i(at(_copyProgram, "uSrgb"), _look.srgb ? 1 : 0);
    bindTexture(0, from.colour, _nearestSampler);
    gl.drawArrays(kTriangles, 0, 3);

    // how far away each cell of it is
    const int nx = cells(from.width) + 1, ny = cells(from.height) + 1;
    Uint measured = 0;
    texture(measured, kRgba32ui, nx, ny, kRgbaInteger, kUnsignedInt, nullptr);
    gl.framebufferTexture2D(kFramebuffer, kColorAttachment0, kTexture2D, measured, 0);
    bool ok = complete("the cells", why);
    std::vector<CellTexel> texels(size_t(nx) * size_t(ny));
    const double qMax = 1.0 / _look.nearest;
    if (ok) {
        gl.viewport(0, 0, nx, ny);
        gl.useProgram(_cellProgram);
        gl.uniform1i(at(_cellProgram, "uDepth"), 1);
        gl.uniform1i(at(_cellProgram, "uColour"), 0);
        gl.uniform2f(at(_cellProgram, "uQ"), float(qMax), float(qMax - 1.0 / _look.farthest));
        gl.uniform2f(at(_cellProgram, "uParts"), float(UiEnd), float(OnTopEnd));
        gl.uniform1f(at(_cellProgram, "uSplit"), float(SplitQ));
        gl.uniform4f(at(_cellProgram, "uVoid"), _look.background[0], _look.background[1], _look.background[2],
                     _look.background[3]);
        const Int size = at(_cellProgram, "uSize");
        gl.uniform2i(size, from.width, from.height);
        bindTexture(0, e.copy, _nearestSampler);
        bindTexture(1, from.depth, _nearestSampler);
        gl.drawArrays(kTriangles, 0, 3);
        gl.readPixels(0, 0, nx, ny, kRgbaInteger, kUnsignedInt, texels.data());
    }
    gl.framebufferTexture2D(kFramebuffer, kColorAttachment0, kTexture2D, 0, 0);
    bindTexture(0, 0, 0);
    bindTexture(1, 0, 0);
    bindTexture(2, 0, 0);
    gl.deleteTextures(1, &measured);
    if (!ok) {
        return false;
    }
    if (const Enum error = gl.getError()) {
        char text[24];
        std::snprintf(text, sizeof(text), "0x%x", error);
        why = std::string("reading the last picture (OpenGL error ") + text + ")";
        return false;
    }

    Surface surface;
    buildSurface(texels.data(), from.width, from.height, qMax, _look.seeThrough, surface);
    e.cellsX = surface.cellsX;
    e.cellsY = surface.cellsY;
    e.indexCount = int(surface.index.size());
    e.backIndexCount = int(surface.backIndex.size());
    e.rimIndexCount = int(surface.rimIndex.size());
    upload(e.array, e.vertices, e.index, surface.vertices, surface.index);
    upload(e.backArray, e.backVertices, e.backIndex, surface.backVertices, surface.backIndex);
    upload(e.rimArray, e.rimVertices, e.rimIndex, surface.rimVertices, surface.rimIndex);
    texture(e.back, kRgba8, e.cellsX, e.cellsY, kRgba, kUnsignedByte, surface.backColour.data());
    texture(e.rim, kRgba8, e.cellsX, e.cellsY, kRgba, kUnsignedByte, surface.rimColour.data());
    texture(e.far, kRgba8, e.cellsX, e.cellsY, kRgba, kUnsignedByte, surface.farColour.data());
    bindTexture(2, 0, 0);
    return true;
}

bool Picture::take(const EyePicture eyes[2], const Look& look, std::string& why)
{
    if (!_started) {
        why = "not started";
        return false;
    }
    _taken = false;
    _look = look;
    plainState(_gl);
    for (int eye = 0; eye < 2; ++eye) {
        if (!takeEye(eye, eyes[eye], why)) {
            return false;
        }
    }
    _taken = true;
    return true;
}

// -- drawing it -----------------------------------------------------------------------------------------------------
bool Picture::draw(int eye, Uint target, int width, int height, const Pose& pose, const Fov& fov, const Sign* sign,
                   const Pose& head, std::string& why)
{
    if (!_taken) {
        why = "no picture was taken";
        return false;
    }
    const Functions& gl = _gl;
    const Eye& e = _eyes[eye];
    const Fov& then = e.from.fov;
    plainState(gl);
    gl.bindFramebuffer(kFramebuffer, _framebuffer);
    if (_depth == 0 || _depthWidth < width || _depthHeight < height) {
        if (_depth == 0) {
            gl.genRenderbuffers(1, &_depth);
        }
        _depthWidth = std::max(_depthWidth, width);
        _depthHeight = std::max(_depthHeight, height);
        gl.bindRenderbuffer(kRenderbuffer, _depth);
        gl.renderbufferStorage(kRenderbuffer, kDepth24Stencil8, _depthWidth, _depthHeight);
    }
    gl.framebufferTexture2D(kFramebuffer, kColorAttachment0, kTexture2D, target, 0);
    gl.framebufferRenderbuffer(kFramebuffer, kDepthStencilAttachment, kRenderbuffer, _depth);
    if (!complete("the headset's picture", why)) {
        gl.framebufferTexture2D(kFramebuffer, kColorAttachment0, kTexture2D, 0, 0);
        return false;
    }
    gl.viewport(0, 0, width, height);
    // (every pixel is drawn anyway; cleared, the Quest's kind of graphics chip need not read the old picture)
    gl.clearColor(_look.background[0], _look.background[1], _look.background[2], _look.background[3]);
    gl.clear(kDepthBufferBit | kColorBufferBit);

    // behind everything
    float back[9];
    backMatrix(e.from.pose, pose, back);
    const float cellW = float(CellPx) * float(e.cellsX), cellH = float(CellPx) * float(e.cellsY);
    const float scaleX = float(e.from.width) / cellW, scaleY = float(e.from.height) / cellH;
    gl.disable(kDepthTest);
    gl.useProgram(_behindProgram);
    gl.uniform1i(at(_behindProgram, "uColour"), 0);
    gl.uniform4f(at(_behindProgram, "uThen"), float(then.left), float(then.right), float(then.down), float(then.up));
    gl.uniform4f(at(_behindProgram, "uNow"), float(fov.left), float(fov.right), float(fov.down), float(fov.up));
    gl.uniform2f(at(_behindProgram, "uTarget"), float(width), float(height));
    gl.uniform2f(at(_behindProgram, "uScale"), scaleX, scaleY);
    gl.uniformMatrix3fv(at(_behindProgram, "uBack"), 1, 0, back);
    gl.uniform4f(at(_behindProgram, "uVoid"), _look.background[0], _look.background[1], _look.background[2],
                 _look.background[3]);
    bindTexture(0, e.far, _linearSampler);
    gl.bindVertexArray(_emptyArray);
    gl.drawArrays(kTriangles, 0, 3);

    // past the old picture's edges, what lies behind things, then what was seen
    float move[16];
    moveMatrix(e.from.pose, pose, fov, _look.nearest, move);
    const double qMax = 1.0 / _look.nearest;
    gl.enable(kDepthTest);
    gl.useProgram(_surfaceProgram);
    gl.uniform1i(at(_surfaceProgram, "uColour"), 0);
    gl.uniform1i(at(_surfaceProgram, "uDepth"), 1);
    gl.uniform4f(at(_surfaceProgram, "uThen"), float(then.left), float(then.right), float(then.down), float(then.up));
    gl.uniformMatrix4fv(at(_surfaceProgram, "uMove"), 1, 0, move);
    gl.uniform2f(at(_surfaceProgram, "uParts"), float(UiEnd), float(OnTopEnd));
    gl.uniform2f(at(_surfaceProgram, "uQ"), float(qMax), float(qMax - 1.0 / _look.farthest));
    gl.uniform2i(at(_surfaceProgram, "uSize"), e.from.width, e.from.height);
    gl.uniform4f(at(_surfaceProgram, "uVoid"), _look.background[0], _look.background[1], _look.background[2],
                 _look.background[3]);
    gl.uniform1f(at(_surfaceProgram, "uRim"), RimWide);
    const Int scale = at(_surfaceProgram, "uScale");
    gl.uniform2f(scale, scaleX, scaleY);
    if (e.rimIndexCount > 0) {
        bindTexture(0, e.rim, _linearSampler);
        gl.bindVertexArray(e.rimArray);
        gl.drawElements(kTriangles, e.rimIndexCount, kUnsignedInt, nullptr);
    }
    if (e.backIndexCount > 0) {
        bindTexture(0, e.back, _linearSampler);
        gl.bindVertexArray(e.backArray);
        gl.drawElements(kTriangles, e.backIndexCount, kUnsignedInt, nullptr);
    }
    gl.clear(kDepthBufferBit);
    if (e.indexCount > 0) {
        gl.uniform2f(scale, 1.0f, 1.0f);
        bindTexture(0, e.copy, _linearSampler);
        bindTexture(1, e.from.depth, _nearestSampler);
        gl.bindVertexArray(e.array);
        gl.drawElements(kTriangles, e.indexCount, kUnsignedInt, nullptr);
    }

    if (sign != nullptr && sign->placed && sign->shown > 0) {
        float see[16];
        viewMatrix(pose, fov, _look.nearest, see);
        const Vec3 to = normalized(head.position - sign->at);
        Vec3 right = normalized(cross(rotate(head.orientation, {0, 1, 0}), to));
        const Vec3 up = cross(to, right);
        gl.disable(kDepthTest);
        gl.enable(kBlend);
        gl.useProgram(_signProgram);
        gl.uniformMatrix4fv(at(_signProgram, "uSee"), 1, 0, see);
        gl.uniform4f(at(_signProgram, "uAt"), float(sign->at.x), float(sign->at.y), float(sign->at.z), float(SignRadiusM));
        gl.uniform4f(at(_signProgram, "uRight"), float(right.x), float(right.y), float(right.z), 0);
        gl.uniform4f(at(_signProgram, "uUp"), float(up.x), float(up.y), float(up.z), 0);
        gl.uniform1f(at(_signProgram, "uShown"), float(sign->shown));
        gl.uniform1f(at(_signProgram, "uTurn"), float(sign->turn));
        gl.bindVertexArray(_emptyArray);
        gl.drawArrays(kTriangles, 0, 6);
        gl.disable(kBlend);
    }
    bindTexture(0, 0, 0);
    bindTexture(1, 0, 0);
    if (gl.es && gl.invalidateFramebuffer != nullptr) {
        const Enum both[2] = {kDepthAttachment, kStencilAttachment};
        gl.invalidateFramebuffer(kFramebuffer, 2, both);
    }
    gl.framebufferTexture2D(kFramebuffer, kColorAttachment0, kTexture2D, 0, 0);
    gl.flush();
    if (const Enum error = gl.getError()) {
        char text[24];
        std::snprintf(text, sizeof(text), "0x%x", error);
        why = std::string("drawing the kept picture (OpenGL error ") + text + ")";
        return false;
    }
    return true;
}

// -- letting go ----------------------------------------------------------------------------------------------------------
void Picture::drop()
{
    _taken = false;
    if (!_started) {
        return;
    }
    // (the picture-sized copies and the lists: some 25 MB; the small things stay for the next time)
    for (Eye& e : _eyes) {
        for (Uint* t : {&e.copy, &e.back, &e.rim, &e.far}) {
            if (*t != 0) {
                _gl.deleteTextures(1, t);
            }
            *t = 0;
        }
        for (Uint* a : {&e.array, &e.backArray, &e.rimArray}) {
            if (*a != 0) {
                _gl.deleteVertexArrays(1, a);
            }
            *a = 0;
        }
        for (Uint* b : {&e.vertices, &e.index, &e.backVertices, &e.backIndex, &e.rimVertices, &e.rimIndex}) {
            if (*b != 0) {
                _gl.deleteBuffers(1, b);
            }
            *b = 0;
        }
    }
    if (_depth != 0) {
        _gl.deleteRenderbuffers(1, &_depth);
        _depth = 0;
        _depthWidth = _depthHeight = 0;
    }
}

void Picture::destroy(bool current)
{
    if (current) {
        drop();
        for (Uint p : {_copyProgram, _cellProgram, _surfaceProgram, _behindProgram, _signProgram}) {
            if (p != 0) {
                _gl.deleteProgram(p);
            }
        }
        if (_nearestSampler != 0) {
            _gl.deleteSamplers(1, &_nearestSampler);
            _gl.deleteSamplers(1, &_linearSampler);
        }
        if (_emptyArray != 0) {
            _gl.deleteVertexArrays(1, &_emptyArray);
        }
        if (_framebuffer != 0) {
            _gl.deleteFramebuffers(1, &_framebuffer);
        }
    }
    _copyProgram = _cellProgram = _surfaceProgram = _behindProgram = _signProgram = 0;
    _nearestSampler = _linearSampler = _emptyArray = _framebuffer = _depth = 0;
    _depthWidth = _depthHeight = 0;
    for (Eye& e : _eyes) {
        e = Eye();
    }
    _started = _taken = false;
}

}  // namespace Still
}  // namespace Fission180XR
