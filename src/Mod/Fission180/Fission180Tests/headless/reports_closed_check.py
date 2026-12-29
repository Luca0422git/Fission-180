# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the hunt reports of December 2026 still had open, closed on 2026-12-23: a look given to a
body on every copy of its component, Center of Mass of free-form bodies, Stitch over a gap one can
see, a mesh body's Physical Material, trail lines pulled longer, pictures of older decals. (The
loft and patch items are in loft_surface_parity_check.py.)

In real FreeCAD without a window (unit/test_reports_closed_freecad.py). "reports closed OK <name>" or
"reports closed BAD <name>: <found>" for each, at the end "reports closed done <count>". CASES="name name"
runs only those."""

import math
import os

import FreeCAD as App
import Part

V = App.Vector
_checks = {"n": 0}


def check(name, ok, *found):
    _checks["n"] += 1
    print("reports closed %s %s%s" % ("OK" if ok else "BAD", name, "" if ok else ": %s" % str(found)[:700]), flush=True)


def near(a, b, tol=1e-6):
    return a is not None and abs(a - b) <= tol * max(1.0, abs(b))


# -- looks -------------------------------------------------------------------------------------------
def looks_of_copies():
    from fission180 import appearance as looks
    from fission180 import appearance_faces, instances

    doc = App.newDocument("Copies")
    part = doc.addObject("App::Part", "Wheel")
    body = doc.addObject("PartDesign::Body", "Body")
    part.addObject(body)
    cube = body.newObject("PartDesign::AdditiveBox", "Box")
    cube.Length, cube.Width, cube.Height = 10, 20, 30
    body.Tip = cube
    doc.recompute()
    copies = [
        instances.make_instance(
            part, None, App.Placement(V(50 * i, 0, 0), App.Rotation(V(0, 0, 1), 30 * i))
        )
        for i in (1, 2)
    ]
    doc.recompute()
    every = [body] + [instances.copy_features(c)[0][1] for c in copies]
    red, green, blue = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)

    def colours():
        return [tuple((looks.effective(b) or {}).get("color") or ()) for b in every]

    def painted():
        found = []
        for b in every:
            steps = appearance_faces.solid_steps(b)
            faces = [appearance_faces.covered(e, steps)[-1] for e in looks.get(b)["faces"]]
            found.append(sorted(i + 1 for one in faces for i in one))
        return found

    def give(b, colour):
        looks.set_body(b, looks.custom(colour))
        looks.share(b)

    give(body, red)
    check("the original painted: every copy", colours() == [red] * 3, colours())
    give(every[2], blue)
    check("a copy's body painted: every one", colours() == [blue] * 3, colours())
    looks.set_occurrence(every[1], looks.custom(green))
    check("one copy (its component's row)", colours() == [blue, green, blue], colours())
    give(body, red)
    check("it keeps its own", colours() == [red, green, red], colours())
    looks.set_occurrence(every[1], None)
    check("its own taken away: as the others", colours() == [red] * 3, colours())
    looks.set_faces(body, body.Tip, ["Face3"], looks.custom(blue))
    looks.share(body)
    check("a face of the original", painted() == [[3]] * 3, painted())
    looks.set_faces(every[1], every[1].Tip, ["Face5"], looks.custom(green))
    looks.share(every[1])
    check("a face of a copy", painted() == [[3, 5]] * 3, painted())
    cube.Length = 15
    doc.recompute()
    check("after the part is changed", painted() == [[3, 5]] * 3, painted())
    looks.remove_faces(body)
    looks.share(body)
    check("taken away again", painted() == [[]] * 3, painted())
    App.closeDocument(doc.Name)


# -- Center of Mass --------------------------------------------------------------------------------
def centre_of_a_wavy_block():
    """20 x 20 under z = 10 + 3 sin(x / 3): the centre from the integrals, and the same number as
    Properties gives."""
    from fission180 import analysis, properties_ui

    points = [[V(x, y, 10 + 3 * math.sin(x / 3.0)) for y in (0, 10, 20)]
              for x in [20 * k / 80.0 for k in range(81)]]
    top = Part.BSplineSurface()
    top.interpolate(points)
    solid = top.toShape().extrude(V(0, 0, -30)).common(Part.makeBox(20, 20, 30))
    doc = App.newDocument("Wavy")
    body = doc.addObject("PartDesign::Body", "Body")
    raw = doc.addObject("Part::Feature", "Raw")
    raw.Shape = solid.Solids[0]
    body.BaseFeature = raw
    doc.recompute()

    def integral(f, count=4000):
        step = 20.0 / count
        return sum(f(step * (k + 0.5)) for k in range(count)) * step

    def high(x):
        return 10 + 3 * math.sin(x / 3.0)

    area = integral(high)
    want = V(integral(lambda x: x * high(x)) / area, 10, integral(lambda x: high(x) ** 2 / 2) / area)
    # (what takes long is read before, in pieces, so that the window can live: Center of Mass on a big body
    # stood still for eight seconds, 2026-12-29)
    from fission180 import volume_exact

    read, real = [], volume_exact._share_steps
    volume_exact._share_steps = lambda *args: read.append(1) or real(*args)
    try:
        pieces = list(analysis.measure_ahead([body]))
        faces = len(read)
        com = analysis.make_com(doc, [body])
        doc.recompute()
    finally:
        volume_exact._share_steps = real
    check("read ahead in pieces", len(pieces) > faces > 3 and pieces[-1] == 1, faces, pieces)
    check("then the analysis only adds up", len(read) == faces, len(read), faces)
    check("the centre of a free-form block", (com.Position - want).Length < 2e-5, com.Position, want)
    volume = body.Shape.Solids[0].Volume
    from fission180 import mass_exact

    exact = mass_exact.volume(body.Shape)
    check("its volume (FreeCAD's own is 5e-5 off)", near(exact, 20 * area, 1e-6), exact, 20 * area, volume)
    given = V(*properties_ui.gather(doc, [body])[0]["center"])
    check("as Properties gives it", (com.Position - given).Length < 1e-9, com.Position, given)
    App.closeDocument(doc.Name)


# -- Stitch ------------------------------------------------------------------------------------------
def stitch_over_a_gap():
    from fission180 import surface_core
    from fission180 import surface_geom as geom

    block = Part.makeBox(20, 30, 10)
    lid = [f for f in block.Faces if f.CenterOfMass.z > 9.9][0]
    rest = Part.Shell([f for f in block.Faces if not f.isSame(lid)])
    pipe = [f for f in Part.makeCylinder(10, 20).Faces if len(f.Edges) == 3][0]
    ends = [Part.Face(Part.Wire(Part.makeCircle(r, V(0, 0, z)))) for r, z in ((10, 0), (10.4, 20))]
    for name, shapes, want in (
        ("a lid 0.5 above its box", [rest, lid.translated(V(0, 0, 0.5))], 6300),
        ("a lid moved aside", [rest, lid.translated(V(0.3, 0.2, 0.1))], 6060),
        ("a pipe and a bigger end", [pipe] + ends, 2000 * math.pi),
        ("no gap", [rest, lid], 6000),
    ):
        made, still = geom.stitch(shapes, 1.0)
        good = len(made.Solids) == 1 and still == 0 and made.isValid()
        check("stitched, %s" % name, good and near(made.Volume, want, 1e-6), made.Volume, want)
    made, still = geom.stitch([rest, lid.translated(V(0, 0, 2))], 1.0)
    check("a gap wider than the tolerance stays open", not made.Solids and still == 8, still)
    made, _still = geom.stitch([rest, lid.translated(V(0, 0, 0.5))], 1.0, False)
    check("a step from before is as it was", near(made.Volume, 6100), made.Volume)
    old = surface_core.LEGACY["stitch"]["close_gaps"]
    check("and is known as one", old is False and surface_core.with_defaults("stitch", {})["close_gaps"])


# -- mesh bodies -------------------------------------------------------------------------------------
def material_of_a_mesh():
    import Mesh

    from fission180 import material, properties_ui

    doc = App.newDocument("MeshMaterial")
    cube = doc.addObject("Mesh::Feature", "Cube")
    cube.Mesh = Mesh.createBox(10, 10, 10)
    doc.recompute()
    steel = material.density_of(material.default_key())
    check("Steel until it is given one", near(material.effective(cube)[1], steel), material.effective(cube))
    key = "aluminium"
    material.assign(cube, key)
    want = material.density_of(key)
    found, label, _look, _counted = properties_ui.gather(doc, [cube])
    check("its own material's mass", near(found["mass"], 1000 * want, 1e-6), found["mass"], 1000 * want)
    check("and name", label == material.entry(key)["label"], label)
    path = os.path.join(App.getTempPath(), "mesh_material_%d.FCStd" % os.getpid())
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    check("saved and opened", material.key_of(doc.getObject("Cube")) == key)
    App.closeDocument(doc.Name)
    os.remove(path)


# -- Properties --------------------------------------------------------------------------------------
def measured_once():
    """Properties measures a body again only when the body or its place changed, also when that happens between
    two pieces of the measuring (2026-12-29: the list of a big design took seconds at every dialog opened)."""
    from fission180 import mass_exact, material, properties_ui

    doc = App.newDocument("MeasuredOnce")
    doc.UndoMode = 1
    part = doc.addObject("App::Part", "Holder")
    found = []
    for name, size in (("Inside", (10, 20, 30)), ("Beside", (4, 5, 6))):
        body = doc.addObject("PartDesign::Body", name)
        if name == "Inside":
            part.addObject(body)
        cube = body.newObject("PartDesign::AdditiveBox", name + "Box")
        cube.Length, cube.Width, cube.Height = size
        body.Tip = cube
        found.append(body)
    inside, beside = found
    doc.recompute()
    asked, real = [], mass_exact.solid_properties
    mass_exact.solid_properties = lambda solid: asked.append(1) or real(solid)

    def numbers():
        del asked[:]
        got = properties_ui.gather(doc, found)[0]
        return got, len(asked)

    try:
        first, n = numbers()
        check("two bodies measured", n == 2 and near(first["volume"], 6120), n, first["volume"])
        again, n = numbers()
        check("asked again: none", n == 0 and again == first, n, again)
        part.Placement = App.Placement(V(100, 0, 0), App.Rotation(V(0, 0, 1), 90))
        moved, n = numbers()
        want = V(6000 * 90 + 120 * 2, 6000 * 5 + 120 * 2.5, 6000 * 15 + 120 * 3) * (1 / 6120.0)
        check("its component moved: that one", n == 1 and (V(*moved["center"]) - want).Length < 1e-6, n, moved["center"])
        material.assign(inside, "aluminium")
        light, n = numbers()
        kg = 6000 * material.density_of("aluminium") + 120 * material.density_of(material.default_key())
        check("another material: none, another mass", n == 0 and near(light["mass"], kg), n, light["mass"], kg)
        doc.recompute()  # (a body given a material is computed again)
        numbers()
        doc.openTransaction("Longer")
        doc.BesideBox.Length = 8
        doc.recompute()
        doc.commitTransaction()
        longer, n = numbers()
        check("a changed body: that one", n == 1 and near(longer["volume"], 6240), n, longer["volume"])
        doc.undo()
        back, _n = numbers()
        check("Undo", back == light, back["volume"], light["volume"])

        properties_ui._MEASURED.clear()
        steps = properties_ui.measure_steps(beside)
        next(steps)
        doc.openTransaction("Longer")
        doc.BesideBox.Length = 8
        doc.recompute()
        doc.commitTransaction()
        pieces = 1 + sum(1 for _piece in steps)
        check("measured in pieces", pieces >= 3, pieces)
        now = properties_ui.measure(beside)[0]
        check("changed between two of them", near(now["volume"], 240) and near(now["box"][3], 8), now)
        doc.undo()
        now = properties_ui.measure(beside)[0]
        steel = material.density_of(material.default_key())
        check("and undone", near(now["volume"], 120) and near(now["mass"], 120 * steel), now)
    finally:
        mass_exact.solid_properties = real
    App.closeDocument(doc.Name)
    properties_ui._keep(("Other", "Body"), None)
    check("a closed design is let go", not [k for k in properties_ui._MEASURED if k[0] == "MeasuredOnce"])
    properties_ui._MEASURED.clear()


# -- animation ---------------------------------------------------------------------------------------
def trail_pulled():
    from fission180 import animation_core as core

    board = core.new_storyboard("S")
    act = core.add_action(
        board, core._action(  # (as a saved storyboard is read)
            {"kind": "transform", "target": "Lid", "start": 0, "end": 1, "move": [0, 0, 30]}
        )
    )
    board["trails"] = ["Lid"]
    core.set_trail_more(board, act["id"], 12)
    check("kept", core.action(board, act["id"])["trail_more"] == 12)
    back = core.reversed_storyboard(board)["actions"][0]
    check("played backwards it is at the line's beginning", back.get("trail_before") == 12, back)
    check("only there", "trail_more" not in back, back)
    why = ""
    try:
        core.set_trail_more(board, act["id"], -1)
    except core.AnimationError as exc:
        why = str(exc)
    check("never shorter than the move", "not shorter" in why, why)
    core.set_trail_more(board, act["id"], 0)
    check("0: as long as the move", "trail_more" not in core.action(board, act["id"]))


# -- decals -------------------------------------------------------------------------------------------
def older_decal():
    """A picture saved by an older version (no rule number) is cut again when its design opens."""
    from Fission180Tests.headless.decal_follow_check import PICTURE

    from fission180 import decal

    doc = App.newDocument("OldDecal")
    body = doc.addObject("PartDesign::Body", "Body")
    cube = body.newObject("PartDesign::AdditiveBox", "Box")
    cube.Length, cube.Width, cube.Height = 40, 40, 10
    body.Tip = cube
    doc.recompute()
    top = [i for i, f in enumerate(body.Shape.Faces) if f.CenterOfMass.z > 9.9][0]
    obj = decal.make(body, "Face%d" % (top + 1), V(20, 20, 10), PICTURE, (200, 100))
    doc.recompute()
    good = [tuple(p) for p in obj.MeshPoints]
    check("a new one has today's number", obj.MeshRule == decal.RULE and decal.renew(doc) == 0)
    obj.MeshPoints = [V(p) + V(0, 0, 5) for p in obj.MeshPoints]  # (a wrong old picture)
    obj.MeshRule = 0
    obj.purgeTouched()
    check("an old one is cut again", decal.renew(doc) == 1)
    now = [tuple(p) for p in obj.MeshPoints]
    check("and right", now == good and obj.MeshRule == decal.RULE, now[:3], good[:3])
    check("nothing is left to compute", "Touched" not in obj.State, obj.State)
    App.closeDocument(doc.Name)


def refusals_name_the_step():
    from fission180.ai.ops import core

    words = core.step_words({"op": "sf_flange_edit", "id": None, "target": "Flange1"})
    check("an edit's refusal names the step it changes", words == "step 'Flange1' (sf_flange_edit)", words)
    words = core.step_words({"op": "sf_thing"})
    check("or no step at all", words == "sf_thing", words)


CASES = (
    refusals_name_the_step,
    looks_of_copies,
    centre_of_a_wavy_block,
    stitch_over_a_gap,
    material_of_a_mesh,
    measured_once,
    trail_pulled,
    older_decal,
)


def main():
    wanted = os.environ.get("CASES", "").split()
    for case in CASES:
        if wanted and case.__name__ not in wanted:
            continue
        try:
            case()
        except Exception as exc:
            import traceback

            print(traceback.format_exc()[-1500:], flush=True)
            check("%s raised" % case.__name__, False, exc)
    print("reports closed done %d" % _checks["n"], flush=True)
