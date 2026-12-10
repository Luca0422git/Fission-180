// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR view (experimental-vr): the Python module Fission180XR.
//
// Python (fission180/vr_view.py) owns the when: the VR button, a timer that calls frame(), the
// messages. This module owns the how (xr_view.cpp). Only Python's stable ABI is used, so the
// same code builds in FreeCAD's build and, for the sandbox tests, against another Python 3.
//
//   probe() -> (ok, message)                       is a VR runtime with a headset there?
//   start(scene_address, cache_context) -> (ok, message)   the 3D view's GL context current
//   frame() -> (running, message)                  the GL context current
//   stop()
//   status() -> str
//   snapshot(path) -> (ok, message)                tests: the left eye's last picture (PPM)
//
// scene_address: int(node.this) of a pivy SoNode (the 3D view's getSceneGraph()); it is ref'd
// while VR runs. Nothing here raises into Python except on wrong arguments.

#include <Python.h>

#include "xr_view.h"

#include <cstdint>
#include <string>

class SoNode;

namespace
{

Fission180XR::VrView* view()
{
    static Fission180XR::VrView* instance = new Fission180XR::VrView;  // (never freed: Coin may be gone at exit)
    return instance;
}

PyObject* answer(bool ok, const std::string& message)
{
    return Py_BuildValue("(Os)", ok ? Py_True : Py_False, message.c_str());
}

PyObject* xr_probe(PyObject*, PyObject*)
{
    std::string message;
    bool ok = false;
    try {
        ok = Fission180XR::VrView::probe(message);
    }
    catch (...) {
        message = "probe: unknown error";
    }
    return answer(ok, message);
}

PyObject* xr_start(PyObject*, PyObject* args)
{
    unsigned long long address = 0;
    unsigned int cacheContext = 0;
    if (!PyArg_ParseTuple(args, "KI", &address, &cacheContext)) {
        return nullptr;
    }
    std::string message;
    bool ok = view()->start(reinterpret_cast<SoNode*>(static_cast<uintptr_t>(address)), cacheContext, message);
    return answer(ok, message);
}

PyObject* xr_frame(PyObject*, PyObject*)
{
    std::string message;
    bool running = view()->frame(message);
    return answer(running, message);
}

PyObject* xr_stop(PyObject*, PyObject*)
{
    view()->stop();
    Py_RETURN_NONE;
}

PyObject* xr_status(PyObject*, PyObject*)
{
    std::string text = view()->status();
    return PyUnicode_FromString(text.c_str());
}

PyObject* xr_snapshot(PyObject*, PyObject* args)
{
    const char* path = nullptr;
    if (!PyArg_ParseTuple(args, "s", &path)) {
        return nullptr;
    }
    std::string message;
    bool ok = view()->snapshot(path, message);
    return answer(ok, message);
}

PyMethodDef methods[] = {
    {"probe", xr_probe, METH_NOARGS, "probe() -> (ok, message): is a VR runtime with a headset there?"},
    {"start", xr_start, METH_VARARGS, "start(scene_address, cache_context) -> (ok, message)"},
    {"frame", xr_frame, METH_NOARGS, "frame() -> (running, message)"},
    {"stop", xr_stop, METH_NOARGS, "stop(): end the VR session"},
    {"status", xr_status, METH_NOARGS, "status() -> str"},
    {"snapshot", xr_snapshot, METH_VARARGS, "snapshot(path) -> (ok, message): the left eye's last picture"},
    {nullptr, nullptr, 0, nullptr}};

PyModuleDef moduleDef = {PyModuleDef_HEAD_INIT, "Fission180XR",
                         "Fission 180's VR view (OpenXR): the design at true size in a headset.", -1, methods,
                         nullptr, nullptr, nullptr, nullptr};

}  // namespace

PyMODINIT_FUNC PyInit_Fission180XR()
{
    return PyModule_Create(&moduleDef);
}
