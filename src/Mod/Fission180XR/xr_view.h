// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR (experimental-vr): one OpenXR session that reads the headset, the controllers
// and the tracked hands once per frame, and draws a Coin scene that Python built (the "room")
// once per eye into the headset.
//
// The split: this module owns only what Python cannot do quickly or at all: the OpenXR
// session, reading every input, drawing Python's room per eye under its own camera, the clear
// colour and the controllers' buzz. Python (fission180/vr_*.py) owns everything else: what the
// room shows (lights, floor grid, the design, menus), what the inputs mean, the timing.
//
// Everything runs on the GUI thread, in VR's own OpenGL context (Python makes it
// current before every call; it shares with the 3D views): Coin draws the pictures into
// OpenXR's textures.
// No call throws: every failure becomes a message (Python logs it, prefixed "[Fission 180]").

#pragma once

#include "xr_math.h"

#include <string>

class SoNode;

namespace Fission180XR
{

class Session;

// A pose this frame, or "not known this frame" (valid false: the headset lost it, or the
// controller is off).
struct MaybePose
{
    bool valid = false;
    Pose pose;
};

// Hand tracking (XR_EXT_hand_tracking): 26 joints in the extension's order (palm, wrist, then
// thumb to little finger, each finger from its base out to its tip).
const int JointCount = 26;

struct Joint
{
    Pose pose;
    double radius = 0;  // how thick the finger is there (metres)
};

// One hand this frame: its controller (buttons, poses) and, with hand tracking, its joints.
struct HandInput
{
    bool active = false;  // a controller is connected and its actions are active
    MaybePose grip;       // where the controller is held (/input/grip/pose)
    MaybePose aim;        // the laser (/input/aim/pose): -Z of its orientation is forward
    double trigger = 0, squeeze = 0;  // 0 .. 1
    double stickX = 0, stickY = 0;    // -1 .. 1, +y = pushed away
    bool stickClick = false;
    bool primary = false;    // X (left) / A (right)
    bool secondary = false;  // Y (left) / B (right)
    bool menu = false;       // the menu button (left hand only)
    // capacitive touch (a thumb or finger resting on it, not pressing): Quest's touch controllers
    bool hasTouch = false;   // the runtime reports touch for this controller (else none of these)
    bool touchTrigger = false, touchStick = false, touchPrimary = false, touchSecondary = false,
         touchThumbrest = false;
    bool tracked = false;    // joints hold this frame's tracked hand
    Joint joints[JointCount];
};

// Everything read for one frame, at the time its pictures will be shown.
struct FrameInput
{
    bool render = false;  // the runtime wants pictures this frame
    double time = 0;      // predicted display time, seconds
    MaybePose head;
    HandInput hands[2];  // 0 left, 1 right
};

// What the running session is like (Python's info()).
struct SessionInfo
{
    std::string runtime;
    int eyeWidth = 0, eyeHeight = 0;
    std::string blend;  // "opaque", "alpha" or "additive"
    // Passthrough: the real room can show behind the pictures now, wherever the background's
    // alpha is under 1 (the Quest: Meta's XR_FB_passthrough layer; elsewhere: a runtime that
    // blends with the real world). False when the runtime has neither, or the headset refused or
    // lost it during this session (it is then not offered again until the next start).
    bool passthrough = false;
    bool handTracking = false;
    std::string floor;  // "headset" (the room's y = 0 is the real floor) or "guess"
};

// The second thread that keeps the picture moving while Fission computes (Python's keeping()).
struct KeepingInfo
{
    bool on = false;            // it may take over
    std::string why;            // why it does not any more ("" while it does)
    long long takeOvers = 0;    // how often it did, in this session
    long long frames = 0;       // the frames it showed
    Pose head;                  // where the head was in the last of them
};

class VrView
{
public:
    VrView();
    ~VrView();

    // Can a VR session start at all here (an OpenXR runtime is installed and active, and has a
    // headset)? Never needs a GL context. message says what was found or what is missing.
    static bool probe(std::string& message);

    // Starts the session showing room (Python's scene, in room metres; ref'd until stop()).
    // cacheContext: VR's Coin cache context. resolutionScale (0.5 .. 1.0) multiplies the eye
    // picture size the runtime recommends. VR's GL context must be current.
    bool start(SoNode* room, unsigned int cacheContext, double resolutionScale, std::string& message);

    // Before start(): whether a second thread keeps the picture moving when nobody calls for a while
    // (Fission computes): it then shows the last picture in 3D from where the head is now, until the
    // next wait() / render(). marker: "" or a file that is there while that is tried for the first time
    // in a session (still there at the next start: the last one crashed). Off unless asked for. While VR
    // runs: off at once; on at once when VR was started with it, else from the next start (keeping().on).
    void keepMoving(bool on, const std::string& marker);
    // What it does; false when VR is not running.
    bool keeping(KeepingInfo& out) const;
    // The PC only (the Quest's context is the module's own): the caller makes VR's GL context current
    // itself, so it takes the turn first, hold(), and gives it back once the context is NOT current any
    // more, letGo(). Without them the second thread never touches the context, nor takes over.
    void hold();
    void letGo();

    // Events, then (once the headset runs the session) waits for the headset's next frame
    // (about 11 ms at 90 Hz), begins it and reads every input into frame. begun says whether a
    // frame was begun: then exactly one render() must follow. Returns false once the session is
    // over (the headset left the app, or a failure: message says which).
    bool wait(FrameInput& frame, bool& begun, std::string& message);

    // Draws both eyes (when the runtime wants pictures) and ends the frame wait() began.
    // Without a begun frame it does nothing and returns true. When the second thread ended the frame
    // meanwhile, a fresh one is begun and shown. The GL context must be current.
    bool render(std::string& message);

    // The colour behind everything (0 .. 1). alpha only counts while info().passthrough: under 1,
    // the real room shows there (on the Quest the headset's cameras run only then; alpha 1 pauses
    // them). Kept until changed, also across stop() and start().
    void setBackground(double r, double g, double b, double a);

    // A buzz on a controller (hand 0 left, 1 right). False when it could not be sent.
    bool haptic(int hand, double seconds, double amplitude);

    // The Quest only (false elsewhere, and where the runtime has no such setting). Both are told to
    // the runtime again each time the headset begins the session again, until stop().
    // How fast domain ("cpu" or "gpu") should run: level "savings", "low", "high" (what it can hold)
    // or "boost" (faster for a short while: a long computing).
    bool performance(const std::string& domain, const std::string& level);
    // What the calling thread does: "main", "worker", "renderer" or "renderer worker"
    // (the runtime gives the first and the third a higher priority).
    bool declareThread(const std::string& kind);

    // What the session is like; false (and nothing filled in) when VR is not running.
    bool info(SessionInfo& out) const;

    // Ends the session and frees everything (GL context current, or textures are leaked).
    void stop();

    bool running() const;
    // True when the last session ended because the runtime asked the app to quit (OpenXR's
    // EXITING: on the Quest, Quit from Meta's menu), not because the VR view just ended. Kept
    // after stop() until the next start().
    bool exitAsked() const;
    // A short line for the report view: runtime, eye size, frames shown, late frames.
    std::string status() const;
    // Tests: the next picture of the left eye is kept; writes it as a PPM file. False before
    // one was drawn.
    bool snapshot(const std::string& path, std::string& message);

private:
    struct Hold;
    Session* _session = nullptr;
    int _held = 0;  // hold()s not let go of yet
    bool _keep = false;
    std::string _keepMarker;
    bool _exitAsked = false;
    float _background[4] = {0.02f, 0.02f, 0.03f, 1.0f};
};

}  // namespace Fission180XR
