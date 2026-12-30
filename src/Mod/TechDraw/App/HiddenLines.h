// SPDX-License-Identifier: LGPL-2.1-or-later
// FISSION180: this file is not in FreeCAD (docs/fission180/core-patches.md #84)

#ifndef TECHDRAW_HIDDENLINES_H
#define TECHDRAW_HIDDENLINES_H

#include <vector>

#include <HLRBRep_Algo.hxx>
#include <gp_Pnt.hxx>

#include <Mod/TechDraw/TechDrawGlobal.h>

class HLRAlgo_Projector;
class TopoDS_Shape;

namespace TechDraw
{

/** Finds the lines of a shape and which of them are hidden, looked at with this projector.
 *
 * May be called by several threads at the same time. A part whose outline OpenCASCADE cannot find is turned by
 * a hair for it (it moves by less than a hundred thousandth of its size). When that does not help either it is
 * left out, and the middle of it is added to `leftOut`: the other parts are complete.
 */
TechDrawExport opencascade::handle<HLRBRep_Algo> findHiddenLines(
    const TopoDS_Shape& shape,
    const HLRAlgo_Projector& projector,
    int isoCount,
    std::vector<gp_Pnt>& leftOut
);

}  // namespace TechDraw

#endif  // TECHDRAW_HIDDENLINES_H
