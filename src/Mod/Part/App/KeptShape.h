// SPDX-License-Identifier: LGPL-2.1-or-later
// SPDX-FileNotice: Part of the Fission 180 project (a fork of FreeCAD).

#ifndef PART_KEPTSHAPE_H
#define PART_KEPTSHAPE_H

#include <vector>

#include <BRep_ListOfCurveRepresentation.hxx>
#include <BRep_ListOfPointRepresentation.hxx>
#include <BRep_TEdge.hxx>
#include <BRep_TFace.hxx>
#include <BRep_TVertex.hxx>
#include <Geom_Surface.hxx>
#include <TopLoc_Location.hxx>
#include <TopoDS_Shape.hxx>
#include <gp_Pnt.hxx>

#include <Mod/Part/PartGlobal.h>

// FISSION180: core-patches.md #67

namespace Part
{

/** The points, curves, surfaces and tolerances of a shape, as they are when this is made.
 *
 * A round or a chamfer is computed on the shape itself, not on a copy: OpenCASCADE raises tolerances
 * of the shape it is given and may write other curves into its edges, also when nothing comes out of
 * it. That shape is the step before, which nobody computes again.
 */
class PartExport KeptShape
{
public:
    explicit KeptShape(const TopoDS_Shape& shape);

    /// Everything as it was: for a shape of which nothing came.
    void putBack() const;

    /** The edges at which a face closes on itself have two curves on it. Where one of them went
     * missing, both are put back: without it the face, and so the shape, is another one. */
    void putSeamsBack() const;

    /** Tolerances of a result that is not valid: what is new in it gets `tolerance`. What it shares
     * with the shape it was made of is put back as it was. */
    void limitTolerance(const TopoDS_Shape& result, double tolerance) const;

private:
    struct Vertex
    {
        Handle(BRep_TVertex) shape;
        double tolerance;
        gp_Pnt point;
        BRep_ListOfPointRepresentation points;
    };
    struct Edge
    {
        Handle(BRep_TEdge) shape;
        double tolerance;
        bool sameParameter;
        bool sameRange;
        bool degenerated;
        BRep_ListOfCurveRepresentation curves;
    };
    struct Face
    {
        Handle(BRep_TFace) shape;
        double tolerance;
        Handle(Geom_Surface) surface;
        TopLoc_Location location;
        bool naturalRestriction;
    };

    std::vector<Vertex> vertices;
    std::vector<Edge> edges;
    std::vector<Face> faces;
};

/** Stands in a function that makes a round or a chamfer of a shape, before OpenCASCADE gets it.
 *
 * On every way out of that function without done() the shape is put back as it was: an error, or a
 * result that nobody gets. After done() only its seams are: what came of it stands on its corners.
 */
class PartExport KeptInput
{
public:
    explicit KeptInput(const TopoDS_Shape& shape)
        : kept(shape)
    {}
    ~KeptInput();

    KeptInput(const KeptInput&) = delete;
    KeptInput(KeptInput&&) = delete;
    KeptInput& operator=(const KeptInput&) = delete;
    KeptInput& operator=(KeptInput&&) = delete;

    void done()
    {
        isDone = true;
    }

private:
    KeptShape kept;
    bool isDone = false;
};

}  // namespace Part

#endif  // PART_KEPTSHAPE_H
