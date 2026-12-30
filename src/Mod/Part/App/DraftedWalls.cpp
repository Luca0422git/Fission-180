// SPDX-License-Identifier: LGPL-2.1-or-later
// SPDX-FileNotice: Part of the Fission 180 project (a fork of FreeCAD).

#include <algorithm>
#include <cmath>
#include <vector>

#include <BRep_Tool.hxx>
#include <Draft_IndexedDataMapOfFaceFaceInfo.hxx>
#include <Draft_Modification.hxx>
#include <Geom2d_Curve.hxx>
#include <Geom_ConicalSurface.hxx>
#include <Geom_RectangularTrimmedSurface.hxx>
#include <Precision.hxx>
#include <Standard_ConstructionError.hxx>
#include <TopExp.hxx>
#include <TopExp_Explorer.hxx>
#include <TopTools_IndexedDataMapOfShapeListOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Face.hxx>
#include <TopoDS_Shape.hxx>
#include <gp_Cone.hxx>
#include <gp_Dir.hxx>
#include <gp_Pln.hxx>
#include <gp_Vec.hxx>

#include "DraftedWalls.h"

// FISSION180: core-patches.md #68

namespace
{

/// How much more the second wall is tilted, as a part of its angle: at 45 degrees 0.00000001 mm on a
/// wall of 1 m. (A fixed part of a degree made drafts by 1 degree not valid that are valid without.)
constexpr double Step = 1e-11;

// The new surfaces, which Draft_Modification keeps to itself: only an explicit instantiation may name
// them
Draft_IndexedDataMapOfFaceFaceInfo& newSurfaces(Draft_Modification& draft);

template<Draft_IndexedDataMapOfFaceFaceInfo Draft_Modification::*Member>
struct Opened
{
    friend Draft_IndexedDataMapOfFaceFaceInfo& newSurfaces(Draft_Modification& draft)
    {
        return draft.*Member;
    }
};

template struct Opened<&Draft_Modification::myFMap>;

/// What it was, but for an edge that has vanished
class DraftModification: public Draft_Modification
{
public:
    DraftModification()
        : Draft_Modification(TopoDS_Shape())
    {}

    Standard_Boolean NewCurve2d(
        const TopoDS_Edge& edge,
        const TopoDS_Face& face,
        const TopoDS_Edge& newEdge,
        const TopoDS_Face& newFace,
        Handle(Geom2d_Curve) & curve,
        Standard_Real& tolerance
    ) override
    {
        double first {};
        double last {};
        BRep_Tool::Range(newEdge, first, last);
        // (ProjLib_ComputeApprox goes from one end to the other in at least two steps)
        const double most = std::max(std::fabs(first), std::fabs(last));
        if (first <= last && most + (last - first) / 2 == most) {
            throw Standard_ConstructionError("An edge vanishes");
        }
        return Draft_Modification::NewCurve2d(edge, face, newEdge, newFace, curve, tolerance);
    }
};

/// The cone behind a surface; null when it is something else
Handle(Geom_ConicalSurface) coneOf(Handle(Geom_Surface) surface)
{
    if (const auto part = Handle(Geom_RectangularTrimmedSurface)::DownCast(surface)) {
        surface = part->BasisSurface();
    }
    return Handle(Geom_ConicalSurface)::DownCast(surface);
}

/// The same wall, tilted by so much more about the plane where it stays
Handle(Geom_Surface)
    tilted(const Handle(Geom_Surface) & wall, double more, const gp_Pln& neutralPlane)
{
    const gp_Cone cone = coneOf(wall)->Cone();
    const gp_Dir up = neutralPlane.Axis().Direction();
    const double z = gp_Vec(cone.Location(), neutralPlane.Location()).Dot(gp_Vec(up))
        / up.Dot(cone.Axis().Direction());
    const double angle = cone.SemiAngle() + std::copysign(more, cone.SemiAngle());
    const double radius = cone.RefRadius() + z * (std::tan(cone.SemiAngle()) - std::tan(angle));
    const Handle(Geom_ConicalSurface) res
        = new Geom_ConicalSurface(gp_Cone(cone.Position(), angle, std::max(radius, 0.0)));

    const auto part = Handle(Geom_RectangularTrimmedSurface)::DownCast(wall);
    if (part.IsNull()) {
        return res;
    }
    double u1 {};
    double u2 {};
    double v1 {};
    double v2 {};
    part->Bounds(u1, u2, v1, v2);
    // (one that ends just before the tip of the cone still does)
    const double tip = -cone.RefRadius() / std::sin(cone.SemiAngle());
    const double tipNow = -res->RefRadius() / std::sin(angle);
    for (double* v : {&v1, &v2}) {
        if (std::fabs(*v - tip) < 1e-6) {
            *v += tipNow - tip;
        }
    }
    return new Geom_RectangularTrimmedSurface(res, u1, u2, v1, v2);
}

}  // namespace

Part::DraftedWalls::DraftedWalls()
{
    myModification = new DraftModification;
}

void Part::DraftedWalls::tiltApart(const gp_Pln& neutralPlane)
{
    const auto draft = Handle(Draft_Modification)::DownCast(myModification);
    if (draft.IsNull()) {
        return;
    }
    Draft_IndexedDataMapOfFaceFaceInfo& walls = newSurfaces(*draft);
    TopTools_IndexedDataMapOfShapeListOfShape facesOfEdge;
    for (int i = 1; i <= walls.Extent(); ++i) {
        const TopoDS_Face face = walls.FindKey(i);
        const Handle(Geom_ConicalSurface) cone = coneOf(walls(i).Geometry());
        if (cone.IsNull()) {
            continue;
        }
        if (facesOfEdge.IsEmpty()) {
            TopExp::MapShapesAndAncestors(myInitialShape, TopAbs_EDGE, TopAbs_FACE, facesOfEdge);
        }
        // the half angles of the cones that it meets at an edge, but for those that come after it
        std::vector<double> taken;
        for (TopExp_Explorer it(face, TopAbs_EDGE); it.More(); it.Next()) {
            const TopoDS_Edge& edge = TopoDS::Edge(it.Current());
            for (const TopoDS_Shape& shape : facesOfEdge.FindFromKey(edge)) {
                const TopoDS_Face& other = TopoDS::Face(shape);
                const int at = walls.FindIndex(other);
                if (other.IsSame(face) || at > i
                    || BRep_Tool::Continuity(edge, face, other) >= GeomAbs_G1) {
                    continue;
                }
                const Handle(Geom_ConicalSurface) met
                    = coneOf(at > 0 ? walls(at).Geometry() : BRep_Tool::Surface(other));
                const gp_Dir along = cone->Axis().Direction();
                if (!met.IsNull()
                    && met->Axis().Direction().IsParallel(along, Precision::Confusion())) {
                    taken.push_back(std::fabs(met->SemiAngle()));
                }
            }
        }
        const double angle = std::fabs(cone->SemiAngle());
        const double step = angle * Step;
        double more = 0.0;
        while (std::any_of(taken.begin(), taken.end(), [&](double one) {
            return std::fabs(one - angle - more) < step / 2;
        })) {
            more += step;
        }
        if (more > 0.0) {
            walls(i).ChangeGeometry() = tilted(walls(i).Geometry(), more, neutralPlane);
        }
    }
}
