// SPDX-License-Identifier: LGPL-2.1-or-later
// FISSION180: this file is not in FreeCAD (docs/fission180/core-patches.md #84)

#include <HLRBRep_Algo.hxx>
#include <HLRBRep_ShapeBounds.hxx>
#include <HLRTopoBRep_OutLiner.hxx>
#include <TopExp_Explorer.hxx>
#include <TopoDS_Shape.hxx>

#include "HlrUpdate.h"
#include "KernelGuard.h"

std::mutex& Part::outlineMutex()
{
    static std::mutex mutex;
    return mutex;
}

bool Part::updateHlr(HLRBRep_Algo& algo)
{
    int faces = 0;  // (the number of shapes that have some)
    for (int i = 1; i <= algo.NbShapes(); ++i) {
        const TopoDS_Shape& shape = algo.ShapeBounds(i).Shape()->OriginalShape();
        if (!shape.IsNull() && TopExp_Explorer(shape, TopAbs_FACE).More()) {
            ++faces;
        }
    }
    if (faces == 0) {  // (lines only: they have no outlines, and need not wait)
        kernelCall([&algo] { algo.Update(); });
        return true;
    }
    const std::lock_guard<std::mutex> lock(outlineMutex());
    kernelCall([&algo] { algo.Update(); });  // (inside of the lock: a crash gives it back too)
    for (int i = 1; i <= algo.NbShapes(); ++i) {
        int vertices = 0, edges = 0, found = 0;
        algo.ShapeBounds(i).Sizes(vertices, edges, found);
        if (found > 0) {
            --faces;
        }
    }
    return faces == 0;
}
