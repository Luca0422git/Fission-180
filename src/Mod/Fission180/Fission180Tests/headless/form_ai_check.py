# SPDX-License-Identifier: LGPL-2.1-or-later
"""Forms through the AI connector in real FreeCAD without a window: what an answer says, sizes worked
out by hand, one undo step each, refusals that change nothing, a design's own curves, planes and bodies
taken into a form, several bodies, save and open. The four shapes of the brief (mouse, knob, bottle,
chair) are docs/ai/recipes/form-shapes.md, which docs_runner runs. Run by
unit/test_form_ai_freecad.py; prints "form ai check BAD <what>" for every failed check."""

import json
import os
import tempfile

import FreeCAD as App

DONE, HOST = [], []


def check(what, good, more=""):
    DONE.append(what)
    print(
        "form ai check %s %s %s" % ("ok" if good else "BAD", what, "" if good else more), flush=True
    )


def call(tool, **args):
    from fission180.ai import headless

    if not HOST:
        HOST.append(headless.HeadlessHost())
    answer = headless.call(tool, args, HOST[0])
    return answer["text"], bool(answer["is_error"])


def said(what, tool, *words, bad=False, **args):
    text, error = call(tool, **args)
    missing = [w for w in words if w not in text]
    check(what, error == bad and not missing, "%s %s" % (missing, text[:600]))
    return text


def steps():
    from fission180 import form

    return [o for o in App.ActiveDocument.Objects if form.is_form(o)]


BOX = {"do": "box", "length": 60, "width": 40, "height": 20}


def case_made_changed_undone():
    call("new_design", name="One")
    said(
        "a box by its sizes",
        "create_form",
        "60 x 40 x 20 mm",
        "24 faces",
        "Pebble",
        name="Pebble",
        edits=[BOX],
    )
    check(
        "in the design's first body", len(App.ActiveDocument.findObjects("PartDesign::Body")) == 1
    )
    said(
        "raised to 26",
        "edit_form",
        "60 x 40 x 26 mm",
        edits=[{"do": "reach", "through": [[[0, 0, 20], [0, 0, 26]]]}],
    )
    top = steps()[0].Shape.optimalBoundingBox(True).ZMax
    check("the solid is 26 high", abs(top - 26) < 1e-3, top)
    said("one undo step", "undo", "60 x 40 x 20 mm")
    before = steps()[0].Cage
    said("an edit that fails is named", "edit_form", "Edit 2 (bevel)", "There are:", "Nothing was changed", bad=True,
         edits=[{"do": "crease", "edges": "all"}, {"do": "bevel"}])  # fmt: skip
    check("and nothing changed", steps()[0].Cage == before)
    said(
        "a row that is not there",
        "create_form",
        "'lenght'",
        "length (mm",
        bad=True,
        edits=[{"do": "box", "lenght": 5}],
    )
    said(
        "no shape at all",
        "create_form",
        "the form is empty",
        bad=True,
        edits=[{"do": "move", "by": [1, 0, 0]}],
    )
    said("a place far off", "edit_form", "nothing of the form is near (900, 0, 0)", bad=True,
         edits=[{"do": "move", "pick": {"faces": [[900, 0, 0]]}, "out": 1}])  # fmt: skip


def case_looked_at():
    call("new_design", name="Two")
    call("create_form", edits=[{"do": "cylinder", "diameter": 40, "height": 30, "height_faces": 2}])
    facts = json.loads(call("get_form", list="edges", where={"rim": [20, 0, 30]})[0])
    check("an open tube", facts["closed"] is False and len(facts["open rims"]) == 2, facts)
    check("its size", facts["size"] == [40.0, 40.0, 30.0], facts["size"])
    rows = facts["edges (number, place, looks to)"]
    check("the upper rim's 8 edges", len(rows) == 8 and all(r[1][2] == 30 for r in rows), rows)
    check("a surface body", not steps()[0].Shape.Solids and len(steps()[0].Shape.Shells) == 1)
    said("closed it is a solid", "edit_form", "mm3", edits=[
        {"do": "fill_hole", "pick": {"edges": {"rim": [20, 0, z]}}} for z in (0, 30)])  # fmt: skip
    check("a solid now", len(steps()[0].Shape.Solids) == 1)
    said("what an edit takes", "get_form", "side_one", "side_two", "twists", about="bridge")


def case_from_the_design():
    """A sketch's circle drawn up, a solid turned into a form, a sketch line as an axis, a pipe."""
    call("new_design", name="Three")
    call("create_sketch", plane="XY", geometry=[{"circle": [50, 0, 10]}, {"circle": [90, 0, 5]}])
    said("one circle of two", "create_form", "20 x 20 x 15 mm", name="Tube", edits=[
        {"do": "extrude", "curves": {"sketch": "Sketch1", "near": [60, 0, 0]}, "distance": 15}])  # fmt: skip
    call(
        "primitive",
        kind="cylinder",
        plane="XY",
        x=0,
        y=60,
        diameter=30,
        height=20,
        operation="new_body",
    )
    body = next(o for o in App.ActiveDocument.findObjects("PartDesign::Body")
                if o.Tip is not None and abs(o.Shape.Volume - 14137.17) < 1)  # fmt: skip
    text = said("a solid as a form", "create_form", "30 x 30 x 20 mm", "lies within", name="Soft", edits=[
        {"do": "convert", "from": {"body": body.Name}}])  # fmt: skip
    check("its volume", abs(steps()[-1].Shape.Volume / 14137.17 - 1) < 0.005, text)
    said("a pipe by its places", "create_form", "50 x 10 x 10 mm", name="Rod", edits=[
        {"do": "pipe", "curves": [[0, -60, 0], [50, -60, 0]], "diameter": 10, "end_type": "square"}])  # fmt: skip
    said("turned about an axis", "create_form", "20 x 20 x 10 mm", name="Ring", edits=[
        {"do": "revolve", "curves": [[10, 0, 100], [10, 0, 110]], "axis": "Z", "faces": 2}])  # fmt: skip


def case_several_bodies():
    call("new_design", name="Four")
    said("two bodies in one go", "create_form", "Pair 2", name="Pair", edits=[
        dict(BOX, symmetry="mirror"), {"do": "sphere", "x": 80, "diameter": 20}])  # fmt: skip
    labels = [s.getParentGeoFeatureGroup().Label for s in steps()]
    check("each body its own name", labels == ["Pair", "Pair 2"], labels)
    check(
        "two steps, one entry of the timeline",
        len(steps()) == 2 and steps()[1].Source is steps()[0],
    )
    volumes = [s.Shape.Volume for s in steps()]
    said("only the box moves, on both sides", "edit_form", edits=[
        {"do": "move", "pick": {"points": [[30, 0, 10]]}, "by": [5, 0, 0]}])  # fmt: skip
    low, high = steps()[0].Shape.BoundBox.XMin, steps()[0].Shape.BoundBox.XMax
    check("alike", abs(low + high) < 1e-3 and high > 30.5, (low, high))
    check("the ball is as it was", abs(steps()[1].Shape.Volume - volumes[1]) < 1e-6)
    said("the ball taken out", "edit_form", edits=[{"do": "delete", "pick": {"faces": {
        "box": [60, -20, -20, 100, 20, 20]}}}])  # fmt: skip
    check("one body left", len(steps()) == 1)
    path = os.path.join(tempfile.mkdtemp(), "four.FCStd")
    call("save", path=path)
    App.closeDocument(App.ActiveDocument.Name)
    call("open_design", path=path)
    said("saved, opened, edited on", "edit_form", "x 40 x 25 mm", edits=[
        {"do": "reach", "through": [[[0, 0, 20], [0, 0, 25]]]}])  # fmt: skip


def case_while_a_person_edits():
    from fission180 import form_draft

    call("new_design", name="Five")
    draft = form_draft.start(App.ActiveDocument)
    said(
        "the person's visit is left alone",
        "create_form",
        "FORM workspace open",
        bad=True,
        edits=[BOX],
    )
    form_draft.cancel(draft)
    said("then it goes", "create_form", "60 x 40 x 20", edits=[BOX])
    # the step an AI made opens as a person's does
    draft = form_draft.open_step(steps()[0])
    visit = form_draft.visit_of(draft)
    check("a person can open it", len(visit.cage.faces) == 24 and len(visit.bodies) == 1)
    form_draft.finish(draft)
    check("and finish it", len(steps()) == 1 and steps()[0].Shape.isValid())


def case_in_a_moved_component():
    """The clay keeps its component's coordinates; the answers say so, and where the component stands."""
    from fission180 import bodies

    call("new_design", name="Six")
    call("create_form", name="Pebble", edits=[BOX])
    call("components_from_bodies", bodies=["Pebble"])
    text = said("its component moved", "move_copy", "from (70, -20, 0)", components=["Component"],
                move_type="translate", dx=100)  # fmt: skip
    check("no warning that nothing moved", "Warning" not in text, text)
    where = "own coordinates; the component stands at (100, 0, 0) in the design"
    said("get_form says whose places these are", "get_form", where, '"from":[-30,-20,0]')
    said("a place of the design finds nothing, and why", "edit_form", "Nothing was changed", where, bad=True,
         edits=[{"do": "move", "pick": {"faces": [[130, 0, 10]]}, "by": [9, 0, 0]}])  # fmt: skip
    said("a place of the component does", "edit_form", where, edits=[
        {"do": "move", "pick": {"faces": {"facing": [1, 0, 0], "within": 40}}, "by": [9, 0, 0]}])  # fmt: skip
    box = bodies.global_shape(bodies.body_of(steps()[0])).optimalBoundingBox(True)
    check("the body where it belongs", abs(box.XMin - 70) < 1e-3 and abs(box.XMax - 139) < 1e-3, box)


def case_in_a_new_component_in_inches():
    """A new component is where the next form goes, also without a window; lengths as texts are read."""
    from fission180 import bodies

    call("new_design", name="Seven")
    call("new_component", label="Grip")
    call("design_units", units="in")
    said("a box in inches", "create_form", "50.8 x 25.4 x 12.7", name="Handle", edits=[
        {"do": "box", "length": "2 in", "width": "1", "height": "12.7 mm", "x": "1 1/2 in"},
        {"do": "move", "pick": {"faces": "all"}, "by": ["-1.5 in", 0, 0]}])  # fmt: skip
    home = bodies.body_of(steps()[0]).getParentGeoFeatureGroup()
    check("it stands in the new component", home is not None and home.Label == "Grip", home and home.Label)
    box = steps()[0].Shape.optimalBoundingBox(True)
    check("and where the words say", abs(box.XMin + 25.4) < 1e-3 and abs(box.XMax - 25.4) < 1e-3, box)
    said("what is no length", "create_form", "is not a length", bad=True, edits=[{"do": "box", "length": "2 kg"}])


def case_a_solid_beside_an_open_form():
    """An extrude never becomes the next step of an open form: the sheet was gone without a word."""
    from fission180 import bodies

    call("new_design", name="Eight")
    call("create_form", name="Sheet", edits=[{"do": "plane", "length": 40, "width": 40}])
    call("create_sketch", plane="XY", offset=30, name="Disc", geometry=[{"circle": [0, 0, 5]}])
    call("extrude", profile="Disc", operation="join", distance=5)
    sheet = bodies.body_of(steps()[0]).Shape
    check("the sheet is there still", len(sheet.Faces) == 1 and not sheet.Solids, len(sheet.Faces))
    volumes = [round(b.Shape.Volume, 2) for b in bodies.list_bodies(App.ActiveDocument) if b.Shape.Solids]
    check("the disc is a body of its own", volumes == [392.7], volumes)


def main():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    for case in (case_made_changed_undone, case_looked_at, case_from_the_design, case_several_bodies,
                 case_while_a_person_edits, case_in_a_moved_component, case_in_a_new_component_in_inches,
                 case_a_solid_beside_an_open_form):  # fmt: skip
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            check(case.__name__, False, repr(exc))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("form ai check done %d" % len(DONE), flush=True)
