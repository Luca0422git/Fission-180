// SPDX-License-Identifier: LGPL-2.1-or-later
// FISSION180: this file is not in FreeCAD (docs/fission180/core-patches.md #51)

#ifndef PART_INSIDEOUT_H
#define PART_INSIDEOUT_H

#include <Mod/Part/PartGlobal.h>

class TopoDS_Solid;

namespace Part
{

/** Is the material of this solid outside of it (its faces look inwards)?
 *
 * The same test, with the same points and so the same answer, as OpenCASCADE's
 * BRepClass3d_SolidClassifier::PerformInfinitePoint(): a line through a point of a face is met with all other
 * faces. That class prepares every face, edge and corner of the solid first, which takes nearly all of its
 * time; here a face is prepared only if the line comes near it.
 */
PartExport bool isInsideOut(const TopoDS_Solid& solid);

}  // namespace Part

#endif  // PART_INSIDEOUT_H
