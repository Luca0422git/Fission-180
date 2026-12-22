/***************************************************************************
 *   Copyright (c) 2015 Stefan Tröger <stefantroeger@gmx.net>              *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/

#include <algorithm>
#include <cmath>
#include <map>
#include <string>
#include <utility>
#include <vector>

#include <BRepAdaptor_Surface.hxx>
#include <BRepLProp_SLProps.hxx>
#include <BRep_Tool.hxx>
#include <Geom2d_Curve.hxx>
#include <GeomLib_IsPlanarSurface.hxx>
#include <Precision.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedDataMapOfShapeListOfShape.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Face.hxx>
#include <gp_Ax1.hxx>
#include <gp_Cylinder.hxx>
#include <gp_Pnt2d.hxx>
#include <gp_Sphere.hxx>
#include <gp_Torus.hxx>
#include <gp_Vec.hxx>


#include <Base/Exception.h>
#include "FeatureThickness.h"

FC_LOG_LEVEL_INIT("PartDesign", true, true)

using namespace PartDesign;

const char* PartDesign::Thickness::ModeEnums[] = {"Skin", "Pipe", "RectoVerso", nullptr};
const char* PartDesign::Thickness::JoinEnums[] = {"Arc", "Intersection", nullptr};

PROPERTY_SOURCE(PartDesign::Thickness, PartDesign::DressUp)

Thickness::Thickness()
{
    ADD_PROPERTY_TYPE(Value, (1.0), "Thickness", App::Prop_None, "Thickness value");
    ADD_PROPERTY_TYPE(Mode, (0L), "Thickness", App::Prop_None, "Mode");
    Mode.setEnums(ModeEnums);
    ADD_PROPERTY_TYPE(Join, (0L), "Thickness", App::Prop_None, "Join type");
    Join.setEnums(JoinEnums);
    ADD_PROPERTY_TYPE(
        Reversed,
        (true),
        "Thickness",
        App::Prop_None,
        "Apply the thickness towards the solids interior"
    );
    ADD_PROPERTY_TYPE(Intersection, (false), "Thickness", App::Prop_None, "Enable intersection-handling");
}

// FISSION180: what OpenCASCADE must not be asked to thicken: it never comes back, or takes the
// program down, and neither can be caught (docs/fission180/core-patches.md). The same two
// questions as fission180/shelling.py (collapse, _meets_twice), which has the measurements.
namespace
{

struct FaceMap
{
    explicit FaceMap(const TopoDS_Shape& solid)
    {
        TopExp::MapShapesAndAncestors(solid, TopAbs_EDGE, TopAbs_FACE, facesOfEdge);
        TopExp::MapShapes(solid, TopAbs_FACE, faces);
    }

    // The other faces at an edge of `face` (none at a seam)
    std::vector<TopoDS_Face> beside(const TopoDS_Shape& face, const TopoDS_Shape& edge) const
    {
        std::vector<TopoDS_Face> found;
        const int index = facesOfEdge.FindIndex(edge);
        if (index == 0) {
            return found;
        }
        for (const TopoDS_Shape& other : facesOfEdge.FindFromIndex(index)) {
            const bool known = std::ranges::any_of(found, [&](const TopoDS_Face& one) {
                return one.IsSame(other);
            });
            if (!known && !other.IsSame(face)) {
                found.push_back(TopoDS::Face(other));
            }
        }
        return found;
    }

    TopTools_IndexedDataMapOfShapeListOfShape facesOfEdge;
    TopTools_IndexedMapOfShape faces;
};

std::vector<TopoDS_Edge> edgesOf(const TopoDS_Shape& face)
{
    TopTools_IndexedMapOfShape map;
    TopExp::MapShapes(face, TopAbs_EDGE, map);
    std::vector<TopoDS_Edge> edges;
    for (int i = 1; i <= map.Extent(); ++i) {
        const TopoDS_Edge& edge = TopoDS::Edge(map(i));
        if (!BRep_Tool::Degenerated(edge)) {
            edges.push_back(edge);
        }
    }
    return edges;
}

// The direction out of the part at a place of a face; false where the face has none
bool normalAt(const TopoDS_Face& face, const gp_Pnt2d& at, gp_Vec& normal, gp_Pnt& point)
{
    const BRepAdaptor_Surface surface(face, Standard_False);
    gp_Vec du;
    gp_Vec dv;
    surface.D1(at.X(), at.Y(), point, du, dv);
    normal = du.Crossed(dv);
    if (normal.Magnitude() < gp::Resolution()) {
        return false;
    }
    normal.Normalize();
    if (face.Orientation() == TopAbs_REVERSED) {
        normal.Reverse();
    }
    return true;
}

bool normalAtMiddle(const TopoDS_Face& face, const TopoDS_Edge& edge, gp_Vec& normal)
{
    double first {};
    double last {};
    const Handle(Geom2d_Curve) trace = BRep_Tool::CurveOnSurface(edge, face, first, last);
    gp_Pnt point;
    return !trace.IsNull() && normalAt(face, trace->Value((first + last) / 2.0), normal, point);
}

bool meetSmoothly(const TopoDS_Face& one, const TopoDS_Face& other, const TopoDS_Edge& edge)
{
    constexpr double smooth = 0.0174533;  // a degree
    gp_Vec a;
    gp_Vec b;
    return normalAtMiddle(one, edge, a) && normalAtMiddle(other, edge, b) && a.Angle(b) < smooth;
}

// The radius of a round (cylinder, ball, tube of a torus) that an offset shrinks to nothing, or 0
double collapsingRadius(const TopoDS_Face& face, double offset)
{
    const BRepAdaptor_Surface surface(face);
    double radius {};
    switch (surface.GetType()) {
        case GeomAbs_Cylinder:
            radius = surface.Cylinder().Radius();
            break;
        case GeomAbs_Sphere:
            radius = surface.Sphere().Radius();
            break;
        case GeomAbs_Torus:
            radius = surface.Torus().MinorRadius();
            break;
        default:
            return 0.0;
    }
    if (fabs(fabs(offset) - radius) > std::max(1e-4, 1e-5 * radius)) {
        return 0.0;
    }
    gp_Vec normal;
    gp_Pnt point;
    const gp_Pnt2d middle(
        (surface.FirstUParameter() + surface.LastUParameter()) / 2.0,
        (surface.FirstVParameter() + surface.LastVParameter()) / 2.0
    );
    if (!normalAt(face, middle, normal, point)) {
        return 0.0;
    }
    gp_Pnt centre;
    if (surface.GetType() == GeomAbs_Sphere) {
        centre = surface.Sphere().Location();
    }
    else {
        const gp_Ax1 axis = surface.GetType() == GeomAbs_Cylinder ? surface.Cylinder().Axis()
                                                                  : surface.Torus().Axis();
        const gp_Vec along(axis.Direction());
        const gp_Vec reach(axis.Location(), point);
        centre = axis.Location().Translated(along * reach.Dot(along));
        if (surface.GetType() == GeomAbs_Torus) {
            const gp_Vec flat(centre, point);
            if (flat.Magnitude() < Precision::Confusion()) {
                return 0.0;
            }
            centre = axis.Location().Translated(
                flat.Normalized() * surface.Torus().MajorRadius()
            );
        }
    }
    // An outside round shrinks when the wall goes in, an inside corner's when it goes out
    const double outward = gp_Vec(centre, point).Dot(normal);
    return outward * offset < 0.0 ? radius : 0.0;
}

// Two rounds that both shrink to nothing meet at a sharp edge: MakeThickSolid never returns,
// and a millionth of a mm beside that size it crashes.
bool roundsCollapse(const FaceMap& map, const TopTools_IndexedMapOfShape& open, double offset)
{
    TopTools_IndexedMapOfShape shrinking;
    for (int i = 1; i <= map.faces.Extent(); ++i) {
        const TopoDS_Shape& face = map.faces(i);
        if (!open.Contains(face) && collapsingRadius(TopoDS::Face(face), offset) > 0.0) {
            shrinking.Add(face);
        }
    }
    if (shrinking.Extent() < 2) {
        return false;
    }
    for (int i = 1; i <= shrinking.Extent(); ++i) {
        const TopoDS_Face& face = TopoDS::Face(shrinking(i));
        for (const TopoDS_Edge& edge : edgesOf(face)) {
            for (const TopoDS_Face& other : map.beside(face, edge)) {
                if (shrinking.Contains(other) && !meetSmoothly(face, other, edge)) {
                    return true;
                }
            }
        }
    }
    return false;
}

bool isFlat(const TopoDS_Face& face)
{
    return GeomLib_IsPlanarSurface(BRep_Tool::Surface(face), Precision::Confusion()).IsPlanar();
}

// The smallest radius a curved face is bent with, at 25 places of it
double smallestRadius(const TopoDS_Face& face)
{
    constexpr int places = 5;
    const BRepAdaptor_Surface surface(face);
    const double u = surface.FirstUParameter();
    const double v = surface.FirstVParameter();
    const double du = (surface.LastUParameter() - u) / places;
    const double dv = (surface.LastVParameter() - v) / places;
    double most = 0.0;
    for (int i = 0; i < places; ++i) {
        for (int j = 0; j < places; ++j) {
            BRepLProp_SLProps
                at(surface, u + (i + 0.5) * du, v + (j + 0.5) * dv, 2, Precision::Confusion());
            if (at.IsCurvatureDefined()) {
                most = std::max({most, fabs(at.MaxCurvature()), fabs(at.MinCurvature())});
            }
        }
    }
    return most > 0.0 ? 1.0 / most : Precision::Infinite();
}

// A curved face that meets one other face along two edges, one of them sharp (a half-round
// block, rib or groove, a post with a flat along it): the sharp join crashes there from a wall
// of 0.24 of the curve's radius on, whatever the radius (2 to 30 mm tried; 0.22 never did).
bool wallCrashesAtCurve(const FaceMap& map, double wall)
{
    constexpr double safe = 0.2;  // of the radius
    for (int i = 1; i <= map.faces.Extent(); ++i) {
        const TopoDS_Face& face = TopoDS::Face(map.faces(i));
        if (isFlat(face) || wall <= safe * smallestRadius(face) + Precision::Confusion()) {
            continue;
        }
        std::vector<std::pair<TopoDS_Face, bool>> met;  // the face there, whether sharply
        for (const TopoDS_Edge& edge : edgesOf(face)) {
            for (const TopoDS_Face& other : map.beside(face, edge)) {
                const bool sharp = !meetSmoothly(face, other, edge);
                for (const auto& [known, sharpToo] : met) {
                    if (known.IsSame(other) && (sharp || sharpToo)) {
                        return true;
                    }
                }
                met.emplace_back(other, sharp);
            }
        }
    }
    return false;
}

}  // namespace

int16_t Thickness::mustExecute() const
{
    if (Placement.isTouched() || Value.isTouched() || Mode.isTouched() || Join.isTouched()) {
        return 1;
    }
    return DressUp::mustExecute();
}

App::DocumentObjectExecReturn* Thickness::execute()
{
    if (onlyHaveRefined()) {
        return App::DocumentObject::StdReturn;
    }

    // Base shape
    Part::TopoShape TopShape;
    try {
        TopShape = getBaseTopoShape();
    }
    catch (Base::Exception& e) {
        return new App::DocumentObjectExecReturn(e.what());
    }

    const std::vector<std::string>& subStrings = Base.getSubValues(true);

    // If the base has no sub elements listed just return a copy of the base.
    if (subStrings.empty()) {
        // We must set the placement of the feature in case it's empty.
        this->positionByBaseFeature();
        this->Shape.setValue(TopShape);
        return App::DocumentObject::StdReturn;
    }

    /* If the feature was ever empty, then Placement was set by positionByBaseFeature.  However,
     * makeThickSolid apparently requires the placement to be empty, so we have to clear it */
    this->Placement.setValue(Base::Placement());

    std::map<int, std::vector<TopoShape>> closeFaces;
    for (const auto& it : subStrings) {
        TopoDS_Shape face;
        try {
            face = TopShape.getSubShape(it.c_str());
        }
        catch (...) {
        }
        if (face.IsNull()) {
            return new App::DocumentObjectExecReturn(
                QT_TRANSLATE_NOOP("Exception", "Invalid face reference")
            );
        }
        // We found the sub element (face) so let's get its history index in our shape
        int index = TopShape.findAncestor(face, TopAbs_SOLID);
        if (!index) {
            FC_WARN(getFullName() << ": Ignore non-solid face  " << it);
            continue;
        }
        closeFaces[index].emplace_back(face);
    }

    bool reversed = Reversed.getValue();
    bool intersection = Intersection.getValue();
    double thickness = (reversed ? -1. : 1.) * Value.getValue();
    double tol = Precision::Confusion();
    auto mode = static_cast<int16_t>(Mode.getValue());
    auto join = Join.getValue();

    std::vector<TopoShape> shapes;
    auto count = static_cast<int>(TopShape.countSubShapes(TopAbs_SOLID));
    if (!count) {
        return new App::DocumentObjectExecReturn("No solid");
    }
    // we do not offer tangent join type
    if (join == 1) {
        join = 2;
    }

    if (fabs(thickness) > 2 * tol) {
        auto mapIterator = closeFaces.begin();
        for (auto loopIndex = 1; loopIndex <= count; ++loopIndex) {
            std::vector<TopoShape> dummy;
            const auto* faces = &dummy;
            TopoShape solid = TopShape;
            // expect the sub element indexes in the map to be in order and matching our loop index,
            // and effectively ignore them if they are not.
            if (mapIterator != closeFaces.end() && loopIndex >= mapIterator->first) {
                faces = &mapIterator->second;
                solid = TopShape.getSubTopoShape(TopAbs_SOLID, mapIterator->first);
            }
            // FISSION180: asked before OpenCASCADE is (the reasons: above)
            if (!faces->empty()) {
                TopTools_IndexedMapOfShape open;
                for (const TopoShape& face : *faces) {
                    open.Add(face.getShape());
                }
                const FaceMap map(solid.getShape());
                if (roundsCollapse(map, open, thickness)) {
                    return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP(
                        "Exception",
                        "The thickness is exactly the radius of rounds that meet at a corner: the "
                        "wall cannot be made at that size. Use a slightly different thickness."
                    ));
                }
                if (static_cast<Part::JoinType>(join) == Part::JoinType::intersection
                    && wallCrashesAtCurve(map, fabs(thickness))) {
                    return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP(
                        "Exception",
                        "The thickness is more than a fifth of the radius of a curved side that "
                        "meets a flat one along two edges: the wall cannot be made. Use a smaller "
                        "thickness."
                    ));
                }
            }
            TopoShape res(0);
            try {
                res = solid.makeElementThickSolid(
                    *faces,
                    thickness,
                    tol,
                    intersection,
                    false,
                    mode,
                    static_cast<Part::JoinType>(join)
                );
                shapes.push_back(res);
            }
            catch (Standard_Failure& e) {
                FC_ERR("Exception on making thick solid: " << e.GetMessageString());
                return new App::DocumentObjectExecReturn("Failed to make thick solid");
            }
            if (mapIterator != closeFaces.end()) {
                ++mapIterator;
            }
        }
    }

    TopoShape result(0);
    if (shapes.size() > 1) {
        result.makeElementFuse(shapes);
    }
    else if (shapes.empty()) {
        result = TopShape;
    }
    else {
        result = shapes.front();
    }
    // store shape before refinement
    this->rawShape = result;
    result = refineShapeIfActive(result);
    this->Shape.setValue(getSolid(result));
    return App::DocumentObject::StdReturn;
}
