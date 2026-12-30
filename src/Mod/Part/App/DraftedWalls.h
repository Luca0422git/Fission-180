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
 * A round wall becomes a cone with the draft angle as its half angle. Where two of them meet, two
 * cones of the same half angle are cut with each other, whose lines run side by side: the place
 * where they cross lies endlessly far away, or, by rounding, at a million kilometres, and
 * OpenCASCADE walks there in steps of 0.0001 mm. So the second of two such walls is tilted a hair
 * more (Step, in DraftedWalls.cpp).
 *
 * And a draft that makes an edge vanish fails instead of never coming back: OpenCASCADE walks along
 * the edge in steps that are too small to change the place where it stands.
 */
class DraftedWalls: public BRepOffsetAPI_DraftAngle
{
public:
    DraftedWalls();

    /** To be called after the last Add(), before Build(). The first of two walls that meet keeps its
     * angle, a cone that is there already and is not drafted keeps its own too. Which one is the
     * second follows from the order of the faces alone, so the same draft always gives the same
     * shape. A wall that meets no other cone of the same half angle stays exactly as it is.
     */
    void tiltApart(const gp_Pln& neutralPlane);
};

}  // namespace Part

#endif  // PART_DRAFTEDWALLS_H
