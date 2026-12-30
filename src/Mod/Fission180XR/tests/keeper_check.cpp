// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR: the picture kept moving while Fission computes, with the real module (VrView, Coin)
// and Monado's pretend headset, whose head moves. Built and run by tools/fission180/xr_check.sh
// (--wrap: this file stands between the module and OpenXR, see the wrappers below).
//
// "Computing" is this thread sleeping or working without a call into the module: between two frames,
// inside one (after wait(), before render()), short and long. Every frame the second thread submits is
// checked: in turn, in the right OpenGL context, seen from where the head is at that moment.
//
//   keeper_check [ROUNDS]     how many short computings in a row (200)
//   KEEPER_OUT=FOLDER         some pictures of the left eye are written there (.ppm)
//
// Also clean under ThreadSanitizer (cmake -DCMAKE_CXX_FLAGS=-fsanitize=thread, run with setarch -R): with
// TSAN_OPTIONS=ignore_noninstrumented_modules=1 and suppressions for Mesa's and Coin's own threads
// ("called_from_lib:libgallium", "race:libgallium", "race:libGLX_mesa", "race:libLLVM", "race:libCoin").

#include "../xr_platform.h"

#include "../xr_view.h"

#include <Inventor/SoDB.h>
#include <Inventor/nodes/SoCube.h>
#include <Inventor/nodes/SoDirectionalLight.h>
#include <Inventor/nodes/SoMaterial.h>
#include <Inventor/nodes/SoSeparator.h>
#include <Inventor/nodes/SoTranslation.h>

#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

using namespace Fission180XR;
using Ms = std::chrono::milliseconds;
using Clock = std::chrono::steady_clock;

namespace
{
std::atomic<int> failures {0};

void check(bool ok, const std::string& what)
{
    std::printf("%s %s\n", ok ? "ok  " : "FAIL", what.c_str());
    std::fflush(stdout);
    failures += ok ? 0 : 1;
}

// -- between the module and OpenXR ------------------------------------------------------------------------
std::thread::id guiThread;
struct Watch
{
    std::mutex mutex;
    int inside = 0;
    std::string wrong;          // the first thing that was not as it has to be
    bool waited = false, begun = false;
    XrSession session = XR_NULL_HANDLE;
    std::deque<XrSessionState> events;   // to be told instead of the runtime's
    bool ended = false;                  // xrEndSession was called for a pause we made up
    std::atomic<int> failAcquire {0}, failWait {0}, failBegin {0};   // the keeper's next calls that fail
    std::atomic<long long> keeperFrames {0}, guiFrames {0}, empty {0};  // submitted
    double worstMm = 0, worstDeg = 0;    // the submitted pose against the head's
    double headFrom[3] = {0}, headMoved = 0;
    bool headKnown = false;
    std::atomic<long long> period {0};
    std::atomic<bool> keepNext {false};  // keep the next keeper picture of the left eye
    std::vector<unsigned char> picture;
    int acquired[2] = {-1, -1};
    XrSwapchain chains[2] = {XR_NULL_HANDLE, XR_NULL_HANDLE};
    std::vector<unsigned> images[2];
} watch;

void wrong(const std::string& what)
{
    std::lock_guard<std::mutex> lock(watch.mutex);
    if (watch.wrong.empty()) {
        watch.wrong = what;
    }
}

struct Inside  // two threads in OpenXR's frame calls at once: never
{
    explicit Inside(const char* what)
    {
        std::lock_guard<std::mutex> lock(watch.mutex);
        if (watch.inside++ != 0 && watch.wrong.empty()) {
            watch.wrong = std::string("two threads at once in ") + what;
        }
    }
    ~Inside()
    {
        std::lock_guard<std::mutex> lock(watch.mutex);
        --watch.inside;
    }
};

bool onKeeper()
{
    return std::this_thread::get_id() != guiThread;
}

double apart(const XrVector3f& a, const XrVector3f& b)
{
    return std::sqrt((a.x - b.x) * (a.x - b.x) + (a.y - b.y) * (a.y - b.y) + (a.z - b.z) * (a.z - b.z));
}
}  // namespace

extern "C" {
XrResult __real_xrPollEvent(XrInstance, XrEventDataBuffer*);
XrResult __real_xrCreateSession(XrInstance, const XrSessionCreateInfo*, XrSession*);
XrResult __real_xrBeginSession(XrSession, const XrSessionBeginInfo*);
XrResult __real_xrEndSession(XrSession);
XrResult __real_xrWaitFrame(XrSession, const XrFrameWaitInfo*, XrFrameState*);
XrResult __real_xrBeginFrame(XrSession, const XrFrameBeginInfo*);
XrResult __real_xrEndFrame(XrSession, const XrFrameEndInfo*);
XrResult __real_xrEnumerateSwapchainImages(XrSwapchain, uint32_t, uint32_t*, XrSwapchainImageBaseHeader*);
XrResult __real_xrAcquireSwapchainImage(XrSwapchain, const XrSwapchainImageAcquireInfo*, uint32_t*);
XrResult __real_xrReleaseSwapchainImage(XrSwapchain, const XrSwapchainImageReleaseInfo*);

XrResult __wrap_xrCreateSession(XrInstance i, const XrSessionCreateInfo* info, XrSession* s)
{
    const XrResult r = __real_xrCreateSession(i, info, s);
    std::lock_guard<std::mutex> lock(watch.mutex);
    watch.session = *s;
    watch.waited = watch.begun = watch.ended = false;
    watch.chains[0] = watch.chains[1] = XR_NULL_HANDLE;
    watch.events.clear();
    return r;
}

XrResult __wrap_xrPollEvent(XrInstance i, XrEventDataBuffer* event)
{
    {
        std::lock_guard<std::mutex> lock(watch.mutex);
        if (!watch.events.empty()) {
            auto* changed = reinterpret_cast<XrEventDataSessionStateChanged*>(event);
            changed->type = XR_TYPE_EVENT_DATA_SESSION_STATE_CHANGED;
            changed->next = nullptr;
            changed->session = watch.session;
            changed->state = watch.events.front();
            watch.events.pop_front();
            return XR_SUCCESS;
        }
    }
    return __real_xrPollEvent(i, event);
}

XrResult __wrap_xrBeginSession(XrSession s, const XrSessionBeginInfo* info)
{
    {
        std::lock_guard<std::mutex> lock(watch.mutex);
        if (watch.ended) {
            watch.ended = false;
            return XR_SUCCESS;
        }
    }
    return __real_xrBeginSession(s, info);
}

XrResult __wrap_xrEndSession(XrSession)
{
    std::lock_guard<std::mutex> lock(watch.mutex);
    watch.ended = true;
    return XR_SUCCESS;
}

XrResult __wrap_xrWaitFrame(XrSession s, const XrFrameWaitInfo* info, XrFrameState* state)
{
    Inside inside("xrWaitFrame");
    if (onKeeper() && watch.failWait > 0) {
        --watch.failWait;
        return XR_ERROR_RUNTIME_FAILURE;
    }
    if (watch.waited || watch.begun) {
        wrong("xrWaitFrame before the last frame was ended");
    }
    watch.waited = true;
    const XrResult r = __real_xrWaitFrame(s, info, state);
    watch.period = state->predictedDisplayPeriod;
    return r;
}

XrResult __wrap_xrBeginFrame(XrSession s, const XrFrameBeginInfo* info)
{
    Inside inside("xrBeginFrame");
    if (!watch.waited || watch.begun) {
        wrong("xrBeginFrame out of turn");
    }
    if (onKeeper() && watch.failBegin > 0) {
        --watch.failBegin;
        return XR_ERROR_RUNTIME_FAILURE;  // (waited stays: a next xrWaitFrame is against the rules, it may never return)
    }
    watch.waited = false;
    watch.begun = true;
    return __real_xrBeginFrame(s, info);
}

XrResult __wrap_xrEnumerateSwapchainImages(XrSwapchain c, uint32_t room, uint32_t* count, XrSwapchainImageBaseHeader* out)
{
    const XrResult r = __real_xrEnumerateSwapchainImages(c, room, count, out);
    if (room > 0) {
        const int eye = watch.chains[0] == XR_NULL_HANDLE ? 0 : 1;
        watch.chains[eye] = c;
        watch.images[eye].clear();
        for (uint32_t i = 0; i < *count; ++i) {
            watch.images[eye].push_back(reinterpret_cast<XrSwapchainImageOpenGLKHR*>(out)[i].image);
        }
    }
    return r;
}

XrResult __wrap_xrAcquireSwapchainImage(XrSwapchain c, const XrSwapchainImageAcquireInfo* info, uint32_t* index)
{
    Inside inside("xrAcquireSwapchainImage");
    if (onKeeper() && watch.failAcquire > 0) {
        --watch.failAcquire;
        return XR_ERROR_RUNTIME_FAILURE;
    }
    if (!watch.begun) {
        wrong("a picture acquired outside a frame");
    }
    if (glXGetCurrentContext() == nullptr) {
        wrong("a picture acquired without VR's OpenGL context");
    }
    const XrResult r = __real_xrAcquireSwapchainImage(c, info, index);
    watch.acquired[c == watch.chains[0] ? 0 : 1] = int(*index);
    return r;
}

XrResult __wrap_xrReleaseSwapchainImage(XrSwapchain c, const XrSwapchainImageReleaseInfo* info)
{
    if (c == watch.chains[0] && watch.keepNext && onKeeper()) {
        watch.keepNext = false;
        static auto gen = reinterpret_cast<void (*)(GLsizei, GLuint*)>(glXGetProcAddressARB(reinterpret_cast<const GLubyte*>("glGenFramebuffers")));
        static auto bind = reinterpret_cast<void (*)(GLenum, GLuint)>(glXGetProcAddressARB(reinterpret_cast<const GLubyte*>("glBindFramebuffer")));
        static auto attach = reinterpret_cast<void (*)(GLenum, GLenum, GLenum, GLuint, GLint)>(glXGetProcAddressARB(reinterpret_cast<const GLubyte*>("glFramebufferTexture2D")));
        GLuint f = 0;
        GLint size[2] = {0, 0}, before = 0, texture = 0;
        glGetIntegerv(GL_FRAMEBUFFER_BINDING, &before);
        glGetIntegerv(GL_TEXTURE_BINDING_2D, &texture);
        const unsigned image = watch.images[0][size_t(watch.acquired[0])];
        glBindTexture(GL_TEXTURE_2D, image);
        glGetTexLevelParameteriv(GL_TEXTURE_2D, 0, GL_TEXTURE_WIDTH, &size[0]);
        glGetTexLevelParameteriv(GL_TEXTURE_2D, 0, GL_TEXTURE_HEIGHT, &size[1]);
        glBindTexture(GL_TEXTURE_2D, GLuint(texture));
        gen(1, &f);
        bind(GL_FRAMEBUFFER, f);
        attach(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, image, 0);
        watch.picture.assign(size_t(size[0]) * size_t(size[1]) * 4, 0);
        glReadPixels(0, 0, size[0], size[1], GL_RGBA, GL_UNSIGNED_BYTE, watch.picture.data());
        bind(GL_FRAMEBUFFER, GLuint(before));
    }
    return __real_xrReleaseSwapchainImage(c, info);
}

XrResult __wrap_xrEndFrame(XrSession s, const XrFrameEndInfo* info)
{
    Inside inside("xrEndFrame");
    if (!watch.begun) {
        wrong("xrEndFrame without a frame");
    }
    watch.begun = false;
    if (info->layerCount == 0) {
        ++watch.empty;
    }
    else {
        const auto* layer = reinterpret_cast<const XrCompositionLayerProjection*>(info->layers[0]);
        ++(onKeeper() ? watch.keeperFrames : watch.guiFrames);
        if (onKeeper()) {
            XrViewLocateInfo where {XR_TYPE_VIEW_LOCATE_INFO};
            where.viewConfigurationType = XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO;
            where.displayTime = info->displayTime;
            where.space = layer->space;
            XrViewState state {XR_TYPE_VIEW_STATE};
            XrView views[2] = {{XR_TYPE_VIEW}, {XR_TYPE_VIEW}};
            uint32_t count = 0;
            if (XR_SUCCEEDED(xrLocateViews(s, &where, &state, 2, &count, views)) && count == 2) {
                std::lock_guard<std::mutex> lock(watch.mutex);
                for (int e = 0; e < 2; ++e) {
                    const XrPosef& a = layer->views[e].pose;
                    const XrPosef& b = views[e].pose;
                    watch.worstMm = std::max(watch.worstMm, 1000 * apart(a.position, b.position));
                    const double d = std::fabs(a.orientation.x * b.orientation.x + a.orientation.y * b.orientation.y
                                               + a.orientation.z * b.orientation.z + a.orientation.w * b.orientation.w);
                    watch.worstDeg = std::max(watch.worstDeg, 2 * 57.29578 * std::acos(std::min(1.0, d)));
                }
                const XrVector3f& p = layer->views[0].pose.position;
                if (!watch.headKnown) {
                    watch.headKnown = true;
                    watch.headFrom[0] = p.x;
                    watch.headFrom[1] = p.y;
                    watch.headFrom[2] = p.z;
                }
                const XrVector3f from {float(watch.headFrom[0]), float(watch.headFrom[1]), float(watch.headFrom[2])};
                watch.headMoved = std::max(watch.headMoved, 1000 * apart(p, from));
            }
        }
    }
    return __real_xrEndFrame(s, info);
}
}

namespace
{
// -- the app, as Python drives it ----------------------------------------------------------------------------
Display* display = nullptr;
GLXContext context = nullptr;
GLXPbuffer surface = 0;
VrView vr;
SoSeparator* room = nullptr;

bool openGl()
{
    XInitThreads();
    display = XOpenDisplay(nullptr);
    if (display == nullptr) {
        return false;
    }
    const int wants[] = {GLX_DRAWABLE_TYPE, GLX_PBUFFER_BIT | GLX_WINDOW_BIT, GLX_RENDER_TYPE, GLX_RGBA_BIT,
                         GLX_RED_SIZE, 8, GLX_GREEN_SIZE, 8, GLX_BLUE_SIZE, 8, GLX_DEPTH_SIZE, 24, None};
    int count = 0;
    GLXFBConfig* configs = glXChooseFBConfig(display, DefaultScreen(display), wants, &count);
    if (configs == nullptr || count == 0) {
        return false;
    }
    const int size[] = {GLX_PBUFFER_WIDTH, 16, GLX_PBUFFER_HEIGHT, 16, None};
    surface = glXCreatePbuffer(display, configs[0], size);
    context = glXCreateNewContext(display, configs[0], GLX_RGBA_TYPE, nullptr, True);
    XFree(configs);
    return context != nullptr;
}

// A call as vr_view._call makes it: the turn, VR's context, the call, the context left, the turn back.
template<typename Fn>
auto call(Fn fn)
{
    vr.hold();
    glXMakeCurrent(display, surface, context);
    auto result = fn();
    glXMakeCurrent(display, None, nullptr);
    vr.letGo();
    return result;
}

SoNode* cube(float x, float y, float z, float size, float r, float g, float b)
{
    auto* s = new SoSeparator;
    auto* t = new SoTranslation;
    t->translation.setValue(x, y, z);
    auto* m = new SoMaterial;
    m->diffuseColor.setValue(r, g, b);
    auto* c = new SoCube;
    c->width = c->height = c->depth = size;
    s->addChild(t);
    s->addChild(m);
    s->addChild(c);
    return s;
}

std::vector<std::string> notes;

bool start(std::string& message, const std::string& marker = "")
{
    vr.keepMoving(true, marker);
    vr.setBackground(0.1, 0.12, 0.16, 1.0);
    return call([&] { return vr.start(room, 77, 1.0, message); });
}

struct Frame
{
    bool alive = false, begun = false;
};

Frame wait(std::string* why = nullptr)
{
    FrameInput input;
    std::string message;
    Frame f;
    f.alive = call([&] { return vr.wait(input, f.begun, message); });
    if (!message.empty()) {
        notes.push_back(message);
    }
    if (why != nullptr) {
        *why = message;
    }
    return f;
}

bool render()
{
    std::string message;
    const bool ok = call([&] { return vr.render(message); });
    if (!message.empty()) {
        notes.push_back("render: " + message);
    }
    return ok;
}

// count whole frames; false when VR ended.
bool frames(int count)
{
    const auto end = Clock::now() + std::chrono::seconds(60);
    for (int shown = 0; shown < count && Clock::now() < end;) {
        const Frame f = wait();
        if (!f.alive || (f.begun && !render())) {
            return false;
        }
        shown += f.begun ? 1 : 0;
        if (!f.begun) {
            std::this_thread::sleep_for(Ms(10));
        }
    }
    return true;
}

// This thread away for ms: asleep, or working hard.
void compute(int ms, bool hard)
{
    const auto end = Clock::now() + Ms(ms);
    if (!hard) {
        std::this_thread::sleep_until(end);
        return;
    }
    volatile double x = 1;
    while (Clock::now() < end) {
        x = std::sqrt(x + 1.0);
    }
}

KeepingInfo keeping()
{
    KeepingInfo k;
    vr.keeping(k);
    return k;
}

void save(const std::vector<unsigned char>& rgba, const char* name)
{
    const char* folder = std::getenv("KEEPER_OUT");
    const int side = int(std::sqrt(double(rgba.size() / 4)));
    if (folder == nullptr || side == 0) {
        return;
    }
    if (std::FILE* f = std::fopen((std::string(folder) + "/" + name + ".ppm").c_str(), "wb")) {
        std::fprintf(f, "P6\n%d %d\n255\n", side, side);
        for (int y = side - 1; y >= 0; --y) {
            for (int x = 0; x < side; ++x) {
                std::fwrite(&rgba[4 * size_t(y * side + x)], 1, 3, f);
            }
        }
        std::fclose(f);
    }
}

bool exists(const std::string& path)
{
    if (std::FILE* f = std::fopen(path.c_str(), "rb")) {
        std::fclose(f);
        return true;
    }
    return false;
}

std::string text(const char* format, double a, double b = 0, double c = 0, double d = 0)
{
    char out[300];
    std::snprintf(out, sizeof(out), format, a, b, c, d);
    return out;
}

// A long computing: frames go on at the headset's rate, seen from where the head is.
void longOne(const char* what, int ms, bool inside, bool hard)
{
    frames(5);
    const long long before = watch.keeperFrames, empty = watch.empty;
    {
        std::lock_guard<std::mutex> lock(watch.mutex);
        watch.headKnown = false;
        watch.headMoved = watch.worstMm = watch.worstDeg = 0;
    }
    Frame f;
    if (inside) {
        f = wait();
    }
    watch.keepNext = true;
    compute(ms, hard);
    const auto t0 = Clock::now();
    const bool ok = inside ? render() : frames(1);
    const double back = std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
    double moved = 0, wrongMm = 0, wrongDeg = 0;
    {
        std::lock_guard<std::mutex> lock(watch.mutex);
        moved = watch.headMoved;
        wrongMm = watch.worstMm;
        wrongDeg = watch.worstDeg;
    }
    const double shown = double(watch.keeperFrames - before), want = ms / (double(watch.period.load()) * 1e-6);
    std::printf("     %s: %.0f frames in %.1f s (the headset: %.0f), the head moved %.1f mm, the pictures' place wrong by "
                "%.3f mm and %.3f degrees at most, back after %.0f ms\n",
                what, shown, ms / 1000.0, want, moved, wrongMm, wrongDeg, back);
    check(ok && shown > 0.5 * want && watch.empty == empty, std::string(what) + ": the picture went on, never an empty frame");
    check(wrongMm < 1.0 && wrongDeg < 0.1 && moved > 1.0,
          std::string(what) + ": and followed the head");
    check(keeping().on && frames(5), std::string(what) + ": then VR goes on as before");
}
}  // namespace

int main(int argc, char** argv)
{
    const int rounds = argc > 1 ? std::atoi(argv[1]) : 200;
    const std::string marker = std::string(std::getenv("KEEPER_OUT") ? std::getenv("KEEPER_OUT") : "/tmp") + "/f180-keeper-marker";
    guiThread = std::this_thread::get_id();
    std::remove(marker.c_str());
    if (!openGl()) {
        std::printf("FAIL no OpenGL (GLX)\n");
        return 1;
    }
    SoDB::init();
    room = new SoSeparator;
    room->ref();
    room->addChild(new SoDirectionalLight);
    room->addChild(cube(0, 1.5f, -1.0f, 0.3f, 0.9f, 0.4f, 0.2f));
    room->addChild(cube(0.5f, 1.8f, -1.6f, 0.4f, 0.2f, 0.7f, 0.4f));
    room->addChild(cube(-0.5f, 1.5f, -2.4f, 0.6f, 0.3f, 0.4f, 0.9f));

    std::string message;
    bool ok = start(message, marker);
    check(ok, "VR starts: " + message);
    if (!ok) {
        return 1;
    }
    check(keeping().on, "the picture is kept moving");
    check(!exists(marker), "no mark left by the start");
    check(frames(60), "60 frames as always");

    // (the picture the second thread draws right after taking over is the last one, moved a little)
    longOne("between two frames, asleep for 3 s", 3000, false, false);
    check(!exists(marker), "the mark is taken away again");
    save(watch.picture, "keeper_first");
    size_t bright = 0;
    for (size_t i = 0; i < watch.picture.size(); i += 4) {
        bright += watch.picture[i] > 100 || watch.picture[i + 1] > 100 || watch.picture[i + 2] > 100 ? 1 : 0;
    }
    check(bright * 20 > watch.picture.size() / 4, "it shows the room, not a black picture ("
          + std::to_string(bright * 400 / std::max<size_t>(1, watch.picture.size())) + " % of it is the cubes)");
    longOne("between two frames, working for 3 s", 3000, false, true);
    longOne("inside a frame, asleep for 3 s", 3000, true, false);
    longOne("inside a frame, working for 3 s", 3000, true, true);
    check(notes.empty(), "nothing to complain about" + (notes.empty() ? std::string() : ": " + notes.front()));

    // Many short ones in a row, in and between frames, with words in between.
    {
        const long long before = keeping().takeOvers, empty = watch.empty;
        bool good = true;
        for (int i = 0; i < rounds && good; ++i) {
            const Frame f = wait();
            good = f.alive;
            if (i % 2 == 0) {
                compute(110 + i % 5 * 15, false);
                if (i % 4 == 0) {
                    vr.haptic(i % 3 % 2, 0.01, 0.5);
                    vr.setBackground(0.1, 0.12, 0.16, 1.0);
                    good = good && !vr.status().empty() && vr.running();
                    compute(30, false);
                }
            }
            good = good && (!f.begun || render());
            if (i % 2 == 1) {
                compute(105 + i % 7 * 10, i % 3 == 0);
            }
        }
        const long long took = keeping().takeOvers - before;
        std::printf("     %d rounds, taken over %lld times, %lld frames kept so far\n", rounds, took, keeping().frames);
        check(good && keeping().on && notes.empty() && took > rounds * 3 / 4, "short computings, one after the other");
        check(watch.empty == empty, "never an empty frame between them");
    }

    // A note put in front of the eyes inside a frame (vr_view.show_now: "Saving ..."), also when the
    // frame was taken meanwhile: shown, and the second thread goes on from that picture.
    for (int late = 0; late < 2; ++late) {
        frames(3);
        const Frame f = wait();
        if (late != 0) {
            compute(300, false);
        }
        SoNode* note = cube(0, 1.6f, -0.5f, 0.1f, 1, 0, 1);
        room->addChild(note);
        const bool shown = f.begun && render();
        compute(150, false);
        watch.keepNext = true;
        const long long before = watch.keeperFrames;
        compute(300, false);
        const bool went = watch.keeperFrames > before;
        call([] { return true; });  // (the turn: the picture below is not being written)
        size_t pink = 0;
        for (size_t i = 0; i < watch.picture.size(); i += 4) {
            pink += watch.picture[i] > 120 && watch.picture[i + 1] < 60 && watch.picture[i + 2] > 120 ? 1 : 0;
        }
        save(watch.picture, late != 0 ? "keeper_note_late" : "keeper_note");
        check(shown && went && pink * 400 > watch.picture.size() / 4,
              std::string(late != 0 ? "a note in a frame that was taken meanwhile" : "a note in the frame") + ": in the kept picture ("
                  + std::to_string(pink * 400 / std::max<size_t>(1, watch.picture.size())) + " %)");
        room->removeChild(note);
    }

    // The setting changed while VR runs.
    {
        vr.keepMoving(false, "");
        frames(3);
        long long before = keeping().takeOvers;
        compute(300, false);
        const bool off = !keeping().on && keeping().takeOvers == before;
        vr.keepMoving(true, marker);
        frames(3);
        before = keeping().takeOvers;
        compute(300, false);
        check(off && keeping().on && keeping().takeOvers == before + 1 && frames(3), "switched off and on again while VR runs");
    }

    // OpenGL's state in VR's context after a taking over, as Coin left it.
    {
        auto state = [&] {
            return call([&] {
                std::vector<GLint> out;
                for (GLenum e : {0x8B8Du, 0x85B5u, 0x8894u, 0x8CA6u, 0x8CAAu, 0x8CA7u, 0x84E0u, 0x8069u, 0x0B74u, 0x0B72u,
                                 0x0BE2u, 0x0B71u, 0x0B44u, 0x0C11u, 0x0B90u, 0x0BC0u, 0x0B50u, 0x0DE1u, 0x80C9u, 0x80C8u,
                                 0x0CF5u, 0x0D05u, 0x0BA0u, 0x8DB9u, 0x0B40u, 0x8037u}) {
                    GLint v[4] = {0};
                    glGetIntegerv(e, v);
                    out.insert(out.end(), v, v + 2);
                }
                while (glGetError() != GL_NO_ERROR) {
                }
                return out;
            });
        };
        frames(3);
        const auto was = state();
        const long long before = keeping().takeOvers;
        compute(300, false);
        check(state() == was && keeping().takeOvers > before, "OpenGL's state is as it was");
    }

    // stop() while the second thread shows frames, and start again.
    {
        bool good = true;
        for (int i = 0; i < 5 && good; ++i) {
            const Frame f = i % 2 ? wait() : Frame {true, false};
            compute(250, false);
            good = f.alive;
            call([&] { vr.stop(); return true; });
            good = good && !vr.running() && start(message, marker) && frames(3) && keeping().on;
        }
        check(good, "stopped while Fission computed and started again, 5 times");
    }

    // The headset taken off during a computing and put on again (the Quest: STOPPING, later READY).
    {
        frames(3);
        const Frame f = wait();
        compute(200, false);
        {
            std::lock_guard<std::mutex> lock(watch.mutex);
            watch.events = {XR_SESSION_STATE_VISIBLE, XR_SESSION_STATE_SYNCHRONIZED, XR_SESSION_STATE_STOPPING};
        }
        compute(400, false);
        bool answered = false;
        long long still = 0;
        {
            std::lock_guard<std::mutex> lock(watch.mutex);
            answered = watch.ended;
            still = watch.keeperFrames;
        }
        check(answered, "taken off while Fission computes: answered at once");
        compute(300, false);
        check(watch.keeperFrames == still, "and no frames while it is off");
        {
            std::lock_guard<std::mutex> lock(watch.mutex);
            watch.events = {XR_SESSION_STATE_IDLE, XR_SESSION_STATE_READY, XR_SESSION_STATE_SYNCHRONIZED, XR_SESSION_STATE_VISIBLE,
                            XR_SESSION_STATE_FOCUSED};
        }
        compute(600, false);
        check(watch.keeperFrames > still, "put on again: the picture is there again, still computing");
        check(f.alive && (!f.begun || render()) && frames(5) && keeping().on, "and VR goes on");
    }

    // The runtime ends the app (Quit) while Fission computes.
    {
        frames(3);
        compute(200, false);
        {
            std::lock_guard<std::mutex> lock(watch.mutex);
            watch.events = {XR_SESSION_STATE_EXITING};
        }
        compute(300, false);
        std::string why;
        const Frame f = wait(&why);
        check(!f.alive && vr.exitAsked() && why == "the headset ended the VR view", "Quit while Fission computes: said by the next call (" + why + ")");
        call([&] { vr.stop(); return true; });
        notes.clear();
    }

    // ... and Quit while Fission computes inside a frame: its own render() is the next call.
    {
        ok = start(message, marker) && frames(3);
        const Frame f = wait();
        compute(200, false);
        {
            std::lock_guard<std::mutex> lock(watch.mutex);
            watch.events = {XR_SESSION_STATE_EXITING};
        }
        compute(300, false);
        const bool shown = render();
        check(ok && f.begun && !shown && vr.exitAsked(), "Quit inside a frame: render() says it, and that it was Quit");
        call([&] { vr.stop(); return true; });
        check(vr.exitAsked(), "... also after VR is closed");
        ok = start(message, marker) && frames(3);
        check(ok && !vr.exitAsked(), "... and not at the next start");
        compute(200, false);
        {
            std::lock_guard<std::mutex> lock(watch.mutex);
            watch.events = {XR_SESSION_STATE_EXITING};
        }
        compute(300, false);
        call([&] { vr.stop(); return true; });
        check(vr.exitAsked(), "Quit, and VR closed before any other call: still known");
        notes.clear();
    }

    // A frame the second thread waited for does not begin: nobody may wait for the next one (OpenXR).
    {
        ok = start(message, marker) && frames(3);
        watch.failBegin = 1;
        compute(300, false);
        std::string why;
        const auto from = Clock::now();
        const Frame f = wait(&why);
        const double ms = std::chrono::duration<double, std::milli>(Clock::now() - from).count();
        check(ok && !f.alive && why.find("xrBeginFrame failed") != std::string::npos && ms < 1000,
              "a frame that does not begin on the second thread ends VR, said by the next call (" + why + ")");
        check(!vr.exitAsked(), "... which is no Quit");
        call([&] { vr.stop(); return true; });
        watch.waited = false;
        notes.clear();
    }

    // Something goes wrong on the second thread: it stops its work, VR goes on without it.
    for (int kind = 0; kind < 2; ++kind) {
        ok = start(message, marker) && frames(3);
        (kind == 0 ? watch.failWait : watch.failAcquire) = 1;
        compute(300, false);
        const bool off = !keeping().on;
        const bool goes = frames(5);
        const long long before = keeping().takeOvers;
        compute(300, false);
        check(ok && off && goes && frames(5) && keeping().takeOvers == before && !exists(marker),
              kind == 0 ? "a failure of its xrWaitFrame: it stops, VR goes on" : "no picture to draw into: it stops, VR goes on");
        check(notes.size() == 1, "said once: " + (notes.empty() ? std::string("nothing") : notes.front()));
        call([&] { vr.stop(); return true; });
        notes.clear();
    }

    // A caller that never lets go of VR's context: nothing is taken over, nothing breaks.
    {
        vr.keepMoving(true, marker);
        glXMakeCurrent(display, surface, context);
        ok = vr.start(room, 77, 1.0, message);
        bool begun = false;
        FrameInput input;
        for (int i = 0; i < 40 && ok; ++i) {
            ok = vr.wait(input, begun, message) && (!begun || vr.render(message));
        }
        compute(400, false);
        check(ok && keeping().takeOvers == 0, "VR's context left current: the second thread keeps away");
        vr.stop();
        // off: as it always was
        vr.keepMoving(false, "");
        ok = vr.start(room, 77, 1.0, message);
        for (int i = 0; i < 40 && ok; ++i) {
            ok = vr.wait(input, begun, message) && (!begun || vr.render(message));
        }
        glXMakeCurrent(display, None, nullptr);
        compute(300, false);
        const KeepingInfo k = keeping();
        check(ok && !k.on && k.takeOvers == 0 && k.why.empty(), "switched off: no second thread");
        glXMakeCurrent(display, surface, context);
        vr.stop();
        glXMakeCurrent(display, None, nullptr);
    }

    check(watch.wrong.empty(), "OpenXR's rules kept all along" + (watch.wrong.empty() ? std::string() : ": " + watch.wrong));
    std::printf(failures == 0 ? "ALL OK\n" : "%d FAILED\n", int(failures));
    return failures == 0 ? 0 : 1;
}
