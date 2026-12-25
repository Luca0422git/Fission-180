# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI's steps while the body worked in holds only a sketch (the active one in the window, or
the one its last sketch went into: a Boundary Fill's, a path's), in a design opened again, in real
FreeCAD without a window (Fission180Tests/unit/test_ai_reopened_freecad.py runs it). Shell, Hole
and others were refused ("there is no solid yet") although the part stood in the next body.
A block of 40 x 30 x 20; volumes worked out by hand.

Prints "ai reopened OK|BAD <what>" and "ai reopened done <n>"."""

import math
import os
import tempfile
import traceback

import FreeCAD as App
import Part

os.environ.setdefault("FISSION180_AI_NAMES", "off")

V = App.Vector
TOP = {"normal": [0, 0, 1]}
UPRIGHT = {"parallel": [0, 0, 1]}
BLOCK = 40.0 * 30.0 * 20.0
_state = {"n": 0}

STEPS = (  # (tool, its arguments, the part's volume afterwards)
    ("shell", {"faces": TOP, "thickness": 2}, BLOCK - 36 * 26 * 18),
    ("fillet", {"edges": UPRIGHT, "radius": 3}, BLOCK - (4 - math.pi) * 9 * 20),
    ("chamfer", {"edges": UPRIGHT, "distance": 3}, BLOCK - 4 * 4.5 * 20),
    (
        "hole",
        {"face": TOP, "at": [20, 15, 20], "diameter": 6, "through_all": True},
        BLOCK - math.pi * 9 * 20,
    ),
    ("press_pull", {"faces": TOP, "distance": 5}, BLOCK + 6000),
)


def _print(ok, what):
    _state["n"] += 1
    print("ai reopened %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _call(doc, tool, args):
    from fission180.ai import headless
    from Fission180Tests.headless import runner

    host = runner.Run(tempfile.mkdtemp()).host
    host.set_active_body(doc.getObject("Body"))  # the one with the sketch
    return headless.call(tool, args, host)


def _opened(blocks):
    """A sketch alone in the first body, `blocks` blocks in bodies of their own; opened."""
    doc = App.newDocument()
    first = doc.addObject("PartDesign::Body", "Body")
    sketch = first.newObject("Sketcher::SketchObject", "Outline")
    sketch.addGeometry(Part.LineSegment(V(0, 0, 0), V(5, 0, 0)), False)
    for i in range(blocks):
        body = doc.addObject("PartDesign::Body", "Block%d" % (i + 1))
        base = body.newObject("PartDesign::Feature", "Base%d" % (i + 1))
        base.Shape = Part.makeBox(40, 30, 20, V(60 * i, 0, 0))
        body.Tip = base
    doc.recompute()
    path = os.path.join(tempfile.mkdtemp(), "again.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    App.setActiveDocument(doc.Name)
    return doc


def _volumes(doc):
    from fission180 import bodies

    return [round(b.Shape.Volume, 4) for b in bodies.solid_bodies(doc)]


def one_part():
    for tool, args, want in STEPS:
        doc = _opened(1)
        result = _call(doc, tool, args)
        got = _volumes(doc)
        ok = not result["is_error"] and len(got) == 1 and abs(got[0] - want) < 0.01
        said = "" if ok else ": " + result["text"][:300]
        _print(ok, "%s on the one part: %s (by hand %.4f)%s" % (tool, got, want, said))
        App.closeDocument(doc.Name)


def two_parts():
    """Which one is meant is asked, by name, and nothing is changed."""
    for tool, args, _want in STEPS[:1] + STEPS[3:4]:
        doc = _opened(2)
        result = _call(doc, tool, args)
        asked = all(b in result["text"] for b in ("Block1", "Block2", "activate"))
        _print(result["is_error"] and asked, "%s with two parts asks which: %s" % (tool, asked))
        _print(_volumes(doc) == [BLOCK, BLOCK], "...and leaves both alone")
        App.closeDocument(doc.Name)


def no_part():
    doc = _opened(0)
    result = _call(doc, *STEPS[0][:2])
    _print(result["is_error"] and "no solid" in result["text"], "nothing to shell is still said")
    App.closeDocument(doc.Name)


def failing_steps():
    """Undo, redo and opening a design say which steps fail in it, as the change that broke them does."""
    from fission180.ai import headless

    host = headless.HeadlessHost()

    def say(tool, **args):
        result = headless.call(tool, args, host)
        if result["is_error"]:
            raise AssertionError("%s: %s" % (tool, result["text"][:300]))
        return result["text"]

    say("new_design", name="Failing")
    say("set_parameter", parameters={"corner": 3})
    say("create_sketch", plane="XY", geometry=[{"rect": [0, 0, 40, 30]}])
    say("extrude", profile="Sketch1", distance=20)
    say("fillet", edges=UPRIGHT, radius="corner")
    broke = say("set_parameter", parameters={"corner": 90})
    _print("These steps now fail: " in broke, "a change that breaks a step names it: %s" % broke[:200])
    back = say("undo")
    _print("fail" not in back, "the undo that mends it says nothing of a failure: %s" % back[:200])
    again = say("redo")
    _print("These steps now fail: Fillet" in again, "the redo that breaks it again says so: %s" % again[:200])
    with tempfile.TemporaryDirectory(prefix="fission180-failing-") as folder:
        path = os.path.join(folder, "failing.FCStd")
        say("save_as", path=path)
        say("close_design")
        opened = say("open_design", path=path)
        _print("These steps fail in it: Fillet" in opened, "opened again it says so: %s" % opened[:250])
        say("set_parameter", parameters={"corner": 3})
        say("save_as", path=path, overwrite=True)
        say("close_design")
        opened = say("open_design", path=path)
        _print("steps fail" not in opened, "a sound design does not: %s" % opened[-150:])


def used_sketches_hidden():
    """Nothing hides a used sketch without a window: they lay over the part when it was opened in one. A sketch that
    no step uses stays, and one that a person shows again as well."""
    from fission180 import configurations as conf
    from fission180.ai import headless

    doc = App.newDocument("looks")
    host = headless.HeadlessHost()

    def say(tool, **args):
        got = headless.call(tool, args, host)
        _print(not got["is_error"], "%s: %s" % (tool, got["text"][:200]))
        return got["text"]

    corner = [{"rect": [0, 0, 40, 30]}]
    say("create_sketch", plane="XY", name="Base", geometry=corner)
    say("extrude", sketch="Base", distance=20)
    say("create_sketch", plane="XZ", name="Idea", geometry=corner)
    shown = lambda: {o.Label: o.Visibility for o in doc.findObjects("Sketcher::SketchObject")}  # noqa: E731
    with tempfile.TemporaryDirectory(prefix="fission180-looks-") as folder:
        path = os.path.join(folder, "looks.FCStd")
        # (a picture of each configuration, a file of each: made in a hidden copy; 2026-12-25)
        say("edit_configurations", action="create")
        before = shown()
        with conf.Variants(doc=doc) as variants:
            _print(variants.doc.Name != doc.Name, "at work in a hidden copy")
            _print(shown() == before == {"Base": True, "Idea": True}, "...the design is as it was: %s" % shown())
        _print(shown() == before, "...and when the copy is closed: %s" % shown())
        say("save_as", path=path)
        _print(shown() == {"Base": False, "Idea": True}, "the used sketch is hidden, the free one is not: %s" % shown())
        base = doc.addObject("Part::Box", "Brought")  # (as an imported solid is: the body draws it)
        body = doc.addObject("PartDesign::Body", "FromIt")
        body.BaseFeature = base
        doc.recompute()
        say("save_as", path=path, overwrite=True)
        _print(not base.Visibility and body.Visibility, "the solid that a body begins with is hidden, the body is not")
        next(o for o in doc.findObjects("Sketcher::SketchObject") if o.Label == "Base").Visibility = True
        say("save_as", path=path, overwrite=True)
        _print(shown() == {"Base": True, "Idea": True}, "one that was shown again stays: %s" % shown())


def copies_leave_it_alone():
    """A copy of the design (what a render or a check of its configurations reads) changes nothing in the design
    itself: its used sketch was hidden by it (2026-12-25). The copy looks as a saved design does, and so does the
    design once it is saved itself."""
    from fission180 import opened_look
    from fission180.ai import headless

    doc = App.newDocument("copied")
    host = headless.HeadlessHost()
    for tool, args in (
        ("create_sketch", {"plane": "XY", "name": "Base", "geometry": [{"rect": [0, 0, 40, 30]}]}),
        ("extrude", {"sketch": "Base", "distance": 20}),
    ):
        got = headless.call(tool, args, host)
        _print(not got["is_error"], "%s: %s" % (tool, got["text"][:200]))
    look = lambda: [(o.Name, o.Visibility) for o in doc.Objects if hasattr(o, "Visibility")]  # noqa: E731
    sketch = doc.findObjects("Sketcher::SketchObject")[0]
    with tempfile.TemporaryDirectory(prefix="fission180-looks-") as folder:
        path, copy = os.path.join(folder, "copied.FCStd"), os.path.join(folder, "a copy.FCStd")
        before = look()
        _print(sketch.Visibility, "the used sketch is shown before anything is saved")
        for when in ("before the design has a file", "again"):
            doc.saveCopy(copy)
            _print(look() == before, "a copy, %s: the design is as it was: %s" % (when, look()))
            _print(sketch.Name in opened_look.hidden_in(copy), "a copy, %s: the used sketch is hidden in it" % when)
        try:
            doc.saveCopy(os.path.join(folder, "no such folder", "x.FCStd"))
        except Exception:
            pass
        _print(look() == before, "a copy that could not be written: the design is as it was: %s" % look())
        doc.saveAs(path)
        _print(not sketch.Visibility, "the design itself saved: the used sketch is hidden")
        _print(sketch.Name in opened_look.hidden_in(path), "and in its file")
        sketch.Visibility = True
        doc.saveCopy(copy)
        _print(sketch.Visibility, "shown again by a person: a copy leaves it")
        _print(sketch.Name not in opened_look.hidden_in(copy), "and shows it too")


def material_made_again():
    """A design opened on another computer: a material of one's own is made again there from what the body keeps.
    Its steps are not computed again for it (each step of such a body was, at every opening)."""
    from fission180 import bodies, material

    doc = _opened(1)
    body = doc.getObject("Block1")
    base = next(row["key"] for row in material.entries() if row.get("freecad"))
    key = material.create_user_material("Own test stock", base, 3.21)
    material.assign(body, key)
    doc.recompute()
    material.delete_user_material(key)
    other = material.material_of(material.entry(base))
    for obj in [body] + body.Group:
        obj.ShapeMaterial = other
        obj.purgeTouched()
    fixed = material.restore_user_materials(doc)
    touched = [o.Name for o in doc.Objects if "Touched" in o.State]
    _print(fixed == [body] and bodies.material_name(body) == "Own test stock", "its material is there again")
    _print(not touched, "nothing is to be computed for it: %s" % touched)
    for row in material.user_entries():
        if row["label"] == "Own test stock":
            material.delete_user_material(row["key"])


CASES = (one_part, two_parts, no_part, failing_steps, used_sketches_hidden, copies_leave_it_alone, material_made_again)


def main():
    for case in CASES:
        try:
            case()
        except Exception:
            _print(False, "%s: %s" % (case.__name__, traceback.format_exc()[-600:]))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("ai reopened done %d" % _state["n"], flush=True)


if __name__ == "__main__":
    main()
