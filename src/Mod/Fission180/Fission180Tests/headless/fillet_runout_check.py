# SPDX-License-Identifier: LGPL-2.1-or-later
"""The book's round where the Tesla Turbine's inlet tube leaves its housing (replay_13's
fillet_size: 0.25 in, 6.35 mm), built every time: in fresh documents, after save and reopen,
whatever size was tried before it (fission180/fillet_runout.py). Run in real FreeCAD without
a window (Fission180Tests/unit/test_fillet_runout_freecad.py runs it, twice, and compares the
two runs' numbers).

The part is Fission180Tests/fixtures/tesla_housing_inlet.brep (the housing as the replay
leaves it before its fillet; not clean: an earlier boolean left edges off their faces). The
tube starts in the middle of the housing's top, so the edge where the two meet ends on the
tube's end face, of which only a sliver 3.2 mm high stands above the housing: OpenCASCADE's
one run gives up on the round at almost every size there (it built 0.16 to 0.2, 1.13 to
2.68, 10 and 12 mm), and Fission 180 refused the book's 0.25 in.

What the round must be is checked against OpenCASCADE itself, not against Fission 180's
numbers:
  - the same part rebuilt clean from its primitives, with the tube passed right through the
    housing (so the edge closes into a loop and nothing ends it): OpenCASCADE's one run
    builds that round; the housing is symmetric about the end face's plane, so the book's
    round adds exactly half of what that one adds;
  - at 10 mm, a size where OpenCASCADE's one run builds the round on the part itself, the
    solid Fission 180 builds is the very same one.

Prints "[Fission 180] fillet runout OK|BAD <what>" per check, "[Fission 180] fillet runout
volume <what> <mm3>" for the numbers two runs must agree on, and "... done <n>".
"""

import os
import shutil
import tempfile

import FreeCAD as App
import Part

from fission180 import blend, fillet_robust, fillet_runout, fillet_sets

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(os.path.dirname(HERE), "fixtures", "tesla_housing_inlet.brep")
V = App.Vector
IN = 25.4
BOOK = 0.25 * IN  # the book's round
R_OUT, R_IN, WIDTH = 9 * 1.02 / 2.0 * IN, 8.5 / 2.0 * IN, 2.25 * IN  # the housing
ROD, CENTER, ROD_END = 1.09 / 2.0 * IN, 4.17 * IN, 4.0 * IN  # the inlet tube
RUNS = 5
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("[Fission 180] fillet runout %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _number(what, value):
    print("[Fission 180] fillet runout volume %s %.6f" % (what, value), flush=True)


def _fixture():
    shape = Part.Shape()
    shape.importBrep(FIXTURE)
    return shape


def _junction(shape):
    """The edge where the inlet tube's outside meets the housing's outside (the longest)."""
    found = []
    for i, edge in enumerate(shape.Edges, start=1):
        faces = list(shape.ancestorsOfType(edge, Part.Face))
        if sorted(type(f.Surface).__name__ for f in faces) != ["Cylinder", "Cylinder"]:
            continue
        radii = sorted(round(f.Surface.Radius, 3) for f in faces)
        if radii == [round(ROD, 3), round(R_OUT, 3)]:
            found.append((edge.Length, i))
    return "Edge%d" % max(found)[1] if found else None


def _clean(start):
    """The housing and tube built clean from primitives, the tube from x = `start` to its
    end, the chamber cut out."""
    housing = Part.makeCylinder(R_OUT, WIDTH, V(0, -WIDTH / 2.0, 0), V(0, 1, 0))
    tube = Part.makeCylinder(ROD, ROD_END - start, V(start, 0, CENTER), V(1, 0, 0))
    chamber = Part.makeCylinder(R_IN, WIDTH, V(0, -WIDTH / 2.0, 0), V(0, 1, 0))
    return housing.fuse(tube).cut(chamber).removeSplitter()


def _round_of(result, base):
    """(what the round added, what it took away) in mm3: the boolean difference with the
    part, measured on a fine mesh. OpenCASCADE's own volume of this part is up to 6 % apart
    for one solid (B-spline faces), its difference of two volumes useless here."""
    import MeshPart

    def volume(shape):
        if shape.isNull() or not shape.Solids:
            return 0.0
        mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.001, AngularDeflection=0.02)
        return abs(mesh.Volume)

    return volume(result.cut(base)), volume(base.cut(result))


def _round_radius(result, base):
    """The radius of the new rounded face(s) of `result` (not on `base`), measured as the
    larger principal curvature across the middle of each; None when there is none."""
    olds = [fillet_robust._surface_key(f) for f in base.Faces]
    radii = []
    for face in result.Faces:
        key = fillet_robust._surface_key(face)
        if key in olds and key[0] in ("Plane", "Cylinder"):
            continue
        u0, u1, v0, v1 = face.ParameterRange
        for fu, fv in ((0.5, 0.5), (0.3, 0.5), (0.7, 0.5)):
            try:
                k1, k2 = face.curvatureAt(u0 + (u1 - u0) * fu, v0 + (v1 - v0) * fv)
                k = max(abs(k1), abs(k2))
                if k > 1e-9:
                    radii.append(1.0 / k)
            except Exception:
                continue
    return radii


def case_reference():
    """What the book's round must add, from OpenCASCADE's own one run (see the text above)."""
    through = _clean(-ROD_END)
    loop = [e for e in through.Edges if len(blend.faces_of(through, e)) == 2]
    loop = [
        e
        for e in loop
        if sorted(
            round(f.Surface.Radius, 3)
            for f in blend.faces_of(through, e)
            if hasattr(f.Surface, "Radius")
        )
        == [round(ROD, 3), round(R_OUT, 3)]
    ]
    rounded = through.makeFillet(BOOK, loop)
    half = _round_of(rounded, through)[0] / 2.0
    _print(
        rounded.isValid() and len(loop) == 2 and half > 0,
        "the tube passed through: OpenCASCADE rounds its closed junction (%d edges, %.3f mm3 "
        "a side)" % (len(loop), half),
    )
    return half


def case_kernel_alike():
    """At 10 mm, where OpenCASCADE's one run builds it on the part itself, the route builds
    the very same solid."""
    shape = _fixture()
    name = _junction(shape)
    edge = blend.element(shape, name)
    plain = shape.makeFillet(10.0, [edge])
    index = int(name[4:])
    fillet_robust.reset()
    routed = fillet_runout._build(
        "fillet", shape, [(index, 10.0, 10.0)], None, fillet_sets.kernel_once
    )
    if not _print(routed is not None, "the route builds 10 mm on the part"):
        return
    apart = plain.cut(routed).Volume + routed.cut(plain).Volume
    _print(apart < 1e-3, "it is OpenCASCADE's own 10 mm round (%.6f mm3 apart)" % apart)


def _trial(shape, name, size):
    info = blend.ShapeInfo(shape)
    try:
        return blend.trial("fillet", info, [name], {"radius": size}), fillet_robust.used()
    except blend.BlendError as exc:
        return None, str(exc)


def case_clean_part(half):
    """Not a matter of the part's dirt: the same part built clean refuses it too without
    the route."""
    shape = _clean(0.0)
    name = _junction(shape)
    if not _print(name is not None, "the clean part's junction edge is found"):
        return
    try:
        shape.makeFillet(BOOK, [blend.element(shape, name)])
        plain = True
    except Exception:
        plain = False
    _print(not plain, "OpenCASCADE's one run refuses 0.25 in on the clean part too")
    result, route = _trial(shape, name, BOOK)
    # (on parts with nothing wrong in them OpenCASCADE's volume is right, and its booleans
    # between two solids this alike are not: they found no overlap at all)
    added = result.Volume - shape.Volume if result is not None else 0.0
    _print(
        result is not None and abs(added - half) < 0.005 * half,
        "the clean part is rounded 0.25 in (%s): adds %.3f mm3, half the through tube's %.3f"
        % (route, added, half),
    )
    try:
        result.check(True)
        clean = True
    except Exception:
        clean = False
    _print(clean, "the clean part's round leaves nothing for OpenCASCADE's check of booleans")
    _print(
        result is not None and len(result.Faces) == len(shape.Faces) + 1,
        "the clean part gets one new face, the round (%d faces, %d before)"
        % (len(result.Faces) if result is not None else 0, len(shape.Faces)),
    )


def case_history(half):
    """The book's size builds whatever was tried before it (a refused size left its group a
    'suspect' that was retried by another way, and refused there: 2 mm and 3 mm)."""
    for before in ([], [0.15], [1.0, 0.2], [0.15, 2.0, 3.0]):
        fillet_robust.reset()
        shape = _fixture()
        name = _junction(shape)
        for size in before:
            _trial(shape, name, size)
        result, route = _trial(shape, name, BOOK)
        added = _round_of(result, shape)[0] if result is not None else 0.0
        _print(
            result is not None and result.isValid() and abs(added - half) < 0.005 * half,
            "0.25 in builds after %r (%s, %.3f mm3)" % (before, route, added),
        )
    for size in (2.0, 3.0):
        shape = _fixture()
        name = _junction(shape)
        _trial(shape, name, 0.15)
        result, route = _trial(shape, name, size)
        _print(result is not None, "%g mm builds after a refused 0.15 mm (%s)" % (size, route))


def _document(path_or_none, i, half):
    """A new design with the housing as its body's base, the book's round made as the
    dialog makes it (blend.make_best); saved to `path_or_none`. Returns its volume."""
    from fission180 import bodies

    doc = App.newDocument("TeslaInlet%d" % i)
    try:
        body = bodies.new_body(doc, "Housing")
        base = doc.addObject("Part::Feature", "Housing")
        base.Shape = _fixture()
        body.BaseFeature = base
        doc.recompute()
        name = _junction(base.Shape)
        step = blend.make_best(body, base, [name], "fillet", {"radius": BOOK})
        doc.recompute()
        shape = step.Shape
        # (the step rounds the part as its body holds it: step.BaseFeature, in the body's
        # coordinates; base.Shape keeps the placement the file gave it)
        before = step.BaseFeature.Shape
        added, lost = _round_of(shape, before) if not shape.isNull() else (0.0, 0.0)
        _print(
            "Invalid" not in list(step.State)
            and shape.isValid()
            and len(shape.Solids) == 1
            and abs(added - half) < 0.005 * half
            and lost < 1e-3,
            "fresh design %d: the step is rounded 0.25 in (%s, %s, adds %.3f mm3, half the "
            "through tube's %.3f; takes away %.4f)"
            % (i, step.TypeId, list(step.State), added, half, lost),
        )
        _print(
            len(shape.Faces) == len(before.Faces) + 1,
            "fresh design %d: one new face, the round (%d faces, %d before)"
            % (i, len(shape.Faces), len(before.Faces)),
        )
        radii = _round_radius(shape, before)
        _print(
            bool(radii) and all(abs(r - BOOK) < 0.01 for r in radii),
            "fresh design %d: its round is 0.25 in across (%r)" % (i, [round(r, 4) for r in radii]),
        )
        if path_or_none:
            doc.saveAs(path_or_none)
        return shape.Volume, step.Name
    finally:
        App.closeDocument(doc.Name)


def case_documents(half):
    folder = tempfile.mkdtemp(prefix="fission180-runout-")
    try:
        volumes = []
        saved = None
        for i in range(RUNS):
            fillet_robust.reset()
            path = os.path.join(folder, "tesla_inlet.FCStd") if i == 0 else None
            volume, step = _document(path, i, half)
            volumes.append(volume)
            if path:
                saved = (path, step)
        _number("fresh", volumes[0])
        _print(
            max(volumes) - min(volumes) < 1e-9,
            "%d fresh designs build the same solid (%r)" % (RUNS, volumes),
        )
        path, name = saved
        doc = App.openDocument(path)
        try:
            for obj in doc.Objects:
                obj.touch()
            doc.recompute()
            step = doc.getObject(name)
            _number("reopened", step.Shape.Volume)
            _print(
                step is not None
                and "Invalid" not in list(step.State)
                and step.Shape.isValid()
                and abs(step.Shape.Volume - volumes[0]) < 1e-9,
                "reopened and rebuilt: the same solid (%.6f vs %.6f, %s)"
                % (step.Shape.Volume, volumes[0], list(step.State)),
            )
        finally:
            App.closeDocument(doc.Name)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def main():
    try:
        half = case_reference()
        for case in (
            case_kernel_alike,
            lambda: case_clean_part(half),
            lambda: case_history(half),
            lambda: case_documents(half),
        ):
            try:
                case()
            except Exception as exc:  # a case that breaks is a failed check, not a crash
                import traceback

                traceback.print_exc()
                _print(False, "a case raised %r" % exc)
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "the reference raised %r" % exc)
    print("[Fission 180] fillet runout done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
