// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR view (experimental-vr): see xr_view.h.

#include "xr_platform.h"  // first: windows.h / GLX before OpenXR's platform header

#include "xr_view.h"
#include "xr_math.h"

#include <Inventor/SbViewportRegion.h>
#include <Inventor/actions/SoGetBoundingBoxAction.h>
#include <Inventor/actions/SoGLRenderAction.h>
#include <Inventor/nodes/SoBaseColor.h>
#include <Inventor/nodes/SoCoordinate3.h>
#include <Inventor/nodes/SoDirectionalLight.h>
#include <Inventor/nodes/SoDrawStyle.h>
#include <Inventor/nodes/SoFrustumCamera.h>
#include <Inventor/nodes/SoLightModel.h>
#include <Inventor/nodes/SoLineSet.h>
#include <Inventor/nodes/SoRotationXYZ.h>
#include <Inventor/nodes/SoSeparator.h>
#include <Inventor/nodes/SoTransform.h>
#include <Inventor/nodes/SoTranslation.h>

#include <cmath>
#include <cstdio>
#include <cstring>
#include <sstream>
#include <vector>

namespace Fission180XR
{

#if FISSION180_XR_SUPPORTED

// -- small helpers -------------------------------------------------------------------------------
static std::string resultText(XrInstance instance, XrResult result)
{
    char text[XR_MAX_RESULT_STRING_SIZE] = {0};
    if (instance != XR_NULL_HANDLE && xrResultToString(instance, result, text) == XR_SUCCESS) {
        return text;
    }
    return "XrResult " + std::to_string(int(result));
}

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

// -- the session ---------------------------------------------------------------------------------
struct EyeTarget
{
    XrSwapchain swapchain = XR_NULL_HANDLE;
    int32_t width = 0, height = 0;
    std::vector<XrSwapchainImageOpenGLKHR> images;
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

    bool create(SoNode* scene, unsigned int cacheContext, std::string& message);
    bool frame(std::string& message);
    void destroy();
    std::string status() const;
    bool snapshot(const std::string& path, std::string& message);

    bool over = false;

private:
    bool fail(const char* what, XrResult result, std::string& message)
    {
        message = std::string(what) + " failed: " + resultText(_instance, result);
        return false;
    }
    bool createInstance(std::string& message);
    bool createSession(std::string& message);
    bool createSpaces(std::string& message);
    bool createSwapchains(std::string& message);
    bool createActions(std::string& message);
    void createHandTrackers();
    void buildScene(SoNode* scene);
    void handleEvents(std::string& message);
    void readHands(XrTime time, Hand hands[2]);
    void placeInFront(const Pose& head);
    void renderEye(int eye, const XrView& view, uint32_t imageIndex);
    void applyModel();

    XrInstance _instance = XR_NULL_HANDLE;
    XrSystemId _system = XR_NULL_SYSTEM_ID;
    XrSession _session = XR_NULL_HANDLE;
    XrSpace _world = XR_NULL_HANDLE;
    XrSpace _head = XR_NULL_HANDLE;
    XrReferenceSpaceType _worldType = XR_REFERENCE_SPACE_TYPE_LOCAL;
    XrEnvironmentBlendMode _blend = XR_ENVIRONMENT_BLEND_MODE_OPAQUE;
    XrSessionState _state = XR_SESSION_STATE_UNKNOWN;
    bool _sessionRunning = false;
    std::string _runtime;
    std::vector<XrViewConfigurationView> _configViews;
    EyeTarget _eyes[2];
    int64_t _format = 0;

    // input
    XrActionSet _actionSet = XR_NULL_HANDLE;
    XrAction _grabAction = XR_NULL_HANDLE;
    XrAction _poseAction = XR_NULL_HANDLE;
    XrAction _resetAction = XR_NULL_HANDLE;
    XrPath _handPaths[2] = {XR_NULL_PATH, XR_NULL_PATH};
    XrSpace _gripSpaces[2] = {XR_NULL_HANDLE, XR_NULL_HANDLE};
    bool _handTrackingExt = false;
    bool _localFloorExt = false;
    XrHandTrackerEXT _handTrackers[2] = {XR_NULL_HANDLE, XR_NULL_HANDLE};
    PFN_xrCreateHandTrackerEXT _createHandTracker = nullptr;
    PFN_xrDestroyHandTrackerEXT _destroyHandTracker = nullptr;
    PFN_xrLocateHandJointsEXT _locateHandJoints = nullptr;
    Pinch _pinch[2];
    Squeeze _squeeze[2];
    bool _usingHands[2] = {false, false};
    bool _resetWasDown = false;

    // what is shown
    GLFunctions _gl;
    Grab _grab;
    bool _placed = false;
    double _floorY = 0.0;
    SoSeparator* _root = nullptr;
    SoFrustumCamera* _camera = nullptr;
    SoDirectionalLight* _light = nullptr;
    SoTransform* _place = nullptr;
    SoTranslation* _centre = nullptr;
    SoTranslation* _floorAt = nullptr;
    SoNode* _scene = nullptr;
    SoGLRenderAction* _render = nullptr;
    unsigned int _cacheContext = 0;
    double _sizeMm = 100.0;  // the design's largest side (mm), for placing it in front

    bool _wantSnapshot = false;
    int _shotW = 0, _shotH = 0;
    std::vector<unsigned char> _shot;
};

bool Session::createInstance(std::string& message)
{
    uint32_t count = 0;
    XrResult r = xrEnumerateInstanceExtensionProperties(nullptr, 0, &count, nullptr);
    if (XR_FAILED(r)) {
        message = "no VR runtime found (" + resultText(XR_NULL_HANDLE, r)
            + "). Start Virtual Desktop's streamer (with VDXR as the OpenXR runtime), SteamVR or Meta's PC app first.";
        return false;
    }
    std::vector<XrExtensionProperties> extensions(count, {XR_TYPE_EXTENSION_PROPERTIES});
    xrEnumerateInstanceExtensionProperties(nullptr, count, &count, extensions.data());
    bool opengl = false;
    for (const auto& e : extensions) {
        if (std::strcmp(e.extensionName, XR_KHR_OPENGL_ENABLE_EXTENSION_NAME) == 0) {
            opengl = true;
        }
        if (std::strcmp(e.extensionName, XR_EXT_HAND_TRACKING_EXTENSION_NAME) == 0) {
            _handTrackingExt = true;
        }
        if (std::strcmp(e.extensionName, "XR_EXT_local_floor") == 0) {
            _localFloorExt = true;
        }
    }
    if (!opengl) {
        message = "the active VR runtime cannot take OpenGL pictures (no XR_KHR_opengl_enable)";
        return false;
    }
    std::vector<const char*> enable = {XR_KHR_OPENGL_ENABLE_EXTENSION_NAME};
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
    r = xrCreateInstance(&info, &_instance);
    if (XR_FAILED(r)) {
        _instance = XR_NULL_HANDLE;
        return fail("starting OpenXR (xrCreateInstance)", r, message);
    }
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
        message = "no headset connected to " + (_runtime.empty() ? std::string("the VR runtime") : _runtime)
            + " (" + resultText(_instance, r) + "). Put the headset on and connect it (Virtual Desktop: connect from the headset) first.";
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
    // LOCAL with the floor guessed 1.5 m under the head.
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

bool Session::createSwapchains(std::string& message)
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
    for (int eye = 0; eye < 2; ++eye) {
        EyeTarget& t = _eyes[eye];
        t.width = int32_t(_configViews[eye].recommendedImageRectWidth);
        t.height = int32_t(_configViews[eye].recommendedImageRectHeight);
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
        t.images.assign(images, {XR_TYPE_SWAPCHAIN_IMAGE_OPENGL_KHR});
        xrEnumerateSwapchainImages(t.swapchain, images, &images,
                                   reinterpret_cast<XrSwapchainImageBaseHeader*>(t.images.data()));
        _gl.genFramebuffers(1, &t.framebuffer);
        _gl.genRenderbuffers(1, &t.depth);
        _gl.bindRenderbuffer(GL_RENDERBUFFER, t.depth);
        _gl.renderbufferStorage(GL_RENDERBUFFER, GL_DEPTH24_STENCIL8, t.width, t.height);
        _gl.bindRenderbuffer(GL_RENDERBUFFER, 0);
    }
    return true;
}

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

    auto action = [&](const char* name, const char* label, XrActionType type, XrAction* out) {
        XrActionCreateInfo info {XR_TYPE_ACTION_CREATE_INFO};
        std::strcpy(info.actionName, name);
        std::strcpy(info.localizedActionName, label);
        info.actionType = type;
        info.countSubactionPaths = 2;
        info.subactionPaths = _handPaths;
        return xrCreateAction(_actionSet, &info, out);
    };
    if (XR_FAILED(r = action("grab", "Hold the design", XR_ACTION_TYPE_FLOAT_INPUT, &_grabAction))
        || XR_FAILED(r = action("hand", "Hand position", XR_ACTION_TYPE_POSE_INPUT, &_poseAction))
        || XR_FAILED(r = action("reset", "Back to true size in front of you", XR_ACTION_TYPE_BOOLEAN_INPUT, &_resetAction))) {
        return fail("xrCreateAction", r, message);
    }
    auto path = [&](const char* text) {
        XrPath p = XR_NULL_PATH;
        xrStringToPath(_instance, text, &p);
        return p;
    };
    auto suggest = [&](const char* profile, const std::vector<XrActionSuggestedBinding>& bindings) {
        XrInteractionProfileSuggestedBinding info {XR_TYPE_INTERACTION_PROFILE_SUGGESTED_BINDING};
        info.interactionProfile = path(profile);
        info.countSuggestedBindings = uint32_t(bindings.size());
        info.suggestedBindings = bindings.data();
        xrSuggestInteractionProfileBindings(_instance, &info);  // (a profile the runtime lacks is skipped)
    };
    // Quest controllers: the grip (middle finger) or the trigger holds; A or X: back to 1:1.
    suggest("/interaction_profiles/oculus/touch_controller",
            {{_grabAction, path("/user/hand/left/input/squeeze/value")},
             {_grabAction, path("/user/hand/right/input/squeeze/value")},
             {_grabAction, path("/user/hand/left/input/trigger/value")},
             {_grabAction, path("/user/hand/right/input/trigger/value")},
             {_poseAction, path("/user/hand/left/input/grip/pose")},
             {_poseAction, path("/user/hand/right/input/grip/pose")},
             {_resetAction, path("/user/hand/left/input/x/click")},
             {_resetAction, path("/user/hand/right/input/a/click")}});
    // Any other controller: its select button holds, its menu button resets.
    suggest("/interaction_profiles/khr/simple_controller",
            {{_grabAction, path("/user/hand/left/input/select/click")},
             {_grabAction, path("/user/hand/right/input/select/click")},
             {_poseAction, path("/user/hand/left/input/grip/pose")},
             {_poseAction, path("/user/hand/right/input/grip/pose")},
             {_resetAction, path("/user/hand/left/input/menu/click")},
             {_resetAction, path("/user/hand/right/input/menu/click")}});

    for (int hand = 0; hand < 2; ++hand) {
        XrActionSpaceCreateInfo info {XR_TYPE_ACTION_SPACE_CREATE_INFO};
        info.action = _poseAction;
        info.subactionPath = _handPaths[hand];
        info.poseInActionSpace.orientation.w = 1.0f;
        xrCreateActionSpace(_session, &info, &_gripSpaces[hand]);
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
}

// The scene the eyes see: a light on the head, the floor grid (10 cm squares, the size
// reference), and the design: placed (where the hands put it), stood upright (CAD's Z up is
// the room's up), centred on its own middle, in millimetres.
void Session::buildScene(SoNode* scene)
{
    _scene = scene;
    _scene->ref();
    _root = new SoSeparator;
    _root->ref();
    _camera = new SoFrustumCamera;
    _camera->viewportMapping = SoCamera::LEAVE_ALONE;
    _camera->nearDistance = 0.02f;
    _camera->farDistance = 100.0f;
    _root->addChild(_camera);
    _light = new SoDirectionalLight;
    _light->intensity = 0.9f;
    _root->addChild(_light);

    SoSeparator* floor = new SoSeparator;
    _floorAt = new SoTranslation;
    floor->addChild(_floorAt);
    SoLightModel* flat = new SoLightModel;
    flat->model = SoLightModel::BASE_COLOR;
    floor->addChild(flat);
    SoBaseColor* colour = new SoBaseColor;
    colour->rgb.setValue(0.25f, 0.66f, 0.96f);  // Fission blue, dimmed by the line width
    floor->addChild(colour);
    SoDrawStyle* style = new SoDrawStyle;
    style->lineWidth = 1.0f;
    floor->addChild(style);
    SoCoordinate3* points = new SoCoordinate3;
    SoLineSet* lines = new SoLineSet;
    const int half = 10;  // 2 m x 2 m, lines every 10 cm
    int n = 0;
    for (int i = -half; i <= half; ++i) {
        float a = 0.1f * float(i);
        points->point.set1Value(n++, a, 0.0f, -0.1f * half);
        points->point.set1Value(n++, a, 0.0f, 0.1f * half);
        points->point.set1Value(n++, -0.1f * half, 0.0f, a);
        points->point.set1Value(n++, 0.1f * half, 0.0f, a);
    }
    floor->addChild(points);
    for (int i = 0; i < n / 2; ++i) {
        lines->numVertices.set1Value(i, 2);
    }
    floor->addChild(lines);
    _root->addChild(floor);

    SoSeparator* model = new SoSeparator;
    _place = new SoTransform;
    model->addChild(_place);
    SoRotationXYZ* upright = new SoRotationXYZ;
    upright->axis = SoRotationXYZ::X;
    upright->angle = float(-3.14159265358979323846 / 2);
    model->addChild(upright);
    _centre = new SoTranslation;
    model->addChild(_centre);
    model->addChild(_scene);
    _root->addChild(model);

    // The design's middle and size (mm): it turns about its middle, and is put in front of you
    // with its near side about 35 cm away.
    SoGetBoundingBoxAction box(SbViewportRegion(100, 100));
    box.apply(_scene);
    SbBox3f b = box.getBoundingBox();
    if (!b.isEmpty()) {
        SbVec3f c = b.getCenter();
        _centre->translation.setValue(-c[0], -c[1], -c[2]);
        float dx, dy, dz;
        b.getSize(dx, dy, dz);
        _sizeMm = std::max({double(dx), double(dy), double(dz), 1.0});
    }

    _render = new SoGLRenderAction(SbViewportRegion(_eyes[0].width, _eyes[0].height));
    _render->setCacheContext(_cacheContext);
    _render->setTransparencyType(SoGLRenderAction::SORTED_OBJECT_BLEND);
    applyModel();
}

void Session::applyModel()
{
    const ModelPose& m = _grab.model;
    _place->translation.setValue(float(m.position.x), float(m.position.y), float(m.position.z));
    _place->rotation.setValue(float(m.orientation.x), float(m.orientation.y), float(m.orientation.z), float(m.orientation.w));
    float s = float(m.scale * 0.001);  // the design is in millimetres, the room in metres
    _place->scaleFactor.setValue(s, s, s);
}

// At the start and on reset: true size, centred about 35 cm + half its size in front of the
// eyes, a little lower, facing you (turned with the head's heading only, never tilted).
void Session::placeInFront(const Pose& head)
{
    Vec3 forward = rotate(head.orientation, Vec3 {0, 0, -1});
    forward.y = 0;
    if (length(forward) < 1e-3) {
        forward = {0, 0, -1};
    }
    forward = normalized(forward);
    double distance = 0.35 + 0.0005 * std::min(_sizeMm, 1500.0);
    ModelPose m;
    m.scale = 1.0;
    m.position = head.position + forward * distance + Vec3 {0, -0.15, 0};
    double yaw = std::atan2(-forward.x, -forward.z);
    m.orientation = axisAngle({0, 1, 0}, yaw);
    _grab = Grab();
    _grab.model = m;
    if (_worldType == XR_REFERENCE_SPACE_TYPE_LOCAL) {
        _floorY = head.position.y - 1.5;
    }
    else {
        _floorY = 0.0;
    }
    _floorAt->translation.setValue(float(m.position.x), float(_floorY), float(m.position.z));
    applyModel();
    _placed = true;
}

bool Session::create(SoNode* scene, unsigned int cacheContext, std::string& message)
{
    _cacheContext = cacheContext;
    if (!_gl.load()) {
        message = "the 3D view's OpenGL has no framebuffer objects (OpenGL 3.0 needed)";
        return false;
    }
    if (!createInstance(message) || !createSession(message) || !createSpaces(message)
        || !createSwapchains(message) || !createActions(message)) {
        return false;
    }
    createHandTrackers();
    buildScene(scene);
    std::ostringstream s;
    s << "VR session started on " << (_runtime.empty() ? std::string("the VR runtime") : _runtime) << ": "
      << _eyes[0].width << "x" << _eyes[0].height << " per eye, "
      << (_blend == XR_ENVIRONMENT_BLEND_MODE_ALPHA_BLEND ? "see-through (passthrough)"
                                                           : "no see-through (the room is dark, the floor grid shows)")
      << ", hand tracking " << (_handTrackingExt ? "available" : "not offered (controllers only)")
      << ", floor from " << (_worldType == XR_REFERENCE_SPACE_TYPE_LOCAL ? "a guess (1.5 m under your head)" : "the headset");
    message = s.str();
    return true;
}

void Session::handleEvents(std::string& message)
{
    XrEventDataBuffer event {XR_TYPE_EVENT_DATA_BUFFER};
    while (xrPollEvent(_instance, &event) == XR_SUCCESS) {
        if (event.type == XR_TYPE_EVENT_DATA_SESSION_STATE_CHANGED) {
            auto* changed = reinterpret_cast<XrEventDataSessionStateChanged*>(&event);
            _state = changed->state;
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
                }
            }
            else if (_state == XR_SESSION_STATE_STOPPING) {
                xrEndSession(_session);
                _sessionRunning = false;
                over = true;
                message = "the headset ended the VR view";
            }
            else if (_state == XR_SESSION_STATE_EXITING || _state == XR_SESSION_STATE_LOSS_PENDING) {
                _sessionRunning = false;
                over = true;
                message = "the headset ended the VR view";
            }
        }
        else if (event.type == XR_TYPE_EVENT_DATA_INSTANCE_LOSS_PENDING) {
            _sessionRunning = false;
            over = true;
            message = "the VR runtime is shutting down";
        }
        event = {XR_TYPE_EVENT_DATA_BUFFER};
    }
}

void Session::readHands(XrTime time, Hand hands[2])
{
    XrActiveActionSet active {_actionSet, XR_NULL_PATH};
    XrActionsSyncInfo sync {XR_TYPE_ACTIONS_SYNC_INFO};
    sync.countActiveActionSets = 1;
    sync.activeActionSets = &active;
    xrSyncActions(_session, &sync);

    bool reset = false;
    for (int hand = 0; hand < 2; ++hand) {
        hands[hand] = Hand {};
        _usingHands[hand] = false;
        // Tracked hands first: a pinch (thumb tip to index tip) holds, at the point between them.
        if (_handTrackers[hand] != XR_NULL_HANDLE) {
            XrHandJointLocationEXT joints[XR_HAND_JOINT_COUNT_EXT];
            XrHandJointLocationsEXT locations {XR_TYPE_HAND_JOINT_LOCATIONS_EXT};
            locations.jointCount = XR_HAND_JOINT_COUNT_EXT;
            locations.jointLocations = joints;
            XrHandJointsLocateInfoEXT info {XR_TYPE_HAND_JOINTS_LOCATE_INFO_EXT};
            info.baseSpace = _world;
            info.time = time;
            if (XR_SUCCEEDED(_locateHandJoints(_handTrackers[hand], &info, &locations)) && locations.isActive) {
                const auto& thumb = joints[XR_HAND_JOINT_THUMB_TIP_EXT];
                const auto& index = joints[XR_HAND_JOINT_INDEX_TIP_EXT];
                const auto& palm = joints[XR_HAND_JOINT_PALM_EXT];
                const XrSpaceLocationFlags valid = XR_SPACE_LOCATION_POSITION_VALID_BIT;
                if ((thumb.locationFlags & valid) && (index.locationFlags & valid) && (palm.locationFlags & valid)) {
                    Vec3 a = toVec(thumb.pose.position), b = toVec(index.pose.position);
                    hands[hand].tracked = true;
                    hands[hand].grabbing = _pinch[hand].update(length(b - a));
                    hands[hand].pose.position = (a + b) * 0.5;
                    hands[hand].pose.orientation = toQuat(palm.pose.orientation);
                    _usingHands[hand] = true;
                    continue;
                }
            }
        }
        // Controllers: the grip or the trigger holds, at the controller's grip.
        XrActionStateGetInfo get {XR_TYPE_ACTION_STATE_GET_INFO};
        get.action = _grabAction;
        get.subactionPath = _handPaths[hand];
        XrActionStateFloat grab {XR_TYPE_ACTION_STATE_FLOAT};
        xrGetActionStateFloat(_session, &get, &grab);
        XrSpaceLocation where {XR_TYPE_SPACE_LOCATION};
        if (_gripSpaces[hand] != XR_NULL_HANDLE && XR_SUCCEEDED(xrLocateSpace(_gripSpaces[hand], _world, time, &where))
            && (where.locationFlags & XR_SPACE_LOCATION_POSITION_VALID_BIT)
            && (where.locationFlags & XR_SPACE_LOCATION_ORIENTATION_VALID_BIT)) {
            hands[hand].tracked = true;
            hands[hand].grabbing = _squeeze[hand].update(grab.isActive ? grab.currentState : 0.0f);
            hands[hand].pose = toPose(where.pose);
        }
        get.action = _resetAction;
        XrActionStateBoolean pressed {XR_TYPE_ACTION_STATE_BOOLEAN};
        if (XR_SUCCEEDED(xrGetActionStateBoolean(_session, &get, &pressed)) && pressed.isActive && pressed.currentState) {
            reset = true;
        }
    }
    if (reset && !_resetWasDown) {
        _placed = false;  // placed again in front, at true size, this frame
    }
    _resetWasDown = reset;
}

void Session::renderEye(int eye, const XrView& view, uint32_t imageIndex)
{
    EyeTarget& t = _eyes[eye];
    GLint previous = 0;
    glGetIntegerv(GL_FRAMEBUFFER_BINDING, &previous);
    _gl.bindFramebuffer(GL_FRAMEBUFFER, t.framebuffer);
    _gl.framebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, t.images[imageIndex].image, 0);
    _gl.framebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_STENCIL_ATTACHMENT, GL_RENDERBUFFER, t.depth);
    if (_gl.checkFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE) {
        glViewport(0, 0, t.width, t.height);
        glDisable(GL_SCISSOR_TEST);
        glDepthMask(GL_TRUE);
        glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
        if (_blend == XR_ENVIRONMENT_BLEND_MODE_ALPHA_BLEND) {
            glClearColor(0.0f, 0.0f, 0.0f, 0.0f);  // see-through where nothing is drawn
        }
        else {
            glClearColor(0.02f, 0.02f, 0.03f, 1.0f);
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
        _render->apply(_root);

        if (eye == 0 && _wantSnapshot) {
            _shotW = t.width;
            _shotH = t.height;
            _shot.assign(size_t(t.width) * size_t(t.height) * 4, 0);
            glPixelStorei(GL_PACK_ALIGNMENT, 1);
            glReadPixels(0, 0, t.width, t.height, GL_RGBA, GL_UNSIGNED_BYTE, _shot.data());
            _wantSnapshot = false;
        }
    }
    _gl.framebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, 0, 0);
    _gl.bindFramebuffer(GL_FRAMEBUFFER, GLuint(previous));
}

bool Session::frame(std::string& message)
{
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

    std::vector<XrCompositionLayerBaseHeader*> layers;
    XrCompositionLayerProjection layer {XR_TYPE_COMPOSITION_LAYER_PROJECTION};
    XrCompositionLayerProjectionView projected[2] = {{XR_TYPE_COMPOSITION_LAYER_PROJECTION_VIEW},
                                                     {XR_TYPE_COMPOSITION_LAYER_PROJECTION_VIEW}};
    if (state.shouldRender) {
        XrSpaceLocation head {XR_TYPE_SPACE_LOCATION};
        bool headValid = XR_SUCCEEDED(xrLocateSpace(_head, _world, state.predictedDisplayTime, &head))
            && (head.locationFlags & XR_SPACE_LOCATION_POSITION_VALID_BIT);
        Hand hands[2];
        readHands(state.predictedDisplayTime, hands);
        if (!_placed && headValid) {
            placeInFront(toPose(head.pose));
        }
        if (_placed) {
            _grab.update(hands);
            applyModel();
        }
        if (headValid) {  // the light comes from the head, like the 3D view's headlight
            Vec3 d = rotate(toQuat(head.pose.orientation), Vec3 {0.2, -0.3, -1});
            _light->direction.setValue(float(d.x), float(d.y), float(d.z));
        }

        XrViewLocateInfo locate {XR_TYPE_VIEW_LOCATE_INFO};
        locate.viewConfigurationType = XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO;
        locate.displayTime = state.predictedDisplayTime;
        locate.space = _world;
        XrViewState viewState {XR_TYPE_VIEW_STATE};
        XrView views[2] = {{XR_TYPE_VIEW}, {XR_TYPE_VIEW}};
        uint32_t viewCount = 0;
        r = xrLocateViews(_session, &locate, &viewState, 2, &viewCount, views);
        bool viewsValid = XR_SUCCEEDED(r) && viewCount == 2
            && (viewState.viewStateFlags & XR_VIEW_STATE_POSITION_VALID_BIT)
            && (viewState.viewStateFlags & XR_VIEW_STATE_ORIENTATION_VALID_BIT);
        if (viewsValid) {
            for (int eye = 0; eye < 2; ++eye) {
                EyeTarget& t = _eyes[eye];
                uint32_t index = 0;
                XrSwapchainImageAcquireInfo acquire {XR_TYPE_SWAPCHAIN_IMAGE_ACQUIRE_INFO};
                xrAcquireSwapchainImage(t.swapchain, &acquire, &index);
                XrSwapchainImageWaitInfo wait {XR_TYPE_SWAPCHAIN_IMAGE_WAIT_INFO};
                wait.timeout = XR_INFINITE_DURATION;
                xrWaitSwapchainImage(t.swapchain, &wait);
                renderEye(eye, views[eye], index);
                XrSwapchainImageReleaseInfo release {XR_TYPE_SWAPCHAIN_IMAGE_RELEASE_INFO};
                xrReleaseSwapchainImage(t.swapchain, &release);
                projected[eye].pose = views[eye].pose;
                projected[eye].fov = views[eye].fov;
                projected[eye].subImage.swapchain = t.swapchain;
                projected[eye].subImage.imageRect.offset = {0, 0};
                projected[eye].subImage.imageRect.extent = {t.width, t.height};
            }
            layer.space = _world;
            layer.viewCount = 2;
            layer.views = projected;
            if (_blend == XR_ENVIRONMENT_BLEND_MODE_ALPHA_BLEND) {
                layer.layerFlags = XR_COMPOSITION_LAYER_BLEND_TEXTURE_SOURCE_ALPHA_BIT;
            }
            layers.push_back(reinterpret_cast<XrCompositionLayerBaseHeader*>(&layer));
        }
    }
    XrFrameEndInfo end {XR_TYPE_FRAME_END_INFO};
    end.displayTime = state.predictedDisplayTime;
    end.environmentBlendMode = _blend;
    end.layerCount = uint32_t(layers.size());
    end.layers = layers.data();
    r = xrEndFrame(_session, &end);
    if (XR_FAILED(r)) {
        message = "xrEndFrame failed: " + resultText(_instance, r);
        over = true;
        return false;
    }
    return true;
}

void Session::destroy()
{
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
    }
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
    if (_root != nullptr) {
        _root->unref();
        _root = nullptr;
    }
    if (_scene != nullptr) {
        _scene->unref();
        _scene = nullptr;
    }
}

std::string Session::status() const
{
    std::ostringstream s;
    double scale = _grab.model.scale;
    if (scale == 1.0) {
        s << "true size (1:1)";
    }
    else {
        s.precision(scale < 10 ? 2 : 3);
        s << scale << "x true size";
    }
    s << "; " << (_sessionRunning ? "showing" : "waiting for the headset");
    int holding = _grab.handsHolding();
    if (holding) {
        s << "; held with " << holding << (holding == 1 ? " hand" : " hands");
    }
    if (_usingHands[0] || _usingHands[1]) {
        s << "; hands tracked";
    }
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
    uint32_t count = 0;
    XrResult r = xrEnumerateInstanceExtensionProperties(nullptr, 0, &count, nullptr);
    if (XR_FAILED(r)) {
        message = "no VR runtime is active. Start Virtual Desktop's streamer (OpenXR runtime: VDXR), SteamVR or Meta's PC app, connect the headset, and try again.";
        return false;
    }
    XrInstance instance = XR_NULL_HANDLE;
    XrInstanceCreateInfo info {XR_TYPE_INSTANCE_CREATE_INFO};
    std::strncpy(info.applicationInfo.applicationName, "Fission 180 (probe)", XR_MAX_APPLICATION_NAME_SIZE - 1);
    info.applicationInfo.apiVersion = XR_API_VERSION_1_0;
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

bool VrView::start(SoNode* scene, unsigned int cacheContext, std::string& message)
{
    stop();
    if (scene == nullptr) {
        message = "nothing to show (no scene)";
        return false;
    }
    _session = new Session;
    bool ok = false;
    try {
        ok = _session->create(scene, cacheContext, message);
    }
    catch (const std::exception& e) {
        message = std::string("starting VR: ") + e.what();
    }
    catch (...) {
        message = "starting VR: unknown error";
    }
    if (!ok) {
        delete _session;
        _session = nullptr;
    }
    return ok;
}

bool VrView::frame(std::string& message)
{
    if (_session == nullptr) {
        message = "VR is not running";
        return false;
    }
    try {
        return _session->frame(message);
    }
    catch (const std::exception& e) {
        message = std::string("VR frame: ") + e.what();
    }
    catch (...) {
        message = "VR frame: unknown error";
    }
    _session->over = true;
    return false;
}

void VrView::stop()
{
    if (_session != nullptr) {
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
bool VrView::start(SoNode*, unsigned int, std::string& message)
{
    message = Unsupported;
    return false;
}
bool VrView::frame(std::string& message)
{
    message = Unsupported;
    return false;
}
void VrView::stop()
{}
bool VrView::running() const
{
    return false;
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
