# SPDX-License-Identifier: LGPL-2.1-or-later
"""A slip in a script or by an AI app (a wrong value given to a function of FreeCAD) is an error message
and never ends the program (docs/fission180/core-patches.md #72 and on). Each of these calls ended the
released program, or never came back. In real FreeCAD without a window; Fission180Tests/unit/
test_core_patches_freecad.py runs it in a program of its own.

Prints "wrong arguments start <what>" before each call, "wrong arguments OK|BAD <what>" after it,
"wrong arguments done <n>" at the end. FISSION180_ONLY=<number> runs that call alone, on any program."""

import os
import sys
import tempfile

import FreeCAD as App
import Part

V = App.Vector
ONLY = os.environ.get("FISSION180_ONLY", "")
_state = {"n": 0}


def _try(what, call, wanted="refused"):
    """`call` is refused with a Python error, or gives what `wanted` (a function) says yes to."""
    _state["n"] += 1
    if ONLY and ONLY != str(_state["n"]):
        return
    print("wrong arguments start %d %s" % (_state["n"], what), flush=True)
    try:
        gave = call()
    except Exception as exc:
        said = "%s: %s" % (type(exc).__name__, exc)
        ok = wanted == "refused" and "exception set" not in said
    else:
        said = "gave %r" % (gave,)
        ok = wanted != "refused" and bool(wanted(gave))
    print("wrong arguments %s %s (%s)" % ("OK" if ok else "BAD", what, ascii(said)[:200]), flush=True)


def _document():
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    return App.newDocument("Wrong")


def constructors():
    """#72: what a constructor threw went through Python to the end of the program."""
    import Import
    import Points
    import Surface

    _try("Part.BSplineCurve(None)", lambda: Part.BSplineCurve(None))
    _try("Part.Face of two texts", lambda: Part.Face("x", "x"))
    _try("Part.Solid of a shape without anything", lambda: Part.Solid(Part.Shape()))
    _try("Surface.BlendPoint(None)", lambda: Surface.BlendPoint(None))
    _try("Import.StepShape of a file that is not there", lambda: Import.StepShape("/no/such/file.step"))
    _try("Points.Points of a file that is not there", lambda: Points.Points("/no/such/file.asc"))
    square = Part.makeBox(1, 1, 1).Face1
    _try("Part.Face of a face", lambda: Part.Face(square).Area, lambda area: abs(area - 1) < 1e-9)


def wrong_places():
    """#73: ten functions told Python the wrong place or the wrong kind for a value."""
    null = Part.Shape()
    for wrong in (None, 5, "x"):
        _try("Part.getFacets(%r)" % (wrong,), lambda: Part.getFacets(wrong))
    for name in ("makeFilledFace", "makeFilledSurface"):
        for wrong, word in ((None, "None"), (5, "5"), (null, "an empty shape")):
            _try("Part.%s of %s and the same" % (name, word), lambda: getattr(Part, name)(wrong, wrong))
    _try("a simulation of nothing", lambda: _document().addObject("Assembly::AssemblyObject").generateSimulation(None))

    corners = (V(0, 0, 0), V(10, 0, 0), V(10, 10, 4), V(0, 10, 0))
    rim = Part.Wire([Part.makeLine(corners[n], corners[(n + 1) % 4]) for n in range(4)])
    edges, ground = rim.Edges, Part.makePlane(10, 10)
    plain = Part.makeFilledFace([rim]).Area
    for name in ("makeFilledFace", "makeFilledSurface"):
        _try(
            "Part.%s with every value by its name" % name,
            lambda: getattr(Part, name)(
                [rim], surface=ground, supports=[(edges[0], ground)], orders=[(edges[0], 1)], degree=3, ptsOnCurve=15,
                numIter=2, anisotropy=False, tol2d=1e-5, tol3d=1e-4, tolG1=0.01, tolG2=0.1, maxDegree=8, maxSegments=9,
            ),
            # (it leaves the ground along the first edge now, so it is another surface on the same rim)
            lambda made: made.isValid() and made.Area > plain + 0.01
            and all(made.distToShape(Part.Vertex(at))[0] < 1e-3 for at in corners),
        )
    points = [V(0, 0, 0), V(5, 8, 0), V(10, 0, 0), V(15, 8, 0)]

    def closed(kind, places):
        curve = kind()
        curve.buildFromPoles(places, True, 3, True)
        return abs(curve.StartPoint.x) + abs(curve.StartPoint.y) < 1e-9, curve.getMultiplicities()

    flat = [App.Base.Vector2d(at.x, at.y) for at in points]
    for what, kind, places in (("", Part.BSplineCurve, points), ("flat ", Part.Geom2d.BSplineCurve2d, flat)):
        _try(
            "a closed %scurve that begins at its first pole" % what,
            lambda: closed(kind, places), lambda gave: gave == (True, [3, 1, 3]),
        )

    def approximated(**how):
        curve = Part.BSplineCurve(points)
        curve.approximate(**how)
        return curve

    _try(
        "a curve made simpler, its largest degree by name",
        lambda: approximated(MaxDegree=4, MaxSegments=50, Continuity="C1", Tolerance=0.01),
        lambda curve: curve.Degree <= 4 and all(curve.toShape().distToShape(Part.Vertex(at))[0] < 9 for at in points),
    )

    def filling(bound):
        made = Part.BRepOffsetAPI.MakeFilling()
        for edge in edges:
            made.add(edge, 0, True)
        made.add(Part.makeLine(V(2, 5, 1), V(8, 5, 1)), 0, bound)
        made.build()
        return made.shape().isValid(), True is not False, repr(True)

    _try("a filling with a curve inside", lambda: filling(False), lambda gave: gave == (True, True, "True"))


def refused_numbers():
    """#76: a whole number that is too large was refused, but the property had become -1."""
    doc = _document()
    thing = doc.addObject("App::FeaturePython", "Thing")
    huge = 2**70

    def set_to(kind, good, wrong):
        name = "%s%d" % (kind, _state["n"])
        thing.addProperty("App::Property" + kind, name)
        if kind == "Enumeration":
            setattr(thing, name, ["a", "b", "c"])
        setattr(thing, name, good)
        before = repr(getattr(thing, name))
        try:
            setattr(thing, name, wrong)
        except Exception as exc:
            refused = "exception set" not in str(exc)
            return refused, repr(getattr(thing, name)) == before, "%s: %s" % (type(exc).__name__, exc)
        return "taken", getattr(thing, name)

    for kind, good, wrong in (
        ("Integer", 7, huge), ("IntegerConstraint", 7, huge), ("Percent", 7, huge), ("IntegerList", [7, 8], [1, huge]),
        ("IntegerSet", [7, 8], [1, huge]), ("Enumeration", "b", huge), ("BoolList", [True, False], [True, huge]),
        ("Color", (0.5, 0.25, 0.75, 0.0), -1), ("Float", 7.5, 10**400), ("Length", 7.5, 10**400),
        ("FloatConstraint", 7.5, 10**400), ("Vector", V(1, 2, 3), (1, 10**400, 3)),
        ("Color", (0.5, 0.25, 0.75, 0.0), (1, 10**400, 3)), ("IntegerList", [7, 8], {huge: 5}),
    ):
        _try(
            "a%s property refuses a number and keeps its value" % ("n " + kind if kind[0] in "IE" else " " + kind),
            lambda: set_to(kind, good, wrong), lambda gave: gave[:2] == (True, True),
        )
    def material_keeps(wrong):
        material = App.Material(DiffuseColor=(0.5, 0.25, 0.75, 0.0))
        before = material.DiffuseColor
        try:
            material.DiffuseColor = wrong
        except Exception as exc:
            return "exception set" not in str(exc) and material.DiffuseColor == before
        return False

    for wrong in (-1, (1, 10**400, 3)):
        _try(
            "a material refuses a colour and keeps its own (%s)" % ("-1" if wrong == -1 else "a list"),
            lambda: material_keeps(wrong), bool,
        )
    for kind, wanted in (("Float", 2.0**70), ("Length", 2.0**70), ("FloatList", [2.0**70])):
        _try(
            "a %s property takes a large whole number as it takes the decimal one" % kind,
            lambda: set_to(kind, [1.5] if kind == "FloatList" else 1.5, [huge] if kind == "FloatList" else huge),
            lambda gave: gave[0] == "taken" and getattr(gave[1], "Value", gave[1]) == wanted,
        )
    for kind, value in (
        ("Integer", -1), ("Integer", 2**31 - 1), ("IntegerConstraint", -1), ("Float", -1), ("Distance", -1),
        ("IntegerList", [-1]),
    ):
        _try(
            "a property (%s) takes %s as before" % (kind, value),
            lambda: set_to(kind, [5] if kind == "IntegerList" else 5, value),
            lambda gave: gave[0] == "taken" and getattr(gave[1], "Value", gave[1]) == value,
        )


def missing_things():
    """#74: what is not there (a shape, a face, a page, a base) was used all the same, or the call never ended."""
    import Fem
    import Materials
    import Measure
    import Mesh
    import PathApp

    null = Part.Shape()
    doc = _document()
    offset, plate, hidden, fix = Part.BRepOffsetAPI, Part.GeomPlate, Part.HLRBRep, Part.ShapeFix
    first, second = Part.makeLine(V(0, 0, 0), V(10, 0, 0)), Part.makeLine(V(10, 0, 0), V(10, 10, 0))

    for name in ("Shell", "makeFace", "makeShell"):
        _try("Part.%s of a shape without anything" % name, lambda: getattr(Part, name)(null))
    for kind, names in (
        ("Edge", "Continuity Degenerated countNodes discretize split curveOnSurface"),
        ("Face", "countNodes countTriangles isPartOfDomain addWire curveOnSurface"),
        ("Wire", "Continuity approximate discretize"),
    ):
        for name in names.split():

            def ask():
                got = getattr(getattr(Part, kind)(), name)  # an edge, a face or a wire without a shape
                given = {
                    "curveOnSurface": 0 if kind == "Edge" else first.Edges[0], "isPartOfDomain": (5, 5),
                    "discretize": 5, "split": 0.5, "addWire": Part.Wire(),
                }.get(name, ())
                return got(*(given if isinstance(given, tuple) else (given,))) if callable(got) else got

            _try("%s of a Part.%s() without a shape" % (name, kind), ask)
    _try("the tolerance of a Part.Vertex()", lambda: setattr(Part.Vertex(), "Tolerance", 5))
    for name in ("Cylinder", "Cone"):
        _try("the shell of a %s without a size" % name.lower(), lambda: getattr(Part, name)().toShell())
    swept = Part.SurfaceOfExtrusion(Part.Circle(), V(0, 0, 1))
    _try("the shell of a circle swept without an end", swept.toShell)
    _try("a surface from sections that are a text", lambda: Part.BSplineSurface().buildFromNSections("x"))
    _try("a prism of nothing", lambda: Part.BRepFeat.MakePrism().perform(5))
    for name in ("G0Error", "G1Error", "G2Error"):
        _try("a filling that is not made, %s" % name, lambda: getattr(offset.MakeFilling(), name)())
        _try("a filling that is not made, %s of a curve" % name, lambda: getattr(offset.MakeFilling(), name)(5))
        _try("a plate that is not made, %s of a curve" % name, lambda: getattr(plate.BuildPlateSurface(), name)(5))
    _try("a plate that is not made, its flat outline", lambda: plate.BuildPlateSurface().disc2dContour(5))
    _try("a plate that is not made, its outline", lambda: plate.BuildPlateSurface().disc3dContour(5, 5))
    _try("hidden lines of nothing", lambda: hidden.Algo().initEdgeStatus())
    for name in (
        "vCompound", "hCompound", "outLineVCompound", "outLineHCompound",
        "Rg1LineVCompound", "Rg1LineHCompound", "RgNLineVCompound", "RgNLineHCompound",
    ):
        _try("hidden lines of nothing, %s" % name, lambda: getattr(hidden.PolyHLRToShape(), name)(), Part.Shape.isNull)
        _try(
            "hidden lines of nothing, %s of a shape" % name,
            lambda: getattr(hidden.PolyHLRToShape(), name)(null), Part.Shape.isNull,
        )
    _try("the regularity of a shape without anything", lambda: fix.encodeRegularity(null))
    for kind, names in (
        ("Face", "fixAddNaturalBound fixMissingSeam fixPeriodicDegenerated fixWiresTwoCoincidentEdges perform"),
        ("FixSmallFace", "fixSpotFace perform"), ("Shape", "perform"), ("Shell", "perform"),
        ("SplitCommonVertex", "perform"), ("Wire", "wire wireAPIMake"), ("WireVertex", "wire"),
    ):
        for name in names.split():
            _try("ShapeFix.%s().%s() without a shape" % (kind, name), lambda: getattr(getattr(fix, kind)(), name)())
    for name in ("FilletAPI", "FilletAlgo"):
        kind = getattr(Part.ChFi2d, name)

        def rounded():
            made = kind()
            made.init(first, second, Part.Plane())
            made.perform(2.0)
            return made.numberOfResults(V(10, 0, 0))

        _try("ChFi2d.%s without edges, its results" % name, lambda: kind().numberOfResults(V(10, 0, 0)))
        _try("ChFi2d.%s without edges, its result" % name, lambda: kind().result(V(10, 0, 0)))
        _try("ChFi2d.%s of edges without a curve" % name, lambda: kind().init(Part.Edge(), Part.Edge(), Part.Plane()))
        _try("ChFi2d.%s of two edges" % name, rounded, lambda gave: gave == 1)
    _try("the parameter of a corner without a place", lambda: first.Edges[0].parameterAt(Part.Vertex()))
    _try("a matrix to the power 2**62", lambda: App.Matrix() ** 2**62)

    cube = Mesh.createBox(1, 1, 1)
    for name in ("removeFacets", "collapseFacets", "meshFromSegment"):
        _try("%s of a face the mesh does not have" % name, lambda: getattr(cube, name)([99999]))
    _try("smooth a mesh -1 times", lambda: cube.copy().smooth("Laplace", -1))
    meshed = doc.addObject("Mesh::Cube", "Cube")
    doc.recompute()
    _try("smooth a mesh object -1 times", lambda: meshed.smooth(-1))

    for name in ("LibraryName", "LibraryRoot", "LibraryIcon"):
        _try("a new material, its %s" % name, lambda: getattr(Materials.Material(), name), lambda gave: True)
    for name in ("LibraryRoot", "LibraryIcon"):
        _try("a new material model, its %s" % name, lambda: getattr(Materials.Model(), name), lambda gave: True)
    for what, call in (
        ("clearExpression", lambda: Measure.MeasureBase().clearExpression("x")),
        ("evalExpression", lambda: Measure.MeasureBase().evalExpression("x")),
        ("getPlacementOf", lambda: Measure.MeasureBase().getPlacementOf("x")),
        ("setExpression", lambda: Measure.MeasureBase().setExpression("x", "x")),
    ):
        _try("a measurement without an object, %s" % what, call)
    _try(
        "Fem.readResult of a file that is not there",
        lambda: Fem.readResult("/no/such/file.vtk", "x"), lambda gave: gave is None,
    )
    _try("a tool path without commands, delete one", lambda: PathApp.Path().deleteCommand())
    _try("a tool path without commands, delete the one before", lambda: PathApp.Path().deleteCommand(-1))

    part = doc.addObject("App::Part", "Part")
    _try("the notes of a part set to a text", lambda: setattr(part, "Meta", "x"))
    material = doc.addObject("App::MaterialObject", "Material")
    _try("a material set to a list", lambda: setattr(material, "Material", [1]))
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    _try("a template's texts set to a text", lambda: setattr(template, "EditableTexts", "x"))
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    _try("toggleDriving of a constraint that is not there", lambda: sketch.toggleDriving(5))
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    _try("the page of a view that is on none", view.findParentPage, lambda gave: gave is None)
    _try("remove a cosmetic corner of an empty view", lambda: view.removeCosmeticVertex("x"), lambda gave: True)
    section = doc.addObject("TechDraw::DrawViewSection", "Section")
    _try("the line of a section without a view", lambda: setattr(section, "SectionLineStretch", 5), lambda gave: True)
    marks = doc.addObject("TechDraw::LandmarkDimension", "Marks")
    _try("delete the dimension of a view that is gone", lambda: doc.removeObject(marks.Name), lambda gave: True)

    def opened():
        """A design with a dimension of nothing, saved and opened again."""
        with tempfile.TemporaryDirectory() as folder:
            other = App.newDocument("Marks")
            other.addObject("TechDraw::LandmarkDimension", "Marks")
            other.saveAs(os.path.join(folder, "marks.FCStd"))
            App.closeDocument(other.Name)
            other = App.openDocument(os.path.join(folder, "marks.FCStd"))
            there = len(other.Objects)
            App.closeDocument(other.Name)
        App.setActiveDocument(doc.Name)
        return there

    _try("open a design with a dimension of nothing", opened, lambda there: there == 1)
    link = doc.addObject("App::FeaturePython", "Link")
    link.addExtension("App::LinkBaseExtensionPython")
    link.addProperty("App::PropertyInteger", "Text")
    _try("a link's place kept in a whole number", lambda: link.configLinkProperty(Placement="Text"))

    def common():
        made = doc.addObject("Part::MultiCommon", "Common")
        doc.recompute()
        said = made.getStatusString()
        doc.removeObject(made.Name)
        return said

    _try("what nothing has in common", common, lambda said: "null" in said.lower())

    def spiral():
        made = doc.addObject("Part::Spiral", "Spiral")
        made.Rotations = 1e300
        doc.recompute()
        said = made.getStatusString()
        doc.removeObject(made.Name)
        return said

    _try("a spiral with 1e300 turns", spiral, lambda said: "rotations" in said.lower())


def half_an_emoji():
    """#75: a text can hold half of an emoji that was cut in two; it has no UTF-8, and the null pointer in
    its place was used as a text."""
    half = chr(0xD83D)
    doc = _document()
    box = doc.addObject("Part::Box", "Box")
    box.addProperty("App::PropertyString", "Text")
    box.addProperty("App::PropertyStringList", "Texts")
    box.addProperty("App::PropertyMap", "Words")
    box.addProperty("App::PropertyFile", "Path")
    for what, call in (
        ("the name of an object", lambda: setattr(box, "Label", half)),
        ("the comment of a design", lambda: setattr(doc, "Comment", half)),
        ("the name of an undo step", lambda: doc.openTransaction(half)),
        ("a text property", lambda: setattr(box, "Text", half)),
        ("a list of texts", lambda: setattr(box, "Texts", ["a", half])),
        ("a dictionary's word", lambda: setattr(box, "Words", {"a": half})),
        ("a dictionary's key", lambda: setattr(box, "Words", {half: "a"})),
        ("a file's path", lambda: setattr(box, "Path", half)),
        ("a length", lambda: setattr(box, "Length", half)),
        ("the name of an attribute that is read", lambda: getattr(box, half)),
        ("the name of an attribute that is set", lambda: setattr(box, half, 1)),
    ):
        _try("half an emoji in " + what, call)
    whole = chr(0x1F600)
    _try(
        "a whole emoji in the name of an object",
        lambda: (setattr(box, "Label", whole), box.Label)[1], lambda gave: gave == whole,
    )
    _try("half an emoji in a message", lambda: App.Console.PrintMessage(half + "\n"), lambda gave: True)


PARTS = (constructors, refused_numbers, missing_things, wrong_places, half_an_emoji)


def patched():
    """True when the running program has these patches (they came in the same full build). Asked without any
    danger, and of no object of a design: before #72 whoever watches designs was told of a refused number with the
    error still standing, and that is an error in the report of its own. (#76: a refused colour was white then.)"""
    material = App.Material(DiffuseColor=(0.5, 0.25, 0.75, 0.0))
    before = material.DiffuseColor
    try:
        material.DiffuseColor = -1
        str(material.DiffuseColor)  # (the error comes up at the next thing done, in a program without them)
    except Exception:
        return material.DiffuseColor == before
    return False


def _still_works():
    doc = _document()
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    return abs(box.Shape.Volume - 1000) < 1e-6


def main():
    if ONLY or patched():
        for part in PARTS:
            part()
        if not ONLY:
            _try("and the program still computes", _still_works, bool)
    else:
        print("wrong arguments SKIP: this program is from before core patch 72", flush=True)
    print("wrong arguments done %d" % _state["n"], flush=True)


if __name__ == "__main__":
    main()
    sys.stdout.flush()
