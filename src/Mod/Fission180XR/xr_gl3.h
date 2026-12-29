// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR: the OpenGL 3 / OpenGL ES 3 calls of the kept picture (xr_still.h), looked up by
// name at run time. No GL header and no name that begins with "gl": on the Quest every plain GL name
// is renamed to gl4es' own (f180_gl_names.h), and these must be the REAL OpenGL ES ones, on the same
// context, behind gl4es' back (so whoever uses them puts back all state they touch: StateKeeper).
//
// Everything here is in OpenGL ES 3.0 and in desktop OpenGL 3.3.

#pragma once

#include <cstddef>
#include <string>

#if defined(_WIN32)
#define F180_GL3CALL __stdcall
#else
#define F180_GL3CALL
#endif

namespace Fission180XR
{
namespace Gl3
{

using Enum = unsigned int;
using Uint = unsigned int;
using Int = int;
using Bool = unsigned char;

constexpr Enum kFalse = 0, kTrue = 1;
constexpr Enum kTriangles = 0x0004;
constexpr Enum kDepthBufferBit = 0x0100, kColorBufferBit = 0x4000;
constexpr Enum kLequal = 0x0203, kAlways = 0x0207;
constexpr Enum kOne = 1, kZero = 0, kOneMinusSrcAlpha = 0x0303, kFuncAdd = 0x8006;
constexpr Enum kBlend = 0x0BE2, kDepthTest = 0x0B71, kScissorTest = 0x0C11, kStencilTest = 0x0B90, kCullFace = 0x0B44,
               kPolygonOffsetFill = 0x8037, kSampleAlphaToCoverage = 0x809E, kSampleCoverage = 0x80A0,
               kRasterizerDiscard = 0x8C89, kDither = 0x0BD0, kPrimitiveRestartFixedIndex = 0x8D69,
               kFramebufferSrgb = 0x8DB9;
// (desktop only)
constexpr Enum kAlphaTest = 0x0BC0, kColorLogicOp = 0x0BF2, kClipPlane0 = 0x3000, kPolygonMode = 0x0B40,
               kFrontAndBack = 0x0408, kFill = 0x1B02, kPrimitiveRestart = 0x8F9D;
constexpr Enum kVersion = 0x1F02, kNumExtensions = 0x821D, kExtensions = 0x1F03;
constexpr Enum kTexture2D = 0x0DE1, kTexture0 = 0x84C0, kActiveTexture = 0x84E0, kTextureBinding2D = 0x8069,
               kSamplerBinding = 0x8919;
constexpr Enum kMinFilter = 0x2801, kMagFilter = 0x2800, kWrapS = 0x2802, kWrapT = 0x2803, kNearest = 0x2600,
               kLinear = 0x2601, kClampToEdge = 0x812F, kCompareMode = 0x884C, kNone = 0;
constexpr Enum kRgba = 0x1908, kRgba8 = 0x8058, kSrgb8Alpha8 = 0x8C43, kUnsignedByte = 0x1401, kUnsignedInt = 0x1405,
               kFloat = 0x1406, kRgba32ui = 0x8D70, kRgbaInteger = 0x8D99, kDepth24Stencil8 = 0x88F0,
               kDepthStencil = 0x84F9, kUnsignedInt248 = 0x84FA;
constexpr Enum kFramebuffer = 0x8D40, kDrawFramebuffer = 0x8CA9, kReadFramebuffer = 0x8CA8,
               kDrawFramebufferBinding = 0x8CA6, kReadFramebufferBinding = 0x8CAA, kFramebufferComplete = 0x8CD5,
               kColorAttachment0 = 0x8CE0, kDepthAttachment = 0x8D00, kStencilAttachment = 0x8D20,
               kDepthStencilAttachment = 0x821A, kRenderbuffer = 0x8D41, kRenderbufferBinding = 0x8CA7,
               kAttachmentObjectName = 0x8CD1;
constexpr Enum kArrayBuffer = 0x8892, kArrayBufferBinding = 0x8894, kElementArrayBuffer = 0x8893,
               kStaticDraw = 0x88E4, kVertexArrayBinding = 0x85B5, kPixelPackBuffer = 0x88EB,
               kPixelUnpackBuffer = 0x88EC, kPixelPackBufferBinding = 0x88ED, kPixelUnpackBufferBinding = 0x88EF;
constexpr Enum kVertexShader = 0x8B31, kFragmentShader = 0x8B30, kCompileStatus = 0x8B81, kLinkStatus = 0x8B82,
               kCurrentProgram = 0x8B8D;
constexpr Enum kViewport = 0x0BA2, kDepthFunc = 0x0B74, kDepthWritemask = 0x0B72, kColorWritemask = 0x0C23,
               kColorClearValue = 0x0C22, kDepthClearValue = 0x0B73, kDepthRange = 0x0B70;
constexpr Enum kBlendSrcRgb = 0x80C9, kBlendDstRgb = 0x80C8, kBlendSrcAlpha = 0x80CB, kBlendDstAlpha = 0x80CA,
               kBlendEquationRgb = 0x8009, kBlendEquationAlpha = 0x883D;
constexpr Enum kUnpackAlignment = 0x0CF5, kUnpackRowLength = 0x0CF2, kUnpackSkipRows = 0x0CF3,
               kUnpackSkipPixels = 0x0CF4, kPackAlignment = 0x0D05, kPackRowLength = 0x0D02, kPackSkipRows = 0x0D03,
               kPackSkipPixels = 0x0D04;

#define F180_GL3_FUNCTIONS(X)                                                                                          \
    X(const unsigned char*, getString, "glGetString", (Enum))                                                         \
    X(const unsigned char*, getStringi, "glGetStringi", (Enum, Uint))                                                 \
    X(Enum, getError, "glGetError", ())                                                                               \
    X(void, getIntegerv, "glGetIntegerv", (Enum, Int*))                                                               \
    X(void, getFloatv, "glGetFloatv", (Enum, float*))                                                                 \
    X(void, getBooleanv, "glGetBooleanv", (Enum, Bool*))                                                              \
    X(Bool, isEnabled, "glIsEnabled", (Enum))                                                                         \
    X(void, enable, "glEnable", (Enum))                                                                               \
    X(void, disable, "glDisable", (Enum))                                                                             \
    X(void, viewport, "glViewport", (Int, Int, Int, Int))                                                             \
    X(void, clearColor, "glClearColor", (float, float, float, float))                                                 \
    X(void, clear, "glClear", (Enum))                                                                                 \
    X(void, depthFunc, "glDepthFunc", (Enum))                                                                         \
    X(void, depthMask, "glDepthMask", (Bool))                                                                         \
    X(void, colorMask, "glColorMask", (Bool, Bool, Bool, Bool))                                                       \
    X(void, blendFuncSeparate, "glBlendFuncSeparate", (Enum, Enum, Enum, Enum))                                       \
    X(void, blendEquationSeparate, "glBlendEquationSeparate", (Enum, Enum))                                           \
    X(void, activeTexture, "glActiveTexture", (Enum))                                                                 \
    X(void, genTextures, "glGenTextures", (Int, Uint*))                                                               \
    X(void, deleteTextures, "glDeleteTextures", (Int, const Uint*))                                                   \
    X(void, bindTexture, "glBindTexture", (Enum, Uint))                                                               \
    X(void, texImage2D, "glTexImage2D", (Enum, Int, Int, Int, Int, Int, Enum, Enum, const void*))                     \
    X(void, texParameteri, "glTexParameteri", (Enum, Enum, Int))                                                      \
    X(void, genSamplers, "glGenSamplers", (Int, Uint*))                                                               \
    X(void, deleteSamplers, "glDeleteSamplers", (Int, const Uint*))                                                   \
    X(void, bindSampler, "glBindSampler", (Uint, Uint))                                                               \
    X(void, samplerParameteri, "glSamplerParameteri", (Uint, Enum, Int))                                              \
    X(void, genFramebuffers, "glGenFramebuffers", (Int, Uint*))                                                       \
    X(void, deleteFramebuffers, "glDeleteFramebuffers", (Int, const Uint*))                                           \
    X(void, bindFramebuffer, "glBindFramebuffer", (Enum, Uint))                                                       \
    X(void, framebufferTexture2D, "glFramebufferTexture2D", (Enum, Enum, Enum, Uint, Int))                            \
    X(void, framebufferRenderbuffer, "glFramebufferRenderbuffer", (Enum, Enum, Enum, Uint))                           \
    X(Enum, checkFramebufferStatus, "glCheckFramebufferStatus", (Enum))                                               \
    X(void, getFramebufferAttachmentParameteriv, "glGetFramebufferAttachmentParameteriv", (Enum, Enum, Enum, Int*))   \
    X(void, genRenderbuffers, "glGenRenderbuffers", (Int, Uint*))                                                     \
    X(void, deleteRenderbuffers, "glDeleteRenderbuffers", (Int, const Uint*))                                         \
    X(void, bindRenderbuffer, "glBindRenderbuffer", (Enum, Uint))                                                     \
    X(void, renderbufferStorage, "glRenderbufferStorage", (Enum, Enum, Int, Int))                                     \
    X(void, genVertexArrays, "glGenVertexArrays", (Int, Uint*))                                                       \
    X(void, deleteVertexArrays, "glDeleteVertexArrays", (Int, const Uint*))                                           \
    X(void, bindVertexArray, "glBindVertexArray", (Uint))                                                             \
    X(void, genBuffers, "glGenBuffers", (Int, Uint*))                                                                 \
    X(void, deleteBuffers, "glDeleteBuffers", (Int, const Uint*))                                                     \
    X(void, bindBuffer, "glBindBuffer", (Enum, Uint))                                                                 \
    X(void, bufferData, "glBufferData", (Enum, std::ptrdiff_t, const void*, Enum))                                    \
    X(void, vertexAttribPointer, "glVertexAttribPointer", (Uint, Int, Enum, Bool, Int, const void*))                  \
    X(void, enableVertexAttribArray, "glEnableVertexAttribArray", (Uint))                                             \
    X(Uint, createShader, "glCreateShader", (Enum))                                                                   \
    X(void, shaderSource, "glShaderSource", (Uint, Int, const char* const*, const Int*))                              \
    X(void, compileShader, "glCompileShader", (Uint))                                                                 \
    X(void, getShaderiv, "glGetShaderiv", (Uint, Enum, Int*))                                                         \
    X(void, getShaderInfoLog, "glGetShaderInfoLog", (Uint, Int, Int*, char*))                                         \
    X(void, deleteShader, "glDeleteShader", (Uint))                                                                   \
    X(Uint, createProgram, "glCreateProgram", ())                                                                     \
    X(void, attachShader, "glAttachShader", (Uint, Uint))                                                             \
    X(void, bindAttribLocation, "glBindAttribLocation", (Uint, Uint, const char*))                                    \
    X(void, linkProgram, "glLinkProgram", (Uint))                                                                     \
    X(void, getProgramiv, "glGetProgramiv", (Uint, Enum, Int*))                                                       \
    X(void, getProgramInfoLog, "glGetProgramInfoLog", (Uint, Int, Int*, char*))                                       \
    X(void, deleteProgram, "glDeleteProgram", (Uint))                                                                 \
    X(void, useProgram, "glUseProgram", (Uint))                                                                       \
    X(Int, getUniformLocation, "glGetUniformLocation", (Uint, const char*))                                           \
    X(void, uniform1i, "glUniform1i", (Int, Int))                                                                     \
    X(void, uniform1f, "glUniform1f", (Int, float))                                                                   \
    X(void, uniform2f, "glUniform2f", (Int, float, float))                                                            \
    X(void, uniform2i, "glUniform2i", (Int, Int, Int))                                                                \
    X(void, uniform4f, "glUniform4f", (Int, float, float, float, float))                                              \
    X(void, uniformMatrix3fv, "glUniformMatrix3fv", (Int, Int, Bool, const float*))                                   \
    X(void, uniformMatrix4fv, "glUniformMatrix4fv", (Int, Int, Bool, const float*))                                   \
    X(void, drawArrays, "glDrawArrays", (Enum, Int, Int))                                                             \
    X(void, drawElements, "glDrawElements", (Enum, Int, Enum, const void*))                                           \
    X(void, readPixels, "glReadPixels", (Int, Int, Int, Int, Enum, Enum, void*))                                      \
    X(void, pixelStorei, "glPixelStorei", (Enum, Int))                                                                \
    X(void, flush, "glFlush", ())

using Lookup = void* (*)(const char*);

struct Functions
{
#define F180_X(R, name, text, args) R(F180_GL3CALL* name) args = nullptr;
    F180_GL3_FUNCTIONS(F180_X)
#undef F180_X
    // the depth clear value and range: OpenGL ES has only the float ones, old desktops only the double ones
    void(F180_GL3CALL* clearDepthf)(float) = nullptr;
    void(F180_GL3CALL* depthRangef)(float, float) = nullptr;
    void(F180_GL3CALL* clearDepthd)(double) = nullptr;
    void(F180_GL3CALL* depthRanged)(double, double) = nullptr;
    // (not in every OpenGL: only used when there)
    void(F180_GL3CALL* polygonMode)(Enum, Enum) = nullptr;
    void(F180_GL3CALL* invalidateFramebuffer)(Enum, Int, const Enum*) = nullptr;

    bool es = false;           // OpenGL ES (else the desktop's)
    bool srgbSwitch = false;   // an sRGB picture's encoding can be switched off (kFramebufferSrgb)
    std::string version;

    // Every function found (the context must be current); missing: what is not there.
    bool load(Lookup lookup, std::string& missing);
    bool hasExtension(const char* name) const;
    void clearErrors() const;  // (every error waiting in this context forgotten)
};

// All state of the context the kept picture touches: read by the constructor, put back by restore()
// (or the destructor), so that whoever else draws in this context (Coin, gl4es with its own idea of
// the state) finds it exactly as it was.
class StateKeeper
{
public:
    explicit StateKeeper(const Functions& functions);
    ~StateKeeper();
    void restore();
    StateKeeper(const StateKeeper&) = delete;
    StateKeeper& operator=(const StateKeeper&) = delete;

    static constexpr int Units = 3;  // the texture units the kept picture uses

private:
    const Functions& _gl;
    bool _done = false;
    Int _program = 0, _vertexArray = 0, _arrayBuffer = 0, _activeTexture = 0, _draw = 0, _read = 0, _renderbuffer = 0;
    Int _textures[Units] = {0}, _samplers[Units] = {0};
    Int _viewport[4] = {0}, _depthFunc = 0, _blend[6] = {0}, _polygonMode[2] = {0};
    Int _packBuffer = 0, _unpackBuffer = 0, _pixelStore[8] = {0};
    Bool _depthMask = 0, _colorMask[4] = {0};
    float _clearColor[4] = {0}, _clearDepth = 1, _depthRange[2] = {0, 1};
    static constexpr int MaxSwitches = 24;
    Enum _switches[MaxSwitches] = {0};
    Bool _on[MaxSwitches] = {0};
    int _switchCount = 0;
};

// What the context is set to before the kept picture draws (after a StateKeeper took note of it).
void plainState(const Functions& gl);

}  // namespace Gl3
}  // namespace Fission180XR
