// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR on the Quest: which of the runtime's picture formats VR draws into, with OpenGL
// ES (Android only: xr_android.h includes it; the PC keeps its own two-line choice in
// xr_view.cpp). Plain C++, no GL header, so tests/test_xr_format.cpp checks it on any machine.
//
// Coin's colours are already display (sRGB) values, and OpenGL ES ALWAYS encodes what it writes
// into an sRGB picture (linear -> sRGB), unless GL_EXT_sRGB_write_control switches that off. The
// OpenXR runtime reads an sRGB format as sRGB and every other format as linear values (OpenXR
// specification, chapter "Rendering", section on swapchains). So, in this order:
//  1. GL_SRGB8_ALPHA8 when GL_EXT_sRGB_write_control is there: GLES' encoding switched off at each
//     eye, Coin's values stored as they are and read as sRGB: the colours of the PC.
//  2. else a linear colour format with alpha (alpha: see-through needs it): GL_RGBA8, then
//     GL_RGB10_A2 (both colour-renderable in every OpenGL ES 3.0). The same fallback as the PC's
//     (RGBA8); the runtime reads it as linear, so the colours may come out lighter than with 1.
//  3. else GL_SRGB8_ALPHA8 with GLES' encoding left on (nothing can switch it off): Coin's values
//     are encoded once too often, the colours come out lighter. The only choice left that draws.
//     No glDisable(GL_FRAMEBUFFER_SRGB_EXT) then: without the extension it is GL_INVALID_ENUM.
//  4. else none (format 0): the runtime offers no format Fission can draw into; VR does not
//     start and says so. The runtime's other formats (its depth formats, among others) are never
//     taken for the picture.

#pragma once

#include <cstdint>
#include <vector>

namespace Fission180XR
{

constexpr int64_t kGlesRgba8 = 0x8058;        // GL_RGBA8
constexpr int64_t kGlesRgb10A2 = 0x8059;      // GL_RGB10_A2
constexpr int64_t kGlesSrgb8Alpha8 = 0x8C43;  // GL_SRGB8_ALPHA8

struct GlesFormatChoice
{
    int64_t format = 0;            // 0: none of the offered formats can be drawn into
    bool srgbEncodingOff = false;  // switch GLES' sRGB encoding off at every eye (case 1 only)
    const char* name = "none";     // for the start message and the log
};

inline GlesFormatChoice chooseGlesFormat(const std::vector<int64_t>& offered, bool srgbWriteControl)
{
    auto has = [&offered](int64_t format) {
        for (int64_t f : offered) {
            if (f == format) {
                return true;
            }
        }
        return false;
    };
    GlesFormatChoice choice;
    if (srgbWriteControl && has(kGlesSrgb8Alpha8)) {
        choice.format = kGlesSrgb8Alpha8;
        choice.srgbEncodingOff = true;
        choice.name = "sRGB (encoding off)";
    }
    else if (has(kGlesRgba8)) {
        choice.format = kGlesRgba8;
        choice.name = "RGBA8";
    }
    else if (has(kGlesRgb10A2)) {
        choice.format = kGlesRgb10A2;
        choice.name = "RGB10_A2";
    }
    else if (has(kGlesSrgb8Alpha8)) {
        choice.format = kGlesSrgb8Alpha8;
        choice.name = "sRGB (encoding on: no GL_EXT_sRGB_write_control, colours lighter than on the PC)";
    }
    return choice;
}

}  // namespace Fission180XR
