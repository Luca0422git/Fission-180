// SPDX-License-Identifier: LGPL-2.1-or-later
// FISSION180: this file is not in FreeCAD (docs/fission180/core-patches.md #49)

#ifndef PART_SAMESHAPE_H
#define PART_SAMESHAPE_H

#include <Mod/Part/PartGlobal.h>

class TopoDS_Shape;

namespace Part
{

/** Are these two the same shape, each with its own copy of the geometry?
 *
 * True only when nothing tells them apart: as many faces, edges and corners, put together in the same
 * order and direction, with the same tolerances, and every curve and surface of the same kind with the same
 * numbers (to 1e-9: a copy that was moved and written to a file differs in the last digits). Kinds of
 * geometry that are not known here count as different. Where the two stand (their own placement) is not
 * looked at.
 */
PartExport bool isSameShape(const TopoDS_Shape& one, const TopoDS_Shape& other);

}  // namespace Part

#endif  // PART_SAMESHAPE_H
