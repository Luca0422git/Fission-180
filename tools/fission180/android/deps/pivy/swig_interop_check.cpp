// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 on the Quest: can C++ built with the same SWIG as pivy hand Coin nodes to pivy and take
// them back? FreeCAD does exactly this everywhere a Coin node crosses into Python (View3DPy.cpp,
// ViewProviderPyImp.cpp, Application.cpp -> Base::Interpreter().createSWIGPointerObj /
// convertSWIGPointerObj -> src/Base/swigpyrun.inl), through SWIG's runtime type table, which pivy's
// _coin module publishes as the capsule "swig_runtime_data4.type_pointer_capsule". If FreeCAD's SWIG
// and pivy's SWIG disagree on that runtime, every such call fails on the headset.
//
// Built by tools/fission180/android/deps/pivy/build.sh (check step) as the extension module
// f180_swigcheck, against swigpyrun.h made by the same SWIG 4.3.1 (swig -python -external-runtime, as
// FreeCAD's src/Base/CMakeLists.txt does), and run under qemu on Android's bionic (qemu step).

#include <Python.h>

#include <Inventor/SoDB.h>
#include <Inventor/SoType.h>
#include <Inventor/nodes/SoCube.h>
#include <Inventor/nodes/SoGroup.h>
#include <Inventor/nodes/SoNode.h>
#include <Inventor/nodes/SoSeparator.h>

#include "swigpyrun.h"

namespace {

// FreeCAD's createSWIGPointerObj_T (src/Base/swigpyrun.inl), with FreeCAD's ownership pattern
// (src/Gui/Application.cpp: node->ref(), then wrapped with own = 1).
PyObject* make_separator(PyObject*, PyObject*)
{
    if (!SWIG_GetModule(nullptr)) {
        PyErr_SetString(PyExc_RuntimeError, "[Fission 180] no SWIG runtime module (import pivy.coin first)");
        return nullptr;
    }
    swig_type_info* type = SWIG_TypeQuery("SoSeparator *");
    if (!type) {
        PyErr_SetString(PyExc_RuntimeError, "[Fission 180] SWIG: no type information for SoSeparator *");
        return nullptr;
    }
    auto* sep = new SoSeparator;
    auto* cube = new SoCube;
    cube->setName("f180_cube");
    cube->width.setValue(2.5f);
    sep->addChild(cube);
    sep->ref();
    PyObject* proxy = SWIG_NewPointerObj(static_cast<void*>(sep), type, 1);
    if (!proxy) {
        sep->unref();
    }
    return proxy;
}

// FreeCAD's convertSWIGPointerObj_T: a pivy object back to the C++ node.
PyObject* node_info(PyObject*, PyObject* obj)
{
    swig_type_info* type = SWIG_TypeQuery("SoNode *");
    void* ptr = nullptr;
    if (!type || SWIG_ConvertPtr(obj, &ptr, type, 0) != 0 || !ptr) {
        PyErr_SetString(PyExc_TypeError, "[Fission 180] SWIG: cannot convert to SoNode *");
        return nullptr;
    }
    auto* node = static_cast<SoNode*>(ptr);
    int children = -1;
    if (node->isOfType(SoGroup::getClassTypeId())) {
        children = static_cast<SoGroup*>(node)->getNumChildren();
    }
    return Py_BuildValue("(sii)", node->getTypeId().getName().getString(), children, node->getRefCount());
}

PyObject* runtime_info(PyObject*, PyObject*)
{
    swig_module_info* module = SWIG_GetModule(nullptr);
    if (!module) {
        PyErr_SetString(PyExc_RuntimeError, "[Fission 180] no SWIG runtime module");
        return nullptr;
    }
    size_t types = 0;
    swig_module_info* it = module;
    do {
        types += it->size;
        it = it->next;
    } while (it && it != module);
    return Py_BuildValue("(sn)", SWIGPY_CAPSULE_NAME, static_cast<Py_ssize_t>(types));
}

PyMethodDef methods[] = {
    {"make_separator", make_separator, METH_NOARGS, "C++ SoSeparator with an SoCube, as a pivy object"},
    {"node_info", node_info, METH_O, "(type name, children, ref count) of a pivy node, read in C++"},
    {"runtime_info", runtime_info, METH_NOARGS, "(capsule name, number of SWIG types)"},
    {nullptr, nullptr, 0, nullptr}};

PyModuleDef module_def = {PyModuleDef_HEAD_INIT, "f180_swigcheck", nullptr, -1, methods,
                          nullptr, nullptr, nullptr, nullptr};

}  // namespace

PyMODINIT_FUNC PyInit_f180_swigcheck()
{
    return PyModule_Create(&module_def);
}
