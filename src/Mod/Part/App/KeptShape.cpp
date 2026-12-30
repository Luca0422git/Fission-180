// SPDX-License-Identifier: LGPL-2.1-or-later
// SPDX-FileNotice: Part of the Fission 180 project (a fork of FreeCAD).

#include <unordered_set>

#include <BRep_CurveRepresentation.hxx>
#include <BRep_PointRepresentation.hxx>
#include <ShapeFix_ShapeTolerance.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopoDS_TShape.hxx>

#include "KeptShape.h"

// FISSION180: core-patches.md #67

using namespace Part;

namespace
{

/// Calls what(TShape) once for each vertex, edge or face of a shape
template<class TShape, class What>
void eachOf(const TopoDS_Shape& shape, TopAbs_ShapeEnum type, What&& what)
{
    TopTools_IndexedMapOfShape found;
    TopExp::MapShapes(shape, type, found);
    for (int i = 1; i <= found.Extent(); ++i) {
        // (one that is there twice, moved, is kept twice: the same both times)
        Handle(TShape) one = Handle(TShape)::DownCast(found(i).TShape());
        if (!one.IsNull()) {
            what(one);
        }
    }
}

/// How many faces close on themselves at an edge with these curves
int seams(const BRep_ListOfCurveRepresentation& curves)
{
    int count = 0;
    for (const auto& curve : curves) {
        count += curve->IsCurveOnClosedSurface() ? 1 : 0;
    }
    return count;
}

}  // namespace

KeptShape::KeptShape(const TopoDS_Shape& shape)
{
    if (shape.IsNull()) {
        return;
    }
    eachOf<BRep_TVertex>(shape, TopAbs_VERTEX, [this](const Handle(BRep_TVertex) & vertex) {
        vertices.push_back({vertex, vertex->Tolerance(), vertex->Pnt(), vertex->Points()});
    });
    eachOf<BRep_TEdge>(shape, TopAbs_EDGE, [this](const Handle(BRep_TEdge) & edge) {
        edges.push_back(
            {edge, edge->Tolerance(), edge->SameParameter(), edge->SameRange(), edge->Degenerated(), {}}
        );
        for (const auto& curve : edge->Curves()) {
            // (copies: a range or a curve is also changed in the entry that is there. The curves
            // and triangles themselves are not copied)
            edges.back().curves.Append(curve->Copy());
        }
    });
    eachOf<BRep_TFace>(shape, TopAbs_FACE, [this](const Handle(BRep_TFace) & face) {
        faces.push_back(
            {face, face->Tolerance(), face->Surface(), face->Location(), face->NaturalRestriction()}
        );
    });
}

void KeptShape::putBack() const
{
    for (const auto& vertex : vertices) {
        vertex.shape->Tolerance(vertex.tolerance);
        vertex.shape->Pnt(vertex.point);
        vertex.shape->ChangePoints() = vertex.points;
    }
    for (const auto& edge : edges) {
        edge.shape->Tolerance(edge.tolerance);
        edge.shape->SameParameter(edge.sameParameter);
        edge.shape->SameRange(edge.sameRange);
        edge.shape->Degenerated(edge.degenerated);
        edge.shape->ChangeCurves() = edge.curves;
    }
    for (const auto& face : faces) {
        face.shape->Tolerance(face.tolerance);
        face.shape->Surface(face.surface);
        face.shape->Location(face.location);
        face.shape->NaturalRestriction(face.naturalRestriction);
    }
}

void KeptShape::putSeamsBack() const
{
    for (const auto& edge : edges) {
        if (seams(edge.shape->Curves()) < seams(edge.curves)) {
            edge.shape->ChangeCurves() = edge.curves;
        }
    }
}

KeptInput::~KeptInput()
{
    try {
        if (isDone) {
            kept.putSeamsBack();
        }
        else {
            kept.putBack();
        }
    }
    catch (...) {  // (no memory left: an exception may be on its way already)
        return;
    }
}

void KeptShape::limitTolerance(const TopoDS_Shape& result, double tolerance) const
{
    std::unordered_set<const TopoDS_TShape*> shared;
    for (const auto& vertex : vertices) {
        shared.insert(vertex.shape.get());
    }
    for (const auto& edge : edges) {
        shared.insert(edge.shape.get());
    }
    for (const auto& face : faces) {
        shared.insert(face.shape.get());
    }

    putBack();
    ShapeFix_ShapeTolerance fix;
    for (auto type : {TopAbs_FACE, TopAbs_EDGE, TopAbs_VERTEX}) {
        TopTools_IndexedMapOfShape found;
        TopExp::MapShapes(result, type, found);
        for (int i = 1; i <= found.Extent(); ++i) {
            if (shared.count(found(i).TShape().get()) == 0) {
                fix.LimitTolerance(found(i), tolerance, tolerance, type);
            }
        }
    }
}
