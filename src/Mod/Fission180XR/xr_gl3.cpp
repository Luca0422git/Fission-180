// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR: see xr_gl3.h.

#include "xr_gl3.h"

#include <cstring>
#include <type_traits>

namespace Fission180XR
{
namespace Gl3
{

bool Functions::load(Lookup lookup, std::string& missing)
{
    missing.clear();
    auto find = [&](auto& out, const char* name, bool needed) {
        out = reinterpret_cast<std::remove_reference_t<decltype(out)>>(lookup(name));
        if (out == nullptr && needed) {
            missing += missing.empty() ? name : std::string(", ") + name;
        }
    };
#define F180_X(R, name, text, args) find(name, text, true);
    F180_GL3_FUNCTIONS(F180_X)
#undef F180_X
    find(clearDepthf, "glClearDepthf", false);
    find(depthRangef, "glDepthRangef", false);
    find(clearDepthd, "glClearDepth", false);
    find(depthRanged, "glDepthRange", false);
    find(polygonMode, "glPolygonMode", false);
    find(invalidateFramebuffer, "glInvalidateFramebuffer", false);
    if ((clearDepthf == nullptr && clearDepthd == nullptr) || (depthRangef == nullptr && depthRanged == nullptr)) {
        missing += missing.empty() ? "glClearDepth" : ", glClearDepth";
    }
    if (!missing.empty()) {
        return false;
    }
    const char* text = reinterpret_cast<const char*>(getString(kVersion));
    version = text != nullptr ? text : "?";
    es = version.compare(0, 9, "OpenGL ES") == 0;
    if (es) {
        polygonMode = nullptr;
    }
    srgbSwitch = !es || hasExtension("GL_EXT_sRGB_write_control");
    return true;
}

bool Functions::hasExtension(const char* name) const
{
    Int count = 0;
    getIntegerv(kNumExtensions, &count);
    for (Int i = 0; i < count; ++i) {
        const char* e = reinterpret_cast<const char*>(getStringi(kExtensions, Uint(i)));
        if (e != nullptr && std::strcmp(e, name) == 0) {
            return true;
        }
    }
    return false;
}

void Functions::clearErrors() const
{
    for (int i = 0; i < 32 && getError() != 0; ++i) {
    }
}

namespace
{
const Enum PixelStores[8] = {kUnpackAlignment, kUnpackRowLength, kUnpackSkipRows, kUnpackSkipPixels,
                             kPackAlignment,   kPackRowLength,   kPackSkipRows,   kPackSkipPixels};

// The switches (glEnable) that change what the kept picture draws.
template<typename Fn>
void eachSwitch(const Functions& gl, Fn fn)
{
    for (Enum s : {kBlend, kDepthTest, kScissorTest, kStencilTest, kCullFace, kPolygonOffsetFill,
                   kSampleAlphaToCoverage, kSampleCoverage, kRasterizerDiscard, kDither}) {
        fn(s);
    }
    if (gl.srgbSwitch) {
        fn(kFramebufferSrgb);
    }
    if (gl.es) {
        fn(kPrimitiveRestartFixedIndex);
        return;
    }
    for (Enum s : {kAlphaTest, kColorLogicOp, kPrimitiveRestart}) {
        fn(s);
    }
    for (Enum i = 0; i < 6; ++i) {
        fn(kClipPlane0 + i);
    }
}
}  // namespace

StateKeeper::StateKeeper(const Functions& functions)
    : _gl(functions)
{
    const Functions& gl = _gl;
    gl.clearErrors();
    gl.getIntegerv(kCurrentProgram, &_program);
    gl.getIntegerv(kVertexArrayBinding, &_vertexArray);
    gl.getIntegerv(kArrayBufferBinding, &_arrayBuffer);
    gl.getIntegerv(kDrawFramebufferBinding, &_draw);
    gl.getIntegerv(kReadFramebufferBinding, &_read);
    gl.getIntegerv(kRenderbufferBinding, &_renderbuffer);
    gl.getIntegerv(kActiveTexture, &_activeTexture);
    for (int i = 0; i < Units; ++i) {
        gl.activeTexture(kTexture0 + Enum(i));
        gl.getIntegerv(kTextureBinding2D, &_textures[i]);
        gl.getIntegerv(kSamplerBinding, &_samplers[i]);
    }
    gl.activeTexture(Enum(_activeTexture));
    gl.getIntegerv(kViewport, _viewport);
    gl.getIntegerv(kDepthFunc, &_depthFunc);
    gl.getBooleanv(kDepthWritemask, &_depthMask);
    gl.getBooleanv(kColorWritemask, _colorMask);
    gl.getFloatv(kColorClearValue, _clearColor);
    gl.getFloatv(kDepthClearValue, &_clearDepth);
    gl.getFloatv(kDepthRange, _depthRange);
    const Enum blend[6] = {kBlendSrcRgb, kBlendDstRgb, kBlendSrcAlpha, kBlendDstAlpha, kBlendEquationRgb,
                           kBlendEquationAlpha};
    for (int i = 0; i < 6; ++i) {
        gl.getIntegerv(blend[i], &_blend[i]);
    }
    if (gl.polygonMode != nullptr) {
        gl.getIntegerv(kPolygonMode, _polygonMode);
    }
    gl.getIntegerv(kPixelPackBufferBinding, &_packBuffer);
    gl.getIntegerv(kPixelUnpackBufferBinding, &_unpackBuffer);
    for (int i = 0; i < 8; ++i) {
        gl.getIntegerv(PixelStores[i], &_pixelStore[i]);
    }
    eachSwitch(gl, [&](Enum s) {
        if (_switchCount < MaxSwitches) {
            _switches[_switchCount] = s;
            _on[_switchCount] = gl.isEnabled(s);
            ++_switchCount;
        }
    });
    gl.clearErrors();  // (a question this OpenGL does not know: nothing to put back then)
}

StateKeeper::~StateKeeper()
{
    restore();
}

void StateKeeper::restore()
{
    if (_done) {
        return;
    }
    _done = true;
    const Functions& gl = _gl;
    for (int i = 0; i < _switchCount; ++i) {
        (_on[i] ? gl.enable : gl.disable)(_switches[i]);
    }
    gl.useProgram(Uint(_program));
    gl.bindVertexArray(Uint(_vertexArray));
    gl.bindBuffer(kArrayBuffer, Uint(_arrayBuffer));
    gl.bindFramebuffer(kDrawFramebuffer, Uint(_draw));
    gl.bindFramebuffer(kReadFramebuffer, Uint(_read));
    gl.bindRenderbuffer(kRenderbuffer, Uint(_renderbuffer));
    for (int i = 0; i < Units; ++i) {
        gl.activeTexture(kTexture0 + Enum(i));
        gl.bindTexture(kTexture2D, Uint(_textures[i]));
        gl.bindSampler(Uint(i), Uint(_samplers[i]));
    }
    gl.activeTexture(Enum(_activeTexture));
    gl.viewport(_viewport[0], _viewport[1], _viewport[2], _viewport[3]);
    gl.depthFunc(Enum(_depthFunc));
    gl.depthMask(_depthMask);
    gl.colorMask(_colorMask[0], _colorMask[1], _colorMask[2], _colorMask[3]);
    gl.clearColor(_clearColor[0], _clearColor[1], _clearColor[2], _clearColor[3]);
    if (gl.clearDepthf != nullptr) {
        gl.clearDepthf(_clearDepth);
    }
    else {
        gl.clearDepthd(double(_clearDepth));
    }
    if (gl.depthRangef != nullptr) {
        gl.depthRangef(_depthRange[0], _depthRange[1]);
    }
    else {
        gl.depthRanged(double(_depthRange[0]), double(_depthRange[1]));
    }
    gl.blendFuncSeparate(Enum(_blend[0]), Enum(_blend[1]), Enum(_blend[2]), Enum(_blend[3]));
    gl.blendEquationSeparate(Enum(_blend[4]), Enum(_blend[5]));
    if (gl.polygonMode != nullptr) {
        gl.polygonMode(kFrontAndBack, Enum(_polygonMode[0]));
    }
    gl.bindBuffer(kPixelPackBuffer, Uint(_packBuffer));
    gl.bindBuffer(kPixelUnpackBuffer, Uint(_unpackBuffer));
    for (int i = 0; i < 8; ++i) {
        gl.pixelStorei(PixelStores[i], _pixelStore[i]);
    }
    gl.clearErrors();
}

void plainState(const Functions& gl)
{
    eachSwitch(gl, [&](Enum s) { gl.disable(s); });
    gl.colorMask(1, 1, 1, 1);
    gl.depthMask(1);
    gl.depthFunc(kLequal);
    if (gl.clearDepthf != nullptr) {
        gl.clearDepthf(1.0f);
    }
    else {
        gl.clearDepthd(1.0);
    }
    if (gl.depthRangef != nullptr) {
        gl.depthRangef(0.0f, 1.0f);
    }
    else {
        gl.depthRanged(0.0, 1.0);
    }
    gl.blendFuncSeparate(kOne, kOneMinusSrcAlpha, kOne, kOneMinusSrcAlpha);
    gl.blendEquationSeparate(kFuncAdd, kFuncAdd);
    if (gl.polygonMode != nullptr) {
        gl.polygonMode(kFrontAndBack, kFill);
    }
    gl.bindBuffer(kPixelPackBuffer, 0);
    gl.bindBuffer(kPixelUnpackBuffer, 0);
    for (int i = 0; i < 8; ++i) {
        gl.pixelStorei(PixelStores[i], (i & 3) == 0 ? 4 : 0);
    }
    gl.clearErrors();
}

}  // namespace Gl3
}  // namespace Fission180XR
