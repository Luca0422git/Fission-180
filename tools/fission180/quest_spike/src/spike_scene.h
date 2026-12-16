// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 Quest spike (W1): Coin scenes and drawing them, shared by the pixel check
// (render_check.cpp: desktop GL and gl4es) and the headset app (xr_app.cpp: gl4es).
#pragma once

#include <Inventor/SbBox3f.h>
#include <Inventor/SbVec3f.h>

#include <string>
#include <vector>

class SoSeparator;
class SoNode;
class SoGLRenderAction;
class SoFrustumCamera;
class SoPerspectiveCamera;
class SoDirectionalLight;

namespace f180
{

struct SceneInfo
{
    std::string name;
    int triangles = 0, lines = 0, points = 0;
    SbBox3f box;  // design millimetres
};

class Scenes
{
public:
    static void initCoin();
    ~Scenes();
    bool addFile(const std::string& path, std::string& message);
    bool addBuffer(const std::string& name, const std::vector<char>& data, std::string& message);
    int count() const
    {
        return int(_scenes.size());
    }
    const SceneInfo& info(int i) const
    {
        return _infos[size_t(i)];
    }
    SoSeparator* scene(int i) const
    {
        return _scenes[size_t(i)];
    }

private:
    bool add(const std::string& name, SoSeparator* root, std::string& message);
    std::vector<SoSeparator*> _scenes;
    std::vector<SceneInfo> _infos;
};

// Draws into whatever framebuffer is bound (viewport and depth test set here). The headlight
// points where the camera looks, as FreeCAD's 3D view does.
class Renderer
{
public:
    explicit Renderer(unsigned int cacheContext);
    ~Renderer();
    // A view of `scene` from direction `dir` (design millimetres), filling the picture.
    void drawView(SoNode* scene, const SbVec3f& dir, int width, int height, const float clear[4]);
    // One eye of the headset: camera at `position` turned by quaternion `q` (x, y, z, w) in room
    // metres, frustum given by OpenXR's angles (radians).
    void drawEye(SoNode* room, const float position[3], const float q[4], float left, float right, float up,
                 float down, int width, int height, const float clear[4]);

private:
    void apply(SoNode* root, int width, int height, const float clear[4]);
    SoGLRenderAction* _action = nullptr;
    SoSeparator* _viewRoot = nullptr;
    SoPerspectiveCamera* _viewCamera = nullptr;
    SoDirectionalLight* _viewLight = nullptr;
    SoSeparator* _eyeRoot = nullptr;
    SoFrustumCamera* _eyeCamera = nullptr;
    SoDirectionalLight* _eyeLight = nullptr;
    SoNode* _eyeRoom = nullptr;
};

}  // namespace f180
