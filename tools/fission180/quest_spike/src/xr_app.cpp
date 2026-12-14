// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 Quest spike (W1): see xr_app.h. Compiled with f180_gl_names.h (gl4es' names).
#include "xr_app.h"

#include "f180_gles.h"
#include "spike_scene.h"
#include "xr_math.h"

#include <EGL/egl.h>
#include <EGL/eglext.h>
#define GL_GLEXT_PROTOTYPES 1
#include <GL/gl.h>
#include <GL/glext.h>

#ifdef __ANDROID__
#include <android/log.h>
#include <jni.h>
#define XR_USE_PLATFORM_ANDROID
#else
#define XR_USE_PLATFORM_EGL
#endif
#define XR_USE_GRAPHICS_API_OPENGL_ES
#include <openxr/openxr.h>
#include <openxr/openxr_platform.h>

#include <Inventor/SbRotation.h>
#include <Inventor/elements/SoGLCacheContextElement.h>
#include <Inventor/nodes/SoAsciiText.h>
#include <Inventor/nodes/SoCube.h>
#include <Inventor/nodes/SoFont.h>
#include <Inventor/nodes/SoLightModel.h>
#include <Inventor/nodes/SoMaterial.h>
#include <Inventor/nodes/SoSeparator.h>
#include <Inventor/nodes/SoSwitch.h>
#include <Inventor/nodes/SoTransform.h>

#include <dirent.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <sstream>

#ifndef GL_DEPTH_ATTACHMENT
#define GL_DEPTH_ATTACHMENT 0x8D00
#endif
#ifndef GL_STENCIL_ATTACHMENT
#define GL_STENCIL_ATTACHMENT 0x8D20
#endif

namespace f180
{

using Fission180XR::Pose;
using Fission180XR::Quat;
using Fission180XR::Vec3;

void log(const char* format, ...)
{
    char buf[1024];
    va_list args;
    va_start(args, format);
    std::vsnprintf(buf, sizeof(buf), format, args);
    va_end(args);
#ifdef __ANDROID__
    __android_log_print(ANDROID_LOG_INFO, "Fission180", "[Fission 180] %s", buf);
#else
    std::printf("[Fission 180] %s\n", buf);
    std::fflush(stdout);
#endif
}

namespace
{

using Clock = std::chrono::steady_clock;

std::string xrResult(XrInstance instance, XrResult r)
{
    char text[XR_MAX_RESULT_STRING_SIZE] = {0};
    if (instance != XR_NULL_HANDLE) {
        xrResultToString(instance, r, text);
    }
    if (text[0] == 0) {
        std::snprintf(text, sizeof(text), "%d", int(r));
    }
    return text;
}

Vec3 toVec(const XrVector3f& v)
{
    return {v.x, v.y, v.z};
}
Quat toQuat(const XrQuaternionf& q)
{
    return {q.x, q.y, q.z, q.w};
}

struct EyeTarget
{
    XrSwapchain swapchain = XR_NULL_HANDLE;
    int width = 0, height = 0;
    std::vector<XrSwapchainImageOpenGLESKHR> images;
    unsigned int fbo = 0, depth = 0;
};

struct Hand
{
    XrPath path = XR_NULL_PATH;
    XrSpace grip = XR_NULL_HANDLE;
    bool valid = false;
    Pose pose;
    float squeeze = 0;
};

struct Stats
{
    long frames = 0, late = 0, windowFrames = 0;
    double windowStart = 0;
    std::vector<double> eyeMs, frameMs;
    double fps = 0, eyeAvg = 0, eyeP95 = 0, frameAvg = 0, frameP95 = 0;
};

double percentile(std::vector<double> v, double p)
{
    if (v.empty()) {
        return 0;
    }
    std::sort(v.begin(), v.end());
    return v[std::min(v.size() - 1, size_t(p * double(v.size())))];
}

}  // namespace

struct XrApp::Impl
{
    XrPlatform platform;
    // EGL
    EGLDisplay display = EGL_NO_DISPLAY;
    EGLConfig config = nullptr;
    EGLContext context = EGL_NO_CONTEXT;
    EGLSurface surface = EGL_NO_SURFACE;
    // OpenXR
    XrInstance instance = XR_NULL_HANDLE;
    XrSystemId system = XR_NULL_SYSTEM_ID;
    XrSession session = XR_NULL_HANDLE;
    XrSessionState state = XR_SESSION_STATE_UNKNOWN;
    bool running = false;
    XrSpace world = XR_NULL_HANDLE, head = XR_NULL_HANDLE;
    EyeTarget eyes[2];
    int64_t format = 0;
    bool srgbControl = false;
    XrActionSet actionSet = XR_NULL_HANDLE;
    XrAction gripPose = XR_NULL_HANDLE, squeeze = XR_NULL_HANDLE, buttonA = XR_NULL_HANDLE, buttonB = XR_NULL_HANDLE,
             buttonX = XR_NULL_HANDLE, buttonY = XR_NULL_HANDLE;
    Hand hands[2];
    bool prevA = false, prevB = false, prevX = false, prevY = false;
    // Passthrough (XR_FB_passthrough)
    bool hasPassthrough = false, passthroughOn = false;
    XrPassthroughFB passthrough = XR_NULL_HANDLE;
    XrPassthroughLayerFB passthroughLayer = XR_NULL_HANDLE;
    PFN_xrCreatePassthroughFB createPassthrough = nullptr;
    PFN_xrCreatePassthroughLayerFB createPassthroughLayer = nullptr;
    PFN_xrPassthroughStartFB passthroughStart = nullptr;
    PFN_xrPassthroughLayerResumeFB layerResume = nullptr;
    PFN_xrPassthroughLayerPauseFB layerPause = nullptr;
    // Coin
    Scenes scenes;
    int current = 0;
    Renderer* renderer = nullptr;
    SoSeparator* room = nullptr;
    SoTransform* designXf = nullptr;
    SoSwitch* designSwitch = nullptr;
    SoTransform* handXf[2] = {nullptr, nullptr};
    SoSwitch* handSwitch[2] = {nullptr, nullptr};
    SoTransform* hudXf = nullptr;
    SoAsciiText* hudText = nullptr;
    // The design: where it is (room metres), how it is turned, how big (1 = true size)
    Vec3 designPos;
    Quat designRot;
    double designScale = 1.0;
    bool placed = false;
    // Grabs
    int grabbing = 0;  // hands holding: bit 0 left, bit 1 right
    Vec3 grabRelPos;
    Quat grabRelRot;
    double twoDist0 = 1, twoScale0 = 1;
    Vec3 twoMid0, twoVec0, twoPos0;
    Quat twoRot0;
    // Numbers
    Stats stats;
    XrTime lastDisplayTime = 0;
    std::string glInfo, runtimeInfo;
    double hudUpdated = -1;
    // Linux check
    std::vector<unsigned char> lastLeft;
    int lastLeftW = 0, lastLeftH = 0;

    double now() const
    {
        return std::chrono::duration<double>(Clock::now().time_since_epoch()).count();
    }

    bool fail(std::string& message, const char* what, XrResult r)
    {
        message = std::string(what) + " failed: " + xrResult(instance, r);
        return false;
    }

    bool startEgl(std::string& message)
    {
#ifdef __ANDROID__
        display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
#else
        auto getPlatformDisplay =
            reinterpret_cast<PFNEGLGETPLATFORMDISPLAYEXTPROC>(eglGetProcAddress("eglGetPlatformDisplayEXT"));
        display = getPlatformDisplay ? getPlatformDisplay(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, nullptr)
                                     : eglGetDisplay(EGL_DEFAULT_DISPLAY);
#endif
        if (display == EGL_NO_DISPLAY || !eglInitialize(display, nullptr, nullptr)) {
            message = "no EGL display";
            return false;
        }
        eglBindAPI(EGL_OPENGL_ES_API);
        const EGLint configAttribs[] = {EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT, EGL_SURFACE_TYPE, EGL_PBUFFER_BIT,
                                        EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8,
                                        EGL_DEPTH_SIZE, 0, EGL_NONE};
        EGLint found = 0;
        if (!eglChooseConfig(display, configAttribs, &config, 1, &found) || found == 0) {
            message = "no EGL configuration for OpenGL ES 3";
            return false;
        }
        const EGLint contextAttribs[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE};
        context = eglCreateContext(display, config, EGL_NO_CONTEXT, contextAttribs);
        if (context == EGL_NO_CONTEXT) {
            message = "cannot create an OpenGL ES 3 context";
            return false;
        }
        // (a tiny pbuffer: every picture goes to OpenXR's images, never to this surface)
        const EGLint pbufferAttribs[] = {EGL_WIDTH, 16, EGL_HEIGHT, 16, EGL_NONE};
        surface = eglCreatePbufferSurface(display, config, pbufferAttribs);
        if (!eglMakeCurrent(display, surface, surface, context)) {
            message = "cannot make the OpenGL ES context current";
            return false;
        }
        if (!startGl4es(16, 16, message)) {
            return false;
        }
        RealGles& gl = real();
        glInfo = std::string(reinterpret_cast<const char*>(gl.getString(kVersion))) + " / "
            + reinterpret_cast<const char*>(gl.getString(kRenderer)) + "; gl4es: " + gl4esVersion();
        srgbControl = gl.hasExtension("GL_EXT_sRGB_write_control");
        log("OpenGL ES: %s", glInfo.c_str());
        return true;
    }

    bool startInstance(std::string& message)
    {
#ifdef __ANDROID__
        PFN_xrInitializeLoaderKHR initLoader = nullptr;
        xrGetInstanceProcAddr(XR_NULL_HANDLE, "xrInitializeLoaderKHR",
                              reinterpret_cast<PFN_xrVoidFunction*>(&initLoader));
        if (initLoader != nullptr) {
            XrLoaderInitInfoAndroidKHR init {XR_TYPE_LOADER_INIT_INFO_ANDROID_KHR};
            init.applicationVM = platform.javaVm;
            init.applicationContext = platform.activity;
            initLoader(reinterpret_cast<const XrLoaderInitInfoBaseHeaderKHR*>(&init));
        }
#endif
        uint32_t count = 0;
        xrEnumerateInstanceExtensionProperties(nullptr, 0, &count, nullptr);
        std::vector<XrExtensionProperties> props(count, {XR_TYPE_EXTENSION_PROPERTIES});
        xrEnumerateInstanceExtensionProperties(nullptr, count, &count, props.data());
        auto has = [&](const char* name) {
            for (const auto& p : props) {
                if (std::strcmp(p.extensionName, name) == 0) {
                    return true;
                }
            }
            return false;
        };
        std::vector<const char*> enable;
        if (!has(XR_KHR_OPENGL_ES_ENABLE_EXTENSION_NAME)) {
            message = "the VR runtime cannot take OpenGL ES pictures (no XR_KHR_opengl_es_enable)";
            return false;
        }
        enable.push_back(XR_KHR_OPENGL_ES_ENABLE_EXTENSION_NAME);
#ifdef __ANDROID__
        enable.push_back(XR_KHR_ANDROID_CREATE_INSTANCE_EXTENSION_NAME);
#else
        if (!has(XR_MNDX_EGL_ENABLE_EXTENSION_NAME)) {
            message = "the VR runtime has no XR_MNDX_egl_enable";
            return false;
        }
        enable.push_back(XR_MNDX_EGL_ENABLE_EXTENSION_NAME);
#endif
        hasPassthrough = has(XR_FB_PASSTHROUGH_EXTENSION_NAME);
        if (hasPassthrough) {
            enable.push_back(XR_FB_PASSTHROUGH_EXTENSION_NAME);
        }
        XrInstanceCreateInfo info {XR_TYPE_INSTANCE_CREATE_INFO};
#ifdef __ANDROID__
        XrInstanceCreateInfoAndroidKHR android {XR_TYPE_INSTANCE_CREATE_INFO_ANDROID_KHR};
        android.applicationVM = platform.javaVm;
        android.applicationActivity = platform.activity;
        info.next = &android;
#endif
        std::strncpy(info.applicationInfo.applicationName, "Fission 180 Quest test", XR_MAX_APPLICATION_NAME_SIZE - 1);
        info.applicationInfo.applicationVersion = 1;
        std::strncpy(info.applicationInfo.engineName, "Fission 180 (Coin + gl4es)", XR_MAX_ENGINE_NAME_SIZE - 1);
        info.applicationInfo.apiVersion = XR_API_VERSION_1_0;
        info.enabledExtensionCount = uint32_t(enable.size());
        info.enabledExtensionNames = enable.data();
        XrResult r = xrCreateInstance(&info, &instance);
        if (XR_FAILED(r)) {
            return fail(message, "starting OpenXR (xrCreateInstance)", r);
        }
        XrInstanceProperties ip {XR_TYPE_INSTANCE_PROPERTIES};
        xrGetInstanceProperties(instance, &ip);
        char version[64];
        std::snprintf(version, sizeof(version), " %u.%u.%u", XR_VERSION_MAJOR(ip.runtimeVersion),
                      XR_VERSION_MINOR(ip.runtimeVersion), XR_VERSION_PATCH(ip.runtimeVersion));
        runtimeInfo = std::string(ip.runtimeName) + version;
        log("OpenXR runtime: %s; passthrough: %s", runtimeInfo.c_str(), hasPassthrough ? "yes" : "no");
        XrSystemGetInfo sys {XR_TYPE_SYSTEM_GET_INFO};
        sys.formFactor = XR_FORM_FACTOR_HEAD_MOUNTED_DISPLAY;
        r = xrGetSystem(instance, &sys, &system);
        if (XR_FAILED(r)) {
            return fail(message, "finding the headset (xrGetSystem)", r);
        }
        return true;
    }

    bool startSession(std::string& message)
    {
        PFN_xrGetOpenGLESGraphicsRequirementsKHR requirements = nullptr;
        xrGetInstanceProcAddr(instance, "xrGetOpenGLESGraphicsRequirementsKHR",
                              reinterpret_cast<PFN_xrVoidFunction*>(&requirements));
        XrGraphicsRequirementsOpenGLESKHR req {XR_TYPE_GRAPHICS_REQUIREMENTS_OPENGL_ES_KHR};
        if (requirements != nullptr) {
            requirements(instance, system, &req);  // (must be asked before the session, says the spec)
        }
        XrSessionCreateInfo info {XR_TYPE_SESSION_CREATE_INFO};
#ifdef __ANDROID__
        XrGraphicsBindingOpenGLESAndroidKHR binding {XR_TYPE_GRAPHICS_BINDING_OPENGL_ES_ANDROID_KHR};
        binding.display = display;
        binding.config = config;
        binding.context = context;
#else
        XrGraphicsBindingEGLMNDX binding {XR_TYPE_GRAPHICS_BINDING_EGL_MNDX};
        binding.getProcAddress = reinterpret_cast<PFN_xrEglGetProcAddressMNDX>(eglGetProcAddress);
        binding.display = display;
        binding.config = config;
        binding.context = context;
#endif
        info.next = &binding;
        info.systemId = system;
        XrResult r = xrCreateSession(instance, &info, &session);
        if (XR_FAILED(r)) {
            return fail(message, "starting the VR session (xrCreateSession)", r);
        }
        XrReferenceSpaceCreateInfo space {XR_TYPE_REFERENCE_SPACE_CREATE_INFO};
        space.poseInReferenceSpace.orientation.w = 1;
        space.referenceSpaceType = XR_REFERENCE_SPACE_TYPE_LOCAL;
        r = xrCreateReferenceSpace(session, &space, &world);
        if (XR_FAILED(r)) {
            return fail(message, "xrCreateReferenceSpace (local)", r);
        }
        space.referenceSpaceType = XR_REFERENCE_SPACE_TYPE_VIEW;
        xrCreateReferenceSpace(session, &space, &head);
        return true;
    }

    bool startSwapchains(std::string& message)
    {
        uint32_t viewCount = 0;
        xrEnumerateViewConfigurationViews(instance, system, XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO, 0, &viewCount,
                                          nullptr);
        std::vector<XrViewConfigurationView> views(viewCount, {XR_TYPE_VIEW_CONFIGURATION_VIEW});
        xrEnumerateViewConfigurationViews(instance, system, XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO, viewCount,
                                          &viewCount, views.data());
        if (viewCount != 2) {
            message = "the headset does not have two eyes";
            return false;
        }
        uint32_t formatCount = 0;
        xrEnumerateSwapchainFormats(session, 0, &formatCount, nullptr);
        std::vector<int64_t> formats(formatCount);
        xrEnumerateSwapchainFormats(session, formatCount, &formatCount, formats.data());
        format = formats.empty() ? int64_t(kRgba8) : formats[0];
        // sRGB when its encoding can be switched off (Coin's colours are already display colours);
        // otherwise plain RGBA8.
        std::vector<int64_t> preferred;
        if (srgbControl) {
            preferred.push_back(int64_t(kSrgb8Alpha8));
        }
        preferred.push_back(int64_t(kRgba8));
        for (int64_t want : preferred) {
            if (std::find(formats.begin(), formats.end(), want) != formats.end()) {
                format = want;
                break;
            }
        }
        for (int eye = 0; eye < 2; ++eye) {
            EyeTarget& t = eyes[eye];
            t.width = int(views[size_t(eye)].recommendedImageRectWidth);
            t.height = int(views[size_t(eye)].recommendedImageRectHeight);
            XrSwapchainCreateInfo sc {XR_TYPE_SWAPCHAIN_CREATE_INFO};
            sc.usageFlags = XR_SWAPCHAIN_USAGE_COLOR_ATTACHMENT_BIT | XR_SWAPCHAIN_USAGE_SAMPLED_BIT;
            sc.format = format;
            sc.sampleCount = 1;
            sc.width = uint32_t(t.width);
            sc.height = uint32_t(t.height);
            sc.faceCount = 1;
            sc.arraySize = 1;
            sc.mipCount = 1;
            XrResult r = xrCreateSwapchain(session, &sc, &t.swapchain);
            if (XR_FAILED(r)) {
                return fail(message, "creating the eye pictures (xrCreateSwapchain)", r);
            }
            uint32_t n = 0;
            xrEnumerateSwapchainImages(t.swapchain, 0, &n, nullptr);
            t.images.assign(n, {XR_TYPE_SWAPCHAIN_IMAGE_OPENGL_ES_KHR});
            xrEnumerateSwapchainImages(t.swapchain, n, &n,
                                       reinterpret_cast<XrSwapchainImageBaseHeader*>(t.images.data()));
            // The framebuffer and depth buffer are gl4es' (it tracks them); the colour picture is
            // attached per frame with the real call.
            glGenFramebuffers(1, &t.fbo);
            glGenRenderbuffers(1, &t.depth);
            glBindRenderbuffer(GL_RENDERBUFFER, t.depth);
            glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH24_STENCIL8, t.width, t.height);
            glBindFramebuffer(GL_FRAMEBUFFER, t.fbo);
            glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, t.depth);
            glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_STENCIL_ATTACHMENT, GL_RENDERBUFFER, t.depth);
        }
        log("eyes: %d x %d, %u images each, format 0x%llx (%s), sRGB write control: %s", eyes[0].width, eyes[0].height,
            unsigned(eyes[0].images.size()), (long long)format,
            format == int64_t(kSrgb8Alpha8) ? "sRGB, encoding off" : "RGBA8", srgbControl ? "yes" : "no");
        return true;
    }

    XrPath path(const char* text)
    {
        XrPath p = XR_NULL_PATH;
        xrStringToPath(instance, text, &p);
        return p;
    }

    bool startActions(std::string& message)
    {
        XrActionSetCreateInfo setInfo {XR_TYPE_ACTION_SET_CREATE_INFO};
        std::strcpy(setInfo.actionSetName, "fission180");
        std::strcpy(setInfo.localizedActionSetName, "Fission 180");
        XrResult r = xrCreateActionSet(instance, &setInfo, &actionSet);
        if (XR_FAILED(r)) {
            return fail(message, "xrCreateActionSet", r);
        }
        hands[0].path = path("/user/hand/left");
        hands[1].path = path("/user/hand/right");
        XrPath both[2] = {hands[0].path, hands[1].path};
        auto make = [&](XrAction& out, const char* name, XrActionType type, bool perHand) {
            XrActionCreateInfo info {XR_TYPE_ACTION_CREATE_INFO};
            std::strcpy(info.actionName, name);
            std::strcpy(info.localizedActionName, name);
            info.actionType = type;
            if (perHand) {
                info.countSubactionPaths = 2;
                info.subactionPaths = both;
            }
            return XR_SUCCEEDED(xrCreateAction(actionSet, &info, &out));
        };
        bool ok = make(gripPose, "grip_pose", XR_ACTION_TYPE_POSE_INPUT, true)
            && make(squeeze, "squeeze", XR_ACTION_TYPE_FLOAT_INPUT, true)
            && make(buttonA, "button_a", XR_ACTION_TYPE_BOOLEAN_INPUT, false)
            && make(buttonB, "button_b", XR_ACTION_TYPE_BOOLEAN_INPUT, false)
            && make(buttonX, "button_x", XR_ACTION_TYPE_BOOLEAN_INPUT, false)
            && make(buttonY, "button_y", XR_ACTION_TYPE_BOOLEAN_INPUT, false);
        if (!ok) {
            message = "creating the controller actions failed";
            return false;
        }
        std::vector<XrActionSuggestedBinding> touch = {
            {gripPose, path("/user/hand/left/input/grip/pose")}, {gripPose, path("/user/hand/right/input/grip/pose")},
            {squeeze, path("/user/hand/left/input/squeeze/value")}, {squeeze, path("/user/hand/right/input/squeeze/value")},
            {buttonA, path("/user/hand/right/input/a/click")}, {buttonB, path("/user/hand/right/input/b/click")},
            {buttonX, path("/user/hand/left/input/x/click")}, {buttonY, path("/user/hand/left/input/y/click")}};
        XrInteractionProfileSuggestedBinding suggest {XR_TYPE_INTERACTION_PROFILE_SUGGESTED_BINDING};
        suggest.interactionProfile = path("/interaction_profiles/oculus/touch_controller");
        suggest.countSuggestedBindings = uint32_t(touch.size());
        suggest.suggestedBindings = touch.data();
        r = xrSuggestInteractionProfileBindings(instance, &suggest);
        if (XR_FAILED(r)) {
            log("Touch controller bindings refused: %s", xrResult(instance, r).c_str());
        }
        std::vector<XrActionSuggestedBinding> simple = {
            {gripPose, path("/user/hand/left/input/grip/pose")}, {gripPose, path("/user/hand/right/input/grip/pose")},
            {squeeze, path("/user/hand/left/input/select/click")}, {squeeze, path("/user/hand/right/input/select/click")},
            {buttonA, path("/user/hand/right/input/menu/click")}};
        suggest.interactionProfile = path("/interaction_profiles/khr/simple_controller");
        suggest.countSuggestedBindings = uint32_t(simple.size());
        suggest.suggestedBindings = simple.data();
        xrSuggestInteractionProfileBindings(instance, &suggest);
        for (Hand& h : hands) {
            XrActionSpaceCreateInfo info {XR_TYPE_ACTION_SPACE_CREATE_INFO};
            info.action = gripPose;
            info.subactionPath = h.path;
            info.poseInActionSpace.orientation.w = 1;
            xrCreateActionSpace(session, &info, &h.grip);
        }
        XrSessionActionSetsAttachInfo attach {XR_TYPE_SESSION_ACTION_SETS_ATTACH_INFO};
        attach.countActionSets = 1;
        attach.actionSets = &actionSet;
        r = xrAttachSessionActionSets(session, &attach);
        if (XR_FAILED(r)) {
            return fail(message, "xrAttachSessionActionSets", r);
        }
        return true;
    }

    void startPassthrough()
    {
        if (!hasPassthrough) {
            return;
        }
        xrGetInstanceProcAddr(instance, "xrCreatePassthroughFB", reinterpret_cast<PFN_xrVoidFunction*>(&createPassthrough));
        xrGetInstanceProcAddr(instance, "xrCreatePassthroughLayerFB",
                              reinterpret_cast<PFN_xrVoidFunction*>(&createPassthroughLayer));
        xrGetInstanceProcAddr(instance, "xrPassthroughStartFB", reinterpret_cast<PFN_xrVoidFunction*>(&passthroughStart));
        xrGetInstanceProcAddr(instance, "xrPassthroughLayerResumeFB", reinterpret_cast<PFN_xrVoidFunction*>(&layerResume));
        xrGetInstanceProcAddr(instance, "xrPassthroughLayerPauseFB", reinterpret_cast<PFN_xrVoidFunction*>(&layerPause));
        if (!createPassthrough || !createPassthroughLayer || !passthroughStart || !layerResume || !layerPause) {
            hasPassthrough = false;
            return;
        }
        XrPassthroughCreateInfoFB info {XR_TYPE_PASSTHROUGH_CREATE_INFO_FB};
        info.flags = XR_PASSTHROUGH_IS_RUNNING_AT_CREATION_BIT_FB;
        XrResult r = createPassthrough(session, &info, &passthrough);
        if (XR_FAILED(r)) {
            log("passthrough refused: %s", xrResult(instance, r).c_str());
            hasPassthrough = false;
            return;
        }
        XrPassthroughLayerCreateInfoFB layer {XR_TYPE_PASSTHROUGH_LAYER_CREATE_INFO_FB};
        layer.passthrough = passthrough;
        layer.flags = XR_PASSTHROUGH_IS_RUNNING_AT_CREATION_BIT_FB;
        layer.purpose = XR_PASSTHROUGH_LAYER_PURPOSE_RECONSTRUCTION_FB;
        r = createPassthroughLayer(session, &layer, &passthroughLayer);
        if (XR_FAILED(r)) {
            log("passthrough layer refused: %s", xrResult(instance, r).c_str());
            hasPassthrough = false;
            return;
        }
        passthroughOn = true;
    }

    void buildRoom()
    {
        room = new SoSeparator;
        room->ref();
        // The design: true size, CAD's Z up as the room's up.
        SoSeparator* design = new SoSeparator;
        designXf = new SoTransform;
        designSwitch = new SoSwitch;
        for (int i = 0; i < scenes.count(); ++i) {
            designSwitch->addChild(scenes.scene(i));
        }
        designSwitch->whichChild = scenes.count() > 0 ? 0 : SO_SWITCH_NONE;
        design->addChild(designXf);
        design->addChild(designSwitch);
        room->addChild(design);
        // The controllers: a small bar each, where they are.
        for (int h = 0; h < 2; ++h) {
            SoSeparator* s = new SoSeparator;
            handSwitch[h] = new SoSwitch;
            handXf[h] = new SoTransform;
            SoMaterial* m = new SoMaterial;
            m->diffuseColor.setValue(h == 0 ? 0.2f : 0.9f, 0.6f, h == 0 ? 0.9f : 0.2f);
            SoCube* bar = new SoCube;
            bar->width = 0.025f;
            bar->height = 0.025f;
            bar->depth = 0.10f;
            s->addChild(handXf[h]);
            s->addChild(m);
            s->addChild(bar);
            handSwitch[h]->addChild(s);
            room->addChild(handSwitch[h]);
        }
        // The numbers, above the left controller.
        SoSeparator* hud = new SoSeparator;
        hudXf = new SoTransform;
        SoLightModel* flat = new SoLightModel;
        flat->model = SoLightModel::BASE_COLOR;
        SoMaterial* hm = new SoMaterial;
        hm->diffuseColor.setValue(0.35f, 0.85f, 1.0f);
        SoFont* font = new SoFont;
        font->size = 0.010f;
        hudText = new SoAsciiText;
        hud->addChild(hudXf);
        hud->addChild(flat);
        hud->addChild(hm);
        hud->addChild(font);
        hud->addChild(hudText);
        room->addChild(hud);
    }

    void loadScenes()
    {
        std::string message;
        for (const auto& s : platform.bundledScenes) {
            if (!scenes.addBuffer(s.first, s.second, message)) {
                log("%s", message.c_str());
            }
        }
        std::string dir = platform.filesDir + "/scenes";
        if (DIR* d = opendir(dir.c_str())) {
            while (dirent* e = readdir(d)) {
                std::string n = e->d_name;
                if (n.size() > 3 && n.substr(n.size() - 3) == ".iv" && !scenes.addFile(dir + "/" + n, message)) {
                    log("%s", message.c_str());
                }
            }
            closedir(d);
        }
        for (int i = 0; i < scenes.count(); ++i) {
            const SceneInfo& s = scenes.info(i);
            log("design %d: %s, %d triangles, %d lines, %d points", i, s.name.c_str(), s.triangles, s.lines, s.points);
        }
    }

    // Where the design is drawn: p_room = position + rotation * (scale * 0.001 * standUp * (p_mm - centre)).
    void updateDesignTransform()
    {
        if (scenes.count() == 0) {
            return;
        }
        SbVec3f c = scenes.info(current).box.getCenter();
        Quat standUp = Fission180XR::axisAngle({1, 0, 0}, -3.14159265358979323846 / 2);
        Quat r = designRot * standUp;
        float k = float(0.001 * designScale);
        designXf->center.setValue(c);
        designXf->translation.setValue(float(designPos.x) - c[0], float(designPos.y) - c[1], float(designPos.z) - c[2]);
        designXf->rotation.setValue(float(r.x), float(r.y), float(r.z), float(r.w));
        designXf->scaleFactor.setValue(k, k, k);
    }

    void placeInFront(const Pose& headPose)
    {
        Vec3 forward = Fission180XR::rotate(headPose.orientation, {0, 0, -1});
        forward.y = 0;
        forward = Fission180XR::normalized(forward);
        if (Fission180XR::length(forward) < 0.5) {
            forward = {0, 0, -1};
        }
        designPos = headPose.position + forward * platform.startDistance + Vec3 {0, -0.15, 0};
        // turned to face the head (yaw only)
        double yaw = std::atan2(-forward.x, -forward.z);
        designRot = Fission180XR::axisAngle({0, 1, 0}, yaw);
        designScale = platform.startScale;
        placed = true;
        updateDesignTransform();
    }

    bool readBool(XrAction a)
    {
        XrActionStateGetInfo get {XR_TYPE_ACTION_STATE_GET_INFO};
        get.action = a;
        XrActionStateBoolean s {XR_TYPE_ACTION_STATE_BOOLEAN};
        return XR_SUCCEEDED(xrGetActionStateBoolean(session, &get, &s)) && s.isActive && s.currentState;
    }

    void readInput(XrTime time, const Pose& headPose)
    {
        XrActiveActionSet active {actionSet, XR_NULL_PATH};
        XrActionsSyncInfo sync {XR_TYPE_ACTIONS_SYNC_INFO};
        sync.countActiveActionSets = 1;
        sync.activeActionSets = &active;
        xrSyncActions(session, &sync);
        for (int h = 0; h < 2; ++h) {
            Hand& hand = hands[h];
            XrSpaceLocation loc {XR_TYPE_SPACE_LOCATION};
            hand.valid = XR_SUCCEEDED(xrLocateSpace(hand.grip, world, time, &loc))
                && (loc.locationFlags & XR_SPACE_LOCATION_POSITION_VALID_BIT)
                && (loc.locationFlags & XR_SPACE_LOCATION_ORIENTATION_VALID_BIT);
            if (hand.valid) {
                hand.pose.position = toVec(loc.pose.position);
                hand.pose.orientation = toQuat(loc.pose.orientation);
            }
            XrActionStateGetInfo get {XR_TYPE_ACTION_STATE_GET_INFO};
            get.action = squeeze;
            get.subactionPath = hand.path;
            XrActionStateFloat s {XR_TYPE_ACTION_STATE_FLOAT};
            hand.squeeze = (XR_SUCCEEDED(xrGetActionStateFloat(session, &get, &s)) && s.isActive) ? s.currentState : 0.f;
            handSwitch[h]->whichChild = hand.valid ? 0 : SO_SWITCH_NONE;
            if (hand.valid) {
                const Pose& p = hand.pose;
                handXf[h]->translation.setValue(float(p.position.x), float(p.position.y), float(p.position.z));
                handXf[h]->rotation.setValue(float(p.orientation.x), float(p.orientation.y), float(p.orientation.z),
                                             float(p.orientation.w));
            }
        }
        // Buttons: on press.
        bool a = readBool(buttonA), b = readBool(buttonB), x = readBool(buttonX), y = readBool(buttonY);
        if (a && !prevA && scenes.count() > 0) {
            showScene((current + 1) % scenes.count());
        }
        if (x && !prevX && scenes.count() > 0) {
            showScene((current + scenes.count() - 1) % scenes.count());
        }
        if (y && !prevY) {
            placeInFront(headPose);
        }
        if (b && !prevB && hasPassthrough) {
            passthroughOn = !passthroughOn;
            (passthroughOn ? layerResume : layerPause)(passthroughLayer);
            log("passthrough %s", passthroughOn ? "on" : "off");
        }
        prevA = a;
        prevB = b;
        prevX = x;
        prevY = y;
        updateGrab();
    }

    void showScene(int i)
    {
        current = i;
        designSwitch->whichChild = i;
        updateDesignTransform();
        log("showing %s", scenes.info(i).name.c_str());
    }

    void updateGrab()
    {
        int now = 0;
        for (int h = 0; h < 2; ++h) {
            if (hands[h].valid && hands[h].squeeze > 0.5f) {
                now |= 1 << h;
            }
        }
        if (now != grabbing) {
            // A hand joined or let go: start again from where things are.
            if (now == 1 || now == 2) {
                const Pose& p = hands[now == 1 ? 0 : 1].pose;
                Quat inv = Fission180XR::conjugate(p.orientation);
                grabRelPos = Fission180XR::rotate(inv, designPos - p.position);
                grabRelRot = inv * designRot;
            }
            else if (now == 3) {
                Vec3 l = hands[0].pose.position, r = hands[1].pose.position;
                twoDist0 = std::max(1e-3, Fission180XR::length(r - l));
                twoScale0 = designScale;
                twoMid0 = (l + r) * 0.5;
                twoVec0 = r - l;
                twoPos0 = designPos;
                twoRot0 = designRot;
            }
            grabbing = now;
        }
        if (grabbing == 1 || grabbing == 2) {
            const Pose& p = hands[grabbing == 1 ? 0 : 1].pose;
            designPos = p.position + Fission180XR::rotate(p.orientation, grabRelPos);
            designRot = Fission180XR::normalized(p.orientation * grabRelRot);
            updateDesignTransform();
        }
        else if (grabbing == 3) {
            Vec3 l = hands[0].pose.position, r = hands[1].pose.position;
            double ratio = Fission180XR::length(r - l) / twoDist0;
            designScale = std::min(100.0, std::max(0.01, twoScale0 * ratio));
            Quat turn = Fission180XR::between(twoVec0, r - l);
            Vec3 mid = (l + r) * 0.5;
            designRot = Fission180XR::normalized(turn * twoRot0);
            designPos = mid + Fission180XR::rotate(turn, (twoPos0 - twoMid0) * (designScale / twoScale0));
            updateDesignTransform();
        }
    }

    void updateHud(double t)
    {
        const Hand& left = hands[0];
        if (left.valid) {
            Vec3 at = left.pose.position + Fission180XR::rotate(left.pose.orientation, {-0.04, 0.06, 0.0});
            Quat tilt = left.pose.orientation * Fission180XR::axisAngle({1, 0, 0}, -1.0);
            hudXf->translation.setValue(float(at.x), float(at.y), float(at.z));
            hudXf->rotation.setValue(float(tilt.x), float(tilt.y), float(tilt.z), float(tilt.w));
        }
        else {
            hudXf->translation.setValue(float(designPos.x) - 0.15f, float(designPos.y) + 0.25f, float(designPos.z));
        }
        if (t - hudUpdated < 0.5) {
            return;
        }
        hudUpdated = t;
        const SceneInfo* s = scenes.count() ? &scenes.info(current) : nullptr;
        char lines[6][160];
        std::snprintf(lines[0], 160, "Fission 180 on the Quest - graphics test");
        std::snprintf(lines[1], 160, "%s: %d triangles, %d lines", s ? s->name.c_str() : "(no design)", s ? s->triangles : 0,
                      s ? s->lines : 0);
        std::snprintf(lines[2], 160, "%.0f fps   eye %.1f ms (95%%: %.1f)   frame %.1f ms", stats.fps, stats.eyeAvg,
                      stats.eyeP95, stats.frameAvg);
        std::snprintf(lines[3], 160, "late frames: %ld of %ld   size: %.0f%%", stats.late, stats.frames, designScale * 100);
        std::snprintf(lines[4], 160, "grips: move / scale   A X: design   Y: reset   B: passthrough %s",
                      hasPassthrough ? (passthroughOn ? "(on)" : "(off)") : "(none)");
        std::snprintf(lines[5], 160, " ");
        hudText->string.setNum(5);
        for (int i = 0; i < 5; ++i) {
            hudText->string.set1Value(i, lines[i]);
        }
    }

    void record(double t, double eyeMs, double frameMs, XrTime displayTime, XrDuration period)
    {
        stats.frames += 1;
        stats.windowFrames += 1;
        stats.eyeMs.push_back(eyeMs);
        stats.frameMs.push_back(frameMs);
        if (lastDisplayTime != 0 && period > 0 && double(displayTime - lastDisplayTime) > 1.5 * double(period)) {
            stats.late += 1;
        }
        lastDisplayTime = displayTime;
        if (stats.windowStart == 0) {
            stats.windowStart = t;
        }
        double span = t - stats.windowStart;
        if (span >= 1.0) {
            stats.fps = double(stats.windowFrames) / span;
            stats.windowFrames = 0;
            stats.windowStart = t;
        }
        static double lastReport = 0;
        if (stats.eyeMs.size() >= 2 && (t - lastReport >= 5.0 || lastReport == 0)) {
            stats.eyeAvg = 0;
            for (double v : stats.eyeMs) {
                stats.eyeAvg += v;
            }
            stats.eyeAvg /= double(stats.eyeMs.size());
            stats.eyeP95 = percentile(stats.eyeMs, 0.95);
            stats.frameAvg = 0;
            for (double v : stats.frameMs) {
                stats.frameAvg += v;
            }
            stats.frameAvg /= double(stats.frameMs.size());
            stats.frameP95 = percentile(stats.frameMs, 0.95);
            if (lastReport != 0) {
                const SceneInfo* s = scenes.count() ? &scenes.info(current) : nullptr;
                char line[400];
                std::snprintf(line, sizeof(line),
                              "%s (%d triangles, %d lines): %.1f fps, eye %.2f ms (95%% %.2f), frame %.2f ms (95%% %.2f), "
                              "late %ld of %ld, scale %.0f%%, passthrough %s",
                              s ? s->name.c_str() : "-", s ? s->triangles : 0, s ? s->lines : 0, stats.fps, stats.eyeAvg,
                              stats.eyeP95, stats.frameAvg, stats.frameP95, stats.late, stats.frames, designScale * 100,
                              passthroughOn ? "on" : "off");
                log("%s", line);
                writeResult(line);
            }
            stats.eyeMs.clear();
            stats.frameMs.clear();
            lastReport = t;
        }
    }

    void writeResult(const std::string& line)
    {
        if (platform.filesDir.empty()) {
            return;
        }
        std::ofstream out(platform.filesDir + "/results.txt", std::ios::app);
        out << line << "\n";
    }

    double renderEye(int eye, const XrView& view, uint32_t index, bool keep)
    {
        EyeTarget& t = eyes[eye];
        RealGles& gl = real();
        glBindFramebuffer(GL_FRAMEBUFFER, t.fbo);
        gl.framebufferTexture2D(kFramebuffer, kColorAttachment0, kTexture2D, t.images[index].image, 0);
        if (format == int64_t(kSrgb8Alpha8)) {
            gl.disable(kFramebufferSrgb);  // (Coin's colours are already display colours)
        }
        float clear[4] = {0.10f, 0.11f, 0.13f, 1.0f};
        if (passthroughOn) {
            clear[0] = clear[1] = clear[2] = clear[3] = 0.0f;  // the room shows where nothing is drawn
        }
        float pos[3] = {view.pose.position.x, view.pose.position.y, view.pose.position.z};
        float q[4] = {view.pose.orientation.x, view.pose.orientation.y, view.pose.orientation.z, view.pose.orientation.w};
        auto t0 = Clock::now();
        renderer->drawEye(room, pos, q, view.fov.angleLeft, view.fov.angleRight, view.fov.angleUp, view.fov.angleDown,
                          t.width, t.height, clear);
        double ms = std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
        if (keep) {
            // (Linux check: the picture as OpenXR gets it, read with the real GLES)
            lastLeftW = t.width;
            lastLeftH = t.height;
            lastLeft.assign(size_t(t.width) * size_t(t.height) * 4, 0);
            gl.pixelStorei(kPackAlignment, 1);
            gl.readPixels(0, 0, t.width, t.height, kRgba, kUnsignedByte, lastLeft.data());
        }
        gl.framebufferTexture2D(kFramebuffer, kColorAttachment0, kTexture2D, 0, 0);
        return ms;
    }

    void frame()
    {
        XrFrameWaitInfo waitInfo {XR_TYPE_FRAME_WAIT_INFO};
        XrFrameState fs {XR_TYPE_FRAME_STATE};
        if (XR_FAILED(xrWaitFrame(session, &waitInfo, &fs))) {
            return;
        }
        auto frameStart = Clock::now();
        XrFrameBeginInfo beginInfo {XR_TYPE_FRAME_BEGIN_INFO};
        xrBeginFrame(session, &beginInfo);

        Pose headPose;
        XrSpaceLocation headLoc {XR_TYPE_SPACE_LOCATION};
        bool headValid = XR_SUCCEEDED(xrLocateSpace(head, world, fs.predictedDisplayTime, &headLoc))
            && (headLoc.locationFlags & XR_SPACE_LOCATION_POSITION_VALID_BIT);
        if (headValid) {
            headPose.position = toVec(headLoc.pose.position);
            headPose.orientation = toQuat(headLoc.pose.orientation);
            if (!placed) {
                placeInFront(headPose);
            }
        }
        if (state == XR_SESSION_STATE_FOCUSED) {
            readInput(fs.predictedDisplayTime, headPose);
        }
        double t = std::chrono::duration<double>(Clock::now().time_since_epoch()).count();
        updateHud(t);

        std::vector<const XrCompositionLayerBaseHeader*> layers;
        XrCompositionLayerPassthroughFB ptLayer {XR_TYPE_COMPOSITION_LAYER_PASSTHROUGH_FB};
        XrCompositionLayerProjection proj {XR_TYPE_COMPOSITION_LAYER_PROJECTION};
        XrCompositionLayerProjectionView projViews[2] = {{XR_TYPE_COMPOSITION_LAYER_PROJECTION_VIEW},
                                                         {XR_TYPE_COMPOSITION_LAYER_PROJECTION_VIEW}};
        double eyeMs = 0;
        if (fs.shouldRender == XR_TRUE) {
            XrViewLocateInfo where {XR_TYPE_VIEW_LOCATE_INFO};
            where.viewConfigurationType = XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO;
            where.displayTime = fs.predictedDisplayTime;
            where.space = world;
            XrViewState vs {XR_TYPE_VIEW_STATE};
            XrView views[2] = {{XR_TYPE_VIEW}, {XR_TYPE_VIEW}};
            uint32_t n = 0;
            if (XR_SUCCEEDED(xrLocateViews(session, &where, &vs, 2, &n, views)) && n == 2
                && (vs.viewStateFlags & XR_VIEW_STATE_ORIENTATION_VALID_BIT)) {
                bool drawn = true;
                for (int eye = 0; eye < 2 && drawn; ++eye) {
                    EyeTarget& et = eyes[eye];
                    uint32_t index = 0;
                    XrSwapchainImageAcquireInfo acquire {XR_TYPE_SWAPCHAIN_IMAGE_ACQUIRE_INFO};
                    XrSwapchainImageWaitInfo wait {XR_TYPE_SWAPCHAIN_IMAGE_WAIT_INFO};
                    wait.timeout = XR_INFINITE_DURATION;
                    if (XR_FAILED(xrAcquireSwapchainImage(et.swapchain, &acquire, &index))
                        || XR_FAILED(xrWaitSwapchainImage(et.swapchain, &wait))) {
                        drawn = false;
                        break;
                    }
                    eyeMs += renderEye(eye, views[eye], index, eye == 0 && keepLeft);
                    XrSwapchainImageReleaseInfo release {XR_TYPE_SWAPCHAIN_IMAGE_RELEASE_INFO};
                    xrReleaseSwapchainImage(et.swapchain, &release);
                    projViews[eye].pose = views[eye].pose;
                    projViews[eye].fov = views[eye].fov;
                    projViews[eye].subImage.swapchain = et.swapchain;
                    projViews[eye].subImage.imageRect.offset = {0, 0};
                    projViews[eye].subImage.imageRect.extent = {et.width, et.height};
                }
                if (drawn) {
                    if (passthroughOn) {
                        ptLayer.layerHandle = passthroughLayer;
                        ptLayer.flags = XR_COMPOSITION_LAYER_BLEND_TEXTURE_SOURCE_ALPHA_BIT;
                        layers.push_back(reinterpret_cast<XrCompositionLayerBaseHeader*>(&ptLayer));
                        proj.layerFlags = XR_COMPOSITION_LAYER_BLEND_TEXTURE_SOURCE_ALPHA_BIT;
                    }
                    proj.space = world;
                    proj.viewCount = 2;
                    proj.views = projViews;
                    layers.push_back(reinterpret_cast<XrCompositionLayerBaseHeader*>(&proj));
                    framesDrawn += 1;
                }
            }
        }
        XrFrameEndInfo end {XR_TYPE_FRAME_END_INFO};
        end.displayTime = fs.predictedDisplayTime;
        end.environmentBlendMode = XR_ENVIRONMENT_BLEND_MODE_OPAQUE;
        end.layerCount = uint32_t(layers.size());
        end.layers = layers.data();
        XrResult r = xrEndFrame(session, &end);
        if (XR_FAILED(r)) {
            log("xrEndFrame: %s", xrResult(instance, r).c_str());
        }
        double frameMs = std::chrono::duration<double, std::milli>(Clock::now() - frameStart).count();
        if (fs.shouldRender == XR_TRUE && !layers.empty()) {
            record(t, eyeMs / 2.0, frameMs, fs.predictedDisplayTime, fs.predictedDisplayPeriod);
        }
    }

    bool keepLeft = false;
    long framesDrawn = 0;
};

XrApp::XrApp() : _d(new Impl) {}

XrApp::~XrApp()
{
    stop();
    delete _d;
}

bool XrApp::start(const XrPlatform& platform, std::string& message)
{
    Impl& d = *_d;
    d.platform = platform;
#ifndef __ANDROID__
    d.keepLeft = true;
#endif
    if (!d.startEgl(message)) {
        return false;
    }
    Scenes::initCoin();
    d.loadScenes();
    d.renderer = new Renderer(SoGLCacheContextElement::getUniqueCacheContext());
    d.buildRoom();
    if (!d.startInstance(message) || !d.startSession(message) || !d.startSwapchains(message)
        || !d.startActions(message)) {
        return false;
    }
    d.startPassthrough();
    d.writeResult("--- start: OpenGL ES " + d.glInfo + "; OpenXR " + d.runtimeInfo + "; eyes "
                  + std::to_string(d.eyes[0].width) + "x" + std::to_string(d.eyes[0].height));
    return true;
}

bool XrApp::step()
{
    Impl& d = *_d;
    XrEventDataBuffer event {XR_TYPE_EVENT_DATA_BUFFER};
    while (xrPollEvent(d.instance, &event) == XR_SUCCESS) {
        if (event.type == XR_TYPE_EVENT_DATA_SESSION_STATE_CHANGED) {
            auto* changed = reinterpret_cast<XrEventDataSessionStateChanged*>(&event);
            d.state = changed->state;
            log("session state %d", int(d.state));
            if (d.state == XR_SESSION_STATE_READY) {
                XrSessionBeginInfo begin {XR_TYPE_SESSION_BEGIN_INFO};
                begin.primaryViewConfigurationType = XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO;
                d.running = XR_SUCCEEDED(xrBeginSession(d.session, &begin));
            }
            else if (d.state == XR_SESSION_STATE_STOPPING) {
                xrEndSession(d.session);
                d.running = false;
            }
            else if (d.state == XR_SESSION_STATE_EXITING || d.state == XR_SESSION_STATE_LOSS_PENDING) {
                d.running = false;
                return false;
            }
        }
        else if (event.type == XR_TYPE_EVENT_DATA_INSTANCE_LOSS_PENDING) {
            return false;
        }
        event = {XR_TYPE_EVENT_DATA_BUFFER};
    }
    if (d.running) {
        d.frame();
    }
    return true;
}

bool XrApp::sessionRunning() const
{
    return _d->running;
}

long XrApp::framesDrawn() const
{
    return _d->framesDrawn;
}

bool XrApp::leftEye(std::vector<unsigned char>& rgba, int& width, int& height)
{
    if (_d->lastLeft.empty()) {
        return false;
    }
    rgba = _d->lastLeft;
    width = _d->lastLeftW;
    height = _d->lastLeftH;
    return true;
}

void XrApp::stop()
{
    Impl& d = *_d;
    if (d.instance == XR_NULL_HANDLE && d.context == EGL_NO_CONTEXT) {
        return;
    }
    if (d.room != nullptr) {
        d.room->unref();
        d.room = nullptr;
    }
    delete d.renderer;
    d.renderer = nullptr;
    if (d.session != XR_NULL_HANDLE) {
        for (EyeTarget& t : d.eyes) {
            if (t.swapchain != XR_NULL_HANDLE) {
                xrDestroySwapchain(t.swapchain);
            }
        }
        xrDestroySession(d.session);
        d.session = XR_NULL_HANDLE;
    }
    if (d.instance != XR_NULL_HANDLE) {
        xrDestroyInstance(d.instance);
        d.instance = XR_NULL_HANDLE;
    }
    if (d.display != EGL_NO_DISPLAY) {
        eglMakeCurrent(d.display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
        if (d.surface != EGL_NO_SURFACE) {
            eglDestroySurface(d.display, d.surface);
        }
        if (d.context != EGL_NO_CONTEXT) {
            eglDestroyContext(d.display, d.context);
        }
        d.context = EGL_NO_CONTEXT;
    }
}

}  // namespace f180
