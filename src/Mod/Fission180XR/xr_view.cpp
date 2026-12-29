// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR (experimental-vr): see xr_view.h.
//
// One frame, as Python drives it (fission180/vr_view.py):
//   wait()   events; then xrWaitFrame (waits for the headset's moment), xrBeginFrame,
//            xrSyncActions and every location (head, eyes, controllers, hand joints) at the
//            moment the pictures will be shown;
//   (Python changes its room: the design, menus, the laser, from what wait() read)
//   render() both eyes drawn by Coin from Python's room, then xrEndFrame.
//
// Android (the Quest, Meta's OpenXR runtime): the same, with what only Android needs inside
// "#if defined(__ANDROID__)" (the desktop code is unchanged): Khronos' Android loader, OpenGL ES
// through EGL in VR's own context, gl4es in between, OpenXR's pictures attached with the real
// OpenGL ES call, real see-through (XR_FB_passthrough), Meta's newer controllers' profiles.
// xr_android.h says why; docs/fission180/quest-native/fission180xr-android.md has the details.

#include "xr_platform.h"  // first: windows.h / GLX before OpenXR's platform header

#include "xr_view.h"
#include "xr_android.h"  // (Android only; empty elsewhere)

#include <Inventor/SbViewportRegion.h>
#include <Inventor/actions/SoGLRenderAction.h>
#include <Inventor/nodes/SoFrustumCamera.h>
#include <Inventor/nodes/SoSeparator.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <exception>
#include <map>
#include <sstream>
#include <utility>
#include <vector>

#if defined(__ANDROID__)
#include <unistd.h>  // gettid()
#endif

namespace Fission180XR
{

// Runs fn; a C++ exception becomes a message instead of escaping (into Python, or out of a
// frame half done). False when fn failed or threw.
template<typename Fn>
static bool guarded(const char* what, std::string& message, Fn fn)
{
    try {
        return fn();
    }
    catch (const std::exception& e) {
        message = std::string(what) + ": " + e.what();
    }
    catch (...) {
        message = std::string(what) + ": unknown error";
    }
    return false;
}

static float clamp01(double v)
{
    if (!(v >= 0.0)) {  // (also "not a number")
        return 0.0f;
    }
    return v > 1.0 ? 1.0f : float(v);
}

#if FISSION180_XR_SUPPORTED

static_assert(JointCount == XR_HAND_JOINT_COUNT_EXT, "xr_view.h's JointCount is XR_EXT_hand_tracking's joint count");

// -- small helpers -------------------------------------------------------------------------------
static std::string resultText(XrInstance instance, XrResult result)
{
    char text[XR_MAX_RESULT_STRING_SIZE] = {0};
    if (instance != XR_NULL_HANDLE && xrResultToString(instance, result, text) == XR_SUCCESS) {
        return text;
    }
    return "XrResult " + std::to_string(int(result));
}

#if defined(__ANDROID__)
// What probe() and start() say when the OpenXR loader finds no runtime at all (a phone or a
// tablet: no runtime broker, no runtime file). Fission's flat mode reads "no VR runtime" and
// opens its window on the screen instead (fission180/flat_mode_core.py no_runtime()).
static std::string noRuntime(XrResult r)
{
    if (r == XR_ERROR_RUNTIME_UNAVAILABLE) {
        return "no VR runtime on this device (XR_ERROR_RUNTIME_UNAVAILABLE): not a VR headset";
    }
    return "the headset's VR runtime did not answer (" + resultText(XR_NULL_HANDLE, r) + ")";
}
#endif

static Vec3 toVec(const XrVector3f& v)
{
    return {v.x, v.y, v.z};
}
static Quat toQuat(const XrQuaternionf& q)
{
    return {q.x, q.y, q.z, q.w};
}
static Pose toPose(const XrPosef& p)
{
    return {toVec(p.position), toQuat(p.orientation)};
}

// The OpenGL 3.0 framebuffer functions (Windows' opengl32 exports only OpenGL 1.1).
struct GLFunctions
{
    typedef void(F180_APIENTRY* GenFn)(GLsizei, GLuint*);
    typedef void(F180_APIENTRY* DelFn)(GLsizei, const GLuint*);
    typedef void(F180_APIENTRY* BindFn)(GLenum, GLuint);
    typedef void(F180_APIENTRY* Tex2DFn)(GLenum, GLenum, GLenum, GLuint, GLint);
    typedef void(F180_APIENTRY* StorageFn)(GLenum, GLenum, GLsizei, GLsizei);
    typedef void(F180_APIENTRY* AttachRbFn)(GLenum, GLenum, GLenum, GLuint);
    typedef GLenum(F180_APIENTRY* StatusFn)(GLenum);

    GenFn genFramebuffers = nullptr;
    DelFn deleteFramebuffers = nullptr;
    BindFn bindFramebuffer = nullptr;
    Tex2DFn framebufferTexture2D = nullptr;
    GenFn genRenderbuffers = nullptr;
    DelFn deleteRenderbuffers = nullptr;
    BindFn bindRenderbuffer = nullptr;
    StorageFn renderbufferStorage = nullptr;
    AttachRbFn framebufferRenderbuffer = nullptr;
    StatusFn checkFramebufferStatus = nullptr;

    static void* get(const char* name)
    {
#if defined(_WIN32)
        void* p = reinterpret_cast<void*>(wglGetProcAddress(name));
        if (p == nullptr || p == reinterpret_cast<void*>(1) || p == reinterpret_cast<void*>(2)
            || p == reinterpret_cast<void*>(3) || p == reinterpret_cast<void*>(-1)) {
            return nullptr;
        }
        return p;
#elif defined(__ANDROID__)
        // (gl4es' own functions: a lookup by name never reaches Android's OpenGL ES)
        return gl4es_GetProcAddress(name);
#else
        return reinterpret_cast<void*>(glXGetProcAddressARB(reinterpret_cast<const GLubyte*>(name)));
#endif
    }

    bool load()
    {
        genFramebuffers = reinterpret_cast<GenFn>(get("glGenFramebuffers"));
        deleteFramebuffers = reinterpret_cast<DelFn>(get("glDeleteFramebuffers"));
        bindFramebuffer = reinterpret_cast<BindFn>(get("glBindFramebuffer"));
        framebufferTexture2D = reinterpret_cast<Tex2DFn>(get("glFramebufferTexture2D"));
        genRenderbuffers = reinterpret_cast<GenFn>(get("glGenRenderbuffers"));
        deleteRenderbuffers = reinterpret_cast<DelFn>(get("glDeleteRenderbuffers"));
        bindRenderbuffer = reinterpret_cast<BindFn>(get("glBindRenderbuffer"));
        renderbufferStorage = reinterpret_cast<StorageFn>(get("glRenderbufferStorage"));
        framebufferRenderbuffer = reinterpret_cast<AttachRbFn>(get("glFramebufferRenderbuffer"));
        checkFramebufferStatus = reinterpret_cast<StatusFn>(get("glCheckFramebufferStatus"));
        return genFramebuffers && deleteFramebuffers && bindFramebuffer && framebufferTexture2D
            && genRenderbuffers && deleteRenderbuffers && bindRenderbuffer && renderbufferStorage
            && framebufferRenderbuffer && checkFramebufferStatus;
    }
};

// Gives a swapchain image back to the runtime when it goes out of scope (also when drawing
// stopped half way), so the next frame can have it again.
struct ImageHold
{
    explicit ImageHold(XrSwapchain s)
        : swapchain(s)
    {}
    ~ImageHold()
    {
        XrSwapchainImageReleaseInfo release {XR_TYPE_SWAPCHAIN_IMAGE_RELEASE_INFO};
        xrReleaseSwapchainImage(swapchain, &release);
    }
    ImageHold(const ImageHold&) = delete;
    ImageHold& operator=(const ImageHold&) = delete;

    XrSwapchain swapchain;
};

// -- the session ---------------------------------------------------------------------------------
struct EyeTarget
{
    XrSwapchain swapchain = XR_NULL_HANDLE;
    int32_t width = 0, height = 0;
#if defined(__ANDROID__)
    std::vector<XrSwapchainImageOpenGLESKHR> images;
#else
    std::vector<XrSwapchainImageOpenGLKHR> images;
#endif
    GLuint framebuffer = 0;
    GLuint depth = 0;
};

class Session
{
public:
    ~Session()
    {
        destroy();
    }

    bool create(SoNode* room, unsigned int cacheContext, double resolutionScale, std::string& message);
    bool wait(FrameInput& frame, bool& begun, std::string& message);
    bool render(std::string& message);
    bool haptic(int hand, double seconds, double amplitude);
    bool performance(const std::string& domain, const std::string& level);
    bool declareThread(const std::string& kind);
    void info(SessionInfo& out) const;
    void destroy();
    std::string status() const;
    bool snapshot(const std::string& path, std::string& message);

    bool over = false;
    // the runtime asked the app to quit (OpenXR's EXITING: on the Quest, Quit from Meta's menu),
    // not just the VR view ending: Python's Quest mode then ends Fission instead of starting VR
    // again (VrView::exitAsked)
    bool exitAsked = false;
    float background[4] = {0.02f, 0.02f, 0.03f, 1.0f};  // the clear colour (VrView sets it)

private:
    bool fail(const char* what, XrResult result, std::string& message)
    {
        message = std::string(what) + " failed: " + resultText(_instance, result);
        return false;
    }
    bool createInstance(std::string& message);
    bool createSession(std::string& message);
    bool createSpaces(std::string& message);
    bool createSwapchains(double resolutionScale, std::string& message);
    bool createActions(std::string& message);
    void createHandTrackers();
    void buildEyeRoot(SoNode* room);
    void handleEvents(std::string& message);
#if defined(__ANDROID__)
    void logInteractionProfiles();
#endif
    bool locate(XrSpace space, XrTime time, MaybePose& out) const;
    void readController(int hand, XrTime time, HandInput& out);
    void readJoints(int hand, XrTime time, HandInput& out);
    bool drawEyes(XrCompositionLayerProjectionView projected[2]);
    void renderEye(int eye, const XrView& view, uint32_t imageIndex);
    bool endFrame(const XrCompositionLayerProjectionView* projected, std::string& message);
#if defined(__ANDROID__)
    void createPassthrough();
    void destroyPassthrough();
    void dropPassthrough(const char* why);
    void passthroughChanged(XrPassthroughStateChangedFlagsFB flags);
    bool showRoom(bool show);
    bool tellLevel(int domain);
    bool tellThread(XrAndroidThreadTypeKHR kind, uint32_t thread);
    void tellAll();
#endif

    XrInstance _instance = XR_NULL_HANDLE;
    XrSystemId _system = XR_NULL_SYSTEM_ID;
    XrSession _session = XR_NULL_HANDLE;
    XrSpace _world = XR_NULL_HANDLE;
    XrSpace _head = XR_NULL_HANDLE;
    XrReferenceSpaceType _worldType = XR_REFERENCE_SPACE_TYPE_LOCAL;
    XrEnvironmentBlendMode _blend = XR_ENVIRONMENT_BLEND_MODE_OPAQUE;
    XrEnvironmentBlendMode _runtimeBlend = XR_ENVIRONMENT_BLEND_MODE_OPAQUE;  // (createSession's choice)
    XrSessionState _state = XR_SESSION_STATE_UNKNOWN;
    bool _sessionRunning = false;
    std::string _runtime;
    std::vector<XrViewConfigurationView> _configViews;
    EyeTarget _eyes[2];
    int64_t _format = 0;

    // input: one action per control, each for both hands (subaction paths left, right)
    XrActionSet _actionSet = XR_NULL_HANDLE;
    XrAction _trigger = XR_NULL_HANDLE;
    XrAction _squeeze = XR_NULL_HANDLE;
    XrAction _stick = XR_NULL_HANDLE;
    XrAction _stickClick = XR_NULL_HANDLE;
    XrAction _primary = XR_NULL_HANDLE;
    XrAction _secondary = XR_NULL_HANDLE;
    XrAction _menu = XR_NULL_HANDLE;
    XrAction _touchTrigger = XR_NULL_HANDLE;  // capacitive touch (Quest's touch controllers)
    XrAction _touchStick = XR_NULL_HANDLE;
    XrAction _touchPrimary = XR_NULL_HANDLE;
    XrAction _touchSecondary = XR_NULL_HANDLE;
    XrAction _touchThumbrest = XR_NULL_HANDLE;
    XrAction _gripPose = XR_NULL_HANDLE;
    XrAction _aimPose = XR_NULL_HANDLE;
    XrAction _buzz = XR_NULL_HANDLE;
    XrPath _handPaths[2] = {XR_NULL_PATH, XR_NULL_PATH};
    XrSpace _gripSpaces[2] = {XR_NULL_HANDLE, XR_NULL_HANDLE};
    XrSpace _aimSpaces[2] = {XR_NULL_HANDLE, XR_NULL_HANDLE};
    std::string _bindingProblems;  // controller profiles the runtime refused (for the start message)
    bool _handTrackingExt = false;
    bool _localFloorExt = false;
    XrHandTrackerEXT _handTrackers[2] = {XR_NULL_HANDLE, XR_NULL_HANDLE};
    PFN_xrCreateHandTrackerEXT _createHandTracker = nullptr;
    PFN_xrDestroyHandTrackerEXT _destroyHandTracker = nullptr;
    PFN_xrLocateHandJointsEXT _locateHandJoints = nullptr;
#if defined(__ANDROID__)
    // the Quest: Meta's newer controllers' own profiles, the room through the headset's cameras
    // (XR_FB_passthrough: a layer under the pictures, running only while Python's background
    // alpha is under 1)
    bool _touchProExt = false;    // XR_FB_touch_controller_pro (Quest Pro's controllers)
    bool _touchPlusExt = false;   // XR_META_touch_controller_plus (Quest 3 / 3S controllers)
    bool _passthroughExt = false;
    bool _levelsExt = false;      // XR_EXT_performance_settings
    bool _threadsExt = false;     // XR_KHR_android_thread_settings
    XrPerfSettingsLevelEXT _levels[2] = {XR_PERF_SETTINGS_LEVEL_MAX_ENUM_EXT,   // the processor's,
                                         XR_PERF_SETTINGS_LEVEL_MAX_ENUM_EXT};  // the graphics chip's (max: not said)
    std::vector<std::pair<XrAndroidThreadTypeKHR, uint32_t>> _threads;  // what declareThread() was told
    PFN_xrPerfSettingsSetPerformanceLevelEXT _setLevel = nullptr;
    PFN_xrSetAndroidApplicationThreadKHR _setThread = nullptr;
    bool _seeThrough = false;     // the real room can show where the background's alpha is under 1
    XrPassthroughFB _passthrough = XR_NULL_HANDLE;
    XrPassthroughLayerFB _passthroughLayer = XR_NULL_HANDLE;
    bool _passthroughShown = false;
    PFN_xrCreatePassthroughFB _createPassthrough = nullptr;
    PFN_xrDestroyPassthroughFB _destroyPassthrough = nullptr;
    PFN_xrPassthroughStartFB _passthroughStart = nullptr;
    PFN_xrPassthroughPauseFB _passthroughPause = nullptr;
    PFN_xrCreatePassthroughLayerFB _createPassthroughLayer = nullptr;
    PFN_xrDestroyPassthroughLayerFB _destroyPassthroughLayer = nullptr;
    PFN_xrPassthroughLayerResumeFB _passthroughLayerResume = nullptr;
    PFN_xrPassthroughLayerPauseFB _passthroughLayerPause = nullptr;
    // the picture format (xr_format.h): GLES' sRGB encoding switched off at each eye only for
    // GL_SRGB8_ALPHA8 with GL_EXT_sRGB_write_control
    bool _srgbEncodingOff = false;
    const char* _formatName = "none";
#endif

    // the frame between wait() and render()
    bool _frameBegun = false;
    XrFrameState _frameState {XR_TYPE_FRAME_STATE};
    XrView _views[2] = {{XR_TYPE_VIEW}, {XR_TYPE_VIEW}};
    bool _viewsValid = false;
    XrTime _lastDisplayTime = 0;
    long long _framesShown = 0;
    long long _framesLate = 0;

    // what is shown: per eye, SoSeparator { its camera, Python's room }
    GLFunctions _gl;
    SoSeparator* _eyeRoot = nullptr;
    SoFrustumCamera* _camera = nullptr;
    SoNode* _room = nullptr;
    SoGLRenderAction* _render = nullptr;
    unsigned int _cacheContext = 0;

    bool _wantSnapshot = false;
    int _shotW = 0, _shotH = 0;
    std::vector<unsigned char> _shot;
};

bool Session::createInstance(std::string& message)
{
#if defined(__ANDROID__)
    if (!Android::startLoader(message)) {
        return false;
    }
#endif
    uint32_t count = 0;
    XrResult r = xrEnumerateInstanceExtensionProperties(nullptr, 0, &count, nullptr);
    if (XR_FAILED(r)) {
#if defined(__ANDROID__)
        message = noRuntime(r);
#else
        message = "no VR runtime found (" + resultText(XR_NULL_HANDLE, r)
            + "). Start Virtual Desktop's streamer (with VDXR as the OpenXR runtime), SteamVR or Meta's PC app first.";
#endif
        return false;
    }
    std::vector<XrExtensionProperties> extensions(count, {XR_TYPE_EXTENSION_PROPERTIES});
    xrEnumerateInstanceExtensionProperties(nullptr, count, &count, extensions.data());
    bool opengl = false;
#if defined(__ANDROID__)
    bool androidInstance = false;
#endif
    for (const auto& e : extensions) {
#if defined(__ANDROID__)
        auto is = [&](const char* name) { return std::strcmp(e.extensionName, name) == 0; };
        opengl = opengl || is(XR_KHR_OPENGL_ES_ENABLE_EXTENSION_NAME);
        androidInstance = androidInstance || is(XR_KHR_ANDROID_CREATE_INSTANCE_EXTENSION_NAME);
        _passthroughExt = _passthroughExt || is(XR_FB_PASSTHROUGH_EXTENSION_NAME);
        _touchProExt = _touchProExt || is(XR_FB_TOUCH_CONTROLLER_PRO_EXTENSION_NAME);
        _touchPlusExt = _touchPlusExt || is(XR_META_TOUCH_CONTROLLER_PLUS_EXTENSION_NAME);
        _levelsExt = _levelsExt || is(XR_EXT_PERFORMANCE_SETTINGS_EXTENSION_NAME);
        _threadsExt = _threadsExt || is(XR_KHR_ANDROID_THREAD_SETTINGS_EXTENSION_NAME);
#else
        if (std::strcmp(e.extensionName, XR_KHR_OPENGL_ENABLE_EXTENSION_NAME) == 0) {
            opengl = true;
        }
#endif
        if (std::strcmp(e.extensionName, XR_EXT_HAND_TRACKING_EXTENSION_NAME) == 0) {
            _handTrackingExt = true;
        }
        if (std::strcmp(e.extensionName, "XR_EXT_local_floor") == 0) {
            _localFloorExt = true;
        }
    }
#if defined(__ANDROID__)
    if (!opengl) {
        message = "the headset's VR runtime cannot take OpenGL ES pictures (no XR_KHR_opengl_es_enable)";
        return false;
    }
    if (!androidInstance) {
        message = "the headset's VR runtime cannot start an Android app (no XR_KHR_android_create_instance)";
        return false;
    }
    std::vector<const char*> enable = {XR_KHR_OPENGL_ES_ENABLE_EXTENSION_NAME,
                                       XR_KHR_ANDROID_CREATE_INSTANCE_EXTENSION_NAME};
    for (auto [on, name] : {std::pair<bool, const char*> {_passthroughExt, XR_FB_PASSTHROUGH_EXTENSION_NAME},
                            {_touchProExt, XR_FB_TOUCH_CONTROLLER_PRO_EXTENSION_NAME},
                            {_touchPlusExt, XR_META_TOUCH_CONTROLLER_PLUS_EXTENSION_NAME},
                            {_levelsExt, XR_EXT_PERFORMANCE_SETTINGS_EXTENSION_NAME},
                            {_threadsExt, XR_KHR_ANDROID_THREAD_SETTINGS_EXTENSION_NAME}}) {
        if (on) {
            enable.push_back(name);
        }
    }
#else
    if (!opengl) {
        message = "the active VR runtime cannot take OpenGL pictures (no XR_KHR_opengl_enable)";
        return false;
    }
    std::vector<const char*> enable = {XR_KHR_OPENGL_ENABLE_EXTENSION_NAME};
#endif
    if (_handTrackingExt) {
        enable.push_back(XR_EXT_HAND_TRACKING_EXTENSION_NAME);
    }
    if (_localFloorExt) {
        enable.push_back("XR_EXT_local_floor");
    }
    XrInstanceCreateInfo info {XR_TYPE_INSTANCE_CREATE_INFO};
    std::strncpy(info.applicationInfo.applicationName, "Fission 180", XR_MAX_APPLICATION_NAME_SIZE - 1);
    info.applicationInfo.applicationVersion = 1;
    std::strncpy(info.applicationInfo.engineName, "Fission 180 VR view", XR_MAX_ENGINE_NAME_SIZE - 1);
    info.applicationInfo.apiVersion = XR_API_VERSION_1_0;
    info.enabledExtensionCount = uint32_t(enable.size());
    info.enabledExtensionNames = enable.data();
#if defined(__ANDROID__)
    // (the activity Qt runs in: Meta's runtime ties the VR session to it)
    XrInstanceCreateInfoAndroidKHR androidInfo {XR_TYPE_INSTANCE_CREATE_INFO_ANDROID_KHR};
    androidInfo.applicationVM = Android::javaVm();
    androidInfo.applicationActivity = Android::activity();
    info.next = &androidInfo;
#endif
    r = xrCreateInstance(&info, &_instance);
    if (XR_FAILED(r)) {
        _instance = XR_NULL_HANDLE;
        return fail("starting OpenXR (xrCreateInstance)", r, message);
    }
#if defined(__ANDROID__)
    if (_levelsExt) {
        xrGetInstanceProcAddr(_instance, "xrPerfSettingsSetPerformanceLevelEXT",
                              reinterpret_cast<PFN_xrVoidFunction*>(&_setLevel));
    }
    if (_threadsExt) {
        xrGetInstanceProcAddr(_instance, "xrSetAndroidApplicationThreadKHR",
                              reinterpret_cast<PFN_xrVoidFunction*>(&_setThread));
    }
#endif
    XrInstanceProperties props {XR_TYPE_INSTANCE_PROPERTIES};
    if (XR_SUCCEEDED(xrGetInstanceProperties(_instance, &props))) {
        std::ostringstream s;
        s << props.runtimeName << " " << XR_VERSION_MAJOR(props.runtimeVersion) << "."
          << XR_VERSION_MINOR(props.runtimeVersion) << "." << XR_VERSION_PATCH(props.runtimeVersion);
        _runtime = s.str();
    }
    XrSystemGetInfo systemInfo {XR_TYPE_SYSTEM_GET_INFO};
    systemInfo.formFactor = XR_FORM_FACTOR_HEAD_MOUNTED_DISPLAY;
    r = xrGetSystem(_instance, &systemInfo, &_system);
    if (XR_FAILED(r)) {
#if defined(__ANDROID__)
        message = "the headset's VR runtime (" + (_runtime.empty() ? std::string("?") : _runtime)
            + ") offers no headset (" + resultText(_instance, r) + ")";
#else
        message = "no headset connected to " + (_runtime.empty() ? std::string("the VR runtime") : _runtime)
            + " (" + resultText(_instance, r) + "). Put the headset on and connect it (Virtual Desktop: connect from the headset) first.";
#endif
        return false;
    }
    if (_handTrackingExt) {
        XrSystemHandTrackingPropertiesEXT hand {XR_TYPE_SYSTEM_HAND_TRACKING_PROPERTIES_EXT};
        XrSystemProperties sys {XR_TYPE_SYSTEM_PROPERTIES};
        sys.next = &hand;
        if (XR_FAILED(xrGetSystemProperties(_instance, _system, &sys)) || !hand.supportsHandTracking) {
            _handTrackingExt = false;
        }
    }
    return true;
}

bool Session::createSession(std::string& message)
{
#if defined(__ANDROID__)
    PFN_xrGetOpenGLESGraphicsRequirementsKHR getRequirements = nullptr;
    XrResult r = xrGetInstanceProcAddr(_instance, "xrGetOpenGLESGraphicsRequirementsKHR",
                                       reinterpret_cast<PFN_xrVoidFunction*>(&getRequirements));
    if (XR_FAILED(r) || getRequirements == nullptr) {
        return fail("xrGetOpenGLESGraphicsRequirementsKHR", r, message);
    }
    XrGraphicsRequirementsOpenGLESKHR requirements {XR_TYPE_GRAPHICS_REQUIREMENTS_OPENGL_ES_KHR};
    r = getRequirements(_instance, _system, &requirements);  // (the spec wants it asked before the session)
    if (XR_FAILED(r)) {
        return fail("reading the runtime's OpenGL ES needs", r, message);
    }
    // VR's own OpenGL ES 3 context (xr_android.h: made once, current now).
    XrGraphicsBindingOpenGLESAndroidKHR binding {XR_TYPE_GRAPHICS_BINDING_OPENGL_ES_ANDROID_KHR};
    binding.display = Android::display();
    binding.config = Android::config();
    binding.context = Android::context();
    if (binding.context == EGL_NO_CONTEXT || eglGetCurrentContext() != binding.context) {
        message = "VR's OpenGL ES context is not current";
        return false;
    }
#else
    PFN_xrGetOpenGLGraphicsRequirementsKHR getRequirements = nullptr;
    XrResult r = xrGetInstanceProcAddr(_instance, "xrGetOpenGLGraphicsRequirementsKHR",
                                       reinterpret_cast<PFN_xrVoidFunction*>(&getRequirements));
    if (XR_FAILED(r) || getRequirements == nullptr) {
        return fail("xrGetOpenGLGraphicsRequirementsKHR", r, message);
    }
    XrGraphicsRequirementsOpenGLKHR requirements {XR_TYPE_GRAPHICS_REQUIREMENTS_OPENGL_KHR};
    r = getRequirements(_instance, _system, &requirements);
    if (XR_FAILED(r)) {
        return fail("reading the runtime's OpenGL needs", r, message);
    }

#if defined(_WIN32)
    XrGraphicsBindingOpenGLWin32KHR binding {XR_TYPE_GRAPHICS_BINDING_OPENGL_WIN32_KHR};
    binding.hDC = wglGetCurrentDC();
    binding.hGLRC = wglGetCurrentContext();
    if (binding.hDC == nullptr || binding.hGLRC == nullptr) {
        message = "the 3D view's OpenGL context is not current (no WGL context)";
        return false;
    }
#else
    XrGraphicsBindingOpenGLXlibKHR binding {XR_TYPE_GRAPHICS_BINDING_OPENGL_XLIB_KHR};
    binding.xDisplay = glXGetCurrentDisplay();
    binding.glxContext = glXGetCurrentContext();
    binding.glxDrawable = glXGetCurrentDrawable();
    if (binding.xDisplay == nullptr || binding.glxContext == nullptr) {
        message = "the 3D view's OpenGL context is not a current GLX context (Qt may be using EGL or Wayland: "
                  "VR on Linux needs QT_XCB_GL_INTEGRATION=xcb_glx)";
        return false;
    }
    int configId = 0, screen = 0;
    glXQueryContext(binding.xDisplay, binding.glxContext, GLX_FBCONFIG_ID, &configId);
    glXQueryContext(binding.xDisplay, binding.glxContext, GLX_SCREEN, &screen);
    int attributes[] = {GLX_FBCONFIG_ID, configId, None};
    int found = 0;
    GLXFBConfig* configs = glXChooseFBConfig(binding.xDisplay, screen, attributes, &found);
    if (configs != nullptr && found > 0) {
        binding.glxFBConfig = configs[0];
        XVisualInfo* visual = glXGetVisualFromFBConfig(binding.xDisplay, configs[0]);
        if (visual != nullptr) {
            binding.visualid = uint32_t(visual->visualid);
            XFree(visual);
        }
    }
    if (configs != nullptr) {
        XFree(configs);
    }
#endif
#endif  // __ANDROID__
    XrSessionCreateInfo info {XR_TYPE_SESSION_CREATE_INFO};
    info.next = &binding;
    info.systemId = _system;
    r = xrCreateSession(_instance, &info, &_session);
    if (XR_FAILED(r)) {
        _session = XR_NULL_HANDLE;
        return fail("starting the VR session (xrCreateSession)", r, message);
    }

    // See-through (passthrough) when the runtime offers it to PC apps; else an opaque room.
    uint32_t count = 0;
    xrEnumerateEnvironmentBlendModes(_instance, _system, XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO, 0, &count, nullptr);
    std::vector<XrEnvironmentBlendMode> modes(count);
    xrEnumerateEnvironmentBlendModes(_instance, _system, XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO, count, &count, modes.data());
    _blend = modes.empty() ? XR_ENVIRONMENT_BLEND_MODE_OPAQUE : modes[0];
    for (auto mode : modes) {
        if (mode == XR_ENVIRONMENT_BLEND_MODE_ALPHA_BLEND) {
            _blend = mode;
        }
    }
    _runtimeBlend = _blend;  // (what stays if the Quest's passthrough layer is refused or lost)
    return true;
}

bool Session::createSpaces(std::string& message)
{
    uint32_t count = 0;
    xrEnumerateReferenceSpaces(_session, 0, &count, nullptr);
    std::vector<XrReferenceSpaceType> types(count);
    xrEnumerateReferenceSpaces(_session, count, &count, types.data());
    auto has = [&](XrReferenceSpaceType t) {
        for (auto x : types) {
            if (x == t) {
                return true;
            }
        }
        return false;
    };
    // The floor matters (the grid on it is the size reference): LOCAL_FLOOR, else STAGE, else
    // LOCAL (then Python guesses the floor under the head: info()["floor"] is "guess").
    const XrReferenceSpaceType localFloor = static_cast<XrReferenceSpaceType>(1000426000);  // XR_REFERENCE_SPACE_TYPE_LOCAL_FLOOR_EXT
    if (_localFloorExt && has(localFloor)) {
        _worldType = localFloor;
    }
    else if (has(XR_REFERENCE_SPACE_TYPE_STAGE)) {
        _worldType = XR_REFERENCE_SPACE_TYPE_STAGE;
    }
    else {
        _worldType = XR_REFERENCE_SPACE_TYPE_LOCAL;
    }
    XrReferenceSpaceCreateInfo info {XR_TYPE_REFERENCE_SPACE_CREATE_INFO};
    info.poseInReferenceSpace.orientation.w = 1.0f;
    info.referenceSpaceType = _worldType;
    XrResult r = xrCreateReferenceSpace(_session, &info, &_world);
    if (XR_FAILED(r)) {
        return fail("creating the room's space", r, message);
    }
    info.referenceSpaceType = XR_REFERENCE_SPACE_TYPE_VIEW;
    r = xrCreateReferenceSpace(_session, &info, &_head);
    if (XR_FAILED(r)) {
        return fail("creating the head's space", r, message);
    }
    return true;
}

bool Session::createSwapchains(double resolutionScale, std::string& message)
{
    uint32_t count = 0;
    xrEnumerateViewConfigurationViews(_instance, _system, XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO, 0, &count, nullptr);
    if (count != 2) {
        message = "the headset does not offer two eyes (stereo) views";
        return false;
    }
    _configViews.assign(count, {XR_TYPE_VIEW_CONFIGURATION_VIEW});
    xrEnumerateViewConfigurationViews(_instance, _system, XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO, count, &count, _configViews.data());

    uint32_t formatCount = 0;
    xrEnumerateSwapchainFormats(_session, 0, &formatCount, nullptr);
    std::vector<int64_t> formats(formatCount);
    xrEnumerateSwapchainFormats(_session, formatCount, &formatCount, formats.data());
    if (formats.empty()) {
        message = "the VR runtime offers no picture formats";
        return false;
    }
    // sRGB: Coin writes the same values it writes to the screen, and the screen is sRGB.
    _format = formats[0];
#if defined(__ANDROID__)
    {
        // (OpenGL ES always encodes into an sRGB picture: chosen deliberately, xr_format.h says how;
        //  never the runtime's first format by default, which can be sRGB with no way to switch
        //  the encoding off, or a depth format)
        const GlesFormatChoice choice = chooseGlesFormat(formats, Android::srgbWriteControl());
        std::string offered;
        for (int64_t f : formats) {
            char hex[24];
            std::snprintf(hex, sizeof(hex), "%s0x%llx", offered.empty() ? "" : " ", static_cast<long long>(f));
            offered += hex;
        }
        Android::log("eye picture format: %s (0x%llx); the runtime offers %s; GL_EXT_sRGB_write_control %s",
                     choice.name, static_cast<long long>(choice.format), offered.c_str(),
                     Android::srgbWriteControl() ? "yes" : "no");
        if (choice.format == 0) {
            message = "the VR runtime offers no picture format Fission can draw into (offered: " + offered + ")";
            return false;
        }
        _format = choice.format;
        _srgbEncodingOff = choice.srgbEncodingOff;
        _formatName = choice.name;
    }
#else
    for (int64_t preferred : {int64_t(GL_SRGB8_ALPHA8), int64_t(GL_RGBA8)}) {
        bool found = false;
        for (int64_t f : formats) {
            if (f == preferred) {
                found = true;
            }
        }
        if (found) {
            _format = preferred;
            break;
        }
    }
#endif
    // Smaller eye pictures draw faster (a slow PC): 0.5 .. 1.0 of the size the runtime
    // recommends; anything else (or not a number) is brought back into that range.
    double scale = std::isnan(resolutionScale) ? 1.0 : std::min(1.0, std::max(0.5, resolutionScale));
    for (int eye = 0; eye < 2; ++eye) {
        EyeTarget& t = _eyes[eye];
        t.width = std::max(1, int(double(_configViews[eye].recommendedImageRectWidth) * scale + 0.5));
        t.height = std::max(1, int(double(_configViews[eye].recommendedImageRectHeight) * scale + 0.5));
        XrSwapchainCreateInfo info {XR_TYPE_SWAPCHAIN_CREATE_INFO};
        info.usageFlags = XR_SWAPCHAIN_USAGE_COLOR_ATTACHMENT_BIT | XR_SWAPCHAIN_USAGE_SAMPLED_BIT;
        info.format = _format;
        info.sampleCount = 1;
        info.width = uint32_t(t.width);
        info.height = uint32_t(t.height);
        info.faceCount = 1;
        info.arraySize = 1;
        info.mipCount = 1;
        XrResult r = xrCreateSwapchain(_session, &info, &t.swapchain);
        if (XR_FAILED(r)) {
            t.swapchain = XR_NULL_HANDLE;
            return fail("creating the eye pictures (xrCreateSwapchain)", r, message);
        }
        uint32_t images = 0;
        xrEnumerateSwapchainImages(t.swapchain, 0, &images, nullptr);
#if defined(__ANDROID__)
        t.images.assign(images, {XR_TYPE_SWAPCHAIN_IMAGE_OPENGL_ES_KHR});
#else
        t.images.assign(images, {XR_TYPE_SWAPCHAIN_IMAGE_OPENGL_KHR});
#endif
        xrEnumerateSwapchainImages(t.swapchain, images, &images,
                                   reinterpret_cast<XrSwapchainImageBaseHeader*>(t.images.data()));
        _gl.genFramebuffers(1, &t.framebuffer);
        _gl.genRenderbuffers(1, &t.depth);
        _gl.bindRenderbuffer(GL_RENDERBUFFER, t.depth);
        _gl.renderbufferStorage(GL_RENDERBUFFER, GL_DEPTH24_STENCIL8, t.width, t.height);
        _gl.bindRenderbuffer(GL_RENDERBUFFER, 0);
#if defined(__ANDROID__)
        // (the depth / stencil buffer attached once, through gl4es, which tracks this framebuffer
        //  (gl4es attaches it as depth and as stencil: OpenGL ES 2 has no combined attachment);
        //  OpenXR's colour picture is attached at every frame with the real call: renderEye)
        GLint previous = 0;
        glGetIntegerv(GL_FRAMEBUFFER_BINDING, &previous);
        _gl.bindFramebuffer(GL_FRAMEBUFFER, t.framebuffer);
        _gl.framebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_STENCIL_ATTACHMENT, GL_RENDERBUFFER, t.depth);
        _gl.bindFramebuffer(GL_FRAMEBUFFER, GLuint(previous));
#endif
    }
    return true;
}

// Every control of both hands, as Python's frame dict reports it. The runtime maps them to
// the controllers it has: Quest's touch controllers, or any controller through Khronos'
// simple profile (its select button is the trigger).
bool Session::createActions(std::string& message)
{
    XrActionSetCreateInfo setInfo {XR_TYPE_ACTION_SET_CREATE_INFO};
    std::strcpy(setInfo.actionSetName, "fission180");
    std::strcpy(setInfo.localizedActionSetName, "Fission 180");
    XrResult r = xrCreateActionSet(_instance, &setInfo, &_actionSet);
    if (XR_FAILED(r)) {
        return fail("xrCreateActionSet", r, message);
    }
    xrStringToPath(_instance, "/user/hand/left", &_handPaths[0]);
    xrStringToPath(_instance, "/user/hand/right", &_handPaths[1]);

    struct ActionInfo
    {
        const char* name;   // OpenXR's name: lower case, no spaces
        const char* label;  // what the runtime shows (each label once)
        XrActionType type;
        XrAction* out;
    };
    const ActionInfo actions[] = {
        {"trigger", "Trigger", XR_ACTION_TYPE_FLOAT_INPUT, &_trigger},
        {"squeeze", "Grip button", XR_ACTION_TYPE_FLOAT_INPUT, &_squeeze},
        {"stick", "Thumbstick", XR_ACTION_TYPE_VECTOR2F_INPUT, &_stick},
        {"stick_click", "Thumbstick press", XR_ACTION_TYPE_BOOLEAN_INPUT, &_stickClick},
        {"primary", "A or X", XR_ACTION_TYPE_BOOLEAN_INPUT, &_primary},
        {"secondary", "B or Y", XR_ACTION_TYPE_BOOLEAN_INPUT, &_secondary},
        {"menu", "Menu button", XR_ACTION_TYPE_BOOLEAN_INPUT, &_menu},
        {"touch_trigger", "Finger on the trigger", XR_ACTION_TYPE_BOOLEAN_INPUT, &_touchTrigger},
        {"touch_stick", "Thumb on the thumbstick", XR_ACTION_TYPE_BOOLEAN_INPUT, &_touchStick},
        {"touch_primary", "Thumb on A or X", XR_ACTION_TYPE_BOOLEAN_INPUT, &_touchPrimary},
        {"touch_secondary", "Thumb on B or Y", XR_ACTION_TYPE_BOOLEAN_INPUT, &_touchSecondary},
        {"touch_thumbrest", "Thumb on the thumb rest", XR_ACTION_TYPE_BOOLEAN_INPUT, &_touchThumbrest},
        {"grip_pose", "Controller position", XR_ACTION_TYPE_POSE_INPUT, &_gripPose},
        {"aim_pose", "Pointer direction", XR_ACTION_TYPE_POSE_INPUT, &_aimPose},
        {"buzz", "Buzz", XR_ACTION_TYPE_VIBRATION_OUTPUT, &_buzz},
    };
    for (const ActionInfo& a : actions) {
        XrActionCreateInfo info {XR_TYPE_ACTION_CREATE_INFO};
        std::strcpy(info.actionName, a.name);
        std::strcpy(info.localizedActionName, a.label);
        info.actionType = a.type;
        info.countSubactionPaths = 2;
        info.subactionPaths = _handPaths;
        r = xrCreateAction(_actionSet, &info, a.out);
        if (XR_FAILED(r)) {
            return fail((std::string("xrCreateAction (") + a.name + ")").c_str(), r, message);
        }
    }
    auto path = [&](const char* text) {
        XrPath p = XR_NULL_PATH;
        xrStringToPath(_instance, text, &p);
        return p;
    };
#if defined(__ANDROID__)
    auto suggestOne = [&](const char* profile, const std::vector<XrActionSuggestedBinding>& bindings) {
        XrInteractionProfileSuggestedBinding info {XR_TYPE_INTERACTION_PROFILE_SUGGESTED_BINDING};
        info.interactionProfile = path(profile);
        info.countSuggestedBindings = uint32_t(bindings.size());
        info.suggestedBindings = bindings.data();
        XrResult result = xrSuggestInteractionProfileBindings(_instance, &info);
        if (XR_FAILED(result)) {  // (said in the start message; the other profile may still work)
            _bindingProblems += std::string(_bindingProblems.empty() ? "" : ", ") + profile + " ("
                + resultText(_instance, result) + ")";
        }
    };
    // The Quest: Meta's newer controllers also get the Touch bindings under their own profiles
    // (each profile's paths are a superset of the Touch profile's, OpenXR spec: XR_FB_touch_controller_pro,
    // XR_META_touch_controller_plus), so the runtime reports them as what they are. Without
    // these, Meta's runtime maps them onto the Touch profile, which also works.
    auto suggest = [&](const char* profile, const std::vector<XrActionSuggestedBinding>& bindings) {
        suggestOne(profile, bindings);
        if (std::strcmp(profile, "/interaction_profiles/oculus/touch_controller") == 0) {
            if (_touchProExt) {
                suggestOne("/interaction_profiles/facebook/touch_controller_pro", bindings);
            }
            if (_touchPlusExt) {
                suggestOne("/interaction_profiles/meta/touch_controller_plus", bindings);
            }
        }
    };
#else
    auto suggest = [&](const char* profile, const std::vector<XrActionSuggestedBinding>& bindings) {
        XrInteractionProfileSuggestedBinding info {XR_TYPE_INTERACTION_PROFILE_SUGGESTED_BINDING};
        info.interactionProfile = path(profile);
        info.countSuggestedBindings = uint32_t(bindings.size());
        info.suggestedBindings = bindings.data();
        XrResult result = xrSuggestInteractionProfileBindings(_instance, &info);
        if (XR_FAILED(result)) {  // (said in the start message; the other profile may still work)
            _bindingProblems += std::string(_bindingProblems.empty() ? "" : ", ") + profile + " ("
                + resultText(_instance, result) + ")";
        }
    };
#endif
    // Quest's touch controllers: everything. The menu button (three lines) is on the left controller only
    // (the right one's is the system's).
    suggest("/interaction_profiles/oculus/touch_controller",
            {{_trigger, path("/user/hand/left/input/trigger/value")},
             {_trigger, path("/user/hand/right/input/trigger/value")},
             {_squeeze, path("/user/hand/left/input/squeeze/value")},
             {_squeeze, path("/user/hand/right/input/squeeze/value")},
             {_stick, path("/user/hand/left/input/thumbstick")},
             {_stick, path("/user/hand/right/input/thumbstick")},
             {_stickClick, path("/user/hand/left/input/thumbstick/click")},
             {_stickClick, path("/user/hand/right/input/thumbstick/click")},
             {_primary, path("/user/hand/left/input/x/click")},
             {_primary, path("/user/hand/right/input/a/click")},
             {_secondary, path("/user/hand/left/input/y/click")},
             {_secondary, path("/user/hand/right/input/b/click")},
             {_menu, path("/user/hand/left/input/menu/click")},
             {_touchTrigger, path("/user/hand/left/input/trigger/touch")},
             {_touchTrigger, path("/user/hand/right/input/trigger/touch")},
             {_touchStick, path("/user/hand/left/input/thumbstick/touch")},
             {_touchStick, path("/user/hand/right/input/thumbstick/touch")},
             {_touchPrimary, path("/user/hand/left/input/x/touch")},
             {_touchPrimary, path("/user/hand/right/input/a/touch")},
             {_touchSecondary, path("/user/hand/left/input/y/touch")},
             {_touchSecondary, path("/user/hand/right/input/b/touch")},
             {_touchThumbrest, path("/user/hand/left/input/thumbrest/touch")},
             {_touchThumbrest, path("/user/hand/right/input/thumbrest/touch")},
             {_gripPose, path("/user/hand/left/input/grip/pose")},
             {_gripPose, path("/user/hand/right/input/grip/pose")},
             {_aimPose, path("/user/hand/left/input/aim/pose")},
             {_aimPose, path("/user/hand/right/input/aim/pose")},
             {_buzz, path("/user/hand/left/output/haptic")},
             {_buzz, path("/user/hand/right/output/haptic")}});
    // Any other controller: its select button is the trigger; the menu button counts on the
    // left only, as on Quest's controllers (Python's frame: the right hand's menu is always off).
    suggest("/interaction_profiles/khr/simple_controller",
            {{_trigger, path("/user/hand/left/input/select/click")},
             {_trigger, path("/user/hand/right/input/select/click")},
             {_menu, path("/user/hand/left/input/menu/click")},
             {_gripPose, path("/user/hand/left/input/grip/pose")},
             {_gripPose, path("/user/hand/right/input/grip/pose")},
             {_aimPose, path("/user/hand/left/input/aim/pose")},
             {_aimPose, path("/user/hand/right/input/aim/pose")},
             {_buzz, path("/user/hand/left/output/haptic")},
             {_buzz, path("/user/hand/right/output/haptic")}});

    for (int hand = 0; hand < 2; ++hand) {
        XrActionSpaceCreateInfo info {XR_TYPE_ACTION_SPACE_CREATE_INFO};
        info.subactionPath = _handPaths[hand];
        info.poseInActionSpace.orientation.w = 1.0f;
        info.action = _gripPose;
        xrCreateActionSpace(_session, &info, &_gripSpaces[hand]);
        info.action = _aimPose;
        xrCreateActionSpace(_session, &info, &_aimSpaces[hand]);
    }
    XrSessionActionSetsAttachInfo attach {XR_TYPE_SESSION_ACTION_SETS_ATTACH_INFO};
    attach.countActionSets = 1;
    attach.actionSets = &_actionSet;
    r = xrAttachSessionActionSets(_session, &attach);
    if (XR_FAILED(r)) {
        return fail("xrAttachSessionActionSets", r, message);
    }
    return true;
}

void Session::createHandTrackers()
{
    if (!_handTrackingExt) {
        return;
    }
    xrGetInstanceProcAddr(_instance, "xrCreateHandTrackerEXT", reinterpret_cast<PFN_xrVoidFunction*>(&_createHandTracker));
    xrGetInstanceProcAddr(_instance, "xrDestroyHandTrackerEXT", reinterpret_cast<PFN_xrVoidFunction*>(&_destroyHandTracker));
    xrGetInstanceProcAddr(_instance, "xrLocateHandJointsEXT", reinterpret_cast<PFN_xrVoidFunction*>(&_locateHandJoints));
    if (!_createHandTracker || !_destroyHandTracker || !_locateHandJoints) {
        _handTrackingExt = false;
        return;
    }
    for (int hand = 0; hand < 2; ++hand) {
        XrHandTrackerCreateInfoEXT info {XR_TYPE_HAND_TRACKER_CREATE_INFO_EXT};
        info.hand = hand == 0 ? XR_HAND_LEFT_EXT : XR_HAND_RIGHT_EXT;
        info.handJointSet = XR_HAND_JOINT_SET_DEFAULT_EXT;
        if (XR_FAILED(_createHandTracker(_session, &info, &_handTrackers[hand]))) {
            _handTrackers[hand] = XR_NULL_HANDLE;
        }
    }
    if (_handTrackers[0] == XR_NULL_HANDLE && _handTrackers[1] == XR_NULL_HANDLE) {
        _handTrackingExt = false;
    }
}

#if defined(__ANDROID__)
// The Quest: the real room through the headset's cameras (XR_FB_passthrough), a layer under the
// pictures. Meta's runtime offers only an opaque blend for its own apps: see-through is this
// layer. Made paused: the cameras run (power, GPU time) only while Python's background alpha is
// under 1 (showRoom, at the end of each frame). Without it (no extension, refused, or no opaque
// blend to put it under), the PC way stays: the runtime's own alpha blend when it offers one.
void Session::createPassthrough()
{
    if (!_passthroughExt) {
        return;
    }
    uint32_t count = 0;
    xrEnumerateEnvironmentBlendModes(_instance, _system, XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO, 0, &count, nullptr);
    std::vector<XrEnvironmentBlendMode> modes(count);
    xrEnumerateEnvironmentBlendModes(_instance, _system, XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO, count, &count, modes.data());
    if (std::find(modes.begin(), modes.end(), XR_ENVIRONMENT_BLEND_MODE_OPAQUE) == modes.end()) {
        return;
    }
    auto find = [&](const char* name, auto& fn) {
        fn = nullptr;
        xrGetInstanceProcAddr(_instance, name, reinterpret_cast<PFN_xrVoidFunction*>(&fn));
        return fn != nullptr;
    };
    bool found = find("xrCreatePassthroughFB", _createPassthrough) && find("xrDestroyPassthroughFB", _destroyPassthrough)
        && find("xrPassthroughStartFB", _passthroughStart) && find("xrPassthroughPauseFB", _passthroughPause)
        && find("xrCreatePassthroughLayerFB", _createPassthroughLayer)
        && find("xrDestroyPassthroughLayerFB", _destroyPassthroughLayer)
        && find("xrPassthroughLayerResumeFB", _passthroughLayerResume)
        && find("xrPassthroughLayerPauseFB", _passthroughLayerPause);
    if (!found) {
        return;
    }
    XrPassthroughCreateInfoFB info {XR_TYPE_PASSTHROUGH_CREATE_INFO_FB};  // (flags 0: made paused)
    XrResult r = _createPassthrough(_session, &info, &_passthrough);
    if (XR_FAILED(r)) {
        _passthrough = XR_NULL_HANDLE;
        Android::log("passthrough refused: %s (is com.oculus.feature.PASSTHROUGH in the manifest?)",
                     resultText(_instance, r).c_str());
        return;
    }
    XrPassthroughLayerCreateInfoFB layer {XR_TYPE_PASSTHROUGH_LAYER_CREATE_INFO_FB};  // (flags 0: paused)
    layer.passthrough = _passthrough;
    layer.purpose = XR_PASSTHROUGH_LAYER_PURPOSE_RECONSTRUCTION_FB;
    r = _createPassthroughLayer(_session, &layer, &_passthroughLayer);
    if (XR_FAILED(r)) {
        Android::log("passthrough layer refused: %s", resultText(_instance, r).c_str());
        _destroyPassthrough(_passthrough);
        _passthrough = XR_NULL_HANDLE;
        _passthroughLayer = XR_NULL_HANDLE;
        return;
    }
    _blend = XR_ENVIRONMENT_BLEND_MODE_OPAQUE;  // (the layer shows the room; the runtime blends nothing itself)
    _seeThrough = true;
}

// The passthrough layer running (show) or paused. True when it runs now. A start the runtime
// refuses drops passthrough for the rest of this session (dropPassthrough: said once in the log;
// info().passthrough then says false and Python stops offering it).
bool Session::showRoom(bool show)
{
    if (_passthrough == XR_NULL_HANDLE || _passthroughLayer == XR_NULL_HANDLE) {
        return false;
    }
    if (show && !_passthroughShown) {
        XrResult r = _passthroughStart(_passthrough);
        if (XR_SUCCEEDED(r)) {
            r = _passthroughLayerResume(_passthroughLayer);
            if (XR_FAILED(r)) {
                _passthroughPause(_passthrough);
            }
        }
        if (XR_FAILED(r)) {
            dropPassthrough(("it would not start: " + resultText(_instance, r)).c_str());
            return false;
        }
        _passthroughShown = true;
        Android::log("passthrough on: the headset's cameras show the room behind the design");
    }
    else if (!show && _passthroughShown) {
        _passthroughLayerPause(_passthroughLayer);
        _passthroughPause(_passthrough);
        _passthroughShown = false;
        Android::log("passthrough paused (the cameras are off)");
    }
    return _passthroughShown;
}

// The passthrough layer and feature freed (nothing else changes).
void Session::destroyPassthrough()
{
    if (_passthroughLayer != XR_NULL_HANDLE && _destroyPassthroughLayer != nullptr) {
        _destroyPassthroughLayer(_passthroughLayer);
    }
    _passthroughLayer = XR_NULL_HANDLE;
    if (_passthrough != XR_NULL_HANDLE && _destroyPassthrough != nullptr) {
        _destroyPassthrough(_passthrough);
    }
    _passthrough = XR_NULL_HANDLE;
    _passthroughShown = false;
}

// Passthrough given up for the rest of this session (why: one log line): the layer freed, the
// pictures opaque again, or the runtime's own alpha blend when it offers one (createSession's
// choice). info().passthrough then says whether the room can still show.
void Session::dropPassthrough(const char* why)
{
    destroyPassthrough();
    _blend = _runtimeBlend;
    _seeThrough = _blend == XR_ENVIRONMENT_BLEND_MODE_ALPHA_BLEND;
    Android::log("passthrough off for this VR session: %s%s", why,
                 _seeThrough ? " (the runtime's own alpha blend stays)" : "");
}

// XR_FB_passthrough's state events (the headset's own passthrough service): an error it cannot
// recover from drops passthrough for the session; "reinit required" makes it again (paused: the
// next frame that wants the room starts it); a passing error and its end are only logged (the
// runtime shows no room meanwhile, then the room again by itself).
void Session::passthroughChanged(XrPassthroughStateChangedFlagsFB flags)
{
    if ((flags & XR_PASSTHROUGH_STATE_CHANGED_NON_RECOVERABLE_ERROR_BIT_FB) != 0) {
        dropPassthrough("the headset reported a passthrough error it cannot recover from");
        return;
    }
    if ((flags & XR_PASSTHROUGH_STATE_CHANGED_REINIT_REQUIRED_BIT_FB) != 0) {
        Android::log("passthrough: the headset asked for it to be made again");
        destroyPassthrough();
        createPassthrough();
        if (_passthrough == XR_NULL_HANDLE) {
            dropPassthrough("it could not be made again");
        }
        return;
    }
    if ((flags & XR_PASSTHROUGH_STATE_CHANGED_RECOVERABLE_ERROR_BIT_FB) != 0) {
        Android::log("passthrough: a passing error of the headset (no room shown until it recovers)");
    }
    if ((flags & XR_PASSTHROUGH_STATE_CHANGED_RESTORED_ERROR_BIT_FB) != 0) {
        Android::log("passthrough: the headset recovered (the room shows again)");
    }
}
#endif

// What each eye draws: its own camera (moved to the eye before each picture), then Python's
// room (everything else: lights, floor, the design, menus, in room metres).
void Session::buildEyeRoot(SoNode* room)
{
    _room = room;
    _room->ref();
    _eyeRoot = new SoSeparator;
    _eyeRoot->ref();
    _camera = new SoFrustumCamera;
    _camera->viewportMapping = SoCamera::LEAVE_ALONE;
    _camera->nearDistance = 0.02f;
    _camera->farDistance = 1000.0f;  // (a 2 m design zoomed 50 times reaches 100 m; depth precision is set by near)
    _eyeRoot->addChild(_camera);
    _eyeRoot->addChild(_room);

    _render = new SoGLRenderAction(SbViewportRegion(_eyes[0].width, _eyes[0].height));
    _render->setCacheContext(_cacheContext);
    _render->setTransparencyType(SoGLRenderAction::SORTED_OBJECT_BLEND);
}

bool Session::create(SoNode* room, unsigned int cacheContext, double resolutionScale, std::string& message)
{
    _cacheContext = cacheContext;
    if (!_gl.load()) {
        message = "the 3D view's OpenGL has no framebuffer objects (OpenGL 3.0 needed)";
        return false;
    }
    if (!createInstance(message) || !createSession(message) || !createSpaces(message)
        || !createSwapchains(resolutionScale, message) || !createActions(message)) {
        return false;
    }
    createHandTrackers();
#if defined(__ANDROID__)
    createPassthrough();
    _seeThrough = _seeThrough || _blend == XR_ENVIRONMENT_BLEND_MODE_ALPHA_BLEND;
#endif
    buildEyeRoot(room);
    std::ostringstream s;
#if defined(__ANDROID__)
    s << "VR session started on " << (_runtime.empty() ? std::string("the VR runtime") : _runtime) << ": "
      << _eyes[0].width << "x" << _eyes[0].height << " per eye, "
      << (_passthrough != XR_NULL_HANDLE ? "see-through (passthrough) possible"
              : _seeThrough               ? "see-through (the runtime's alpha blend) possible"
                                          : "no see-through")
      << ", hand tracking " << (_handTrackingExt ? "available" : "not offered (controllers only)")
      << ", floor from " << (_worldType == XR_REFERENCE_SPACE_TYPE_LOCAL ? "a guess (the headset gives none)" : "the headset")
      << ", picture format " << _formatName
      << ", speed levels " << (_setLevel ? "yes" : "no") << ", thread kinds " << (_setThread ? "yes" : "no") << "; "
      << Android::glInfo();
#else
    s << "VR session started on " << (_runtime.empty() ? std::string("the VR runtime") : _runtime) << ": "
      << _eyes[0].width << "x" << _eyes[0].height << " per eye, "
      << (_blend == XR_ENVIRONMENT_BLEND_MODE_ALPHA_BLEND ? "see-through (passthrough) possible" : "no see-through")
      << ", hand tracking " << (_handTrackingExt ? "available" : "not offered (controllers only)")
      << ", floor from " << (_worldType == XR_REFERENCE_SPACE_TYPE_LOCAL ? "a guess (the headset gives none)" : "the headset");
#endif
    if (!_bindingProblems.empty()) {
        s << "; controller bindings refused: " << _bindingProblems;
    }
    message = s.str();
#if defined(__ANDROID__)
    Android::log("%s", message.c_str());
#endif
    return true;
}

#if defined(__ANDROID__)
// The session state's name, for Android's log (first-run diagnosis: how Horizon OS drives Fission
// when the headset comes off, Meta's menu opens, Quit is chosen).
static const char* stateName(XrSessionState state)
{
    switch (state) {
        case XR_SESSION_STATE_IDLE: return "IDLE";
        case XR_SESSION_STATE_READY: return "READY";
        case XR_SESSION_STATE_SYNCHRONIZED: return "SYNCHRONIZED";
        case XR_SESSION_STATE_VISIBLE: return "VISIBLE";
        case XR_SESSION_STATE_FOCUSED: return "FOCUSED";
        case XR_SESSION_STATE_STOPPING: return "STOPPING";
        case XR_SESSION_STATE_LOSS_PENDING: return "LOSS_PENDING";
        case XR_SESSION_STATE_EXITING: return "EXITING";
        default: return "UNKNOWN";
    }
}

// The controllers' profile in use for each hand (after the runtime says it changed), for the log.
void Session::logInteractionProfiles()
{
    std::string hands[2];
    for (int hand = 0; hand < 2; ++hand) {
        XrInteractionProfileState state {XR_TYPE_INTERACTION_PROFILE_STATE};
        if (XR_FAILED(xrGetCurrentInteractionProfile(_session, _handPaths[hand], &state))) {
            hands[hand] = "(not read)";
            continue;
        }
        if (state.interactionProfile == XR_NULL_PATH) {
            hands[hand] = "none";
            continue;
        }
        char text[XR_MAX_PATH_LENGTH] = {0};
        uint32_t length = 0;
        if (XR_SUCCEEDED(xrPathToString(_instance, state.interactionProfile, XR_MAX_PATH_LENGTH, &length, text))) {
            hands[hand] = text;
        }
        else {
            hands[hand] = "(no name)";
        }
    }
    Android::log("VR controllers in use: left %s, right %s", hands[0].c_str(), hands[1].c_str());
}
#endif

void Session::handleEvents(std::string& message)
{
    XrEventDataBuffer event {XR_TYPE_EVENT_DATA_BUFFER};
    while (xrPollEvent(_instance, &event) == XR_SUCCESS) {
        if (event.type == XR_TYPE_EVENT_DATA_SESSION_STATE_CHANGED) {
            auto* changed = reinterpret_cast<XrEventDataSessionStateChanged*>(&event);
            _state = changed->state;
#if defined(__ANDROID__)
            Android::log("VR session state: %s", stateName(_state));
#endif
            if (_state == XR_SESSION_STATE_READY) {
                XrSessionBeginInfo begin {XR_TYPE_SESSION_BEGIN_INFO};
                begin.primaryViewConfigurationType = XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO;
                XrResult r = xrBeginSession(_session, &begin);
                if (XR_FAILED(r)) {
                    message = "xrBeginSession failed: " + resultText(_instance, r);
                    over = true;
                }
                else {
                    _sessionRunning = true;
#if defined(__ANDROID__)
                    tellAll();
#endif
                }
            }
            else if (_state == XR_SESSION_STATE_STOPPING) {
                xrEndSession(_session);
                _sessionRunning = false;
#if defined(__ANDROID__)
                // (the Quest: Fission was paused (the headset taken off, Meta's menu). The session
                //  goes on: READY begins it again, and wait() gives no frames meanwhile. Only
                //  EXITING and LOSS_PENDING end VR.)
                showRoom(false);
                Android::log("VR paused by the headset");
#else
                over = true;
                message = "the headset ended the VR view";
#endif
            }
            else if (_state == XR_SESSION_STATE_EXITING) {
                // The runtime asks the app to quit (the Quest: Quit from Meta's menu). Its own flag
                // (exitAsked): Python's Quest mode keeps the work and ends Fission, never starts VR
                // again. (The PC: the same words as before; nothing there reads the flag.)
                _sessionRunning = false;
                over = true;
                exitAsked = true;
#if defined(__ANDROID__)
                message = "the Quest asked Fission 180 to quit";
#else
                message = "the headset ended the VR view";
#endif
            }
            else if (_state == XR_SESSION_STATE_LOSS_PENDING) {
                _sessionRunning = false;
                over = true;
                message = "the headset ended the VR view";
            }
        }
        else if (event.type == XR_TYPE_EVENT_DATA_INSTANCE_LOSS_PENDING) {
            _sessionRunning = false;
            over = true;
            message = "the VR runtime is shutting down";
#if defined(__ANDROID__)
            Android::log("VR runtime shutting down (instance loss pending)");
#endif
        }
#if defined(__ANDROID__)
        // (Android only, log lines and nothing else: first-run diagnosis)
        else if (event.type == XR_TYPE_EVENT_DATA_INTERACTION_PROFILE_CHANGED) {
            logInteractionProfiles();
        }
        else if (event.type == XR_TYPE_EVENT_DATA_REFERENCE_SPACE_CHANGE_PENDING) {
            auto* pending = reinterpret_cast<XrEventDataReferenceSpaceChangePending*>(&event);
            Android::log("VR recentred (reference space %d)", int(pending->referenceSpaceType));
        }
        else if (event.type == XR_TYPE_EVENT_DATA_PASSTHROUGH_STATE_CHANGED_FB) {
            passthroughChanged(reinterpret_cast<XrEventDataPassthroughStateChangedFB*>(&event)->flags);
        }
        else if (event.type == XR_TYPE_EVENT_DATA_EVENTS_LOST) {
            auto* lost = reinterpret_cast<XrEventDataEventsLost*>(&event);
            Android::log("VR events lost: %u", unsigned(lost->lostEventCount));
        }
#endif
        event = {XR_TYPE_EVENT_DATA_BUFFER};
    }
}

// Where space is in the room at time; out.valid false when the runtime does not know (both
// position and orientation are needed).
bool Session::locate(XrSpace space, XrTime time, MaybePose& out) const
{
    out.valid = false;
    if (space == XR_NULL_HANDLE) {
        return false;
    }
    XrSpaceLocation where {XR_TYPE_SPACE_LOCATION};
    if (XR_SUCCEEDED(xrLocateSpace(space, _world, time, &where))
        && (where.locationFlags & XR_SPACE_LOCATION_POSITION_VALID_BIT)
        && (where.locationFlags & XR_SPACE_LOCATION_ORIENTATION_VALID_BIT)) {
        out.valid = true;
        out.pose = toPose(where.pose);
    }
    return out.valid;
}

// One controller's buttons, stick and poses (after xrSyncActions). A control the controller
// does not have, or a controller that is off, reads as 0 / not pressed.
void Session::readController(int hand, XrTime time, HandInput& out)
{
    XrActionStateGetInfo get {XR_TYPE_ACTION_STATE_GET_INFO};
    get.subactionPath = _handPaths[hand];
    auto number = [&](XrAction action) {
        get.action = action;
        XrActionStateFloat state {XR_TYPE_ACTION_STATE_FLOAT};
        if (XR_SUCCEEDED(xrGetActionStateFloat(_session, &get, &state)) && state.isActive) {
            return double(clamp01(state.currentState));
        }
        return 0.0;
    };
    auto button = [&](XrAction action) {
        get.action = action;
        XrActionStateBoolean state {XR_TYPE_ACTION_STATE_BOOLEAN};
        return XR_SUCCEEDED(xrGetActionStateBoolean(_session, &get, &state)) && state.isActive
            && state.currentState == XR_TRUE;
    };
    auto poseActive = [&](XrAction action) {
        get.action = action;
        XrActionStatePose state {XR_TYPE_ACTION_STATE_POSE};
        return XR_SUCCEEDED(xrGetActionStatePose(_session, &get, &state)) && state.isActive == XR_TRUE;
    };

    bool gripOn = poseActive(_gripPose);
    bool aimOn = poseActive(_aimPose);
    out.active = gripOn || aimOn;
    out.trigger = number(_trigger);
    out.squeeze = number(_squeeze);
    get.action = _stick;
    XrActionStateVector2f stick {XR_TYPE_ACTION_STATE_VECTOR2F};
    if (XR_SUCCEEDED(xrGetActionStateVector2f(_session, &get, &stick)) && stick.isActive) {
        out.stickX = std::min(1.0, std::max(-1.0, double(stick.currentState.x)));
        out.stickY = std::min(1.0, std::max(-1.0, double(stick.currentState.y)));  // (OpenXR: +y is pushed away)
    }
    out.stickClick = button(_stickClick);
    out.primary = button(_primary);
    out.secondary = button(_secondary);
    out.menu = hand == 0 && button(_menu);
    // capacitive touch: reported only when the runtime has it for this controller (an action
    // bound to a controller without touch sensors is not active)
    auto touch = [&](XrAction action, bool& value) {
        get.action = action;
        XrActionStateBoolean state {XR_TYPE_ACTION_STATE_BOOLEAN};
        if (XR_SUCCEEDED(xrGetActionStateBoolean(_session, &get, &state)) && state.isActive) {
            out.hasTouch = true;
            value = state.currentState == XR_TRUE;
        }
    };
    out.hasTouch = false;
    touch(_touchTrigger, out.touchTrigger);
    touch(_touchStick, out.touchStick);
    touch(_touchPrimary, out.touchPrimary);
    touch(_touchSecondary, out.touchSecondary);
    touch(_touchThumbrest, out.touchThumbrest);
    if (gripOn) {
        locate(_gripSpaces[hand], time, out.grip);
    }
    if (aimOn) {
        locate(_aimSpaces[hand], time, out.aim);
    }
}

// A tracked hand's 26 joints (hand tracking). Only a whole hand counts: when the runtime does
// not know where one of its joints is, the hand is reported as not tracked this frame.
void Session::readJoints(int hand, XrTime time, HandInput& out)
{
    out.tracked = false;
    if (_handTrackers[hand] == XR_NULL_HANDLE || _locateHandJoints == nullptr) {
        return;
    }
    XrHandJointLocationEXT joints[XR_HAND_JOINT_COUNT_EXT];
    XrHandJointLocationsEXT locations {XR_TYPE_HAND_JOINT_LOCATIONS_EXT};
    locations.jointCount = XR_HAND_JOINT_COUNT_EXT;
    locations.jointLocations = joints;
    XrHandJointsLocateInfoEXT info {XR_TYPE_HAND_JOINTS_LOCATE_INFO_EXT};
    info.baseSpace = _world;
    info.time = time;
    if (XR_FAILED(_locateHandJoints(_handTrackers[hand], &info, &locations)) || !locations.isActive) {
        return;
    }
    for (int i = 0; i < JointCount; ++i) {
        if (!(joints[i].locationFlags & XR_SPACE_LOCATION_POSITION_VALID_BIT)) {
            return;
        }
    }
    for (int i = 0; i < JointCount; ++i) {
        out.joints[i].pose.position = toVec(joints[i].pose.position);
        // (a joint without a known turn is reported unturned rather than with a made-up one)
        out.joints[i].pose.orientation = (joints[i].locationFlags & XR_SPACE_LOCATION_ORIENTATION_VALID_BIT)
            ? toQuat(joints[i].pose.orientation)
            : Quat {};
        out.joints[i].radius = joints[i].radius;
    }
    out.tracked = true;
}

bool Session::wait(FrameInput& frame, bool& begun, std::string& message)
{
    begun = false;
    frame = FrameInput();
    if (over) {
        message = "the VR session has ended";
        return false;
    }
    // A frame begun by the last wait() that was never rendered (Python skipped render()): end
    // it now, without pictures, or the runtime would refuse the next one.
    if (_frameBegun && !endFrame(nullptr, message)) {
        return false;
    }
    handleEvents(message);
    if (over) {
        return false;
    }
    if (!_sessionRunning) {
        return true;  // waiting for the headset (READY comes when it is put on / connected)
    }
    XrFrameState state {XR_TYPE_FRAME_STATE};
    XrResult r = xrWaitFrame(_session, nullptr, &state);
    if (XR_FAILED(r)) {
        message = "xrWaitFrame failed: " + resultText(_instance, r);
        over = true;
        return false;
    }
    r = xrBeginFrame(_session, nullptr);
    if (XR_FAILED(r)) {
        message = "xrBeginFrame failed: " + resultText(_instance, r);
        over = true;
        return false;
    }
    _frameBegun = true;
    begun = true;
    _frameState = state;
    _viewsValid = false;

    // Late: this frame is shown more than one headset frame after the last one, so the headset
    // showed an old picture again in between (Fission was too slow for its moment).
    if (_lastDisplayTime != 0 && state.predictedDisplayPeriod > 0
        && state.predictedDisplayTime - _lastDisplayTime > state.predictedDisplayPeriod * 3 / 2) {
        ++_framesLate;
    }
    _lastDisplayTime = state.predictedDisplayTime;

    // Every input, where it will be when this frame's pictures are shown.
    XrActiveActionSet active {_actionSet, XR_NULL_PATH};
    XrActionsSyncInfo sync {XR_TYPE_ACTIONS_SYNC_INFO};
    sync.countActiveActionSets = 1;
    sync.activeActionSets = &active;
    xrSyncActions(_session, &sync);  // (not focused: every action reads as inactive)

    const XrTime time = state.predictedDisplayTime;
    frame.render = state.shouldRender == XR_TRUE;
    frame.time = double(time) * 1e-9;  // (OpenXR counts nanoseconds)
    locate(_head, time, frame.head);
    for (int hand = 0; hand < 2; ++hand) {
        readController(hand, time, frame.hands[hand]);
        readJoints(hand, time, frame.hands[hand]);
    }

    // The eyes, for render().
    XrViewLocateInfo where {XR_TYPE_VIEW_LOCATE_INFO};
    where.viewConfigurationType = XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO;
    where.displayTime = time;
    where.space = _world;
    XrViewState viewState {XR_TYPE_VIEW_STATE};
    _views[0] = {XR_TYPE_VIEW};
    _views[1] = {XR_TYPE_VIEW};
    uint32_t viewCount = 0;
    r = xrLocateViews(_session, &where, &viewState, 2, &viewCount, _views);
    _viewsValid = XR_SUCCEEDED(r) && viewCount == 2 && (viewState.viewStateFlags & XR_VIEW_STATE_POSITION_VALID_BIT)
        && (viewState.viewStateFlags & XR_VIEW_STATE_ORIENTATION_VALID_BIT);
    return true;
}

void Session::renderEye(int eye, const XrView& view, uint32_t imageIndex)
{
    EyeTarget& t = _eyes[eye];
    GLint previous = 0;
    glGetIntegerv(GL_FRAMEBUFFER_BINDING, &previous);
    _gl.bindFramebuffer(GL_FRAMEBUFFER, t.framebuffer);
#if defined(__ANDROID__)
    // OpenXR's picture attached with the REAL OpenGL ES call, on gl4es' framebuffer (through gl4es it
    // would be swapped for an empty texture of its own); the depth buffer is attached since
    // createSwapchains. Then sRGB encoding off: Coin's colours are already display colours (only
    // when createSwapchains chose sRGB with GL_EXT_sRGB_write_control: without the extension this
    // enum is GL_INVALID_ENUM).
    Android::RealGles& gles = Android::real();
    gles.framebufferTexture2D(Android::kFramebuffer, Android::kColorAttachment0, Android::kTexture2D,
                              t.images[imageIndex].image, 0);
    if (_srgbEncodingOff) {
        gles.disable(Android::kFramebufferSrgb);
    }
#else
    _gl.framebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, t.images[imageIndex].image, 0);
    _gl.framebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_STENCIL_ATTACHMENT, GL_RENDERBUFFER, t.depth);
#endif
    try {
#if defined(__ANDROID__)
        if (gles.checkFramebufferStatus(Android::kFramebuffer) == Android::kFramebufferComplete) {
#else
        if (_gl.checkFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE) {
#endif
            glViewport(0, 0, t.width, t.height);
            glDisable(GL_SCISSOR_TEST);
            // Near things hide far ones. Coin's viewers switch this on before they draw; VR's own
            // context starts with it off, and Python's room need not contain anything that
            // switches it on (FreeCAD's 3D view scene does).
            glEnable(GL_DEPTH_TEST);
            glDepthFunc(GL_LEQUAL);
            glDepthMask(GL_TRUE);
            glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
#if defined(__ANDROID__)
            if (_seeThrough) {  // (the passthrough layer, or the runtime's own alpha blend)
#else
            if (_blend == XR_ENVIRONMENT_BLEND_MODE_ALPHA_BLEND) {
#endif
                // See-through runtime: alpha 0 shows the real room. The runtime expects colours
                // already multiplied by their alpha.
                float a = background[3];
                glClearColor(background[0] * a, background[1] * a, background[2] * a, a);
            }
            else {
                glClearColor(background[0], background[1], background[2], 1.0f);
            }
            glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT | GL_STENCIL_BUFFER_BIT);

            float n = _camera->nearDistance.getValue();
            _camera->position.setValue(view.pose.position.x, view.pose.position.y, view.pose.position.z);
            _camera->orientation.setValue(view.pose.orientation.x, view.pose.orientation.y, view.pose.orientation.z,
                                          view.pose.orientation.w);
            _camera->left = n * std::tan(view.fov.angleLeft);
            _camera->right = n * std::tan(view.fov.angleRight);
            _camera->top = n * std::tan(view.fov.angleUp);
            _camera->bottom = n * std::tan(view.fov.angleDown);
            _camera->aspectRatio = float(t.width) / float(t.height);
            _render->setViewportRegion(SbViewportRegion(t.width, t.height));
            _render->apply(_eyeRoot);
#if defined(__ANDROID__)
            // The end of the eye, in this order. The Quest's GPU (a tile GPU) keeps the picture,
            // depth and stencil on the chip and writes every attachment still valid to memory when
            // the render pass ends, which a real glFlush (gl4es' glFlush makes one), a read-back
            // or detaching the picture all do. Depth and stencil are needed by every draw until the
            // last one and by nothing after it, so:
            //  1. gl4es sends what it still holds (the last glBegin / glEnd batch, glBitmap text
            //     and markers: measured on Linux, without this they never reach the picture) with
            //     NO real flush (sendHeldDrawing). Those draws still test against the depth buffer:
            //     invalidated before them, they would be tested against undefined values.
            //  2. depth and stencil invalidated (real call; the colour picture is kept): when the
            //     render pass ends, only the picture is written to memory.
            //  3. (tests only) the picture read back; 4. gl4es' glFlush (below): nothing is left in
            //     gl4es, and the real flush sends the eye to the GPU.
            Android::sendHeldDrawing();
            gles.invalidateDepthStencil();
#endif

            if (eye == 0 && _wantSnapshot) {
                _shotW = t.width;
                _shotH = t.height;
                _shot.assign(size_t(t.width) * size_t(t.height) * 4, 0);
#if defined(__ANDROID__)
                // (read with the real OpenGL ES: gl4es does not know this framebuffer's picture;
                //  the pack alignment put back as it was, gl4es keeps its own idea of it)
                Android::GLintR alignment = 4;
                gles.getIntegerv(Android::kPackAlignment, &alignment);
                gles.pixelStorei(Android::kPackAlignment, 1);
                gles.readPixels(0, 0, t.width, t.height, Android::kRgba, Android::kUnsignedByte, _shot.data());
                gles.pixelStorei(Android::kPackAlignment, alignment);
#else
                glPixelStorei(GL_PACK_ALIGNMENT, 1);
                glReadPixels(0, 0, t.width, t.height, GL_RGBA, GL_UNSIGNED_BYTE, _shot.data());
#endif
                _wantSnapshot = false;
            }
#if defined(__ANDROID__)
            glFlush();  // (4. above: gl4es', after the invalidation)
#endif
        }
    }
    catch (...) {
#if defined(__ANDROID__)
        gles.framebufferTexture2D(Android::kFramebuffer, Android::kColorAttachment0, Android::kTexture2D, 0, 0);
#else
        _gl.framebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, 0, 0);
#endif
        _gl.bindFramebuffer(GL_FRAMEBUFFER, GLuint(previous));
        throw;
    }
#if defined(__ANDROID__)
    gles.framebufferTexture2D(Android::kFramebuffer, Android::kColorAttachment0, Android::kTexture2D, 0, 0);
#else
    _gl.framebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, 0, 0);
#endif
    _gl.bindFramebuffer(GL_FRAMEBUFFER, GLuint(previous));
}

// Both eyes drawn into the runtime's pictures; projected says where each was seen from. False
// when the runtime gave no picture to draw into (the frame then ends without pictures).
bool Session::drawEyes(XrCompositionLayerProjectionView projected[2])
{
    for (int eye = 0; eye < 2; ++eye) {
        EyeTarget& t = _eyes[eye];
        uint32_t index = 0;
        XrSwapchainImageAcquireInfo acquire {XR_TYPE_SWAPCHAIN_IMAGE_ACQUIRE_INFO};
        if (XR_FAILED(xrAcquireSwapchainImage(t.swapchain, &acquire, &index))) {
            return false;
        }
        XrSwapchainImageWaitInfo wait {XR_TYPE_SWAPCHAIN_IMAGE_WAIT_INFO};
        wait.timeout = XR_INFINITE_DURATION;
        if (XR_FAILED(xrWaitSwapchainImage(t.swapchain, &wait))) {
            // (an image whose wait failed cannot be released: the runtime takes it back)
            return false;
        }
        ImageHold hold(t.swapchain);  // (given back when this eye is done, whatever happens)
        if (index >= t.images.size()) {
            return false;
        }
        renderEye(eye, _views[eye], index);
        projected[eye].pose = _views[eye].pose;
        projected[eye].fov = _views[eye].fov;
        projected[eye].subImage.swapchain = t.swapchain;
        projected[eye].subImage.imageRect.offset = {0, 0};
        projected[eye].subImage.imageRect.extent = {t.width, t.height};
    }
    return true;
}

// Ends the frame wait() began: with the two eye pictures (projected), or none (nullptr).
bool Session::endFrame(const XrCompositionLayerProjectionView* projected, std::string& message)
{
    _frameBegun = false;
    XrCompositionLayerProjection layer {XR_TYPE_COMPOSITION_LAYER_PROJECTION};
#if defined(__ANDROID__)
    // The real room (the passthrough layer) first, under the pictures.
    XrCompositionLayerPassthroughFB room {XR_TYPE_COMPOSITION_LAYER_PASSTHROUGH_FB};
    const XrCompositionLayerBaseHeader* layers[2] = {reinterpret_cast<const XrCompositionLayerBaseHeader*>(&room),
                                                     reinterpret_cast<const XrCompositionLayerBaseHeader*>(&layer)};
    XrFrameEndInfo end {XR_TYPE_FRAME_END_INFO};
    end.displayTime = _frameState.predictedDisplayTime;
    end.environmentBlendMode = _blend;
    if (projected != nullptr) {
        layer.space = _world;
        layer.viewCount = 2;
        layer.views = projected;
        // See-through only where Python asked for it (a background alpha under 1), as on the PC;
        // the cameras run only then.
        const bool seeThrough = _seeThrough && background[3] < 1.0f;
        if (seeThrough) {
            layer.layerFlags = XR_COMPOSITION_LAYER_BLEND_TEXTURE_SOURCE_ALPHA_BIT;
        }
        if (showRoom(seeThrough)) {
            room.layerHandle = _passthroughLayer;
            room.flags = XR_COMPOSITION_LAYER_BLEND_TEXTURE_SOURCE_ALPHA_BIT;
            end.layerCount = 2;
            end.layers = layers;
        }
        else {
            end.layerCount = 1;
            end.layers = layers + 1;
        }
    }
#else
    const XrCompositionLayerBaseHeader* layers[1] = {reinterpret_cast<const XrCompositionLayerBaseHeader*>(&layer)};
    XrFrameEndInfo end {XR_TYPE_FRAME_END_INFO};
    end.displayTime = _frameState.predictedDisplayTime;
    end.environmentBlendMode = _blend;
    if (projected != nullptr) {
        layer.space = _world;
        layer.viewCount = 2;
        layer.views = projected;
        // See-through only where Python asked for it (a background alpha under 1): otherwise
        // the alpha Coin's blending leaves would punch holes where panels are translucent.
        if (_blend == XR_ENVIRONMENT_BLEND_MODE_ALPHA_BLEND && background[3] < 1.0f) {
            layer.layerFlags = XR_COMPOSITION_LAYER_BLEND_TEXTURE_SOURCE_ALPHA_BIT;
        }
        end.layerCount = 1;
        end.layers = layers;
    }
#endif
    XrResult r = xrEndFrame(_session, &end);
    if (XR_FAILED(r)) {
        message = "xrEndFrame failed: " + resultText(_instance, r);
        over = true;
        return false;
    }
    if (projected != nullptr) {
        ++_framesShown;
    }
    return true;
}

bool Session::render(std::string& message)
{
    if (!_frameBegun) {
        return true;  // no frame begun (wait() had none, or render() came twice): nothing to do
    }
    XrCompositionLayerProjectionView projected[2] = {{XR_TYPE_COMPOSITION_LAYER_PROJECTION_VIEW},
                                                     {XR_TYPE_COMPOSITION_LAYER_PROJECTION_VIEW}};
    bool drawn = false;
    std::string problem;
    if (_frameState.shouldRender && _viewsValid) {
        drawn = guarded("drawing the eyes", problem, [&] { return drawEyes(projected); });
    }
    // The frame is always ended, also when drawing failed: the runtime waits for it.
    if (!endFrame(drawn ? projected : nullptr, message)) {
        return false;
    }
    if (!problem.empty()) {
        message = problem;  // (VR goes on: Python logs it)
    }
    return true;
}

bool Session::haptic(int hand, double seconds, double amplitude)
{
    if (over || !_sessionRunning || hand < 0 || hand > 1 || _buzz == XR_NULL_HANDLE) {
        return false;
    }
    XrHapticVibration buzz {XR_TYPE_HAPTIC_VIBRATION};
    // (at most 10 s; 0 or less: the shortest buzz the controller can do)
    buzz.duration = seconds > 0.0 ? XrDuration(std::min(seconds, 10.0) * 1e9) : XrDuration(XR_MIN_HAPTIC_DURATION);
    buzz.frequency = XR_FREQUENCY_UNSPECIFIED;
    buzz.amplitude = clamp01(amplitude);
    XrHapticActionInfo info {XR_TYPE_HAPTIC_ACTION_INFO};
    info.action = _buzz;
    info.subactionPath = _handPaths[hand];
    return xrApplyHapticFeedback(_session, &info, reinterpret_cast<const XrHapticBaseHeader*>(&buzz)) == XR_SUCCESS;
}

#if defined(__ANDROID__)
// Only the running session takes these; what is asked before it runs is told when it begins, and all
// of it again when the headset begins it anew (put back on, back from Meta's menu).
bool Session::tellLevel(int domain)
{
    const XrResult r = _setLevel(_session, domain == 0 ? XR_PERF_SETTINGS_DOMAIN_CPU_EXT : XR_PERF_SETTINGS_DOMAIN_GPU_EXT,
                                 _levels[domain]);
    if (XR_FAILED(r)) {
        Android::log("%s level %d refused: %s", domain == 0 ? "processor" : "graphics", int(_levels[domain]),
                     resultText(_instance, r).c_str());
    }
    return XR_SUCCEEDED(r);
}

bool Session::tellThread(XrAndroidThreadTypeKHR kind, uint32_t thread)
{
    const XrResult r = _setThread(_session, kind, thread);
    Android::log("thread %u is of kind %d: %s", unsigned(thread), int(kind), resultText(_instance, r).c_str());
    return XR_SUCCEEDED(r);
}

void Session::tellAll()
{
    for (int domain = 0; _setLevel && domain < 2; ++domain) {
        if (_levels[domain] != XR_PERF_SETTINGS_LEVEL_MAX_ENUM_EXT) {
            tellLevel(domain);
        }
    }
    for (const auto& [kind, thread] : _threads) {
        tellThread(kind, thread);
    }
}

bool Session::performance(const std::string& domain, const std::string& level)
{
    static const std::map<std::string, XrPerfSettingsLevelEXT> levels {
        {"savings", XR_PERF_SETTINGS_LEVEL_POWER_SAVINGS_EXT},
        {"low", XR_PERF_SETTINGS_LEVEL_SUSTAINED_LOW_EXT},
        {"high", XR_PERF_SETTINGS_LEVEL_SUSTAINED_HIGH_EXT},
        {"boost", XR_PERF_SETTINGS_LEVEL_BOOST_EXT}};
    const auto found = levels.find(level);
    if (over || !_setLevel || found == levels.end() || (domain != "cpu" && domain != "gpu")) {
        return false;
    }
    const int which = domain == "cpu" ? 0 : 1;
    _levels[which] = found->second;
    return !_sessionRunning || tellLevel(which);
}

bool Session::declareThread(const std::string& kind)
{
    static const std::map<std::string, XrAndroidThreadTypeKHR> kinds {
        {"main", XR_ANDROID_THREAD_TYPE_APPLICATION_MAIN_KHR},
        {"worker", XR_ANDROID_THREAD_TYPE_APPLICATION_WORKER_KHR},
        {"renderer", XR_ANDROID_THREAD_TYPE_RENDERER_MAIN_KHR},
        {"renderer worker", XR_ANDROID_THREAD_TYPE_RENDERER_WORKER_KHR}};
    const auto found = kinds.find(kind);
    if (over || !_setThread || found == kinds.end()) {
        return false;
    }
    const auto thread = uint32_t(gettid());
    _threads.emplace_back(found->second, thread);
    return !_sessionRunning || tellThread(found->second, thread);
}
#else
bool Session::performance(const std::string&, const std::string&)
{
    return false;
}

bool Session::declareThread(const std::string&)
{
    return false;
}
#endif

void Session::info(SessionInfo& out) const
{
    out.runtime = _runtime;
    out.eyeWidth = _eyes[0].width;
    out.eyeHeight = _eyes[0].height;
#if defined(__ANDROID__)
    // ("alpha" with the passthrough layer too, as before info()["passthrough"] existed: while
    //  Python's Passthrough shows, the void's alpha is 0 (vr_settings_core.void) and the real room
    //  shows there)
    out.blend = _seeThrough ? "alpha" : _blend == XR_ENVIRONMENT_BLEND_MODE_ADDITIVE ? "additive" : "opaque";
    out.passthrough = _seeThrough;  // (the passthrough layer, or the runtime's own alpha blend)
#else
    out.blend = _blend == XR_ENVIRONMENT_BLEND_MODE_ALPHA_BLEND ? "alpha"
        : _blend == XR_ENVIRONMENT_BLEND_MODE_ADDITIVE           ? "additive"
                                                                 : "opaque";
    out.passthrough = _blend == XR_ENVIRONMENT_BLEND_MODE_ALPHA_BLEND;
#endif
    out.handTracking = _handTrackingExt;
    out.floor = _worldType == XR_REFERENCE_SPACE_TYPE_LOCAL ? "guess" : "headset";
}

void Session::destroy()
{
    _frameBegun = false;  // (destroying the session ends a begun frame too)
    for (auto& t : _eyes) {
        if (t.framebuffer != 0 && _gl.deleteFramebuffers) {
            _gl.deleteFramebuffers(1, &t.framebuffer);
        }
        if (t.depth != 0 && _gl.deleteRenderbuffers) {
            _gl.deleteRenderbuffers(1, &t.depth);
        }
        t.framebuffer = t.depth = 0;
        if (t.swapchain != XR_NULL_HANDLE) {
            xrDestroySwapchain(t.swapchain);
            t.swapchain = XR_NULL_HANDLE;
        }
    }
    for (int hand = 0; hand < 2; ++hand) {
        if (_handTrackers[hand] != XR_NULL_HANDLE && _destroyHandTracker) {
            _destroyHandTracker(_handTrackers[hand]);
        }
        _handTrackers[hand] = XR_NULL_HANDLE;
        if (_gripSpaces[hand] != XR_NULL_HANDLE) {
            xrDestroySpace(_gripSpaces[hand]);
        }
        _gripSpaces[hand] = XR_NULL_HANDLE;
        if (_aimSpaces[hand] != XR_NULL_HANDLE) {
            xrDestroySpace(_aimSpaces[hand]);
        }
        _aimSpaces[hand] = XR_NULL_HANDLE;
    }
#if defined(__ANDROID__)
    destroyPassthrough();
#endif
    if (_head != XR_NULL_HANDLE) {
        xrDestroySpace(_head);
        _head = XR_NULL_HANDLE;
    }
    if (_world != XR_NULL_HANDLE) {
        xrDestroySpace(_world);
        _world = XR_NULL_HANDLE;
    }
    if (_session != XR_NULL_HANDLE) {
        if (_sessionRunning) {
            xrRequestExitSession(_session);
            xrEndSession(_session);  // (may fail if not in STOPPING; destroying ends it anyway)
            _sessionRunning = false;
        }
        xrDestroySession(_session);
        _session = XR_NULL_HANDLE;
    }
    if (_actionSet != XR_NULL_HANDLE) {
        xrDestroyActionSet(_actionSet);  // (its actions with it)
        _actionSet = XR_NULL_HANDLE;
    }
    if (_instance != XR_NULL_HANDLE) {
        xrDestroyInstance(_instance);
        _instance = XR_NULL_HANDLE;
    }
    delete _render;
    _render = nullptr;
    if (_eyeRoot != nullptr) {
        _eyeRoot->unref();
        _eyeRoot = nullptr;
        _camera = nullptr;
    }
    if (_room != nullptr) {
        _room->unref();
        _room = nullptr;
    }
}

std::string Session::status() const
{
    std::ostringstream s;
    s << (_runtime.empty() ? std::string("VR runtime") : _runtime) << ": " << _eyes[0].width << "x"
      << _eyes[0].height << " per eye, " << _framesShown << " frames shown, " << _framesLate << " late";
    if (!_sessionRunning) {
        s << "; waiting for the headset";
    }
#if defined(__ANDROID__)
    if (_passthroughShown) {
        s << "; passthrough on";
    }
#endif
    return s.str();
}

bool Session::snapshot(const std::string& path, std::string& message)
{
    if (_shot.empty()) {
        _wantSnapshot = true;
        message = "no picture yet (one is kept from the next frame)";
        return false;
    }
    FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) {
        message = "cannot write " + path;
        return false;
    }
    std::fprintf(f, "P6\n%d %d\n255\n", _shotW, _shotH);
    for (int y = _shotH - 1; y >= 0; --y) {  // (OpenGL's rows start at the bottom)
        for (int x = 0; x < _shotW; ++x) {
            const unsigned char* p = &_shot[(size_t(y) * size_t(_shotW) + size_t(x)) * 4];
            std::fwrite(p, 1, 3, f);
        }
    }
    std::fclose(f);
    _shot.clear();
    _wantSnapshot = true;  // keep the next one too
    message = "left eye picture written to " + path;
    return true;
}

// -- VrView --------------------------------------------------------------------------------------
VrView::VrView() = default;

VrView::~VrView()
{
    stop();
}

bool VrView::probe(std::string& message)
{
#if defined(__ANDROID__)
    if (!Android::startLoader(message)) {
        return false;
    }
#endif
    uint32_t count = 0;
    XrResult r = xrEnumerateInstanceExtensionProperties(nullptr, 0, &count, nullptr);
    if (XR_FAILED(r)) {
#if defined(__ANDROID__)
        message = noRuntime(r);
#else
        message = "no VR runtime is active. Start Virtual Desktop's streamer (OpenXR runtime: VDXR), SteamVR or Meta's PC app, connect the headset, and try again.";
#endif
        return false;
    }
    XrInstance instance = XR_NULL_HANDLE;
    XrInstanceCreateInfo info {XR_TYPE_INSTANCE_CREATE_INFO};
    std::strncpy(info.applicationInfo.applicationName, "Fission 180 (probe)", XR_MAX_APPLICATION_NAME_SIZE - 1);
    info.applicationInfo.apiVersion = XR_API_VERSION_1_0;
#if defined(__ANDROID__)
    // (an Android instance needs the activity: XR_KHR_android_create_instance)
    const char* androidExtension = XR_KHR_ANDROID_CREATE_INSTANCE_EXTENSION_NAME;
    XrInstanceCreateInfoAndroidKHR androidInfo {XR_TYPE_INSTANCE_CREATE_INFO_ANDROID_KHR};
    androidInfo.applicationVM = Android::javaVm();
    androidInfo.applicationActivity = Android::activity();
    info.next = &androidInfo;
    info.enabledExtensionCount = 1;
    info.enabledExtensionNames = &androidExtension;
#endif
    r = xrCreateInstance(&info, &instance);
    if (XR_FAILED(r)) {
        message = "the VR runtime would not start (" + resultText(XR_NULL_HANDLE, r) + ")";
        return false;
    }
    XrInstanceProperties props {XR_TYPE_INSTANCE_PROPERTIES};
    xrGetInstanceProperties(instance, &props);
    XrSystemGetInfo systemInfo {XR_TYPE_SYSTEM_GET_INFO};
    systemInfo.formFactor = XR_FORM_FACTOR_HEAD_MOUNTED_DISPLAY;
    XrSystemId system = XR_NULL_SYSTEM_ID;
    r = xrGetSystem(instance, &systemInfo, &system);
    bool ok = XR_SUCCEEDED(r);
    message = std::string("VR runtime: ") + props.runtimeName
        + (ok ? ", headset connected" : ", no headset connected (" + resultText(instance, r) + ")");
    xrDestroyInstance(instance);
    return ok;
}

bool VrView::start(SoNode* room, unsigned int cacheContext, double resolutionScale, std::string& message)
{
    stop();
    _exitAsked = false;
    if (room == nullptr) {
        message = "nothing to show (no room)";
        return false;
    }
#if defined(__ANDROID__)
    // VR's own OpenGL ES context, made at the first start from the one Python made current, and
    // gl4es on it (xr_android.h: why not Python's own); current while VR starts. Coin's cache
    // context: the first start's, kept (the same GL context).
    if (!guarded("starting VR's OpenGL ES", message, [&] { return Android::startGl(message); })) {
        return false;
    }
    Android::GlScope gl;
    cacheContext = Android::cacheContext(cacheContext);
#endif
    bool ok = guarded("starting VR", message, [&] {
        _session = new Session;
        for (int i = 0; i < 4; ++i) {
            _session->background[i] = _background[i];
        }
        return _session->create(room, cacheContext, resolutionScale, message);
    });
    if (!ok) {
        stop();
    }
    return ok;
}

bool VrView::wait(FrameInput& frame, bool& begun, std::string& message)
{
    begun = false;
    if (_session == nullptr) {
        message = "VR is not running";
        return false;
    }
#if defined(__ANDROID__)
    Android::GlScope gl;  // (a frame left over from the last wait() may be ended here: xrEndFrame)
#endif
    bool ok = guarded("VR frame", message, [&] { return _session->wait(frame, begun, message); });
    if (!ok) {
        _session->over = true;
    }
    if (_session->exitAsked) {
        _exitAsked = true;  // (kept after stop(), until the next start())
    }
    return ok;
}

bool VrView::render(std::string& message)
{
    if (_session == nullptr) {
        return true;  // no frame begun: nothing to do
    }
#if defined(__ANDROID__)
    Android::GlScope gl;
#endif
    bool ok = guarded("VR frame", message, [&] { return _session->render(message); });
    if (!ok) {
        _session->over = true;
    }
    return ok;
}

void VrView::setBackground(double r, double g, double b, double a)
{
    _background[0] = clamp01(r);
    _background[1] = clamp01(g);
    _background[2] = clamp01(b);
    _background[3] = clamp01(a);
    if (_session != nullptr) {
        for (int i = 0; i < 4; ++i) {
            _session->background[i] = _background[i];
        }
    }
}

bool VrView::haptic(int hand, double seconds, double amplitude)
{
    if (_session == nullptr) {
        return false;
    }
    std::string ignored;
    return guarded("VR buzz", ignored, [&] { return _session->haptic(hand, seconds, amplitude); });
}

bool VrView::performance(const std::string& domain, const std::string& level)
{
    std::string ignored;
    return _session != nullptr
        && guarded("VR speed level", ignored, [&] { return _session->performance(domain, level); });
}

bool VrView::declareThread(const std::string& kind)
{
    std::string ignored;
    return _session != nullptr && guarded("VR thread kind", ignored, [&] { return _session->declareThread(kind); });
}

bool VrView::info(SessionInfo& out) const
{
    if (_session == nullptr || _session->over) {
        return false;
    }
    _session->info(out);
    return true;
}

void VrView::stop()
{
    if (_session != nullptr) {
#if defined(__ANDROID__)
        Android::GlScope gl;  // (swapchains and framebuffers are freed in VR's own context)
#endif
        try {
            delete _session;
        }
        catch (...) {
        }
        _session = nullptr;
    }
}

bool VrView::running() const
{
    return _session != nullptr && !_session->over;
}

bool VrView::exitAsked() const
{
    return _exitAsked;
}

std::string VrView::status() const
{
    return _session != nullptr ? _session->status() : std::string("VR is not running");
}

bool VrView::snapshot(const std::string& path, std::string& message)
{
    if (_session == nullptr) {
        message = "VR is not running";
        return false;
    }
    return _session->snapshot(path, message);
}

#else  // FISSION180_XR_SUPPORTED

class Session
{
};

VrView::VrView() = default;
VrView::~VrView() = default;

static const char* Unsupported = "VR needs Windows (or a Linux build with GLX); this build has no VR support";

bool VrView::probe(std::string& message)
{
    message = Unsupported;
    return false;
}
bool VrView::start(SoNode*, unsigned int, double, std::string& message)
{
    message = Unsupported;
    return false;
}
bool VrView::wait(FrameInput& frame, bool& begun, std::string& message)
{
    frame = FrameInput();
    begun = false;
    message = Unsupported;
    return false;
}
bool VrView::render(std::string&)
{
    return true;
}
void VrView::setBackground(double r, double g, double b, double a)
{
    _background[0] = clamp01(r);
    _background[1] = clamp01(g);
    _background[2] = clamp01(b);
    _background[3] = clamp01(a);
}
bool VrView::haptic(int, double, double)
{
    return false;
}
bool VrView::performance(const std::string&, const std::string&)
{
    return false;
}
bool VrView::declareThread(const std::string&)
{
    return false;
}
bool VrView::info(SessionInfo&) const
{
    return false;
}
void VrView::stop()
{}
bool VrView::running() const
{
    return false;
}
bool VrView::exitAsked() const
{
    return _exitAsked;  // (never set without OpenXR)
}
std::string VrView::status() const
{
    return Unsupported;
}
bool VrView::snapshot(const std::string&, std::string& message)
{
    message = Unsupported;
    return false;
}

#endif  // FISSION180_XR_SUPPORTED

}  // namespace Fission180XR
