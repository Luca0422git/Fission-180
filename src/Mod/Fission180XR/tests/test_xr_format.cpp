// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR on the Quest: the picture format VR picks from what the runtime offers
// (xr_format.h, used by xr_view.cpp on Android). Plain C++, runs on any machine:
//   g++ -std=c++17 -Wall -Wextra src/Mod/Fission180XR/tests/test_xr_format.cpp -o /tmp/test_xr_format && /tmp/test_xr_format
// (src/Mod/Fission180XR/tests/android_check.sh runs it too.)
#include "../xr_format.h"

#include <cstdio>
#include <cstring>

using namespace Fission180XR;

namespace
{
constexpr int64_t kDepth24Stencil8 = 0x88F0;   // GL_DEPTH24_STENCIL8 (runtimes list depth formats too)
constexpr int64_t kDepthComponent24 = 0x81A6;  // GL_DEPTH_COMPONENT24
constexpr int64_t kRgba16f = 0x881A;           // GL_RGBA16F (not taken: not renderable on every ES 3.0)
constexpr int64_t kSrgb8 = 0x8C41;             // GL_SRGB8 (no alpha, not colour-renderable in ES 3.0)

int failures = 0;

void expect(const char* what, const std::vector<int64_t>& offered, bool control, int64_t format, bool off,
            const char* nameStart)
{
    GlesFormatChoice c = chooseGlesFormat(offered, control);
    bool ok = c.format == format && c.srgbEncodingOff == off && std::strncmp(c.name, nameStart, std::strlen(nameStart)) == 0;
    std::printf("%s: %s -> 0x%llx, encoding off %s, \"%s\"\n", ok ? "PASS" : "FAIL", what, (long long)c.format,
                c.srgbEncodingOff ? "yes" : "no", c.name);
    if (!ok) {
        ++failures;
    }
}
}  // namespace

int main()
{
    expect("sRGB + RGBA8, write control", {kGlesSrgb8Alpha8, kGlesRgba8}, true, kGlesSrgb8Alpha8, true,
           "sRGB (encoding off)");
    expect("RGBA8 listed first, write control: sRGB still", {kGlesRgba8, kGlesSrgb8Alpha8}, true, kGlesSrgb8Alpha8,
           true, "sRGB (encoding off)");
    expect("sRGB + RGBA8, no write control", {kGlesSrgb8Alpha8, kGlesRgba8}, false, kGlesRgba8, false, "RGBA8");
    expect("only RGBA8, write control", {kGlesRgba8, kDepth24Stencil8}, true, kGlesRgba8, false, "RGBA8");
    expect("sRGB + RGB10_A2, no write control", {kGlesSrgb8Alpha8, kGlesRgb10A2, kDepth24Stencil8}, false,
           kGlesRgb10A2, false, "RGB10_A2");
    // the verifier's case: neither sRGB-with-control nor RGBA8; formats[0] is sRGB
    expect("sRGB first, no RGBA8-class, no write control", {kGlesSrgb8Alpha8, kRgba16f, kDepth24Stencil8}, false,
           kGlesSrgb8Alpha8, false, "sRGB (encoding on");
    expect("depth formats first, then RGBA8", {kDepthComponent24, kDepth24Stencil8, kGlesRgba8}, false, kGlesRgba8,
           false, "RGBA8");
    expect("nothing drawable (depth, RGBA16F, SRGB8)", {kDepth24Stencil8, kDepthComponent24, kRgba16f, kSrgb8}, true,
           0, false, "none");
    expect("empty list", {}, true, 0, false, "none");
    std::printf("%s: %d failure(s)\n", failures == 0 ? "passed" : "FAILED", failures);
    return failures == 0 ? 0 : 1;
}
