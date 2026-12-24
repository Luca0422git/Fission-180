// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 Quest spike (W1): see spike_scene.h.
#include "spike_scene.h"

#include <Inventor/SbRotation.h>
#include <Inventor/SbViewportRegion.h>
#include <Inventor/SoDB.h>
#include <Inventor/SoInput.h>
#include <Inventor/SoInteraction.h>
#include <Inventor/actions/SoGLRenderAction.h>
#include <Inventor/actions/SoGetBoundingBoxAction.h>
#include <Inventor/actions/SoGetPrimitiveCountAction.h>
#include <Inventor/nodekits/SoNodeKit.h>
#include <Inventor/nodes/SoDirectionalLight.h>
#include <Inventor/nodes/SoFrustumCamera.h>
#include <Inventor/nodes/SoPerspectiveCamera.h>
#include <Inventor/nodes/SoSeparator.h>
#include <Inventor/elements/SoGLCacheContextElement.h>

#include <GL/gl.h>  // (built for gl4es: with f180_gl_names.h these are gl4es' functions)

#include <cmath>

namespace f180
{

void Scenes::initCoin()
{
    static bool done = false;
    if (!done) {
        SoDB::init();
        SoNodeKit::init();
        SoInteraction::init();
        done = true;
    }
}

Scenes::~Scenes()
{
    for (SoSeparator* s : _scenes) {
        s->unref();
    }
}

bool Scenes::add(const std::string& name, SoSeparator* root, std::string& message)
{
    if (root == nullptr) {
        message = name + ": not an Inventor scene Coin can read";
        return false;
    }
    root->ref();
    SceneInfo info;
    info.name = name;
    SoGetPrimitiveCountAction count(SbViewportRegion(1000, 1000));
    count.apply(root);
    info.triangles = count.getTriangleCount();
    info.lines = count.getLineCount();
    info.points = count.getPointCount();
    SoGetBoundingBoxAction box(SbViewportRegion(1000, 1000));
    box.apply(root);
    info.box = box.getBoundingBox();
    _scenes.push_back(root);
    _infos.push_back(info);
    return true;
}

bool Scenes::addFile(const std::string& path, std::string& message)
{
    SoInput in;
    if (!in.openFile(path.c_str())) {
        message = path + ": cannot open";
        return false;
    }
    std::string name = path.substr(path.find_last_of('/') + 1);
    return add(name, SoDB::readAll(&in), message);
}

bool Scenes::addBuffer(const std::string& name, const std::vector<char>& data, std::string& message)
{
    SoInput in;
    in.setBuffer(data.data(), data.size());
    return add(name, SoDB::readAll(&in), message);
}

Renderer::Renderer(unsigned int cacheContext)
{
    _action = new SoGLRenderAction(SbViewportRegion(16, 16));
    _action->setCacheContext(cacheContext);
    _action->setTransparencyType(SoGLRenderAction::SORTED_OBJECT_BLEND);

    _viewRoot = new SoSeparator;
    _viewRoot->ref();
    _viewCamera = new SoPerspectiveCamera;
    _viewLight = new SoDirectionalLight;
    _viewRoot->addChild(_viewCamera);
    _viewRoot->addChild(_viewLight);

    _eyeRoot = new SoSeparator;
    _eyeRoot->ref();
    _eyeCamera = new SoFrustumCamera;
    _eyeCamera->viewportMapping = SoCamera::LEAVE_ALONE;
    _eyeCamera->nearDistance = 0.02f;
    _eyeCamera->farDistance = 1000.0f;
    _eyeLight = new SoDirectionalLight;
    _eyeRoot->addChild(_eyeCamera);
    _eyeRoot->addChild(_eyeLight);
}

Renderer::~Renderer()
{
    delete _action;
    _viewRoot->unref();
    _eyeRoot->unref();
}

void Renderer::apply(SoNode* root, int width, int height, const float clear[4])
{
    glViewport(0, 0, width, height);
    glDisable(GL_SCISSOR_TEST);
    glEnable(GL_DEPTH_TEST);
    glDepthFunc(GL_LEQUAL);
    glDepthMask(GL_TRUE);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    glClearColor(clear[0], clear[1], clear[2], clear[3]);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT | GL_STENCIL_BUFFER_BIT);
    _action->setViewportRegion(SbViewportRegion(short(width), short(height)));
    _action->apply(root);
}

void Renderer::drawView(SoNode* scene, const SbVec3f& dir, int width, int height, const float clear[4])
{
    while (_viewRoot->getNumChildren() > 2) {
        _viewRoot->removeChild(2);
    }
    _viewRoot->addChild(scene);
    SbViewportRegion vp((short)width, (short)height);
    SoGetBoundingBoxAction box(vp);
    box.apply(scene);
    SbVec3f center = box.getBoundingBox().getCenter();
    SbVec3f d = dir;
    d.normalize();
    _viewCamera->heightAngle = float(M_PI / 4);
    _viewCamera->aspectRatio = float(width) / float(height);
    _viewCamera->position = center - d * 1000.0f;
    // (up is the design's Z, unless the view looks along Z: then the design's Y)
    _viewCamera->pointAt(center, std::fabs(d[2]) > 0.99f ? SbVec3f(0, 1, 0) : SbVec3f(0, 0, 1));
    _viewCamera->viewAll(scene, vp);
    _viewLight->direction = d;
    apply(_viewRoot, width, height, clear);
}

void Renderer::drawEye(SoNode* room, const float position[3], const float q[4], float left, float right, float up,
                       float down, int width, int height, const float clear[4])
{
    if (_eyeRoom != room) {
        if (_eyeRoom != nullptr) {
            _eyeRoot->removeChild(_eyeRoom);
        }
        _eyeRoot->addChild(room);
        _eyeRoom = room;
    }
    float n = _eyeCamera->nearDistance.getValue();
    _eyeCamera->position.setValue(position[0], position[1], position[2]);
    SbRotation turn(q[0], q[1], q[2], q[3]);
    _eyeCamera->orientation = turn;
    _eyeCamera->left = n * std::tan(left);
    _eyeCamera->right = n * std::tan(right);
    _eyeCamera->top = n * std::tan(up);
    _eyeCamera->bottom = n * std::tan(down);
    _eyeCamera->aspectRatio = float(width) / float(height);
    SbVec3f forward;
    turn.multVec(SbVec3f(0, 0, -1), forward);
    _eyeLight->direction = forward;
    apply(_eyeRoot, width, height, clear);
}

}  // namespace f180
