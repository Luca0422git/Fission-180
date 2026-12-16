// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 Quest spike (W1): the headset app on Linux, for the check with Monado.
//   fission180quest OUT_DIR FRAMES SCALE SCENE.iv...
// Runs until FRAMES frames were drawn (or 120 s), writes OUT_DIR/left-eye.png (the left eye's last
// picture, as OpenXR got it) and OUT_DIR/results.txt; exit code 0 when frames were drawn.
#include "xr_app.h"

#include <png.h>

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

static bool writePng(const std::string& path, int w, int h, const std::vector<unsigned char>& rgba)
{
    FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) {
        return false;
    }
    png_structp png = png_create_write_struct(PNG_LIBPNG_VER_STRING, nullptr, nullptr, nullptr);
    png_infop info = png_create_info_struct(png);
    if (setjmp(png_jmpbuf(png))) {
        png_destroy_write_struct(&png, &info);
        std::fclose(f);
        return false;
    }
    png_init_io(png, f);
    png_set_IHDR(png, info, png_uint_32(w), png_uint_32(h), 8, PNG_COLOR_TYPE_RGBA, PNG_INTERLACE_NONE,
                 PNG_COMPRESSION_TYPE_DEFAULT, PNG_FILTER_TYPE_DEFAULT);
    png_write_info(png, info);
    for (int y = h - 1; y >= 0; --y) {
        png_write_row(png, rgba.data() + size_t(y) * size_t(w) * 4);
    }
    png_write_end(png, nullptr);
    png_destroy_write_struct(&png, &info);
    std::fclose(f);
    return true;
}

int main(int argc, char** argv)
{
    if (argc < 5) {
        std::fprintf(stderr, "usage: fission180quest OUT_DIR FRAMES SCALE SCENE.iv...\n");
        return 2;
    }
    f180::XrPlatform platform;
    platform.filesDir = argv[1];
    long frames = std::atol(argv[2]);
    platform.startScale = std::atof(argv[3]);
    platform.startDistance = 0.5;
    for (int i = 4; i < argc; ++i) {
        std::ifstream in(argv[i], std::ios::binary);
        std::vector<char> data((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
        std::string name = argv[i];
        platform.bundledScenes.push_back({name.substr(name.find_last_of('/') + 1), data});
    }
    f180::XrApp app;
    std::string message;
    if (!app.start(platform, message)) {
        f180::log("start failed: %s", message.c_str());
        return 1;
    }
    auto t0 = std::chrono::steady_clock::now();
    while (app.framesDrawn() < frames) {
        if (!app.step()) {
            break;
        }
        if (std::chrono::steady_clock::now() - t0 > std::chrono::seconds(120)) {
            f180::log("timed out after 120 s");
            break;
        }
    }
    std::vector<unsigned char> rgba;
    int w = 0, h = 0;
    bool shot = app.leftEye(rgba, w, h) && writePng(platform.filesDir + "/left-eye.png", w, h, rgba);
    f180::log("frames drawn: %ld, left eye %dx%d %s", app.framesDrawn(), w, h, shot ? "saved" : "missing");
    app.stop();
    return app.framesDrawn() > 0 && shot ? 0 : 1;
}
