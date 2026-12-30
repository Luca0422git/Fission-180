// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2024 Eric Price (CorvusCorax)                           *
 *                      <eric.price[at]tuebingen.mpg.de>                   *
 *                                                                         *
 *   This file is part of FreeCAD.                                         *
 *                                                                         *
 *   FreeCAD is free software: you can redistribute it and/or modify it    *
 *   under the terms of the GNU Lesser General Public License as           *
 *   published by the Free Software Foundation, either version 2.1 of the  *
 *   License, or (at your option) any later version.                       *
 *                                                                         *
 *   FreeCAD is distributed in the hope that it will be useful, but        *
 *   WITHOUT ANY WARRANTY; without even the implied warranty of            *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU      *
 *   Lesser General Public License for more details.                       *
 *                                                                         *
 *   You should have received a copy of the GNU Lesser General Public      *
 *   License along with FreeCAD. If not, see                               *
 *   <https://www.gnu.org/licenses/>.                                      *
 *                                                                         *
 **************************************************************************/

/**
 * FCBRepAlgoAPI provides a wrapper for various OCCT functions.
 */

#include <FCBRepAlgoAPI_BooleanOperation.h>
#include <BRepBndLib.hxx>
#include <Bnd_Box.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRep_Builder.hxx>
#include <Standard_Version.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Shape.hxx>
#include <TopoDS_Iterator.hxx>
#include <Precision.hxx>
#include <FuzzyHelper.h>
// FISSION180: each kernelCall() in this file: a crash inside OpenCASCADE is a failed step, not the end
// of the program (docs/fission180/core-patches.md #61)
#include <KernelGuard.h>
#include <Base/Console.h>
#include <exception>

// FISSION180: buildPair() is written after OpenCASCADE 7.8. Another version does its own (core-patches.md #89)
#if OCC_VERSION_HEX >= 0x070800 && OCC_VERSION_HEX < 0x070900
# define FISSION180_CHECK_ONLY_NEW
# include <BOPAlgo_BOP.hxx>
# include <BOPAlgo_PaveFiller.hxx>
# include <BOPDS_DS.hxx>
# include <BOPTools_AlgoTools.hxx>
# include <Message_ProgressScope.hxx>
# include <TopExp_Explorer.hxx>
# include <TopTools_IndexedMapOfShape.hxx>

namespace
{

/** FISSION180: at the end of a boolean OpenCASCADE checks the tolerances of all faces, edges and corners of the
 * result, and leaves alone what came from the inputs as it was. In a big body with a small hole that is nearly
 * everything, and the check was the dearest part. Here a face is checked only if one of its edges or corners is new:
 * the others have nothing that could be changed. (docs/fission180/core-patches.md #89)
 */
class CheckOnlyNew: public BOPAlgo_BOP
{
public:
    explicit CheckOnlyNew(const Handle(NCollection_BaseAllocator) & allocator)
        : BOPAlgo_BOP(allocator)
    {}

protected:
    // (after BOPAlgo_Builder::PostTreat())
    void PostTreat(const Message_ProgressRange& range) override
    {
        if (!myPaveFiller->NonDestructive()) {
            BOPAlgo_BOP::PostTreat(range);  // (then the inputs may be changed too)
            return;
        }
        TopTools_IndexedMapOfShape inputs;
        for (int i = 0; i < myDS->NbSourceShapes(); ++i) {
            const TopoDS_Shape& shape = myDS->ShapeInfo(i).Shape();
            const TopAbs_ShapeEnum type = myDS->ShapeInfo(i).ShapeType();
            if (type == TopAbs_VERTEX || type == TopAbs_EDGE || type == TopAbs_FACE) {
                inputs.Add(shape);
            }
        }
        const auto isNew = [&inputs](const TopoDS_Shape& face) {
            for (TopExp_Explorer edge(face, TopAbs_EDGE); edge.More(); edge.Next()) {
                if (!inputs.Contains(edge.Current())) {
                    return true;
                }
                for (TopoDS_Iterator corner(edge.Current()); corner.More(); corner.Next()) {
                    if (!inputs.Contains(corner.Value())) {
                        return true;
                    }
                }
            }
            for (TopExp_Explorer corner(face, TopAbs_VERTEX, TopAbs_EDGE); corner.More(); corner.Next()) {
                if (!inputs.Contains(corner.Current())) {
                    return true;
                }
            }
            return false;
        };
        BRep_Builder builder;
        TopoDS_Compound toCheck;
        builder.MakeCompound(toCheck);
        for (TopExp_Explorer face(myShape, TopAbs_FACE); face.More(); face.Next()) {
            if (isNew(face.Current())) {
                builder.Add(toCheck, face.Current());
            }
        }
        for (TopExp_Explorer edge(myShape, TopAbs_EDGE, TopAbs_FACE); edge.More(); edge.Next()) {
            builder.Add(toCheck, edge.Current());
        }

        Message_ProgressScope scope(range, "Post treatment of result shape", 2);
        BOPTools_AlgoTools::CorrectTolerances(toCheck, inputs, 0.05, myRunParallel);
        scope.Next();
        BOPTools_AlgoTools::CorrectShapeTolerances(toCheck, inputs, myRunParallel);
    }
};

}  // namespace
#endif

FCBRepAlgoAPI_BooleanOperation::FCBRepAlgoAPI_BooleanOperation()
{
    SetRunParallel(Standard_True);
    SetNonDestructive(Standard_True);
}


FCBRepAlgoAPI_BooleanOperation::FCBRepAlgoAPI_BooleanOperation(
    const TopoDS_Shape& theS1,
    const TopoDS_Shape& theS2,
    const BOPAlgo_Operation theOperation
)
    : BRepAlgoAPI_BooleanOperation(theS1, theS2, theOperation)
{
    // FISSION180: the inputs are checked only if the operation fails (Build), not here
    // (docs/fission180/core-patches.md #25): checking a detailed part took 0.15 to 2 s per
    // cut or slice, only to print a warning (efficiency E6-10)
    myCheckS1 = theS1;
    myCheckS2 = theS2;
    myCheckInputs = true;
    myHasCheckInputs = true;

    setAutoFuzzy();
    SetRunParallel(Standard_True);
    SetNonDestructive(Standard_True);
}

void FCBRepAlgoAPI_BooleanOperation::setAutoFuzzy()
{
    FCBRepAlgoAPIHelper::setAutoFuzzy(this);
}


void FCBRepAlgoAPIHelper::setAutoFuzzy(BRepAlgoAPI_BooleanOperation* op)
{
    Bnd_Box bounds;
    for (TopTools_ListOfShape::Iterator it(op->Arguments()); it.More(); it.Next()) {
        BRepBndLib::Add(it.Value(), bounds);
    }
    for (TopTools_ListOfShape::Iterator it(op->Tools()); it.More(); it.Next()) {
        BRepBndLib::Add(it.Value(), bounds);
    }
    op->SetFuzzyValue(
        Part::FuzzyHelper::getBooleanFuzzy() * sqrt(bounds.SquareExtent()) * Precision::Confusion()
    );
}

void FCBRepAlgoAPIHelper::setAutoFuzzy(BRepAlgoAPI_BuilderAlgo* op)
{
    Bnd_Box bounds;
    for (TopTools_ListOfShape::Iterator it(op->Arguments()); it.More(); it.Next()) {
        BRepBndLib::Add(it.Value(), bounds);
    }
    op->SetFuzzyValue(
        Part::FuzzyHelper::getBooleanFuzzy() * sqrt(bounds.SquareExtent()) * Precision::Confusion()
    );
}

void FCBRepAlgoAPI_BooleanOperation::Build()
{
    Message_ProgressRange progressRange;
    Build(progressRange);
}

void FCBRepAlgoAPI_BooleanOperation::Build(const Message_ProgressRange& progressRange)
{
    // FISSION180: only the outermost Build of a two-shape operation looks at its inputs (the
    // compound cases below call Build again for their parts); see warnInvalidInputs
    const bool checkInputs = myCheckInputs;
    myCheckInputs = false;
    // (an operation that throws has failed too: warn on the way out, as before the change the
    // warnings came before Build)
    struct WarnIfThrown
    {
        FCBRepAlgoAPI_BooleanOperation* op;
        bool armed;
        int before = std::uncaught_exceptions();
        ~WarnIfThrown()
        {
            if (armed && std::uncaught_exceptions() > before) {
                try {
                    op->warnInvalidInputs();
                }
                catch (...) {  // never a second exception while one is on its way
                }
            }
        }
    } warnIfThrown {this, checkInputs};
    if (progressRange.UserBreak()) {
        Standard_ConstructionError::Raise("User aborted");
    }
    if (myOperation == BOPAlgo_CUT && myArguments.Size() == 1 && myTools.Size() == 1
        && myTools.First().ShapeType() == TopAbs_COMPOUND) {
        // cut argument and compound tool
        TopTools_ListOfShape myOriginalArguments = myArguments;
        TopTools_ListOfShape myOriginalTools = myTools;
        RecursiveCutFusedTools(myOriginalArguments, myOriginalTools.First());
        myArguments = myOriginalArguments;
        myTools = myOriginalTools;
    }
    else if (myOperation == BOPAlgo_CUT && myArguments.Size() == 1
             && myArguments.First().ShapeType() == TopAbs_COMPOUND) {
        // cut compound argument
        TopTools_ListOfShape myOriginalArguments = myArguments;
        RecursiveCutCompound(myOriginalArguments.First());
        myArguments = myOriginalArguments;
    }
    else {
        Part::kernelCall([&] { buildPair(progressRange); });
    }
    if (progressRange.UserBreak()) {
        Standard_ConstructionError::Raise("User aborted");
    }
    if (checkInputs && (!IsDone() || myShape.IsNull())) {
        warnInvalidInputs();
    }
}

// FISSION180: docs/fission180/core-patches.md #89
void FCBRepAlgoAPI_BooleanOperation::buildPair(const Message_ProgressRange& progressRange)
{
#ifdef FISSION180_CHECK_ONLY_NEW
    // (after BRepAlgoAPI_BooleanOperation::Build(), without its dump for developers. All else is left to it)
    const char* what = nullptr;
    if (myOperation == BOPAlgo_COMMON) {
        what = "Performing COMMON operation";
    }
    else if (myOperation == BOPAlgo_FUSE) {
        what = "Performing FUSE operation";
    }
    else if (myOperation == BOPAlgo_CUT || myOperation == BOPAlgo_CUT21) {
        what = "Performing CUT operation";
    }
    if (what && !myArguments.IsEmpty() && !myTools.IsEmpty()) {
        NotDone();
        Clear();
        Message_ProgressScope scope(progressRange, what, myIsIntersectionNeeded ? 100 : 30);
        if (myIsIntersectionNeeded) {
            TopTools_ListOfShape all = myArguments;
            for (TopTools_ListOfShape::Iterator it(myTools); it.More(); it.Next()) {
                all.Append(it.Value());
            }
            IntersectShapes(all, scope.Next(70));
            if (HasErrors()) {
                return;
            }
        }
        auto* builder = new CheckOnlyNew(myAllocator);
        myBuilder = builder;  // (Clear() deletes it)
        builder->SetArguments(myArguments);
        builder->SetTools(myTools);
        builder->SetOperation(myOperation);
        BuildResult(scope.Next(30));
        return;
    }
#endif
#if OCC_VERSION_HEX >= 0x070600
    BRepAlgoAPI_BooleanOperation::Build(progressRange);
#else
    BRepAlgoAPI_BooleanOperation::Build();
#endif
}

// FISSION180: the two-shape constructor's warnings about invalid inputs, given when the
// operation failed (docs/fission180/core-patches.md #25); a cut that succeeded no longer
// validates both whole shapes just to warn
void FCBRepAlgoAPI_BooleanOperation::warnInvalidInputs()
{
    if (!myHasCheckInputs) {
        return;  // not a two-shape operation, or warned already
    }
    myHasCheckInputs = false;
    if (!BRepCheck_Analyzer(myCheckS1).IsValid()) {
        Base::Console().warning("Base shape is not valid for boolean operation");
    }

    if (!BRepCheck_Analyzer(myCheckS2).IsValid()) {
        Base::Console().warning("Tool shape is not valid for boolean operation");
    }
}

void FCBRepAlgoAPI_BooleanOperation::RecursiveAddTools(const TopoDS_Shape& theTool)
{
    TopoDS_Iterator it(theTool);
    for (; it.More(); it.Next()) {
        if (it.Value().ShapeType() == TopAbs_COMPOUND) {
            RecursiveAddTools(it.Value());
        }
        else {
            myTools.Append(it.Value());
        }
    }
}

void FCBRepAlgoAPI_BooleanOperation::RecursiveCutFusedTools(
    const TopTools_ListOfShape& theOriginalArguments,
    const TopoDS_Shape& theTool
)
{
    // get a list of shapes in the tool compound
    myTools.Clear();
    RecursiveAddTools(theTool);

    // if tool consists of two or more shapes, fuse them together
    if (myTools.Size() >= 2) {
        myArguments.Clear();
        myArguments.Append(myTools.First());
        myTools.RemoveFirst();
        myOperation = BOPAlgo_FUSE;
        Build();

        // restore original state
        myOperation = BOPAlgo_CUT;
        myArguments = theOriginalArguments;

        if (!IsDone()) {
            myShape = {};
            return;
        }

        // use fused shape as new tool
        // if the original tools didn't all touch, the fused shape will be a compound
        // which we convert into a list of shapes so we don't attempt to fuse them again
        myTools.Clear();
        RecursiveAddTools(myShape);
    }

    // do the cut
    Build();
}

void FCBRepAlgoAPI_BooleanOperation::RecursiveCutCompound(const TopoDS_Shape& theArgument)
{
    BRep_Builder builder;
    TopoDS_Compound comp;
    builder.MakeCompound(comp);

    // iterate through shapes in argument compound and cut each one with the tool
    TopoDS_Iterator it(theArgument);
    for (; it.More(); it.Next()) {
        myArguments.Clear();
        myArguments.Append(it.Value());
        Build();

        if (!IsDone()) {
            myShape = {};
            return;
        }

        builder.Add(comp, myShape);
    }

    // result is a compound of individual cuts
    myShape = comp;
}
