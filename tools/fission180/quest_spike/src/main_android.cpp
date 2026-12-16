// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 Quest spike (W1): the Quest app's entry (NativeActivity + native_app_glue).
// Designs: the APK's assets/scenes/*.iv, plus any .iv in the app's external files folder
// (/sdcard/Android/data/org.fission180.questspike/files/scenes, e.g. through adb push).
#include "xr_app.h"

#include <android/asset_manager.h>
#include <android/log.h>
#include <android_native_app_glue.h>

#include <algorithm>
#include <string>
#include <vector>

namespace
{
struct AppState
{
    bool resumed = false;
};

void onCommand(android_app* app, int32_t cmd)
{
    auto* s = static_cast<AppState*>(app->userData);
    if (cmd == APP_CMD_RESUME) {
        s->resumed = true;
    }
    else if (cmd == APP_CMD_PAUSE) {
        s->resumed = false;
    }
}

std::vector<std::pair<std::string, std::vector<char>>> bundled(AAssetManager* assets)
{
    std::vector<std::pair<std::string, std::vector<char>>> out;
    AAssetDir* dir = AAssetManager_openDir(assets, "scenes");
    if (dir == nullptr) {
        return out;
    }
    while (const char* name = AAssetDir_getNextFileName(dir)) {
        std::string path = std::string("scenes/") + name;
        AAsset* a = AAssetManager_open(assets, path.c_str(), AASSET_MODE_BUFFER);
        if (a == nullptr) {
            continue;
        }
        const char* data = static_cast<const char*>(AAsset_getBuffer(a));
        out.push_back({name, std::vector<char>(data, data + AAsset_getLength(a))});
        AAsset_close(a);
    }
    AAssetDir_close(dir);
    // Fission's own design first (the Pi 5 case, 91 mm: easy to judge at true size), then by name.
    std::sort(out.begin(), out.end(), [](const auto& a, const auto& b) {
        bool pa = a.first.rfind("pi5", 0) == 0, pb = b.first.rfind("pi5", 0) == 0;
        return pa != pb ? pa : a.first < b.first;
    });
    return out;
}
}  // namespace

void android_main(android_app* app)
{
    AppState state;
    app->userData = &state;
    app->onAppCmd = onCommand;
    f180::XrPlatform platform;
    platform.javaVm = app->activity->vm;
    platform.activity = app->activity->clazz;
    platform.filesDir = app->activity->externalDataPath ? app->activity->externalDataPath : "";
    platform.bundledScenes = bundled(app->activity->assetManager);
    f180::XrApp xr;
    std::string message;
    bool ok = xr.start(platform, message);
    if (!ok) {
        f180::log("start failed: %s", message.c_str());
    }
    while (app->destroyRequested == 0) {
        // Wait for events only when nothing is drawn (paused, no session).
        int timeout = (!state.resumed && !xr.sessionRunning()) ? -1 : 0;
        int events = 0;
        android_poll_source* source = nullptr;
        while (ALooper_pollOnce(timeout, nullptr, &events, reinterpret_cast<void**>(&source)) >= 0) {
            if (source != nullptr) {
                source->process(app, source);
            }
            if (app->destroyRequested != 0) {
                break;
            }
            timeout = (!state.resumed && !xr.sessionRunning() && app->destroyRequested == 0) ? -1 : 0;
        }
        if (app->destroyRequested != 0) {
            break;
        }
        if (ok && !xr.step()) {
            ANativeActivity_finish(app->activity);
            ok = false;
        }
    }
    xr.stop();
}
