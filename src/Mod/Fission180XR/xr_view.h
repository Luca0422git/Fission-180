// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR view (experimental-vr): one OpenXR session that shows a Coin scene (the 3D
// view's own scene graph: what the 3D view shows, the headset shows, live) at true size, and
// lets the hands or controllers hold, turn and scale it.
//
// Everything runs on the GUI thread, in VR's own OpenGL context (Python makes it
// current before every call; it shares with the 3D views): Coin draws the pictures into
// OpenXR's textures.
// No call throws: every failure becomes a message (Python logs it, prefixed "[Fission 180]").

#pragma once

#include <string>

class SoNode;

namespace Fission180XR
{

class Session;

class VrView
{
public:
    VrView();
    ~VrView();

    // Can a VR session start at all here (an OpenXR runtime is installed and active, and has a
    // headset)? Never needs a GL context. message says what was found or what is missing.
    static bool probe(std::string& message);

    // Starts the session showing scene (the 3D view's scene graph, ref'd until stop()).
    // cacheContext: the 3D view's Coin cache context. The 3D view's GL context must be current.
    bool start(SoNode* scene, unsigned int cacheContext, std::string& message);

    // One step: events, and when the headset wants a frame, the frame (waits for the headset's
    // next frame, about 11 ms at 90 Hz). Returns false once the session is over (the headset
    // left the app, or a failure: message says which). The GL context must be current.
    bool frame(std::string& message);

    // Ends the session and frees everything (GL context current, or textures are leaked).
    void stop();

    bool running() const;
    // A short line for the status bar: runtime, size ("true size" or "2.4x"), hands.
    std::string status() const;
    // Tests: the next picture of the left eye is kept; writes it as a PPM file. False before
    // one was drawn.
    bool snapshot(const std::string& path, std::string& message);

private:
    Session* _session = nullptr;
};

}  // namespace Fission180XR
