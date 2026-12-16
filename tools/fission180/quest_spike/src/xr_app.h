// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 Quest spike (W1): the headset app's core, shared by the Quest (Android: Meta's
// OpenXR runtime, XR_KHR_opengl_es_enable) and the Linux check (Monado, XR_MNDX_egl_enable).
//
// OpenGL ES 3 context (EGL) -> gl4es started on it -> Coin draws the design into each eye's
// swapchain image (attached with the real glFramebufferTexture2D, see f180_gles.h).
// Controls: either grip holds the design (both grips: scale and turn it), A / X next / previous
// design, Y back to true size in front of you, B passthrough on / off. A text above the left
// controller shows frames per second, CPU time per eye and late frames; every 5 s the numbers also
// go to the log (logcat tag Fission180) and results.txt.
#pragma once

#include <string>
#include <utility>
#include <vector>

namespace f180
{

struct XrPlatform
{
    void* javaVm = nullptr;        // Android: JavaVM*
    void* activity = nullptr;      // Android: the activity (jobject)
    std::string filesDir;          // results.txt; extra designs in filesDir/scenes/*.iv
    std::vector<std::pair<std::string, std::vector<char>>> bundledScenes;  // (name, .iv bytes)
    double startScale = 1.0;       // 1: true size (the Linux check enlarges for Monado's tiny eyes)
    double startDistance = 0.6;    // metres in front of the head
};

class XrApp
{
public:
    XrApp();
    ~XrApp();
    bool start(const XrPlatform& platform, std::string& message);
    // Polls OpenXR's events and, while the session runs, draws one frame. False: the app should end.
    bool step();
    bool sessionRunning() const;
    void stop();
    // Linux check: frames drawn so far, and the left eye of the last frame as RGBA (bottom row first).
    long framesDrawn() const;
    bool leftEye(std::vector<unsigned char>& rgba, int& width, int& height);

private:
    struct Impl;
    Impl* _d;
};

void log(const char* format, ...);

}  // namespace f180
