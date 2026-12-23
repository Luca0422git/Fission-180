# SPDX-License-Identifier: LGPL-2.1-or-later
"""How long the steps after a finished form take, on five real parts: a knob, a mouse, a bottle, a grip and a mask, in real
FreeCAD without a window. On each: a hole through it, a boss, the boss' rim rounded, a flat cut across, a shell of the
bare form, and a size of the hole changed with the others after it. Each step as the connector makes it.

    freecadcmd -c "from Fission180Tests.headless import form_steps_speed as c; c.main(('knob',))"

Prints "form steps <part> <step>: <processor seconds>, kernel <s> ...; volume, area, faces" (the numbers to compare a
change of the code with) and "form steps done". PROFILE=<folder> in the environment writes a profile of each step."""

import cProfile
import json
import os
import re
import time

import FreeCAD as App

from Fission180Tests.headless import form_after_check as after

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def recipe(page, name):
    """The edits of a form in the recipes."""
    with open(os.path.join(HERE, "docs", "ai", "recipes", page), encoding="utf-8") as handle:
        for block in re.findall(r"```json fission180-calls\n(.*?)```", handle.read(), re.S):
            for one in json.loads(block):
                if one["tool"] == "create_form" and one["args"]["name"] == name:
                    return one["args"]["edits"]
    raise KeyError(name)


def mask():
    from Fission180Tests import form_things

    return list(form_things.mask())[-1][1]


PARTS = {
    "knob": lambda: after.FORMS["knob"],
    "mouse": lambda: after.FORMS["mouse"],
    "bottle": lambda: recipe("form-shapes.md", "Bottle"),
    "grip": lambda: recipe("form-objects.md", "Knife handle"),
    "mask": mask,
}
LARGE = {"bottle", "mask"}  # (hollow already: no shell)


def made(name):
    """(document, the form's step)."""
    from fission180 import form

    after.call("new_design", name=name)
    edits = PARTS[name]()
    if isinstance(edits, list):
        text, bad = after.call("create_form", name="Form", edits=edits)
        if bad:
            raise RuntimeError(text)
        return App.ActiveDocument, next(o for o in App.ActiveDocument.Objects if form.is_form(o))
    doc = App.ActiveDocument
    step = form.make(doc, [("Form", None, edits)])[0]
    doc.recompute()
    return doc, step


def steps(step):
    """[(name, tool, arguments)]. The hole and the boss go where the form has most of itself."""
    import Part

    shape = step.Shape
    box, solid = shape.BoundBox, shape.Solids[0]
    size = max(box.XLength, box.YLength, box.ZLength)
    best = None
    for a in range(1, 10):  # the thickest place, looked at from above
        for b in range(1, 10):
            x, y = box.XMin + box.XLength * a / 10, box.YMin + box.YLength * b / 10
            line = Part.makeLine((x, y, box.ZMin - 1), (x, y, box.ZMax + 1)).common(solid)
            if line.Edges and (best is None or line.Length > best[0]):
                best = line.Length, x, y, max(v.Z for v in line.Vertexes)
    _long, x, y, top = best
    r = round(0.03 * size, 2)
    x, y, top = round(x, 2), round(y, 2), round(top, 2)
    other = round(x - 0.16 * size, 2)
    return [
        ("hole", "primitive", dict(kind="cylinder", plane="XY", x=other, y=y, offset=round(box.ZMin - 2, 2), diameter=2 * r,
                                   height=round(box.ZLength + 4, 2), operation="cut")),
        ("boss", "primitive", dict(kind="cylinder", plane="XY", x=x, y=y, offset=round(top - 0.04 * size, 2), diameter=4 * r,
                                   height=round(0.12 * size, 2), operation="join")),
        ("fillet", "fillet", dict(edges={"type": "circle", "at": [x, y, round(top + 0.08 * size, 2)], "count": 1},
                                  radius=round(0.4 * r, 2))),
        ("flat cut", "primitive", dict(kind="box", plane="XY", x=round(box.XMin - 1, 2), y=round(box.YMin - 1, 2),
                                       offset=round(box.ZMin - 1, 2), length=round(0.12 * box.XLength, 2),
                                       width=round(box.YLength + 2, 2), height=round(box.ZLength + 2, 2),
                                       operation="cut")),
    ]  # fmt: skip


def timed(name, what, work):
    folder, profile = os.environ.get("PROFILE"), cProfile.Profile()
    begin, wall = time.process_time(), time.perf_counter()
    if folder:
        profile.enable()
    text, bad = work()
    profile.disable()
    took, wall = time.process_time() - begin, time.perf_counter() - wall
    if folder:
        profile.dump_stats(os.path.join(folder, "%s-%s.prof" % (name, what.replace(" ", "_"))))
    return took, wall, text, bad


def told(name, what, took, wall, body, note=""):
    from fission180 import mass_exact

    shape = body.Shape
    print("form steps %s %s: %.2f s (clock %.2f); volume %.6f area %.5f faces %d valid %s%s" % (
        name, what, took, wall, sum(mass_exact.volume(s) for s in shape.Solids), mass_exact.area(shape), len(shape.Faces),
        shape.isValid(), note), flush=True)  # fmt: skip


def one(name):
    begin = time.process_time()
    doc, step = made(name)
    body = step.getParentGeoFeatureGroup()
    told(name, "the form", time.process_time() - begin, 0.0, body)
    first = None
    if name not in LARGE:
        took, wall, text, bad = timed(name, "shell", lambda: after.call("shell", thickness=1.5, body=True))
        told(name, "shell", took, wall, body, " REFUSED " + text[:160] if bad else "")
        if not bad:
            after.call("undo")
    for what, tool, args in steps(step):
        took, wall, text, bad = timed(name, what, lambda: after.call(tool, **args))
        if first is None and not bad:
            first = body.Tip
        told(name, what, took, wall, body, " REFUSED " + text[:160].replace("\n", " ") if bad else "")
    if first is not None:
        size = round(1.2 * float(first.Diameter.Value if hasattr(first, "Diameter") else first.Radius.Value * 2), 2)
        took, wall, text, bad = timed(name, "hole changed", lambda: after.call("edit_step", step=first.Name, set={"diameter": size}))
        told(name, "hole changed", took, wall, body, " REFUSED " + text[:300].replace("\n", " ") if bad else "")
    App.closeDocument(doc.Name)


def main(names=None):
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    for name in names or PARTS:
        one(name)
    print("form steps done", flush=True)
