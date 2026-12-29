// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR (experimental-vr): the Python module Fission180XR.
//
// Python (fission180/vr_view.py) owns the when and the what: the VR button, a timer that calls
// wait() and render(), the room it draws (a Coin scene Python builds and changes every frame),
// what the controllers do. This module owns the how (xr_view.cpp): the OpenXR session, reading
// the inputs, drawing the room into the headset. Only Python's stable ABI is used, so the same
// code builds in FreeCAD's build and, for the sandbox tests, against another Python 3.
//
//   probe() -> (ok, message)                  is a VR runtime with a headset there?
//   start(root_address, cache_context, resolution_scale=1.0) -> (ok, message)
//   keep_moving(on, marker="")                before start(): a second thread keeps the picture moving
//                                             while nobody calls (Fission computes)
//   keeping() -> dict                         what it does: on, why (not), take_overs, frames, head,
//                                             hold (the PC: call hold() / let_go() around the calls)
//   hold(), let_go()                          the PC: around making VR's GL context current, using it
//                                             and leaving it (the second thread uses the same one)
//   wait() -> (running, message, frame)       frame: a dict, or None (no frame begun); running with a
//                                             message: something to log, VR goes on
//   render() -> (running, message)            after every wait() that gave a frame
//   set_background(r, g, b, a=1.0)           the colour behind everything (0 .. 1); while
//                                             info()["passthrough"], an alpha under 1 shows the
//                                             real room there (the Quest's cameras run only then)
//   haptic(hand, seconds, amplitude) -> bool  a buzz (hand 0 left, 1 right)
//   performance(domain, level) -> bool        the Quest: how fast its "cpu" or "gpu" should run:
//                                             "savings", "low", "high", "boost" (for a short while)
//   declare_thread(kind) -> bool              the Quest: what the calling thread does: "main",
//                                             "worker", "renderer", "renderer worker"
//   info() -> dict                            runtime, eye size, blend, passthrough (the real room
//                                             can show: bool), hand tracking, floor
//   stop()
//   status() -> str
//   exit_asked() -> bool                      the last session ended because the runtime asked the
//                                             app to quit (OpenXR's EXITING; Quest mode then ends
//                                             Fission, never starts VR again); until the next start
//   snapshot(path) -> (ok, message)           tests: the left eye's last picture (PPM)
//
// root_address: int(node.this) of a pivy SoSeparator Python built (the room, in metres); it is
// ref'd while VR runs. start, wait, render, stop and snapshot want VR's GL context current (Python
// makes it current). Nothing here raises into Python except on wrong arguments.
//
// frame (room metres; a pose is (x, y, z, qx, qy, qz, qw), or None when not known):
//   {"render": bool, "time": float (seconds), "head": pose,
//    "hands": [left, right], each {"active": bool, "grip": pose, "aim": pose,
//        "trigger": float, "squeeze": float, "stick": (x, y), "stick_click": bool,
//        "primary": bool, "secondary": bool, "menu": bool,
//        "touch": {"trigger", "stick", "primary", "secondary", "thumbrest": bool} or None,
//        "joints": None or 26 tuples (x, y, z, qx, qy, qz, qw, radius)}}

#include <Python.h>

#include "xr_view.h"

#include <cstdint>
#include <string>

class SoNode;

namespace
{

using namespace Fission180XR;

VrView* view()
{
    static VrView* instance = new VrView;  // (never freed: Coin may be gone at exit)
    return instance;
}

// A Python str from text the runtime may have written (its name, its error texts): bytes that
// are not UTF-8 become a replacement character instead of an error in Python.
PyObject* text(const std::string& value)
{
    return PyUnicode_DecodeUTF8(value.data(), Py_ssize_t(value.size()), "replace");
}

PyObject* answer(bool ok, const std::string& message)
{
    return Py_BuildValue("(ON)", ok ? Py_True : Py_False, text(message));  // (N: takes the str)
}

// -- building the frame dict ---------------------------------------------------------------------
// put(): sets dict[key] = value and lets go of value. False when value is missing (Python ran
// out of memory) or could not be set.
bool put(PyObject* dict, const char* key, PyObject* value)
{
    if (value == nullptr) {
        return false;
    }
    int failed = PyDict_SetItemString(dict, key, value);
    Py_DECREF(value);
    return failed == 0;
}

PyObject* boolean(bool value)
{
    return PyBool_FromLong(value ? 1 : 0);
}

PyObject* pose(const MaybePose& p)
{
    if (!p.valid) {
        Py_RETURN_NONE;
    }
    const Pose& q = p.pose;
    return Py_BuildValue("(ddddddd)", q.position.x, q.position.y, q.position.z, q.orientation.x, q.orientation.y,
                         q.orientation.z, q.orientation.w);
}

PyObject* joints(const HandInput& h)
{
    if (!h.tracked) {
        Py_RETURN_NONE;
    }
    PyObject* list = PyList_New(JointCount);
    if (list == nullptr) {
        return nullptr;
    }
    for (int i = 0; i < JointCount; ++i) {
        const Joint& j = h.joints[i];
        PyObject* item = Py_BuildValue("(dddddddd)", j.pose.position.x, j.pose.position.y, j.pose.position.z,
                                       j.pose.orientation.x, j.pose.orientation.y, j.pose.orientation.z,
                                       j.pose.orientation.w, j.radius);
        if (item == nullptr) {
            Py_DECREF(list);
            return nullptr;
        }
        PyList_SetItem(list, i, item);  // (takes item)
    }
    return list;
}

// Capacitive touch: {"trigger", "stick", "primary", "secondary", "thumbrest": bool}, or None when
// the runtime does not report touch for this controller.
PyObject* touch(const HandInput& h)
{
    if (!h.hasTouch) {
        Py_RETURN_NONE;
    }
    return Py_BuildValue("{s:O,s:O,s:O,s:O,s:O}", "trigger", h.touchTrigger ? Py_True : Py_False, "stick",
                         h.touchStick ? Py_True : Py_False, "primary", h.touchPrimary ? Py_True : Py_False,
                         "secondary", h.touchSecondary ? Py_True : Py_False, "thumbrest",
                         h.touchThumbrest ? Py_True : Py_False);
}

PyObject* hand(const HandInput& h)
{
    PyObject* d = PyDict_New();
    if (d == nullptr) {
        return nullptr;
    }
    bool ok = put(d, "active", boolean(h.active)) && put(d, "grip", pose(h.grip)) && put(d, "aim", pose(h.aim))
        && put(d, "trigger", PyFloat_FromDouble(h.trigger)) && put(d, "squeeze", PyFloat_FromDouble(h.squeeze))
        && put(d, "stick", Py_BuildValue("(dd)", h.stickX, h.stickY))
        && put(d, "stick_click", boolean(h.stickClick)) && put(d, "primary", boolean(h.primary))
        && put(d, "secondary", boolean(h.secondary)) && put(d, "menu", boolean(h.menu))
        && put(d, "touch", touch(h)) && put(d, "joints", joints(h));
    if (!ok) {
        Py_DECREF(d);
        return nullptr;
    }
    return d;
}

PyObject* frameDict(const FrameInput& f)
{
    PyObject* hands = PyList_New(2);
    if (hands == nullptr) {
        return nullptr;
    }
    for (int i = 0; i < 2; ++i) {
        PyObject* h = hand(f.hands[i]);
        if (h == nullptr) {
            Py_DECREF(hands);
            return nullptr;
        }
        PyList_SetItem(hands, i, h);  // (takes h)
    }
    PyObject* d = PyDict_New();
    if (d == nullptr) {
        Py_DECREF(hands);
        return nullptr;
    }
    // ("hands" first: put() always takes its value, so nothing is left over when a later one fails)
    bool ok = put(d, "hands", hands) && put(d, "render", boolean(f.render))
        && put(d, "time", PyFloat_FromDouble(f.time)) && put(d, "head", pose(f.head));
    if (!ok) {
        Py_DECREF(d);
        return nullptr;
    }
    return d;
}

// -- the module's functions ----------------------------------------------------------------------
PyObject* xr_probe(PyObject*, PyObject*)
{
    std::string message;
    bool ok = false;
    try {
        ok = VrView::probe(message);
    }
    catch (...) {
        message = "probe: unknown error";
    }
    return answer(ok, message);
}

PyObject* xr_start(PyObject*, PyObject* args, PyObject* kwargs)
{
    static const char* names[] = {"root_address", "cache_context", "resolution_scale", nullptr};
    unsigned long long address = 0;
    unsigned int cacheContext = 0;
    double scale = 1.0;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "KI|d", const_cast<char**>(names), &address, &cacheContext,
                                     &scale)) {
        return nullptr;
    }
    std::string message;
    bool ok = false;
    try {
        ok = view()->start(reinterpret_cast<SoNode*>(static_cast<uintptr_t>(address)), cacheContext, scale, message);
    }
    catch (...) {
        message = "start: unknown error";
        ok = false;
    }
    return answer(ok, message);
}

PyObject* xr_wait(PyObject*, PyObject*)
{
    std::string message;
    bool running = false;
    bool begun = false;
    FrameInput* frame = nullptr;
    try {
        frame = new FrameInput;  // (on the heap: 2 x 26 joints)
        running = view()->wait(*frame, begun, message);
    }
    catch (...) {
        message = "wait: unknown error";
        running = false;
    }
    PyObject* result = nullptr;
    if (running && begun && frame != nullptr) {
        PyObject* d = frameDict(*frame);
        if (d == nullptr) {
            // (Python is out of memory: no frame for it; the next wait() ends this one)
            PyErr_Clear();
            result = Py_BuildValue("(OsO)", Py_True, "out of memory building the frame", Py_None);
        }
        else {
            result = Py_BuildValue("(ONN)", Py_True, text(message), d);  // (N: takes the str and d)
        }
    }
    else {
        result = Py_BuildValue("(ONO)", running ? Py_True : Py_False, text(message), Py_None);
    }
    delete frame;
    return result;
}

PyObject* xr_render(PyObject*, PyObject*)
{
    std::string message;
    bool running = false;
    try {
        running = view()->render(message);
    }
    catch (...) {
        message = "render: unknown error";
        running = false;
    }
    return answer(running, message);
}

PyObject* xr_set_background(PyObject*, PyObject* args, PyObject* kwargs)
{
    static const char* names[] = {"r", "g", "b", "a", nullptr};
    double r = 0, g = 0, b = 0, a = 1.0;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "ddd|d", const_cast<char**>(names), &r, &g, &b, &a)) {
        return nullptr;
    }
    try {
        view()->setBackground(r, g, b, a);
    }
    catch (...) {
    }
    Py_RETURN_NONE;
}

PyObject* xr_haptic(PyObject*, PyObject* args, PyObject* kwargs)
{
    static const char* names[] = {"hand", "seconds", "amplitude", nullptr};
    int which = 0;
    double seconds = 0, amplitude = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "idd", const_cast<char**>(names), &which, &seconds, &amplitude)) {
        return nullptr;
    }
    bool ok = false;
    try {
        ok = view()->haptic(which, seconds, amplitude);
    }
    catch (...) {
        ok = false;
    }
    return boolean(ok);
}

PyObject* xr_performance(PyObject*, PyObject* args, PyObject* kwargs)
{
    static const char* names[] = {"domain", "level", nullptr};
    const char* domain = nullptr;
    const char* level = nullptr;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "ss", const_cast<char**>(names), &domain, &level)) {
        return nullptr;
    }
    bool ok = false;
    try {
        ok = view()->performance(domain, level);
    }
    catch (...) {
        ok = false;
    }
    return boolean(ok);
}

PyObject* xr_declare_thread(PyObject*, PyObject* args)
{
    const char* kind = nullptr;
    if (!PyArg_ParseTuple(args, "s", &kind)) {
        return nullptr;
    }
    bool ok = false;
    try {
        ok = view()->declareThread(kind);
    }
    catch (...) {
        ok = false;
    }
    return boolean(ok);
}

PyObject* xr_info(PyObject*, PyObject*)
{
    SessionInfo info;
    bool known = false;
    try {
        known = view()->info(info);
    }
    catch (...) {
        known = false;
    }
    PyObject* d = PyDict_New();
    if (d == nullptr || !known) {
        return d;  // ({} when VR is not running)
    }
    bool ok = put(d, "runtime", text(info.runtime))
        && put(d, "eye", Py_BuildValue("(ii)", info.eyeWidth, info.eyeHeight))
        && put(d, "blend", PyUnicode_FromString(info.blend.c_str()))
        && put(d, "passthrough", boolean(info.passthrough))
        && put(d, "hand_tracking", boolean(info.handTracking))
        && put(d, "floor", PyUnicode_FromString(info.floor.c_str()));
    if (!ok) {
        Py_DECREF(d);
        return nullptr;
    }
    return d;
}

PyObject* xr_keep_moving(PyObject*, PyObject* args, PyObject* kwargs)
{
    static const char* names[] = {"on", "marker", nullptr};
    int on = 0;
    const char* marker = "";
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "p|s", const_cast<char**>(names), &on, &marker)) {
        return nullptr;
    }
    try {
        view()->keepMoving(on != 0, marker);
    }
    catch (...) {
    }
    Py_RETURN_NONE;
}

PyObject* xr_keeping(PyObject*, PyObject*)
{
    KeepingInfo info;
    bool known = false;
    try {
        known = view()->keeping(info);
    }
    catch (...) {
        known = false;
    }
    PyObject* d = PyDict_New();
    if (d == nullptr || !known) {
        return d;  // ({} when VR is not running)
    }
#if defined(__ANDROID__)
    const bool hold = false;
#else
    const bool hold = true;
#endif
    const Pose& h = info.head;
    bool ok = put(d, "on", boolean(info.on)) && put(d, "why", text(info.why))
        && put(d, "take_overs", PyLong_FromLongLong(info.takeOvers))
        && put(d, "frames", PyLong_FromLongLong(info.frames)) && put(d, "hold", boolean(hold))
        && put(d, "head", Py_BuildValue("(ddddddd)", h.position.x, h.position.y, h.position.z, h.orientation.x,
                                        h.orientation.y, h.orientation.z, h.orientation.w));
    if (!ok) {
        Py_DECREF(d);
        return nullptr;
    }
    return d;
}

PyObject* xr_hold(PyObject*, PyObject*)
{
    try {
        view()->hold();
    }
    catch (...) {
    }
    Py_RETURN_NONE;
}

PyObject* xr_let_go(PyObject*, PyObject*)
{
    try {
        view()->letGo();
    }
    catch (...) {
    }
    Py_RETURN_NONE;
}

PyObject* xr_stop(PyObject*, PyObject*)
{
    try {
        view()->stop();
    }
    catch (...) {
    }
    Py_RETURN_NONE;
}

PyObject* xr_status(PyObject*, PyObject*)
{
    std::string line;
    try {
        line = view()->status();
    }
    catch (...) {
        line = "status: unknown error";
    }
    return text(line);
}

PyObject* xr_exit_asked(PyObject*, PyObject*)
{
    bool asked = false;
    try {
        asked = view()->exitAsked();
    }
    catch (...) {
        asked = false;
    }
    return boolean(asked);
}

PyObject* xr_snapshot(PyObject*, PyObject* args)
{
    const char* path = nullptr;
    if (!PyArg_ParseTuple(args, "s", &path)) {
        return nullptr;
    }
    std::string message;
    bool ok = false;
    try {
        ok = view()->snapshot(path, message);
    }
    catch (...) {
        message = "snapshot: unknown error";
        ok = false;
    }
    return answer(ok, message);
}

// (functions that take keywords are stored as a plain PyCFunction, as Python's docs do)
template<typename Fn>
PyCFunction keywords(Fn fn)
{
    return reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(fn));
}

PyMethodDef methods[] = {
    {"probe", xr_probe, METH_NOARGS, "probe() -> (ok, message): is a VR runtime with a headset there?"},
    {"start", keywords(xr_start), METH_VARARGS | METH_KEYWORDS,
     "start(root_address, cache_context, resolution_scale=1.0) -> (ok, message): VR shows the room "
     "(int(node.this) of a pivy SoSeparator, in metres)"},
    {"wait", xr_wait, METH_NOARGS,
     "wait() -> (running, message, frame): waits for the headset's next frame and reads every input; "
     "frame is None when no frame was begun, else render() must follow"},
    {"render", xr_render, METH_NOARGS, "render() -> (running, message): draws both eyes and ends the frame"},
    {"set_background", keywords(xr_set_background), METH_VARARGS | METH_KEYWORDS,
     "set_background(r, g, b, a=1.0): the colour behind everything (0 .. 1); alpha under 1 shows the "
     "real room there while info()['passthrough']"},
    {"haptic", keywords(xr_haptic), METH_VARARGS | METH_KEYWORDS,
     "haptic(hand, seconds, amplitude) -> bool: a buzz on a controller (0 left, 1 right)"},
    {"performance", keywords(xr_performance), METH_VARARGS | METH_KEYWORDS,
     "performance(domain, level) -> bool: how fast the Quest's 'cpu' or 'gpu' should run: 'savings', "
     "'low', 'high' or 'boost' (for a short while); False where there is no such setting"},
    {"declare_thread", xr_declare_thread, METH_VARARGS,
     "declare_thread(kind) -> bool: tells the Quest what the calling thread does: 'main', 'worker', "
     "'renderer' or 'renderer worker'; False where there is no such setting"},
    {"info", xr_info, METH_NOARGS, "info() -> dict: runtime, eye, blend, passthrough, hand_tracking, floor ({} when not running)"},
    {"keep_moving", keywords(xr_keep_moving), METH_VARARGS | METH_KEYWORDS,
     "keep_moving(on, marker=''): before start(): a second thread keeps the picture moving while nobody calls"},
    {"keeping", xr_keeping, METH_NOARGS, "keeping() -> dict: on, why, take_overs, frames, head, hold ({} when not running)"},
    {"hold", xr_hold, METH_NOARGS, "hold(): the PC: VR's GL context is about to be made current and used"},
    {"let_go", xr_let_go, METH_NOARGS, "let_go(): the PC: it is not current any more"},
    {"stop", xr_stop, METH_NOARGS, "stop(): end the VR session"},
    {"status", xr_status, METH_NOARGS, "status() -> str: runtime, eye size, frames shown, late frames"},
    {"exit_asked", xr_exit_asked, METH_NOARGS,
     "exit_asked() -> bool: the last session ended because the runtime asked the app to quit (EXITING)"},
    {"snapshot", xr_snapshot, METH_VARARGS, "snapshot(path) -> (ok, message): the left eye's last picture"},
    {nullptr, nullptr, 0, nullptr}};

PyModuleDef moduleDef = {PyModuleDef_HEAD_INIT, "Fission180XR",
                         "Fission 180's VR module (OpenXR): the headset, controllers and hands, and a room drawn in it.",
                         -1, methods, nullptr, nullptr, nullptr, nullptr};

}  // namespace

PyMODINIT_FUNC PyInit_Fission180XR()
{
    return PyModule_Create(&moduleDef);
}
