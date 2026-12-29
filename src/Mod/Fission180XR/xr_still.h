// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR: the last picture of both eyes, kept as a surface in the room and drawn from where
// the eyes are now, while Fission computes and cannot draw a new one (xr_view.cpp's second thread).
//
//   start()  once: the functions and the shaders
//   take()   the two pictures and their depth, copied and measured (xr_still_math.h makes the surface);
//            the depth pictures must stay as they are until drop()
//   draw()   one eye's picture into a picture of the VR runtime's
//   drop()   the copies freed
//
// OpenGL ES 3 or OpenGL 3.3 (xr_gl3.h), in a context that is current; whoever calls takes note of
// the context's state before and puts it back after (Gl3::StateKeeper). No OpenXR, no Coin, so
// tests/still_check.cpp draws it on its own and compares it with the truth.

#pragma once

#include "xr_gl3.h"
#include "xr_still_math.h"

#include <string>

namespace Fission180XR
{
namespace Still
{

struct EyePicture
{
    Gl3::Uint colour = 0;  // the picture (a 2D texture)
    Gl3::Uint depth = 0;   // its depth (a 2D texture, DEPTH24_STENCIL8)
    int width = 0, height = 0;
    Pose pose;             // where it was seen from (the room, metres)
    Fov fov;
};

struct Look
{
    bool srgb = false;           // the pictures are sRGB ones holding display values (their encoding was off)
    bool seeThrough = false;     // the real room shows where nothing was drawn
    float background[4] = {0, 0, 0, 1};  // what the pictures were cleared to
    double nearest = 0.02, farthest = 1000;  // the eye cameras' planes (metres)
};

class Picture
{
public:
    // False with why: nothing was made and nothing may be drawn.
    bool start(Gl3::Lookup lookup, std::string& why);
    bool started() const
    {
        return _started;
    }
    const Gl3::Functions& gl() const
    {
        return _gl;
    }

    bool take(const EyePicture eyes[2], const Look& look, std::string& why);
    bool taken() const
    {
        return _taken;
    }
    // Into the 2D texture target (width x height), as seen by the eye at pose with fov. sign: null, or
    // the ring that says Fission is working.
    bool draw(int eye, Gl3::Uint target, int width, int height, const Pose& pose, const Fov& fov, const Sign* sign,
              const Pose& head, std::string& why);
    void drop();
    // Everything freed (the context must be current; without it the names are just forgotten).
    void destroy(bool current);

    int quads(int eye) const  // (tests, the log)
    {
        return _eyes[eye].indexCount / 6;
    }

private:
    struct Eye
    {
        Gl3::Uint copy = 0;                   // the picture's copy
        Gl3::Uint back = 0, rim = 0, far = 0;  // (coarse) what lies behind, the picture, only what is farthest
        Gl3::Uint array = 0, vertices = 0, index = 0;
        Gl3::Uint backArray = 0, backVertices = 0, backIndex = 0;
        Gl3::Uint rimArray = 0, rimVertices = 0, rimIndex = 0;
        int indexCount = 0, backIndexCount = 0, rimIndexCount = 0;
        int cellsX = 0, cellsY = 0;
        EyePicture from;
    };
    bool program(Gl3::Uint& out, const char* vertex, const char* fragment, const char* what, std::string& why);
    bool takeEye(int eye, const EyePicture& from, std::string& why);
    void upload(Gl3::Uint& array, Gl3::Uint& vertices, Gl3::Uint& index, const std::vector<Vertex>& points,
                const std::vector<uint32_t>& order);
    bool complete(const char* what, std::string& why);
    void bindTexture(int unit, Gl3::Uint texture, Gl3::Uint sampler);
    Gl3::Int at(Gl3::Uint program, const char* name) const
    {
        return _gl.getUniformLocation(program, name);
    }

    Gl3::Functions _gl;
    bool _started = false;
    bool _taken = false;
    Look _look;
    Eye _eyes[2];
    Gl3::Uint _copyProgram = 0, _cellProgram = 0, _surfaceProgram = 0, _behindProgram = 0, _signProgram = 0;
    Gl3::Uint _nearestSampler = 0, _linearSampler = 0;
    Gl3::Uint _emptyArray = 0, _framebuffer = 0;
    Gl3::Uint _depth = 0;  // the depth buffer of what is drawn now
    int _depthWidth = 0, _depthHeight = 0;
};

}  // namespace Still
}  // namespace Fission180XR
