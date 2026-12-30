// SPDX-License-Identifier: LGPL-2.1-or-later
// FISSION180: this file is not in FreeCAD (docs/fission180/core-patches.md #51)

#include <algorithm>
#include <cmath>
#include <memory>
#include <vector>

#include <BRepClass3d_SolidClassifier.hxx>
#include <BRepClass3d_SolidExplorer.hxx>
#include <BRep_Tool.hxx>
#include <Bnd_Box.hxx>
#include <Geom_BSplineCurve.hxx>
#include <Geom_BSplineSurface.hxx>
#include <Geom_BezierCurve.hxx>
#include <Geom_BezierSurface.hxx>
#include <Geom_Circle.hxx>
#include <Geom_ConicalSurface.hxx>
#include <Geom_CylindricalSurface.hxx>
#include <Geom_Line.hxx>
#include <Geom_Plane.hxx>
#include <Geom_RectangularTrimmedSurface.hxx>
#include <Geom_TrimmedCurve.hxx>
#include <IntCurvesFace_Intersector.hxx>
#include <Precision.hxx>
#include <TopExp_Explorer.hxx>
#include <TopTools_MapOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Face.hxx>
#include <TopoDS_Solid.hxx>
#include <gp_Lin.hxx>
#include <math_BullardGenerator.hxx>

#include "InsideOut.h"

namespace
{

/// A face as this test needs it: a box that surely holds it, and OpenCASCADE's line and face intersection,
/// made when a line comes near
struct Side
{
    TopoDS_Face face;
    Bnd_Box box;            // void: not known, the face is always looked at
    bool measured = false;  // box was tried
    std::unique_ptr<IntCurvesFace_Intersector> meets;
};

/// Adds a curve's box, from its points alone. False for a kind that is not known here
bool addCurve(const Handle(Geom_Curve) & any, const gp_Trsf& place, double first, double last, Bnd_Box& box)
{
    Handle(Geom_Curve) curve = any;
    while (curve->IsKind(STANDARD_TYPE(Geom_TrimmedCurve))) {
        curve = Handle(Geom_TrimmedCurve)::DownCast(curve)->BasisCurve();
    }
    if (curve->IsKind(STANDARD_TYPE(Geom_Line))) {
        if (Precision::IsInfinite(first) || Precision::IsInfinite(last)) {
            return false;
        }
        box.Add(curve->Value(first).Transformed(place));
        box.Add(curve->Value(last).Transformed(place));
        return true;
    }
    if (auto circle = Handle(Geom_Circle)::DownCast(curve)) {
        const gp_Pnt middle = circle->Position().Location().Transformed(place);
        const double radius = circle->Radius() * std::fabs(place.ScaleFactor());
        box.Add(middle.Translated(gp_Vec(radius, radius, radius)));
        box.Add(middle.Translated(gp_Vec(-radius, -radius, -radius)));
        return true;
    }
    if (auto spline = Handle(Geom_BSplineCurve)::DownCast(curve)) {
        for (int i = 1; i <= spline->NbPoles(); ++i) {
            box.Add(spline->Pole(i).Transformed(place));
        }
        return true;
    }
    if (auto bezier = Handle(Geom_BezierCurve)::DownCast(curve)) {
        for (int i = 1; i <= bezier->NbPoles(); ++i) {
            box.Add(bezier->Pole(i).Transformed(place));
        }
        return true;
    }
    return false;
}

/** A box that surely holds the face, from points alone; void when there is no such quick answer.
 *
 * A flat face, and one on a cylinder or cone, lies between the points of its border (straight lines lead from
 * border to border through each of its points); a spline surface lies between its poles.
 */
Bnd_Box boxOf(const TopoDS_Face& face)
{
    const Bnd_Box unknown;
    TopLoc_Location location;
    Handle(Geom_Surface) surface = BRep_Tool::Surface(face, location);
    if (surface.IsNull()) {
        return unknown;
    }
    while (surface->IsKind(STANDARD_TYPE(Geom_RectangularTrimmedSurface))) {
        surface = Handle(Geom_RectangularTrimmedSurface)::DownCast(surface)->BasisSurface();
    }
    Bnd_Box box;
    double tolerance = BRep_Tool::Tolerance(face);
    if (auto spline = Handle(Geom_BSplineSurface)::DownCast(surface)) {
        for (int i = 1; i <= spline->NbUPoles(); ++i) {
            for (int j = 1; j <= spline->NbVPoles(); ++j) {
                box.Add(spline->Pole(i, j).Transformed(location.Transformation()));
            }
        }
    }
    else if (auto bezier = Handle(Geom_BezierSurface)::DownCast(surface)) {
        for (int i = 1; i <= bezier->NbUPoles(); ++i) {
            for (int j = 1; j <= bezier->NbVPoles(); ++j) {
                box.Add(bezier->Pole(i, j).Transformed(location.Transformation()));
            }
        }
    }
    else if (surface->IsKind(STANDARD_TYPE(Geom_Plane))
             || surface->IsKind(STANDARD_TYPE(Geom_CylindricalSurface))
             || surface->IsKind(STANDARD_TYPE(Geom_ConicalSurface))) {
        for (TopExp_Explorer it(face, TopAbs_EDGE); it.More(); it.Next()) {
            const TopoDS_Edge& edge = TopoDS::Edge(it.Current());
            tolerance = std::max(tolerance, BRep_Tool::Tolerance(edge));
            if (BRep_Tool::Degenerated(edge)) {  // the tip of a cone
                TopExp_Explorer corner(edge, TopAbs_VERTEX);
                if (!corner.More()) {
                    return unknown;
                }
                const TopoDS_Vertex& tip = TopoDS::Vertex(corner.Current());
                tolerance = std::max(tolerance, BRep_Tool::Tolerance(tip));
                box.Add(BRep_Tool::Pnt(tip));
                continue;
            }
            double first = 0.0;
            double last = 0.0;
            TopLoc_Location place;
            Handle(Geom_Curve) curve = BRep_Tool::Curve(edge, place, first, last);
            if (curve.IsNull() || !addCurve(curve, place.Transformation(), first, last, box)) {
                return unknown;
            }
        }
    }
    if (!box.IsVoid()) {
        box.Enlarge(2.0 * tolerance + 1e-3);  // far more than any rounding
    }
    return box;
}

/// Can the line meet the box before the parameter until?
bool comesNear(const gp_Lin& line, const Bnd_Box& box, double until)
{
    double low[3];
    double high[3];
    box.Get(low[0], low[1], low[2], high[0], high[1], high[2]);
    double from = -RealLast();
    double to = until;
    for (int i = 0; i < 3; ++i) {
        const double start = line.Location().Coord(i + 1);
        const double way = line.Direction().Coord(i + 1);
        if (std::fabs(way) < 1e-9) {  // (as good as parallel: 1e-9 is nothing over the size of a part)
            if (start < low[i] - 1.0 || start > high[i] + 1.0) {
                return false;
            }
            continue;
        }
        double one = (low[i] - start) / way;
        double two = (high[i] - start) / way;
        if (one > two) {
            std::swap(one, two);
        }
        from = std::max(from, one);
        to = std::min(to, two);
        if (from > to) {
            return false;
        }
    }
    return true;
}

bool normalOf(const TopoDS_Face& face, double u, double v, gp_Dir& normal)
{
    gp_Pnt point;
    gp_Vec alongU;
    gp_Vec alongV;
    BRep_Tool::Surface(face)->D1(u, v, point, alongU, alongV);
    gp_Vec across = alongU.Crossed(alongV);
    if (across.Magnitude() <= gp::Resolution()) {
        return false;
    }
    across.Normalize();
    normal.SetXYZ(across.XYZ());
    if (face.Orientation() == TopAbs_REVERSED) {
        normal.Reverse();
    }
    return true;
}

}  // namespace

bool Part::isInsideOut(const TopoDS_Solid& solid)
{
    std::vector<Side> sides;
    TopTools_MapOfShape seen;
    bool twice = false;
    for (TopExp_Explorer shell(solid, TopAbs_SHELL); shell.More(); shell.Next()) {
        for (TopExp_Explorer face(shell.Current(), TopAbs_FACE); face.More(); face.Next()) {
            twice = !seen.Add(face.Current()) || twice;
            sides.emplace_back();
            sides.back().face = TopoDS::Face(face.Current());
        }
    }
    if (twice || sides.empty()) {  // a face that is there twice, no face at all: OpenCASCADE's own answer
        BRepClass3d_SolidClassifier test(solid);
        test.PerformInfinitePoint(Precision::Confusion());
        return test.State() == TopAbs_IN;
    }

    // (the order, the numbers and the comparisons below are those of BRepClass3d_SClassifier)
    math_BullardGenerator random;
    for (int round = 0; round < 10; ++round) {
        for (const Side& start : sides) {
            double where = 0.1 + 0.8 * random.NextReal();
            gp_Pnt point;
            double u = 0.0;
            double v = 0.0;
            gp_Dir normal;
            if (!BRepClass3d_SolidExplorer::FindAPointInTheFace(start.face, point, u, v, where)
                || !normalOf(start.face, u, v, normal)) {
                continue;
            }
            const gp_Lin line(point, -normal);
            double nearest = RealLast();
            TopAbs_State state = TopAbs_OUT;
            IntCurveSurface_TransitionOnCurve crossing = IntCurveSurface_Tangent;
            for (Side& side : sides) {
                if (!side.meets) {
                    if (!side.measured) {
                        side.measured = true;
                        side.box = boxOf(side.face);
                    }
                    if (!side.box.IsVoid() && !comesNear(line, side.box, nearest)) {
                        continue;
                    }
                    side.meets = std::make_unique<IntCurvesFace_Intersector>(
                        side.face,
                        Precision::Confusion(),
                        Standard_True,
                        Standard_False
                    );
                }
                side.meets->Perform(line, -RealLast(), nearest);
                if (!side.meets->IsDone() || side.meets->NbPnt() == 0) {
                    continue;
                }
                int first = 1;
                for (int i = 2; i <= side.meets->NbPnt(); ++i) {
                    if (side.meets->WParameter(i) < side.meets->WParameter(first)) {
                        first = i;
                    }
                }
                nearest = side.meets->WParameter(first);
                state = side.meets->State(first);
                crossing = side.meets->Transition(first);
            }
            if (state == TopAbs_IN) {
                if (crossing == IntCurveSurface_Out) {
                    return true;
                }
                if (crossing == IntCurveSurface_In) {
                    return false;
                }
            }
        }
    }
    return false;  // (on the border, or no answer: not inside out, as OpenCASCADE's users of the test have it)
}
