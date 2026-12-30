// SPDX-License-Identifier: LGPL-2.1-or-later
// FISSION180: this file is not in FreeCAD (docs/fission180/core-patches.md #49)

#include <cmath>

#include <Adaptor3d_Curve.hxx>
#include <Adaptor3d_Surface.hxx>
#include <BRepAdaptor_Curve.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <BRep_Tool.hxx>
#include <Geom2d_Curve.hxx>
#include <Geom_BSplineCurve.hxx>
#include <Geom_BSplineSurface.hxx>
#include <Geom_BezierCurve.hxx>
#include <Geom_BezierSurface.hxx>
#include <TopExp.hxx>
#include <TopLoc_Location.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Iterator.hxx>
#include <gp_Circ.hxx>
#include <gp_Cone.hxx>
#include <gp_Cylinder.hxx>
#include <gp_Elips.hxx>
#include <gp_Hypr.hxx>
#include <gp_Lin.hxx>
#include <gp_Parab.hxx>
#include <gp_Pln.hxx>
#include <gp_Sphere.hxx>
#include <gp_Torus.hxx>

#include "SameShape.h"

namespace
{

constexpr double Near = 1e-9;

bool same(double a, double b)
{
    return a == b || std::fabs(a - b) <= Near;
}

bool same(const gp_XYZ& a, const gp_XYZ& b)
{
    return same(a.X(), b.X()) && same(a.Y(), b.Y()) && same(a.Z(), b.Z());
}

bool same(const gp_Pnt& a, const gp_Pnt& b)
{
    return same(a.XYZ(), b.XYZ());
}

bool same(const gp_Dir& a, const gp_Dir& b)
{
    return same(a.XYZ(), b.XYZ());
}

template<typename Axes>  // gp_Ax2, gp_Ax3
bool sameAxes(const Axes& a, const Axes& b)
{
    return same(a.Location(), b.Location()) && same(a.Direction(), b.Direction())
        && same(a.XDirection(), b.XDirection()) && same(a.YDirection(), b.YDirection());
}

bool same(const Handle(Geom_BSplineCurve) & a, const Handle(Geom_BSplineCurve) & b)
{
    if (a.IsNull() || b.IsNull() || a->Degree() != b->Degree() || a->NbPoles() != b->NbPoles()
        || a->NbKnots() != b->NbKnots() || a->IsPeriodic() != b->IsPeriodic()) {
        return false;
    }
    for (int i = 1; i <= a->NbPoles(); ++i) {
        if (!same(a->Pole(i), b->Pole(i)) || !same(a->Weight(i), b->Weight(i))) {
            return false;
        }
    }
    for (int i = 1; i <= a->NbKnots(); ++i) {
        if (!same(a->Knot(i), b->Knot(i)) || a->Multiplicity(i) != b->Multiplicity(i)) {
            return false;
        }
    }
    return true;
}

bool same(const Handle(Geom_BezierCurve) & a, const Handle(Geom_BezierCurve) & b)
{
    if (a.IsNull() || b.IsNull() || a->NbPoles() != b->NbPoles()) {
        return false;
    }
    for (int i = 1; i <= a->NbPoles(); ++i) {
        if (!same(a->Pole(i), b->Pole(i)) || !same(a->Weight(i), b->Weight(i))) {
            return false;
        }
    }
    return true;
}

template<typename Surface>  // Geom_BSplineSurface, Geom_BezierSurface
bool samePoles(const Surface& a, const Surface& b)
{
    if (a.NbUPoles() != b.NbUPoles() || a.NbVPoles() != b.NbVPoles()) {
        return false;
    }
    for (int u = 1; u <= a.NbUPoles(); ++u) {
        for (int v = 1; v <= a.NbVPoles(); ++v) {
            if (!same(a.Pole(u, v), b.Pole(u, v)) || !same(a.Weight(u, v), b.Weight(u, v))) {
                return false;
            }
        }
    }
    return true;
}

bool same(const Handle(Geom_BSplineSurface) & a, const Handle(Geom_BSplineSurface) & b)
{
    if (a.IsNull() || b.IsNull() || a->UDegree() != b->UDegree() || a->VDegree() != b->VDegree()
        || a->NbUKnots() != b->NbUKnots() || a->NbVKnots() != b->NbVKnots()
        || a->IsUPeriodic() != b->IsUPeriodic() || a->IsVPeriodic() != b->IsVPeriodic()) {
        return false;
    }
    for (int i = 1; i <= a->NbUKnots(); ++i) {
        if (!same(a->UKnot(i), b->UKnot(i)) || a->UMultiplicity(i) != b->UMultiplicity(i)) {
            return false;
        }
    }
    for (int i = 1; i <= a->NbVKnots(); ++i) {
        if (!same(a->VKnot(i), b->VKnot(i)) || a->VMultiplicity(i) != b->VMultiplicity(i)) {
            return false;
        }
    }
    return samePoles(*a, *b);
}

bool same(const Adaptor3d_Curve& a, const Adaptor3d_Curve& b)
{
    if (a.GetType() != b.GetType() || !same(a.FirstParameter(), b.FirstParameter())
        || !same(a.LastParameter(), b.LastParameter())) {
        return false;
    }
    switch (a.GetType()) {
        case GeomAbs_Line:
            return same(a.Line().Location(), b.Line().Location())
                && same(a.Line().Direction(), b.Line().Direction());
        case GeomAbs_Circle:
            return sameAxes(a.Circle().Position(), b.Circle().Position())
                && same(a.Circle().Radius(), b.Circle().Radius());
        case GeomAbs_Ellipse:
            return sameAxes(a.Ellipse().Position(), b.Ellipse().Position())
                && same(a.Ellipse().MajorRadius(), b.Ellipse().MajorRadius())
                && same(a.Ellipse().MinorRadius(), b.Ellipse().MinorRadius());
        case GeomAbs_Hyperbola:
            return sameAxes(a.Hyperbola().Position(), b.Hyperbola().Position())
                && same(a.Hyperbola().MajorRadius(), b.Hyperbola().MajorRadius())
                && same(a.Hyperbola().MinorRadius(), b.Hyperbola().MinorRadius());
        case GeomAbs_Parabola:
            return sameAxes(a.Parabola().Position(), b.Parabola().Position())
                && same(a.Parabola().Focal(), b.Parabola().Focal());
        case GeomAbs_BezierCurve:
            return same(a.Bezier(), b.Bezier());
        case GeomAbs_BSplineCurve:
            return same(a.BSpline(), b.BSpline());
        default:
            return false;
    }
}

bool same(const Adaptor3d_Surface& a, const Adaptor3d_Surface& b)
{
    if (a.GetType() != b.GetType()) {
        return false;
    }
    switch (a.GetType()) {
        case GeomAbs_Plane:
            return sameAxes(a.Plane().Position(), b.Plane().Position());
        case GeomAbs_Cylinder:
            return sameAxes(a.Cylinder().Position(), b.Cylinder().Position())
                && same(a.Cylinder().Radius(), b.Cylinder().Radius());
        case GeomAbs_Cone:
            return sameAxes(a.Cone().Position(), b.Cone().Position())
                && same(a.Cone().RefRadius(), b.Cone().RefRadius())
                && same(a.Cone().SemiAngle(), b.Cone().SemiAngle());
        case GeomAbs_Sphere:
            return sameAxes(a.Sphere().Position(), b.Sphere().Position())
                && same(a.Sphere().Radius(), b.Sphere().Radius());
        case GeomAbs_Torus:
            return sameAxes(a.Torus().Position(), b.Torus().Position())
                && same(a.Torus().MajorRadius(), b.Torus().MajorRadius())
                && same(a.Torus().MinorRadius(), b.Torus().MinorRadius());
        case GeomAbs_BezierSurface: {
            const auto one = a.Bezier();
            const auto other = b.Bezier();
            return !one.IsNull() && !other.IsNull() && samePoles(*one, *other);
        }
        case GeomAbs_BSplineSurface:
            return same(a.BSpline(), b.BSpline());
        case GeomAbs_SurfaceOfExtrusion:
            return same(a.Direction(), b.Direction()) && same(*a.BasisCurve(), *b.BasisCurve());
        case GeomAbs_SurfaceOfRevolution:
            return same(a.AxeOfRevolution().Location(), b.AxeOfRevolution().Location())
                && same(a.AxeOfRevolution().Direction(), b.AxeOfRevolution().Direction())
                && same(*a.BasisCurve(), *b.BasisCurve());
        case GeomAbs_OffsetSurface:
            return same(a.OffsetValue(), b.OffsetValue()) && same(*a.BasisSurface(), *b.BasisSurface());
        default:
            return false;
    }
}

bool sameEdge(const TopoDS_Edge& a, const TopoDS_Edge& b)
{
    if (!same(BRep_Tool::Tolerance(a), BRep_Tool::Tolerance(b))
        || BRep_Tool::Degenerated(a) != BRep_Tool::Degenerated(b)
        || BRep_Tool::SameParameter(a) != BRep_Tool::SameParameter(b)
        || BRep_Tool::SameRange(a) != BRep_Tool::SameRange(b)) {
        return false;
    }
    if (BRep_Tool::Degenerated(a)) {
        double firstA {};
        double lastA {};
        double firstB {};
        double lastB {};
        BRep_Tool::Range(a, firstA, lastA);
        BRep_Tool::Range(b, firstB, lastB);
        return same(firstA, firstB) && same(lastA, lastB);
    }
    return same(BRepAdaptor_Curve(a), BRepAdaptor_Curve(b));
}

/// The line an edge follows on its face, which says what is inside of it.
bool sameOnFace(const TopoDS_Edge& a, const TopoDS_Face& faceA, const TopoDS_Edge& b, const TopoDS_Face& faceB)
{
    double firstA {};
    double lastA {};
    double firstB {};
    double lastB {};
    const auto curveA = BRep_Tool::CurveOnSurface(a, faceA, firstA, lastA);
    const auto curveB = BRep_Tool::CurveOnSurface(b, faceB, firstB, lastB);
    if (curveA.IsNull() || curveB.IsNull()) {
        return curveA.IsNull() && curveB.IsNull();
    }
    if (!same(firstA, firstB) || !same(lastA, lastB)) {
        return false;
    }
    constexpr int Steps = 4;
    for (int i = 0; i <= Steps; ++i) {
        const double at = firstA + (lastA - firstA) * i / Steps;
        const gp_Pnt2d one = curveA->Value(at);
        const gp_Pnt2d other = curveB->Value(at);
        if (!same(one.X(), other.X()) || !same(one.Y(), other.Y())) {
            return false;
        }
    }
    return true;
}

bool sameFace(const TopoDS_Face& a, const TopoDS_Face& b)
{
    if (!same(BRep_Tool::Tolerance(a), BRep_Tool::Tolerance(b))
        || BRep_Tool::NaturalRestriction(a) != BRep_Tool::NaturalRestriction(b)) {
        return false;
    }
    const BRepAdaptor_Surface surfaceA(a, Standard_False);
    const BRepAdaptor_Surface surfaceB(b, Standard_False);
    if (!same(surfaceA, surfaceB)) {
        return false;
    }
    if (surfaceA.GetType() == GeomAbs_Plane) {
        return true;  // the edges say it all, and most planes have no lines of their own
    }
    for (TopoDS_Iterator wireA(a), wireB(b); wireA.More() && wireB.More(); wireA.Next(), wireB.Next()) {
        TopoDS_Iterator edgeA(wireA.Value());
        TopoDS_Iterator edgeB(wireB.Value());
        for (; edgeA.More() && edgeB.More(); edgeA.Next(), edgeB.Next()) {
            if (edgeA.Value().ShapeType() == TopAbs_EDGE && edgeB.Value().ShapeType() == TopAbs_EDGE
                && !sameOnFace(TopoDS::Edge(edgeA.Value()), a, TopoDS::Edge(edgeB.Value()), b)) {
                return false;
            }
        }
    }
    return true;
}

bool sameGeometry(const TopoDS_Shape& a, const TopoDS_Shape& b)
{
    switch (a.ShapeType()) {
        case TopAbs_VERTEX:
            return same(BRep_Tool::Pnt(TopoDS::Vertex(a)), BRep_Tool::Pnt(TopoDS::Vertex(b)))
                && same(BRep_Tool::Tolerance(TopoDS::Vertex(a)), BRep_Tool::Tolerance(TopoDS::Vertex(b)));
        case TopAbs_EDGE:
            return sameEdge(TopoDS::Edge(a), TopoDS::Edge(b));
        case TopAbs_FACE:
            return sameFace(TopoDS::Face(a), TopoDS::Face(b));
        default:
            return true;
    }
}

}  // namespace

bool Part::isSameShape(const TopoDS_Shape& one, const TopoDS_Shape& other)
{
    if (one.IsNull() || other.IsNull() || one.Orientation() != other.Orientation()) {
        return false;
    }
    const TopoDS_Shape a = one.Located(TopLoc_Location());
    const TopoDS_Shape b = other.Located(TopLoc_Location());
    if (a.IsPartner(b)) {
        return true;
    }

    TopTools_IndexedMapOfShape partsA;
    TopTools_IndexedMapOfShape partsB;
    TopExp::MapShapes(a, partsA);
    TopExp::MapShapes(b, partsB);
    if (partsA.Extent() != partsB.Extent()) {
        return false;
    }
    // first how they are put together, then (it takes longer) what they are
    for (int i = 1; i <= partsA.Extent(); ++i) {
        const TopoDS_Shape& partA = partsA(i);
        const TopoDS_Shape& partB = partsB(i);
        if (partA.ShapeType() != partB.ShapeType() || partA.Orientation() != partB.Orientation()
            || partA.Closed() != partB.Closed()) {
            return false;
        }
        TopoDS_Iterator childA(partA);
        TopoDS_Iterator childB(partB);
        for (; childA.More() && childB.More(); childA.Next(), childB.Next()) {
            if (childA.Value().Orientation() != childB.Value().Orientation()
                || partsA.FindIndex(childA.Value()) != partsB.FindIndex(childB.Value())) {
                return false;
            }
        }
        if (childA.More() || childB.More()) {
            return false;
        }
    }
    for (int i = 1; i <= partsA.Extent(); ++i) {
        if (!sameGeometry(partsA(i), partsB(i))) {
            return false;
        }
    }
    return true;
}
