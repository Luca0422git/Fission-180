// SPDX-License-Identifier: LGPL-2.1-or-later


#include "MeasureBase.h"

// Inclusion of the generated files (generated out of MeasureBasePy.xml)
#include "MeasureBasePy.h"
#include "MeasureBasePy.cpp"


#include <Base/GeometryPyCXX.h>


// returns a string which represents the object e.g. when printed in python
std::string MeasureBasePy::representation() const
{
    return "<Measure::MeasureBase>";
}

PyObject* MeasureBasePy::PyMake(struct _typeobject*, PyObject*, PyObject*)  // Python wrapper
{
    // FISSION180: a measurement outside a document ended the program at the first question about
    // its expressions or its place
    PyErr_SetString(
        PyExc_RuntimeError,
        "A measurement is made in a document: use its addObject('Measure::MeasureBase')"
    );
    return nullptr;
}


// constructor method
int MeasureBasePy::PyInit(PyObject* /*args*/, PyObject* /*kwd*/)
{
    return 0;
}

PyObject* MeasureBasePy::getCustomAttributes(const char* /*attr*/) const
{
    return nullptr;
}

int MeasureBasePy::setCustomAttributes(const char* /*attr*/, PyObject* /*obj*/)
{
    return 0;
}
