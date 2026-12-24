// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 Quest spike (W1): the real OpenGL ES functions, and starting gl4es on the current
// context.
//
// Two kinds of GL calls live in one process:
//  - Coin's and FreeCAD's desktop OpenGL calls: compiled with f180_gl_names.h, so they are gl4es'
//    f180_ functions and gl4es keeps its own picture of the GL state;
//  - a few real OpenGL ES calls (below) that must go past gl4es: attaching OpenXR's swapchain
//    images (gl4es replaces a texture it did not create with an empty one of its own), switching
//    off sRGB encoding, reading pixels back. Their names have no "gl" prefix here, so the rename
//    header cannot touch them, and they never change state gl4es tracks (a binding they change is
//    put back).
#pragma once

#include <string>

namespace f180
{

using GLenumR = unsigned int;
using GLuintR = unsigned int;
using GLintR = int;

// The GLES enums this file needs (desktop gl.h lacks some).
constexpr GLenumR kTexture2D = 0x0DE1;
constexpr GLenumR kFramebuffer = 0x8D40;
constexpr GLenumR kColorAttachment0 = 0x8CE0;
constexpr GLenumR kFramebufferComplete = 0x8CD5;
constexpr GLenumR kFramebufferBinding = 0x8CA6;
constexpr GLenumR kTextureBinding2D = 0x8069;
constexpr GLenumR kRgba = 0x1908;
constexpr GLenumR kRgba8 = 0x8058;
constexpr GLenumR kSrgb8Alpha8 = 0x8C43;
constexpr GLenumR kUnsignedByte = 0x1401;
constexpr GLenumR kPackAlignment = 0x0D05;
constexpr GLenumR kFramebufferSrgb = 0x8DB9;  // GL_FRAMEBUFFER_SRGB_EXT (GL_EXT_sRGB_write_control)
constexpr GLenumR kExtensions = 0x1F03;
constexpr GLenumR kVersion = 0x1F02;
constexpr GLenumR kRenderer = 0x1F01;
constexpr GLenumR kNumExtensions = 0x821D;

struct RealGles
{
    void (*genTextures)(int, GLuintR*) = nullptr;
    void (*deleteTextures)(int, const GLuintR*) = nullptr;
    void (*bindTexture)(GLenumR, GLuintR) = nullptr;
    void (*texImage2D)(GLenumR, int, int, int, int, int, GLenumR, GLenumR, const void*) = nullptr;
    void (*texStorage2D)(GLenumR, int, GLenumR, int, int) = nullptr;
    void (*framebufferTexture2D)(GLenumR, GLenumR, GLenumR, GLuintR, int) = nullptr;
    GLenumR (*checkFramebufferStatus)(GLenumR) = nullptr;
    void (*bindFramebuffer)(GLenumR, GLuintR) = nullptr;
    void (*readPixels)(int, int, int, int, GLenumR, GLenumR, void*) = nullptr;
    void (*pixelStorei)(GLenumR, int) = nullptr;
    void (*getIntegerv)(GLenumR, GLintR*) = nullptr;
    const unsigned char* (*getString)(GLenumR) = nullptr;
    const unsigned char* (*getStringi)(GLenumR, GLuintR) = nullptr;
    void (*enable)(GLenumR) = nullptr;
    void (*disable)(GLenumR) = nullptr;
    void (*finish)() = nullptr;
    GLenumR (*getError)() = nullptr;

    // The GLES library (dlopen'ed privately) and eglGetProcAddress. True when every function above
    // was found.
    bool load(std::string& message);
    bool hasExtension(const char* name) const;
    // Also gl4es' "get proc address": every GLES function gl4es itself calls comes from here.
    static void* lookup(const char* name);
};

RealGles& real();

// Starts gl4es on the context current on this thread (after eglMakeCurrent): its GLES functions
// from RealGles::lookup, its "main framebuffer" size (never drawn to here: everything goes to FBOs).
bool startGl4es(int width, int height, std::string& message);

// Desktop-GL strings as gl4es reports them (what Coin sees).
std::string gl4esVersion();

}  // namespace f180
