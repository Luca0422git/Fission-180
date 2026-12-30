// SPDX-License-Identifier: LGPL-2.1-or-later
// SPDX-FileNotice: Part of the Fission 180 project (a fork of FreeCAD).

#include <algorithm>
#include <cmath>
#include <limits>
#include <map>
#include <numbers>
#include <set>
#include <utility>
#include <vector>

#include <Adaptor3d_TopolTool.hxx>
#include <BRepTools.hxx>
#include <BRep_Tool.hxx>
#include <Draft_IndexedDataMapOfEdgeEdgeInfo.hxx>
#include <Draft_IndexedDataMapOfFaceFaceInfo.hxx>
#include <Draft_Modification.hxx>
#include <Geom2d_Curve.hxx>
#include <GeomAdaptor_Curve.hxx>
#include <GeomAdaptor_Surface.hxx>
#include <Geom_ConicalSurface.hxx>
#include <Geom_Plane.hxx>
#include <Geom_RectangularTrimmedSurface.hxx>
#include <Geom_TrimmedCurve.hxx>
#include <IntPatch_ArcFunction.hxx>
#include <IntPatch_TheSOnBounds.hxx>
#include <IntSurf_Quadric.hxx>
#include <Precision.hxx>
#include <ProjLib_ProjectedCurve.hxx>
#include <Standard_ConstructionError.hxx>
#include <TopExp.hxx>
#include <TopExp_Explorer.hxx>
#include <TopTools_IndexedDataMapOfShapeListOfShape.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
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

/// How much more a wall is tilted that has to give way, as a part of its angle: at 45 degrees
/// 0.00000001 mm on a wall of 1 m. (A fixed part of a degree made drafts by 1 degree not valid that
/// are valid without.)
constexpr double Step = 1e-11;

/// So many points of a line are looked at, at most, to find where it crosses a surface: less than a
/// thousand are usual, two thousand millions when rounding is taken for crossings
constexpr int MostPoints = 1000000;

/// And so many for a wall that is to take the place of one that was not found
constexpr int MostPointsOfAnother = 100000;

/// And so many of an edge that is only a few numbers long
constexpr int MostPointsOfAnEdge = 100000;

// The new surfaces and the edges, which Draft_Modification keeps to itself: only an explicit
// instantiation may name them
Draft_IndexedDataMapOfFaceFaceInfo& newSurfaces(Draft_Modification& draft);
Draft_IndexedDataMapOfEdgeEdgeInfo& newEdges(Draft_Modification& draft);

template<Draft_IndexedDataMapOfFaceFaceInfo Draft_Modification::*Member>
struct OpenedFaces
{
    friend Draft_IndexedDataMapOfFaceFaceInfo& newSurfaces(Draft_Modification& draft)
    {
        return draft.*Member;
    }
};

template<Draft_IndexedDataMapOfEdgeEdgeInfo Draft_Modification::*Member>
struct OpenedEdges
{
    friend Draft_IndexedDataMapOfEdgeEdgeInfo& newEdges(Draft_Modification& draft)
    {
        return draft.*Member;
    }
};

template struct OpenedFaces<&Draft_Modification::myFMap>;
template struct OpenedEdges<&Draft_Modification::myEMap>;

/// A curve that gives up when it is asked for too many points
class CountedCurve: public GeomAdaptor_Curve
{
public:
    CountedCurve(const Handle(Geom_Curve) & curve, double first, double last)
        : GeomAdaptor_Curve(curve, first, last)
    {}

    gp_Pnt Value(const Standard_Real at) const override
    {
        count();
        return GeomAdaptor_Curve::Value(at);
    }

    void D0(const Standard_Real at, gp_Pnt& point) const override
    {
        count();
        GeomAdaptor_Curve::D0(at, point);
    }

    void D1(const Standard_Real at, gp_Pnt& point, gp_Vec& first) const override
    {
        count();
        GeomAdaptor_Curve::D1(at, point, first);
    }

    void D2(const Standard_Real at, gp_Pnt& point, gp_Vec& first, gp_Vec& second) const override
    {
        count();
        GeomAdaptor_Curve::D2(at, point, first, second);
    }

    bool gaveUp() const
    {
        return asked > MostPointsOfAnEdge;
    }

private:
    void count() const
    {
        if (++asked > MostPointsOfAnEdge) {
            throw Standard_ConstructionError("Too many points");
        }
    }

    mutable int asked {0};
};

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
        // (from one number to the next, where the edge is)
        const double most = std::max(std::fabs(first), std::fabs(last));
        const double least = std::nextafter(most, std::numeric_limits<double>::infinity()) - most;
        if (first < last && last - first < 100 * least
            && !isProjected(edge, face, first, last)) {
            throw Standard_ConstructionError("An edge vanishes");
        }
        return Draft_Modification::NewCurve2d(edge, face, newEdge, newFace, curve, tolerance);
    }

private:
    /** Whether OpenCASCADE comes back from laying an edge of almost no length into its face.
     * ProjLib_ComputeApprox goes along it in steps that may be too small to change the place where
     * it stands. The edge is laid here as Draft_Modification::NewCurve2d() does it.
     */
    bool isProjected(const TopoDS_Edge& edge, const TopoDS_Face& face, double first, double last)
    {
        const Draft_IndexedDataMapOfEdgeEdgeInfo& edges = newEdges(*this);
        const Draft_IndexedDataMapOfFaceFaceInfo& walls = newSurfaces(*this);
        if (!edges.Contains(edge) || !walls.Contains(face)) {
            return true;
        }
        const Draft_EdgeInfo& info = edges.FindFromKey(edge);
        if ((info.FirstFace().IsSame(face) && !info.FirstPC().IsNull())
            || (info.SecondFace().IsSame(face) && !info.SecondPC().IsNull())) {
            return true;  // known already
        }
        if (!info.NewGeometry()) {
            double before {};
            double after {};
            BRep_Tool::Range(edge, before, after);
            if (before <= first && last <= after) {
                return true;  // stays
            }
        }
        const Handle(Geom_Surface) surface = walls.FindFromKey(face).Geometry();
        if (surface.IsNull() || info.Geometry().IsNull()) {
            return true;
        }
        const Handle(Geom_TrimmedCurve) part
            = new Geom_TrimmedCurve(info.Geometry(), first, last);
        const Handle(CountedCurve) line
            = new CountedCurve(part, part->FirstParameter(), part->LastParameter());
        try {
            const ProjLib_ProjectedCurve laid(new GeomAdaptor_Surface(surface),
                                              line,
                                              BRep_Tool::Tolerance(edge));
        }
        catch (const Standard_Failure&) {
            // (another failure than ours is met by the draft itself)
        }
        return !line->gaveUp();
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

/// The distance of a line's points from a surface, asked for no longer than is usual
class CountedDistance: public IntPatch_ArcFunction
{
public:
    explicit CountedDistance(int most)
        : most(most)
    {}

    Standard_Boolean Value(const Standard_Real at, Standard_Real& distance) override
    {
        if (++asked > most) {
            throw Standard_ConstructionError("Too many points");
        }
        return IntPatch_ArcFunction::Value(at, distance);
    }

    bool gaveUp() const
    {
        return asked > most;
    }

private:
    int most;
    int asked {0};
};

/** Whether OpenCASCADE finds out in a usual time where the borders of a surface (of a cone: the
 * line where its angle begins) cross another one. This is what IntPatch_ImpImpIntersection does,
 * with the same numbers. Planes, cylinders and cones are looked at: others are cut in another way.
 */
bool bordersAreFound(const Handle(Geom_Surface) & surface,
                     const Handle(Geom_Surface) & other,
                     int most = MostPoints)
{
    // (a plane has no borders)
    if (surface.IsNull() || other.IsNull() || surface->IsKind(STANDARD_TYPE(Geom_Plane))) {
        return true;
    }
    const Handle(GeomAdaptor_Surface) first = new GeomAdaptor_Surface(surface);
    const GeomAdaptor_Surface second(other);
    const auto isKnown = [](GeomAbs_SurfaceType type) {
        return type == GeomAbs_Plane || type == GeomAbs_Cylinder || type == GeomAbs_Cone;
    };
    if (!isKnown(first->GetType()) || !isKnown(second.GetType())) {
        return true;
    }
    CountedDistance distance(most);
    if (second.GetType() == GeomAbs_Plane) {
        distance.SetQuadric(IntSurf_Quadric(second.Plane()));
    }
    else if (second.GetType() == GeomAbs_Cylinder) {
        distance.SetQuadric(IntSurf_Quadric(second.Cylinder()));
    }
    else {
        distance.SetQuadric(IntSurf_Quadric(second.Cone()));
    }
    const Handle(Adaptor3d_TopolTool) borders = new Adaptor3d_TopolTool(first);
    distance.Set(first);
    try {
        IntPatch_TheSOnBounds search;
        search.Perform(distance, borders, Precision::Confusion(), Precision::Confusion());
    }
    catch (const Standard_Failure&) {
        // (another failure than ours is met by the draft itself)
    }
    return !distance.gaveUp();
}

/// The surface of a face that is not drafted, as Draft_FaceInfo keeps it: without its limits
Handle(Geom_Surface) unchanged(const TopoDS_Face& face)
{
    const Handle(Geom_Surface) surface = BRep_Tool::Surface(face);
    const auto part = Handle(Geom_RectangularTrimmedSurface)::DownCast(surface);
    return part.IsNull() ? surface : part->BasisSurface();
}

/// The same cone: only its angle begins elsewhere
Handle(Geom_Surface) turned(const Handle(Geom_Surface) & wall, double by)
{
    const gp_Cone cone = coneOf(wall)->Cone();
    const gp_Ax3& old = cone.Position();
    const gp_Vec x
        = gp_Vec(old.XDirection()) * std::cos(by) + gp_Vec(old.YDirection()) * std::sin(by);
    gp_Ax3 place(old.Location(), old.Direction(), gp_Dir(x));
    if (!old.Direct()) {
        place.YReverse();
    }
    const Handle(Geom_ConicalSurface) res
        = new Geom_ConicalSurface(gp_Cone(place, cone.SemiAngle(), cone.RefRadius()));

    const auto part = Handle(Geom_RectangularTrimmedSurface)::DownCast(wall);
    if (part.IsNull()) {
        return res;
    }
    double u1 {};
    double u2 {};
    double v1 {};
    double v2 {};
    part->Bounds(u1, u2, v1, v2);
    return new Geom_RectangularTrimmedSurface(res, u1, u2, v1, v2);
}

/** The middle of the part of a round wall that its face leaves open, as an angle of the new wall
 * from -pi to pi, and half the size of this part.
 */
std::pair<double, double> gapOf(const TopoDS_Face& face, const Handle(Geom_Surface) & wall)
{
    double u1 {};
    double u2 {};
    double v1 {};
    double v2 {};
    BRepTools::UVBounds(face, u1, u2, v1, v2);
    const gp_Pnt middle = BRep_Tool::Surface(face)->Value((u1 + u2) / 2, (v1 + v2) / 2);
    const gp_Ax3 place = coneOf(wall)->Cone().Position();
    const gp_Vec out(place.Location(), middle);
    const double angle
        = std::atan2(out.Dot(gp_Vec(place.YDirection())), out.Dot(gp_Vec(place.XDirection())));
    constexpr double pi = std::numbers::pi;
    return {angle > 0 ? angle - pi : angle + pi, pi - (u2 - u1) / 2};
}

}  // namespace

Part::DraftedWalls::DraftedWalls()
{
    myModification = new DraftModification;
}

void Part::DraftedWalls::makeCuttable(const gp_Pln& neutralPlane)
{
    const auto draft = Handle(Draft_Modification)::DownCast(myModification);
    if (draft.IsNull()) {
        return;
    }
    Draft_IndexedDataMapOfFaceFaceInfo& walls = newSurfaces(*draft);
    // (so far these are only the edges at smooth places and seams)
    const Draft_IndexedDataMapOfEdgeEdgeInfo& known = newEdges(*draft);
    TopTools_IndexedDataMapOfShapeListOfShape facesOfEdge;
    TopExp::MapShapesAndAncestors(myInitialShape, TopAbs_EDGE, TopAbs_FACE, facesOfEdge);

    // the surfaces that Draft_Modification::Perform() will cut with each other: the first ones are
    // the drafted walls, in their order, after them come the unchanged faces that they meet
    TopTools_IndexedMapOfShape faces;
    std::vector<Handle(Geom_Surface)> surfaces(1);
    for (int i = 1; i <= walls.Extent(); ++i) {
        faces.Add(walls.FindKey(i));
        surfaces.push_back(walls(i).Geometry());
    }
    std::vector<std::set<int>> cutWith(surfaces.size());
    for (int i = 1; i <= walls.Extent(); ++i) {
        for (TopExp_Explorer it(faces(i), TopAbs_EDGE); it.More(); it.Next()) {
            const TopoDS_Edge& edge = TopoDS::Edge(it.Current());
            gp_Pnt fixed;
            if (known.Contains(edge)
                && (!known.FindFromKey(edge).Geometry().IsNull()
                    || known.FindFromKey(edge).IsTangent(fixed))) {
                continue;  // its new curve is known, or found in another way
            }
            for (const TopoDS_Shape& other : facesOfEdge.FindFromKey(edge)) {
                if (other.IsSame(faces(i))) {
                    continue;
                }
                const int at = faces.Add(other);
                if (at == static_cast<int>(surfaces.size())) {
                    surfaces.push_back(unchanged(TopoDS::Face(other)));
                    cutWith.emplace_back();
                }
                cutWith[i].insert(at);
                cutWith[at].insert(i);
            }
        }
    }

    // (each pair is asked once)
    std::map<std::pair<Handle(Geom_Surface), Handle(Geom_Surface)>, bool> answers;
    const auto isFound = [&](const Handle(Geom_Surface) & one,
                             const Handle(Geom_Surface) & other,
                             int most = MostPoints) {
        const auto [answer, isNew] = answers.try_emplace({one, other}, false);
        if (isNew) {
            answer->second = bordersAreFound(one, other, most);
        }
        return answer->second;
    };
    const auto lostWith = [&](int i) {
        std::vector<int> lost;
        for (int other : cutWith[i]) {
            if (!isFound(surfaces[i], surfaces[other])) {
                lost.push_back(other);
            }
        }
        return lost;
    };
    const auto isDraftedCone = [&](int i) {
        return i <= walls.Extent() && !coneOf(surfaces[i]).IsNull();
    };
    // whether two cones have the same axis direction and, but for rounding, the same half angle
    const auto areAlike = [](const Handle(Geom_Surface) & one,
                             const Handle(Geom_Surface) & other) {
        const Handle(Geom_ConicalSurface) first = coneOf(one);
        const Handle(Geom_ConicalSurface) second = coneOf(other);
        return !first.IsNull() && !second.IsNull()
            && first->Axis().Direction().IsParallel(second->Axis().Direction(),
                                                    Precision::Confusion())
            && std::fabs(std::fabs(first->SemiAngle()) - std::fabs(second->SemiAngle()))
            < std::fabs(first->SemiAngle()) * Step / 2;
    };
    // a wall that meets a cone of the same half angle, tilted a hair more; null for all others
    const auto tiltedApart = [&](int i) {
        Handle(Geom_Surface) res;
        const double step = std::fabs(coneOf(surfaces[i])->SemiAngle()) * Step;
        for (int times = 1; times <= static_cast<int>(cutWith[i].size()) + 1; ++times) {
            const Handle(Geom_Surface) now = res.IsNull() ? surfaces[i] : res;
            if (std::none_of(cutWith[i].begin(), cutWith[i].end(), [&](int other) {
                    return areAlike(now, surfaces[other]);
                })) {
                break;
            }
            res = tilted(surfaces[i], times * step, neutralPlane);
        }
        return res;
    };
    const auto change = [&](int i, const Handle(Geom_Surface) & to) {
        surfaces[i] = to;
        walls(i).ChangeGeometry() = to;
    };
    // the wall itself gives way
    const auto isChanged = [&](int i, const std::vector<int>& lost) {
        const Handle(Geom_Surface) more = tiltedApart(i);
        const bool tiltFirst = std::any_of(lost.begin(), lost.end(), [&](int other) {
            return areAlike(surfaces[i], surfaces[other]);
        });
        const auto [middle, half] = gapOf(TopoDS::Face(faces(i)), surfaces[i]);
        for (const Handle(Geom_Surface) & wall :
             {tiltFirst ? more : surfaces[i], tiltFirst ? surfaces[i] : more}) {
            if (wall.IsNull()) {
                continue;
            }
            // the line where its angle begins moves into the part that its face leaves open
            for (const double by : {0.0, 0.1, 0.07, 0.03, 0.01}) {
                if (by >= half) {
                    continue;
                }
                const Handle(Geom_Surface) other
                    = by > 0.0 ? turned(wall, std::copysign(by, middle)) : wall;
                if (std::all_of(cutWith[i].begin(), cutWith[i].end(), [&](int at) {
                        return isFound(other, surfaces[at], MostPointsOfAnother);
                    })) {
                    change(i, other);
                    return true;
                }
            }
        }
        return false;
    };
    // or the walls that it is cut with do
    const auto othersAreChanged = [&](int i, const std::vector<int>& lost) {
        return std::all_of(lost.begin(), lost.end(), [&](int other) {
            const Handle(Geom_Surface) wall
                = isDraftedCone(other) ? tiltedApart(other) : Handle(Geom_Surface)();
            if (wall.IsNull() || !isFound(surfaces[i], wall, MostPointsOfAnother)) {
                return false;
            }
            change(other, wall);
            return true;
        });
    };

    // (a wall that was changed is not the same for its neighbours to the last digit: they are asked
    // again)
    bool changed = true;
    for (int times = 0; changed; ++times) {
        changed = false;
        for (int i = 1; i <= faces.Extent(); ++i) {
            const std::vector<int> lost = lostWith(i);
            if (lost.empty()) {
                continue;
            }
            if (times == 5
                || (!(isDraftedCone(i) && isChanged(i, lost)) && !othersAreChanged(i, lost))) {
                throw Standard_ConstructionError("The walls cannot be cut with each other");
            }
            changed = true;
        }
    }
}
