// SPDX-License-Identifier: LGPL-2.1-or-later
// SPDX-FileNotice: Part of the Fission 180 project (a fork of FreeCAD).

#ifndef PART_DRAFTEDWALLS_H
#define PART_DRAFTEDWALLS_H

#include <BRepOffsetAPI_DraftAngle.hxx>

class gp_Pln;

// FISSION180: core-patches.md #68

namespace Part
{

/** A draft that does not stand still where round walls meet.
 *
 * A round wall becomes a cone with the draft angle as its half angle, and OpenCASCADE looks where
 * the line at which the angle of the cone begins crosses the next surface. It never comes back when
 * the two run side by side: next to a second cone of the same half angle, or next to a flat face
 * that goes through the axis, as at a half round pocket. Then rounding makes crossings out of
 * nothing, up to a million kilometres apart, and it looks for more of them in between.
 *
 * So each pair of surfaces is asked beforehand, with a limit. Only where one does not come back a
 * wall gives way: its angle begins a little further on, which leaves the wall itself as it is, or
 * it is tilted a hair more (Step, in DraftedWalls.cpp).
 *
 * And a draft that makes an edge vanish fails instead of never coming back: OpenCASCADE walks along
 * the edge in steps that are too small to change the place where it stands.
 */
class DraftedWalls: public BRepOffsetAPI_DraftAngle
{
public:
    DraftedWalls();

    /** To be called after the last Add(), before Build(). A draft whose pairs of surfaces all come
     * back stays exactly as it is. Which wall gives way otherwise follows from the order of the
     * faces alone, so the same draft always gives the same shape. Throws
     * Standard_ConstructionError when nothing helps.
     */
    void makeCuttable(const gp_Pln& neutralPlane);
};

}  // namespace Part

#endif  // PART_DRAFTEDWALLS_H
