# SPDX-License-Identifier: LGPL-2.1-or-later
"""The tooltip pictures of the GENERATIVE DESIGN workspace (track next-generative):
tools/fission180/make_tip_pictures.sh generative [picture ...].

A lever's holder: two bosses bolted down and one up in the air for a pin that is pulled, with a tool's room between them. The space as
Preview Space shows it, and three outcomes really worked out (some minutes): any shape, for a 3D print and for milling."""

import os

import tip_pictures as tp

os.environ["FISSION180_GENERATIVE"] = "1"


def holder():
    import FreeCAD as App

    from fission180 import generative as gen
    from fission180 import simulation as sim

    tp.new_design("Holder")
    doc = tp.doc()

    def ring(name, at, along):
        shape = None
        import Part

        way = App.Vector(*along)
        foot = App.Vector(*at) - way * 6
        shape = Part.makeCylinder(9, 12, foot, way).cut(Part.makeCylinder(4.5, 12, foot, way))
        return named(name, shape)

    def named(name, shape):
        body = doc.addObject("PartDesign::Body", "Body")
        body.Label = name
        step = body.newObject("PartDesign::Feature", "Step")
        step.Shape = shape
        body.Tip = step
        tp.recompute()
        return body

    import Part

    low = [ring("Bolt 1", (0, 0, 6), (0, 0, 1)), ring("Bolt 2", (60, 0, 6), (0, 0, 1))]
    high = ring("Pin", (30, 34, 34), (0, 0, 1))
    tool = named("Room", Part.makeBox(20, 20, 26, App.Vector(20, 2, 0)))
    study = gen.create_study(doc, keep=low + [high], avoid=[tool])

    def hole(body):
        faces = body.Shape.Faces
        best = min((f.Surface.Radius, i) for i, f in enumerate(faces) if hasattr(f.Surface, "Radius"))
        return body, "Face%d" % (best[1] + 1)

    sim.add_item(study, "constraint", "fixed", [hole(b) for b in low])
    sim.add_item(study, "load", "force", [hole(high)], {"magnitude": 700.0, "direction": "vector", "vector": [0, 0.6, -0.8]})
    gen.change_settings(study, {
        "materials": ["aluminium_6061"], "margin": 6.0, "detail": "draft",
        "light": {"on": False}, "stiff": {"on": True, "mass": 0.075},
        "ways": {"free": {"on": True}, "print": {"on": True, "up": ["+z"]}, "mill": {"on": True, "ways": ["+z", "-z"], "tool": 6}},
    })  # fmt: skip
    return doc, study


@tp.picture("gen_space.png")
def gen_space():
    from fission180 import generative_view as view

    doc, study = holder()
    tp.camera()
    view.show_space(True)
    view.refresh(doc, study, force=True)
    for obj in doc.Objects:
        if obj.isDerivedFrom("PartDesign::Body"):
            tp.hide(obj)
    tp._zoom(tp.view(), 0.7)  # (the space is bigger than the bodies the camera fitted)
    tp.view().redraw()  # (an image is cut off at the depths of the last drawing, and that knew only the bodies)
    shot = tp.render()
    view.show_space(False)
    view.clear()
    return tp.finish(shot)


@tp.picture("gen_outcomes.png")
def gen_outcomes():
    from fission180 import generative as gen
    from fission180 import generative_view as view

    doc, study = holder()
    made, gen.ENGINE["form"] = gen.ENGINE["form"], lambda *_a, **_k: (_ for _ in ()).throw(ValueError("no form for a picture"))
    run = gen.generate(study)
    run.wait(2400, lambda: tp.wait(50))
    gen.ENGINE["form"] = made
    rows = sorted(gen.rows(study), key=lambda r: r["number"])
    if len(rows) != 3 or not all(r["state"] == "meets" for r in rows):  # (one alone made a picture too, 2026-12-24)
        raise RuntimeError("three outcomes that hold are wanted: %s, %s" % ([(r["title"], r["state"]) for r in rows], [t.words for t in run.tasks]))
    for row in rows:
        tp.log("%s: %.0f g, safety factor %s" % (row["title"], 1000 * row["mass"], row["safety"]))
    tp.camera()
    shots = []
    for row in rows:
        view.show_outcomes(doc, [row["name"]], say=lambda _row: "")
        shots.append(tp.render())
    view.show_outcomes(doc, [])
    view.clear()
    old = [r["title"] for r in gen.rows(study) if r["stale"]]
    if old:  # (an outcome out of date is drawn grey: two of the three were, for nothing but being looked at, 2026-12-24)
        raise RuntimeError("out of date: %s" % old)
    return tp.side_by_side(shots, ("Any shape", "3D print", "Milling"))
