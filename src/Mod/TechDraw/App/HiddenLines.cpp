// SPDX-License-Identifier: LGPL-2.1-or-later
// FISSION180: this file is not in FreeCAD (docs/fission180/core-patches.md #84)

#include <BRepBndLib.hxx>
#include <BRep_Builder.hxx>
#include <Bnd_Box.hxx>
#include <HLRAlgo_Projector.hxx>
#include <TopExp_Explorer.hxx>
#include <TopLoc_Location.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Shape.hxx>
#include <gp_Ax1.hxx>
#include <gp_Dir.hxx>
#include <gp_Trsf.hxx>

#include <Mod/Part/App/HlrUpdate.h>
#include <Mod/Part/App/KernelGuard.h>

#include "HiddenLines.h"

namespace
{

/// The lines of a shape, with the outlines of its curved faces. False if these were not found
bool findLines(
    const opencascade::handle<HLRBRep_Algo>& algo,
    const TopoDS_Shape& shape,
    const HLRAlgo_Projector& projector,
    int isoCount
)
{
    algo->Add(shape, isoCount);
    algo->Projector(projector);
    return Part::updateHlr(*algo);
}

gp_Pnt middleOf(const TopoDS_Shape& shape)
{
    Bnd_Box box;
    BRepBndLib::AddOptimal(shape, box, false, false);
    if (box.IsVoid()) {
        return {};
    }
    return gp_Pnt((box.CornerMin().XYZ() + box.CornerMax().XYZ()) / 2.0);
}

/// The part, turned by a hair if its outlines are not found as it is. Nothing if that does not help
TopoDS_Shape withOutlines(const TopoDS_Shape& part, const HLRAlgo_Projector& projector, int isoCount, const gp_Pnt& middle)
{
    const auto isFound = [&](const TopoDS_Shape& shape) {
        return findLines(new HLRBRep_Algo(), shape, projector, isoCount);
    };
    if (isFound(part)) {
        return part;
    }
    for (const double angle : {1e-7, 1e-6, 1e-5}) {
        for (const gp_Dir& axis : {gp_Dir(0.48, 0.6, 0.64), gp_Dir(0.6, -0.64, 0.48)}) {
            gp_Trsf turn;
            turn.SetRotation(gp_Ax1(middle, axis), angle);
            const TopoDS_Shape turned = part.Moved(TopLoc_Location(turn));
            if (isFound(turned)) {
                return turned;
            }
        }
    }
    return {};
}

}  // namespace

opencascade::handle<HLRBRep_Algo> TechDraw::findHiddenLines(
    const TopoDS_Shape& shape,
    const HLRAlgo_Projector& projector,
    int isoCount,
    std::vector<gp_Pnt>& leftOut
)
{
    opencascade::handle<HLRBRep_Algo> algo = new HLRBRep_Algo();
    if (!findLines(algo, shape, projector, isoCount)) {
        // the outline of one face is enough for that: look at each part by itself
        BRep_Builder builder;
        TopoDS_Compound parts;
        builder.MakeCompound(parts);
        const auto add = [&](TopAbs_ShapeEnum kind, TopAbs_ShapeEnum notIn) {
            for (TopExp_Explorer it(shape, kind, notIn); it.More(); it.Next()) {
                const TopoDS_Shape& part = it.Current();
                if (kind > TopAbs_FACE) {
                    builder.Add(parts, part);
                    continue;
                }
                const gp_Pnt middle = middleOf(part);
                const TopoDS_Shape good = withOutlines(part, projector, isoCount, middle);
                if (good.IsNull()) {
                    leftOut.push_back(middle);
                }
                else {
                    builder.Add(parts, good);
                }
            }
        };
        add(TopAbs_SOLID, TopAbs_SHAPE);
        add(TopAbs_SHELL, TopAbs_SOLID);
        add(TopAbs_FACE, TopAbs_SHELL);
        add(TopAbs_EDGE, TopAbs_FACE);
        algo = new HLRBRep_Algo();
        if (!findLines(algo, parts, projector, isoCount)) {
            leftOut.push_back(middleOf(shape));
        }
    }
    Part::kernelCall([&algo] { algo->Hide(); });
    return algo;
}
