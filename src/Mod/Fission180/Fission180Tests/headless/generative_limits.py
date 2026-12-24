# SPDX-License-Identifier: LGPL-2.1-or-later
"""What an independent review of Generative Design found (24 December 2026), a check for each, on generative_check.py's
stand-ins; run by Fission180Tests/unit/test_generative_limits_freecad.py."""

import glob
import math
import os
import tempfile
import time

import FreeCAD as App
import Part

from fission180 import bodies, generative as gen, generative_core as core, material
from fission180 import simulation as sim
from Fission180Tests.headless import generative_check as base
from Fission180Tests.headless.generative_check import V, check, hole, near

STATE, Check = base.STATE, base.Check


def ready(name, tool=None, **changes):
    """(design, Left, Right, Tool, study) with its constraint, its load and Draft."""
    doc, left, right, away = base.design(name)
    if tool is not None:
        away.Tip.Shape = tool
        doc.recompute()
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    base.loaded(study, left, right)
    gen.change_settings(study, dict({"detail": "draft"}, **changes))
    Check.ratio = 1.5
    STATE.update(asked=[], follow=False, first=None, safety=2.0, high=None, finer=1.0, met=True, slow=0.0)
    return doc, left, right, away, study


def made(study):
    gen.generate(study).wait(60)
    return gen.rows(study)[0]


def advised(study):
    return core.reasons(gen.rows(study))


def todays_limits():
    """1: an outcome made for a safety factor of 2 stayed recommended when 4 was asked."""
    doc, left, right, away, study = ready("Limits", materials=["aluminium"])
    row = made(study)
    best = row["safety"]  # (all shapes of this stand-in hold the same)
    check(row["state"] == core.MEETS and advised(study)[0] is not None, "it holds what was asked", (row["state"], best))
    gen.change_settings(study, {"light": {"safety": 4.0}})
    row = gen.rows(study)[0]
    check(row["state"] == core.BELOW and not row["stale"] and "where 4 was asked" in row["why"], "twice the safety factor: below the limits", (row["state"], row["why"]))
    check(advised(study)[0] is None, "and not recommended", advised(study)[1])
    check(any("made for other limits: a safety factor of 2. Today's are a safety factor of 4" in n for n in row["notes"]), "what it was made for is said", row["notes"][:1])
    gen.change_settings(study, {"light": {"safety": 2.0, "movement": 0.01}})
    row = gen.rows(study)[0]
    check(row["state"] == core.BELOW and "it moves 0.2 mm where 0.01 mm" in row["why"], "a limit on the movement", row["why"])
    gen.change_settings(study, {"light": {"safety": 2.1, "movement": None}})  # (the check looked closer only at what could come under 3)
    row = gen.rows(study)[0]
    check(row["state"] == core.UNCHECKED and "Generate again" in row["why"] and advised(study)[0] is None, "a raised limit, and less than 1.5 times that: not checked for it", (row["state"], row["why"]))
    obj, saved = gen.outcomes(study)[0], bodies.load_meta(gen.outcomes(study)[0], gen.OUT_PROP)
    bodies.save_meta(obj, gen.OUT_PROP, dict(saved, safety=4.3, answers=[{"safety": 4.3, "movement": 0.2}]))
    check(gen.rows(study)[0]["state"] == core.MEETS, "twice another limit: it holds on one mesh", gen.rows(study)[0]["why"])
    bodies.save_meta(obj, gen.OUT_PROP, saved)
    gen.change_settings(study, {"light": {"safety": 2.0}})
    row = gen.rows(study)[0]
    check(row["state"] == core.MEETS and not any("other limits" in n for n in row["notes"]), "changed back: as it was", row["notes"])
    obj = gen.outcomes(study)[0]
    saved = bodies.load_meta(obj, gen.OUT_PROP)
    bodies.save_meta(obj, gen.OUT_PROP, dict(saved, safety=4.2, answers=[{"safety": 4.2, "movement": 0.2}]))
    gen.change_settings(study, {"light": {"safety": 4.0}})
    row = gen.rows(study)[0]
    check(row["state"] == core.UNCHECKED and "not checked on a finer mesh" in row["why"] and advised(study)[0] is None,
          "close to a limit it was not made for: no pass on one mesh", (row["state"], row["why"]))  # fmt: skip
    bodies.save_meta(obj, gen.OUT_PROP, dict(saved, make={"level": 1}, goal=None))
    check(gen.rows(study) == [], "one that cannot be read is left out, and nothing breaks")
    App.closeDocument(doc.Name)

    # the stiffest part and its target mass
    doc, left, right, away, study = ready("Target", materials=["aluminium"], light={"on": False}, stiff={"on": True})
    row = made(study)
    kg = row["mass"]
    gen.change_settings(study, {"stiff": {"mass": 0.8 * kg}})
    row = gen.rows(study)[0]
    check(row["state"] == core.BELOW and "It weighs" in row["why"], "heavier than today's target mass", (row["state"], row["why"]))
    gen.change_settings(study, {"stiff": {"mass": 1.3 * kg}})
    row = gen.rows(study)[0]
    check(row["stale"] and "target mass" in row["stale_why"], "much lighter than it: another part would come", row["stale_why"])
    App.closeDocument(doc.Name)


def other_settings():
    """1: another angle, direction or cutter makes another part."""
    doc, left, right, away, study = ready("Ways", materials=["aluminium"], ways={"free": {"on": False}, "print": {"on": True, "up": ["+z"]}, "mill": {"on": True, "ways": ["+z", "-z"]}})
    made(study)

    def stale(way):
        return next(r["stale"] and r["stale_why"] for r in gen.rows(study) if r["making"]["way"] == way)

    check(not stale("print") and not stale("mill"), "in date")
    gen.change_settings(study, {"ways": {"mill": {"ways": ["-z", "+z"]}}})
    check(not stale("mill"), "the same directions in another order change nothing")
    for way, change, back in (("print", {"angle": 60.0}, {"angle": 45.0}), ("print", {"up": ["+x"]}, {"up": ["+z"]}), ("mill", {"tool": 3.0}, {"tool": 10.0}), ("mill", {"ways": ["+z"]}, {"ways": ["+z", "-z"]}), ("mill", {"depth": 5.0}, {"depth": None})):
        gen.change_settings(study, {"ways": {way: change}})
        check("were changed since" in (stale(way) or ""), "%s with another %s is out of date" % (way, list(change)[0]), stale(way))
        gen.change_settings(study, {"ways": {way: back}})
        check(not stale(way), "changed back: in date again")
    gen.change_settings(study, {"ways": {"mill": {"on": False}}})
    check("does not ask for this way" in (stale("mill") or "") and not stale("print"), "a way that is not asked for any more", stale("mill"))
    App.closeDocument(doc.Name)


def its_own_material():
    """2, 3: steel's safety factor on a body of ABS; and every body was made of the first kept one's material."""
    doc, left, right, away, study = ready("Steel")
    for one in (left, right):
        material.assign(one, "steel")
    row = made(study)
    check(row["material"] == "Steel" and not row["stale"], "of the kept bodies' steel", row["material"])
    for one in (left, right):
        material.assign(one, "abs")
    doc.recompute()
    row = gen.rows(study)[0]
    check(row["stale"] and "Steel is not a material of this study any more" in row["stale_why"] and advised(study)[0] is None, "they are of ABS now: out of date", row["stale_why"])
    body = gen.create(gen.outcomes(study)[0])
    check(material.key_of(body) == "steel" and "out of date" in body.Label, "a body of it is still of what was checked, and says what is wrong", (material.key_of(body), body.Label))
    App.closeDocument(doc.Name)

    doc, left, right, away, study = ready("Two")
    material.assign(left, "aluminium")
    material.assign(right, "steel")
    doc.recompute()
    made(study)
    for obj in gen.outcomes(study):
        row, body = gen.row_of(obj), gen.create(obj)
        check(gen._material(material.key_of(body))["name"] == row["material"], "two materials: the body is of the outcome's own", (row["material"], material.key_of(body)))
    App.closeDocument(doc.Name)


def one_sheet():
    """5, 12: a kept boss of 40 mm in "one sheet 10 mm thick", recommended."""
    import numpy as np

    doc, left, right, away, study = ready("Sheet", materials=["aluminium"], ways={"free": {"on": False}, "cut": {"on": True, "along": ["z"]}})
    gen.set_space(study, avoid=[])
    check(not any("out of the sheet" in t for _l, t in gen.precheck(study)), "equally high: nothing to say", gen.precheck(study))
    left.Tip.Shape = Part.makeBox(20, 20, 40, V(-10, -10, 0)).cut(Part.makeCylinder(4, 40))
    doc.recompute()
    said = [t for _l, t in gen.precheck(study)]
    check(any("Left stands out of the sheet" in t and "10 mm thick" in t for t in said), "pre-check says which body is too high", said)
    real = gen.ENGINE["solid"]

    def plate(*args):
        space = gen.Space(study, {"way": "cut", "along": "z"})
        return base.Made(Part.makeBox(60, 12, 10, V(0, -6, 0)).cut([Part.makeCylinder(4, 10), Part.makeCylinder(4, 10, V(60, 0, 0))]).fuse(space.keep).removeSplitter())

    gen.ENGINE["solid"] = plate
    try:
        run = gen.generate(study)
        run.wait(60)
    finally:
        gen.ENGINE["solid"] = real
    row = gen.rows(study)[0]
    check(row["state"] == core.UNMADE and "flat sides" in row["why"] and advised(study)[0] is None, "a step cannot be cut", (row["state"], row["why"]))
    check(not any("one sheet" in n for n in row["notes"]), "and nobody says that it comes from one sheet", row["notes"])
    grid, room, _keep = run.place["ground"]
    high = grid.centers()[room][:, 2]
    check(high.min() > 0 and high.max() < 10, "no cube of the space lies above the sheet or under it", (high.min(), high.max()))

    def mesh(shape):
        points, triangles = shape.tessellate(0.2)
        return np.array([tuple(p) for p in points]), np.array(triangles)

    cut = {"way": "cut", "along": "z"}
    step = Part.makeBox(40, 40, 10).fuse(Part.makeBox(20, 40, 30))
    pocket = Part.makeBox(60, 60, 30).cut(Part.makeBox(40, 40, 20, V(10, 10, 5)))
    for shape, what in ((step, "a step"), (pocket, "a pocket")):
        check(core.makeability(*mesh(shape), cut)["level"] == 2, "%s is not one outline" % what, core.makeability(*mesh(shape), cut))
    ring = Part.makeBox(60, 60, 30).cut(Part.makeBox(40, 40, 30, V(10, 10, 0)))
    check(core.makeability(*mesh(ring), cut)["level"] == 0, "a ring is", core.makeability(*mesh(ring), cut))
    # 7: the kept bodies' own overhang
    table = Part.makeBox(5, 40, 30).fuse(Part.makeBox(40, 40, 5, V(0, 0, 30)))
    words = core.makeability(*mesh(table), {"way": "print", "up": "+z", "angle": 45.0}, [mesh(Part.makeBox(40, 40, 5, V(0, 0, 30)))])["words"]
    check("It prints without supports" not in words and "The bodies you keep need supports" in words, "a kept body that needs supports is said", words)
    App.closeDocument(doc.Name)


def clearance_kept():
    """6: 3 mm asked round a tube, a loft or two solids in one body: 0 mm kept."""
    circle, square = Part.Wire(Part.makeCircle(5, V(30, 0, -5))), Part.makePolygon([V(26, -4, 15), V(34, -4, 15), V(34, 4, 15), V(26, 4, 15), V(26, -4, 15)])
    shapes = {
        "two solids": Part.makeCompound([Part.makeBox(6, 6, 20, V(20, -3, -5)), Part.makeBox(6, 6, 20, V(36, -3, -5))]),
        "a tube": Part.makeCylinder(6, 20, V(30, 0, -5)).cut(Part.makeCylinder(1, 20, V(30, 0, -5))),
        "a wide tube": Part.makeCylinder(6, 20, V(30, 0, -5)).cut(Part.makeCylinder(4, 20, V(30, 0, -5))),
        "a cone": Part.makeCone(5, 0, 20, V(30, 0, -5)),
    }
    doc, left, right, away, study = ready("Clear", materials=["aluminium"], margin=20.0, clearance=3.0)
    for name, shape in shapes.items():
        away.Tip.Shape = shape
        doc.recompute()
        space = gen.Space(study)
        free = min(f.distToShape(shape)[0] for f in space.shape.cut(space.keep).Faces)
        near(free, 3.0, "%s: 3 mm stay free" % name, 1e-3)
        check(not space.wide and not any("no exact offset" in n for n in space.notes), "and exactly", space.notes)
    loft = Part.makeLoft([circle, square], True)
    away.Tip.Shape = loft
    doc.recompute()
    check(any("measured on the finished part" in t and "Tool" in t for _l, t in gen.precheck(study)), "no offset of a loft: said before", gen.precheck(study))
    run = gen.generate(study)
    run.wait(60)
    grid, room, _keep = run.place["ground"]
    centers = grid.centers()[room]
    close = centers[abs(centers[:, 0] - 30) < 12]
    far = min(Part.Vertex(*p).distToShape(loft)[0] for p in close[:: max(len(close) // 400, 1)])
    check(far > 3.0 + 0.5 * grid.step, "the cubes stay away from it", (far, grid.step))
    row = gen.rows(study)[0]  # (the stand-in's body goes right up to the loft)
    check(row["state"] == core.UNMADE and "3 mm were to stay free" in row["why"] and advised(study)[0] is None, "a part that comes nearer is no pass", (row["state"], row["why"]))
    App.closeDocument(doc.Name)


def no_strength():
    """4: concrete "Meets the limits" without a safety factor."""
    doc, left, right, away, study = ready("Concrete", materials=["concrete"], light={"on": False}, stiff={"on": True})
    said = [t for level, t in gen.precheck(study) if level == "warning"]
    check(any("no strength is known" in t for t in said), "pre-check says it", said)
    poll = Check.poll

    def without(self):
        state = poll(self)
        if state == "done":
            self.result["safety"] = None
        return state

    Check.poll = without
    try:
        row = made(study)
    finally:
        Check.poll = poll
    check(row["state"] == core.UNCHECKED and "no strength" in row["why"] and row["tries"] == 1, "no safety factor, no pass", (row["state"], row["why"], row["tries"]))
    check(advised(study)[0] is None, "not recommended", advised(study)[1])
    App.closeDocument(doc.Name)


def weak_ones_say_so():
    """8, 13: a body of a part that breaks came without a word; and the words themselves."""
    doc, left, right, away, study = ready("Weak")
    Check.ratio = 0.3
    gen.generate(study).wait(60)
    row, obj = gen.rows(study)[0], gen.outcomes(study)[0]
    check(row["state"] == core.BELOW and "breaks" in gen.warning(row), "the warning says that it breaks", gen.warning(row))
    body = gen.create(obj)
    check(body.Label == "Design from Outcome 1 (below its limits)", "and so does the body's name", body.Label)
    enough = gen.Run._enough
    for name, value in (("once", "no finer mesh"), ("rising", 14)):  # (1.73 of 2 stood there as "Not checked", with "Weaker than you asked for" as the reason, 2026-12-24)

        def ended_so(self, *args, **kinds):
            again, found, broke = enough(self, *args, **kinds)
            return again, dict(found, **{name: value}) if found else found, broke

        gen.Run._enough = ended_so
        try:
            gen.generate(study).wait(60)
        finally:
            gen.Run._enough = enough
        saved = bodies.load_meta(gen.outcomes(study)[-1], gen.OUT_PROP)
        check(saved["state"] == core.BELOW and "was found where 2 was asked" in saved["why"], "too weak is too weak, however its check ended (%s)" % name, (saved["state"], saved["why"]))
    gen.change_settings(study, {"margin": 21.0})
    row = gen.rows(study)[0]
    check(core.status(row) == "Below the limits, out of date" and "out of date" in gen.warning(row), "too weak and out of date: both are said", core.status(row))
    App.closeDocument(doc.Name)
    check("1.99 was found where 2 was" in core.below({"safety": 2.0}, {"safety": 1.996}), "cut down, never rounded up to what was asked", core.below({"safety": 2.0}, {"safety": 1.996}))
    doc, left, right, away, study = ready("Both", stiff={"on": True, "mass": 0.12})
    made(study)
    check("the only one that keeps the limits" not in advised(study)[1], "a stiffest part holds too: not the only one", advised(study)[1])
    App.closeDocument(doc.Name)


def its_form():
    """A form of 1.94 where 2 was asked, checked on one mesh, was offered beside its solid as if nothing were wrong."""
    from fission180.ai.actions import generative_actions as ai

    doc, left, right, away, study = ready("Form", materials=["aluminium"])
    Check.ratio, STATE["finer"] = 1.12, [0.97, 0.965]
    row = made(study)
    check(row["state"] == core.MEETS and len(row["form"]["answers"]) > 1, "a form near the limit is checked on finer meshes too", row["form"])
    near(row["form"]["safety"], min(a["safety"] for a in row["form"]["answers"]), "and the lowest number counts")
    check(core.form_state(row) == (core.MEETS, ""), "it holds", core.form_state(row))
    STATE["finer"] = 1.0
    obj = gen.outcomes(study)[0]
    saved = bodies.load_meta(obj, gen.OUT_PROP)

    def form(*numbers):
        bodies.save_meta(obj, gen.OUT_PROP, dict(saved, form=dict(saved["form"], safety=min(numbers), answers=[{"safety": n, "movement": 0.2} for n in numbers])))
        return gen.row_of(obj)

    for numbers, state, mark, words in (((1.94,), core.BELOW, "(below its limits)", "1.94 was found where 2 was asked"), ((1.996,), core.BELOW, "(below its limits)", "1.99 was found where 2 was asked"),
                                        ((2.1,), core.UNCHECKED, "(close to the limit)", "not checked on a finer mesh")):  # fmt: skip
        row = form(*numbers)
        check(row["state"] == core.MEETS and core.form_state(row)[0] == state, "a form of %s: no pass, its solid holds" % numbers, core.form_state(row))
        check(gen._body_name(obj, "form").endswith(mark) and gen._body_name(obj) == "Design from Outcome 1", "its body's name says so, the solid's does not", gen._body_name(obj, "form"))
        check("The form does not meet what was asked" in gen.warning(row, kind="form") and words in gen.warning(row, kind="form") and gen.warning(row) == "", "so does the message", gen.warning(row, kind="form"))
        check(core.heading(row) == "Outcome 1: Meets the limits. Its editable form: %s" % ("below the limits" if state == core.BELOW else "close to the limit"), "and the first line about it", core.heading(row))
        said = ai._form(row)
        check(said["result"] == ("Below the limits" if state == core.BELOW else "Close to the limit") and said["safety_factor"] == int(100 * numbers[0] + 1e-6) / 100, "and the answer to the AI", said)
    check("Take the solid body" in core.form_text(form(1.94)) or "take the solid body" in core.form_text(form(1.94)), "and the outcome's text", core.form_text(form(1.94)))
    check(core.form_state(form(2.5))[0] == core.UNCHECKED, "well above it on one mesh: not known", core.form_state(form(2.5)))
    row = form(2.5, 2.5)
    check(core.form_state(row)[0] == core.MEETS and core.heading(row) == "Outcome 1: Meets the limits", "well above it: it holds", core.heading(row))
    gen.change_settings(study, {"light": {"safety": 4.0}})
    row = gen.row_of(obj)
    check(core.form_state(row)[0] == core.BELOW and gen._body_name(obj, "form").endswith("(below its limits)"), "today's limits judge it too", core.form_state(row))
    gen.change_settings(study, {"light": {"safety": 2.0}})
    # the solid misses something of its own already: both are said
    saved.update(state=core.UNMADE, why="It cannot be milled like this.")
    row = form(0.9)
    said = gen.warning(row, kind="form")
    check("The form does not meet what was asked" in said and "0.9 was found where 2 was asked" in said and "cannot be milled" in said, "the solid cannot be milled and the form breaks: both", said)
    check(gen._body_name(obj, "form").endswith("(below its limits, not as asked)") and gen._body_name(obj).endswith("(not as asked)"), "in the body's name too", gen._body_name(obj, "form"))
    check("cannot be milled" in gen.warning(row) and "form" not in gen.warning(row), "of the solid only its own", gen.warning(row))
    App.closeDocument(doc.Name)


def form_too_near():
    """A form 0.3 mm from a tool, where 2 mm were to stay free, met the limits: only the solid was measured."""
    doc, left, right, away, study = ready("FormNear", materials=["aluminium"], margin=20.0, clearance=2.0)
    away.Tip.Shape = Part.makeLoft([Part.Wire(Part.makeCircle(3, V(30, 14, -5))), Part.makePolygon([V(27, 11, 15), V(33, 11, 15), V(33, 17, 15), V(27, 17, 15), V(27, 11, 15)])], True)
    doc.recompute()
    real = gen.ENGINE["form"]

    def lay(made_, *rest):
        out = real(made_, *rest)
        out["shape"] = made_.shape.fuse(Part.makeBox(6, 4.2, 6, V(27, 6.5, 2))).removeSplitter().exportBrepToString()
        return out

    gen.ENGINE["form"] = lay
    try:
        row = made(study)
    finally:
        gen.ENGINE["form"] = real
    check(row["state"] == core.MEETS, "the solid stays away", (row["state"], row["why"]))
    state, why = core.form_state(row)
    check(state == core.UNMADE and "Tool" in why and "2 mm were to stay free" in why, "its form does not, and says so", (state, why))
    name, said = gen._body_name(gen.outcomes(study)[0], "form"), gen.warning(row, kind="form")
    check(name.endswith("(not as asked)") and "The form does not meet" in said and gen.warning(row) == "", "so do its body's name and the message", (name, said))
    App.closeDocument(doc.Name)


def bare_material():
    """A material without a stiffness: Pre-check warned, and the run ended in a TypeError."""
    doc, left, right, away, study = ready("Bare", light={"on": False}, stiff={"on": True})
    whole = gen.materials
    for key, words in (("youngs_mpa", "no Young's modulus"), ("poisson", "no Poisson's ratio"), ("density", "no density")):
        gen.materials = lambda s: [dict(m, **{key: None}) for m in whole(s)]
        try:
            said = [t for level, t in gen.precheck(study) if level == "error"]
            check(any(words in t for t in said), "refused: %s" % words, said)
            try:
                gen.generate(study)
                check(False, "Generate does not start")
            except gen.GenerativeError as exc:
                check(words in str(exc), "Generate does not start, and says why", exc)
        finally:
            gen.materials = whole
    check(not any(level == "error" for level, _t in gen.precheck(study)), "with all of them known it may", gen.precheck(study))
    App.closeDocument(doc.Name)


def no_target():
    """The stiffest part made for a target mass stayed in date when the target was taken away."""
    doc, left, right, away, study = ready("Target", materials=["aluminium"], light={"on": False}, stiff={"on": True, "mass": 0.03})
    Check.ratio = 2.0
    row = made(study)
    check(not row["stale"], "in date", row["stale_why"])
    gen.change_settings(study, {"stiff": {"mass": None}})
    row = gen.rows(study)[0]
    check(row["stale"] and "target mass of 30 g, and none is asked now" in row["stale_why"] and advised(study)[0] is None, "no target any more: out of date", row["stale_why"])
    check("no target mass" in row["notes"][0], "and both limits are said", row["notes"][0])
    gen.change_settings(study, {"stiff": {"mass": 0.03}})
    check(not gen.rows(study)[0]["stale"], "put back: in date again")
    App.closeDocument(doc.Name)


def a_floor():
    """One of any shape (2026-12-24): 40.08, 43.47, 45.28 and 46.21 g were asked for and 47.15 g came out each time, 15 minutes; then it
    ended at 2.34 of 2, with a try left and no other shape searched with less."""
    doc, left, right, away, study = ready("Floor", materials=["aluminium"])
    real, most, tried, seen = core.next_try, core.SEARCHES, core.TRIES, []

    def next_try(goal, tries, *rest, **more):
        out = real(goal, tries, *rest, **more)
        seen.append((tries, out))
        return out

    def go(shapes, thin=0.98, **more):
        """The strength does not answer to the weight; the first `shapes` shapes get no lighter than `thin` of the first body."""
        seen.clear()
        STATE.update(dict(dict(follow=True, flat=True, thin=thin, thin_shapes=shapes, bodies=[], asked=[], first=None), **more))
        Check.ratio, core.SEARCHES, core.next_try = 1.17, 1, next_try
        try:
            return made(study), seen[-1][0]
        finally:
            core.SEARCHES, core.next_try = most, real
            STATE.update(flat=False, thin=None, thin_shapes=99, follow=False, more=1.0, over=1.0, shut=None)

    # a body is judged by what came out, not by what was asked for: 45.39 g for 44.89 g was thrown away, and it ended at 46.2 g
    row, tries = go(99, 1e-6, over=1.011)
    check(len(tries) == len(STATE["bodies"]) == core.TRIES, "each body 1.1 % heavier than asked is checked, and is one of the six", (len(tries), STATE["bodies"]))
    check(row["mass"] == min(t["mass"] for t in tries) and "nothing new" not in str(row["notes"]) and "gets no lighter" not in str(row["notes"]), "the lightest of them is the outcome", (row["mass"], [t["mass"] for t in tries]))
    # no sound body at all
    row, tries = go(99, 1e-6, shut=lambda volume: len(STATE["bodies"]) > 1)
    said = " ".join(n for n in row["notes"] if n.startswith("It is stronger"))
    check(len(tries) == 1 and len(STATE["bodies"]) <= core.TRIES + core.UNSOUND and "lighter ones did not come out sound" in said and "gets no lighter" not in said, "no other body came out sound: that is said, not that it gets no lighter", (len(STATE["bodies"]), said))
    row, tries = go(1)
    one = [t for t in tries if t["shape"] == 1]
    lightest = min(t["mass"] for t in one)
    asked = [out["mass"] for _tries, out in seen if out and out["shape"] == 1 and out["mass"] < 0.995 * lightest]
    check(len(asked) == 1, "one weight below that shape's lightest body gives that body again, and no other is asked for", (lightest, asked))
    check([bool(t.get("floor")) for t in one] == [t["mass"] == lightest for t in one], "that is remembered", [(t["mass"], t.get("floor")) for t in one])
    check(len(STATE["asked"]) > 1 and any(t["shape"] == 2 for t in tries), "then another shape is searched with less", STATE["asked"])
    check(row["state"] == core.MEETS and row["mass"] < 0.92 * lightest and len(tries) <= core.TRIES, "it is the lightest that holds, of six weights at most", (row["mass"], lightest, len(tries)))
    core.TRIES = 3  # (not enough for another shape)
    try:
        row, tries = go(99)
    finally:
        core.TRIES = tried
    said = " ".join(n for n in row["notes"] if n.startswith("It is stronger"))
    check("this shape gets no lighter at this Detail, another shape searched with less came out heavier and all 3 weights" in said, "no shape gets lighter: what was tried is said", said)
    App.closeDocument(doc.Name)


def thin_ribs():
    """45.95 g held with 2.54 of 2 on three meshes and was thrown away for 48.73 g, because its ribs were thinner than the search likes (2026-12-24)."""
    doc, left, right, away, study = ready("Thin ribs", materials=["aluminium"])
    tried, core.TRIES = core.TRIES, 1
    Check.ratio, first = 2.2, Check.ratio  # (over twice what is asked: from there on one mesh is enough, but for the ribs)

    def go(rib, met=True):
        STATE.update(rib=rib, met=met)
        Check.seen.clear()
        try:
            return made(study), [c.fine for c in Check.seen]
        finally:
            STATE.update(rib=None, met=True)

    try:
        row, sizes = go(8.0)
        check(row["state"] == core.MEETS and row["met"] and core.reasons([row])[0] is not None, "nobody typed a thickness: it is an outcome like the others", (row["state"], row["why"]))
        check(any(n.startswith("26 % of the shape is thinner") for n in row["notes"]), "and the note says it", row["notes"])
        check(sizes == [[], []], "two elements fit across its thinnest rib: one mesh for the solid, one for the form", sizes)
        row, sizes = go(3.0)
        check(row["state"] == core.MEETS and sizes == 2 * [[], [([30.0, 0.0, 5.0], 2.25)]] and not any(c.size for c in Check.seen if c.size != 3.0), "a rib of 3 mm on elements of 3 mm: a finer mesh at the rib, not everywhere", sizes)
        row, sizes = go(1.0)
        check(row["state"] == core.UNCHECKED and len(sizes) == 3 and "thinnest rib, 1 mm, has less than two elements" in row["why"] and core.reasons([row])[0] is None, "no mesh gets that fine: not checked", (row["state"], row["why"], sizes))
        check(not row.get("form") and row["no_form"] == gen.NO_RIBS, "and no form is made: it would have the same rib", row["no_form"])
        STATE["rib_holds"], Check.ratio, usual = 4.5, 2.4, Check.ratio
        row, sizes = go(1.0)
        Check.ratio = usual
        check(row["state"] == core.MEETS and sizes == [[], []], "a rib that holds more than twice what is asked: nobody needs a finer mesh for it", (row["state"], row["why"], sizes))
        gen.change_settings(study, {"light": {"safety": 2.3}})
        check("thinnest rib, 1 mm" in gen.rows(study)[0]["why"], "but one that was made for less is judged again", gen.rows(study)[0]["why"])
        gen.change_settings(study, {"light": {"safety": 2.0}})
        STATE["rib_holds"] = 2.5
        Check.ratio, was = 0.8, Check.ratio
        row, sizes = go(1.0)
        Check.ratio = was
        check(row["state"] == core.BELOW and len(sizes) == 1, "too weak is too weak, on any mesh", (row["state"], sizes))
        row, sizes = go(8.0, met=False)
        check(row["state"] == core.UNMADE and "12 cubes" in row["why"], "something else was missed: refused as ever", (row["state"], row["why"]))
        gen.change_settings(study, {"thinnest": 4.0})
        row, sizes = go(8.0)
        check(row["state"] == core.UNMADE and "thinner than the" in row["why"], "a thickness was typed: it is a limit", (row["state"], row["why"]))
        gen.change_settings(study, {"thinnest": None, "ways": {"free": {"on": False}, "cut": {"on": True, "along": "z"}}})
        row, sizes = go(8.0)
        check(row["state"] == core.UNMADE, "and so it is for a part that is cut", (row["state"], row["why"]))
    finally:
        core.TRIES, Check.ratio = tried, first
    App.closeDocument(doc.Name)


def a_thin_rib_for_real():
    """The real Static Stress check on two arms with a web of 1.5 mm between them: the usual elements are longer than the web is thick. It
    carries nothing, so nobody needs finer ones for it; asked for as much as a tenth of what it holds, they get smaller there and only
    there, and the part holds. (No mesh was ever fine enough, 2026-12-24.)"""
    doc, left, right, away = base.design("Web")
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    sim.add_item(study, "constraint", "fixed", [hole(left)])
    sim.add_item(study, "load", "force", [hole(right)], {"magnitude": 50.0, "direction": "vector", "vector": [0, 0, -1]})
    gen.change_settings(study, {"detail": "draft", "materials": ["aluminium_6061"]})
    was, spare, tried, seen, at = dict(gen.ENGINE), core.RIB_SPARE, core.TRIES, [], (40.75, 0.0, 5.0)

    class Body(base.Made):
        text = None

    def solid(*_args, **_more):
        arms = [Part.makeBox(42, 4, 10, V(9, y, 0)) for y in (6, -10)]
        out = Body(Part.makeBox(1.5, 13, 10, V(40, -6.5, 0)).fuse(arms + [bodies.global_shape(b) for b in (left, right)]).removeSplitter())
        out.facts = {"volume": out.shape.Volume, "asked": out.shape.Volume, "thinnest": 1.5, "thinnest_at": at}
        return out

    def real(*args, **more):
        seen.append(gen._check(*args, **more))
        return seen[-1]

    def laid(*_args):
        raise ValueError("no form in this test")

    def go():
        seen.clear()
        STATE.update(first=None, volume=1.0, follow=False)
        gen.generate(study).wait(300)
        row = gen.rows(study)[0]
        ribs = [c.result["rib"] for c in seen]
        print("the web, mesh by mesh:", ribs, "nodes", [len(c.result.sizes.points) for c in seen], "safety", row["safety"], flush=True)
        return row, ribs

    gen.ENGINE.update(solid=solid, setup=gen._setup, cases=gen._cases, check=real, form=laid)
    core.TRIES, STATE["rib"], STATE["met"] = 1, 1.5, True
    try:
        row, ribs = go()
        check(row["state"] == core.MEETS and len(ribs) == 1, "it holds many times what is asked: one mesh is enough", (row["state"], row["why"], ribs))
        check(ribs[0]["size"] > 0.75 and ribs[0]["safety"] > 4.0, "though the elements are longer than half the web", ribs)
        core.RIB_SPARE = 1e6
        row, ribs = go()
        far = [c.result.sizes.at([(60.0, 9.5, 5.0)])[0] for c in seen]
    finally:
        gen.ENGINE.update(was)
        core.TRIES, core.RIB_SPARE, STATE["rib"] = tried, spare, None
    check(row["state"] == core.MEETS and 1 < len(ribs) <= 3 and ribs[-1]["size"] <= 0.765, "one that needs it: the elements in the web got as small as half its thickness", (row["state"], row["why"], ribs))
    check(far[-1] > 0.6 * far[0], "and those far from it did not", far)
    App.closeDocument(doc.Name)


def _own_corners(space, more=20.0):
    """[(degrees, mm long, place)] of the edges where a face that only the rooms made meets another one, theirs or a kept body's, in a
    notch of the part."""
    drawn = [f for k in space.keep for f in k.Faces] + (space.drawn.Faces if space.drawn is not None else [])
    rows, faces = {}, space.shape.Faces

    def ours(face):
        u0, u1, v0, v1 = face.ParameterRange
        tries = ((0.5, 0.5), (0.31, 0.27), (0.73, 0.71), (0.03, 0.03), (0.97, 0.97), (0.03, 0.97), (0.97, 0.03), (0.12, 0.5), (0.5, 0.12))
        spots = [face.valueAt(u0 + a * (u1 - u0), v0 + b * (v1 - v0)) for a, b in tries]
        spot = next((p for p in spots if face.distToShape(Part.Vertex(p))[0] < 1e-7), face.Vertexes[0].Point)
        side = isinstance(face.Surface, Part.Plane) and any(all(abs(v.Point[i % 3] - space.box[i]) < 1e-6 for v in face.Vertexes) for i in range(6))
        return not side and not any(k.distToShape(Part.Vertex(spot))[0] < 1e-6 for k in drawn)

    own = [ours(f) for f in faces]
    for n, face in enumerate(faces):
        for edge in face.Edges:
            if not edge.Degenerated:
                rows.setdefault(edge.hashCode(), []).append((n, edge))
    out = []
    for pair in rows.values():
        if len(pair) != 2 or pair[0][0] == pair[1][0] or not (own[pair[0][0]] or own[pair[1][0]]):
            continue
        edge = pair[0][1]
        middle = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
        one, two = (faces[n].normalAt(*faces[n].Surface.parameter(middle)) for n, _e in pair)
        turn = math.degrees(one.getAngle(two))
        if turn > more and space.shape.isInside(middle + (one - two).normalize() * 0.02, 1e-7, False):
            out.append((round(turn, 1), round(edge.Length, 1), [round(c, 1) for c in middle]))
    return sorted(out, reverse=True)


def no_corner_in_a_room():
    """A corner of the rooms in front of holes and faces is a notch in every part: 60 degrees between two slopes under a boss, and the
    stress there climbed on every finer mesh (2.53, 1.73, 1.37, 1.14 of 2, 2026-12-24). So is one of 45 where a slope begins at a face's
    edge (44.1 g 1.87, 46.8 g 1.91): only a print's ceilings have it, where nothing level can be printed."""
    ways = ({"way": core.FREE}, {"way": core.PRINT, "up": "+z"}, {"way": core.PRINT, "up": "+x"}, {"way": core.MILL, "ways": ["+z", "-z"], "tool": 6})
    doc, left, right, away, study = ready("Rooms", materials=["aluminium"])
    plate = base.body(doc, "Plate", Part.makeBox(60, 60, 8, V(-30, 70, 0)).cut(Part.makeCylinder(3, 8, V(0, 100, 0))))
    post = base.body(doc, "Post", Part.makeBox(10, 30, 20, V(60, 85, 30)))
    wide = gen.create_study(doc, keep=[plate, post])
    sim.add_item(wide, "constraint", "fixed", [hole(plate)])
    sim.add_item(wide, "load", "force", [(post, base.face(post, lambda f: f.normalAt(0, 0).x > 0.9))], {"magnitude": 100.0, "direction": "vector", "vector": [0, 0, -1]})
    gen.change_settings(wide, {"detail": "draft"})

    def look(study, what):
        for way in ways:
            space = gen.Space(study, way)
            up = V(*core.SIDE_VECTORS[way["up"]]) if way.get("up") else None
            found = [r for r in _own_corners(space) if up is None or r[0] > 45.1 or space.shape.isInside(V(*r[2]) - up * 0.3, 1e-6, True)]
            name = "%s, %s %s" % (what, way["way"], way.get("up", ""))
            check(space.shape.isValid() and not found, "%s: no notch in the rooms or where they begin" % name, found[:3])
            thin = gen.strips(space, 0.1 * core.step_for(space.box, gen.settings(study)))
            check(not thin, "%s: no strip" % name, thin[:3])
            check(not any(room.common(k).Volume > 1e-6 for room in space.taken for k in space.keep), "%s: nothing kept is given up" % name)

    look(study, "two bosses")
    space = gen.Space(study)
    check(space.drawn.distToShape(Part.Vertex(12.977, 12.977, -2.977))[0] > 5 and space.drawn.distToShape(Part.Vertex(25, 5, 0))[0] < 1e-6, "the room's corner is not handed over as drawn, the tool's is")
    for end in (V(0, 0, 10), V(60, 0, -4)):  # (a bolt's head with its washer, twice as wide as the hole)
        check(space.shape.common(Part.makeCylinder(8, 4, end)).Volume < 1e-6, "the rounded room leaves a bolt's head its place")
    gen.change_settings(study, {"margin": 20.0})  # (the rooms end inside the space)
    look(study, "a wide space")
    gen.change_settings(study, {"margin": None})
    sim.add_item(study, "load", "force", [base.top(right)], {"magnitude": 10.0, "direction": "vector", "vector": [0, 0, -1]})
    look(study, "a loaded end face")
    look(wide, "a hole in a plate, a loaded side")
    line = Part.makePolygon([V(0, 0, 0), V(30, 0, 0), V(30, 10, 0), V(10, 10, 0), V(10, 30, 0), V(0, 30, 0), V(0, 0, 0)])  # (an L)
    room = gen._swept(line, V(0, 0, 1), [(0.0, 0.0), (4.0, 4.0), (4.0, 10.0), (0.0, 10.0)], [0, 2.0, 2.0, 0], 2.0)
    check(room.isValid() and Part.Face(line).extrude(V(0, 0, 1)).cut(room).Volume < 10 and len(room.Solids) == 1, "an L too, with its hollow corner", room.Volume)
    bite = Part.makeBox(40, 20, 1, V(-20, -20, 0)).cut(Part.makeCylinder(8, 1, V(0, 0, 0)))
    line = next(f for f in bite.Faces if f.CenterOfMass.z > 0.99).OuterWire
    room = gen._swept(line, V(0, 0, 1), [(0.0, 0.0), (4.0, 4.0), (4.0, 10.0), (0.0, 10.0)], [0, 2.0, 2.0, 0], 2.0)
    inside = [room.isInside(V(0, -y, z), 1e-6, True) for y, z in ((8.1, 1.05), (6.0, 1.5), (6.0, 4.0), (3.0, 8.0))]
    check(inside == [True, False, True, False] and room.isValid(), "and beside a hollow arc it gets wider too", inside)
    App.closeDocument(doc.Name)


def each_space_once():
    """Generate made every space twice, and each round room of it anew (0.2 s each): 8.6 s before the first outcome (2026-12-24)."""
    doc, left, right, away, study = ready("Once", ways={"free": {"on": True}, "print": {"on": True}, "mill": {"on": True}})
    made, rooms, make, room = [], [], gen.Space._make, gen._make_room
    gen.Space._make = lambda self, *args: made.append(1) or make(self, *args)
    gen._make_room = lambda *args: rooms.append(1) or room(*args)
    gen._ROOMS.clear()
    try:
        run = gen.generate(study)
        run.cancel()
        run.wait(20)
        ways = len({gen._Rooms(t.wish["making"]).key for t in run.tasks})
        check(len(made) == ways and len(run.places) == ways, "each way's space is made once", (len(made), ways))
        check(0 < len(rooms) <= 2 * ways, "the four ends of two equal bosses are few rooms", (len(rooms), ways))
        first = [p["space"].shape.Volume for p in run.places.values()]
        gen._ROOMS.clear()
        fresh = [gen.Space(study, t.wish["making"]).shape.Volume for t in run.tasks[:1]]
        gen._swept, kept = gen._make_room, gen._swept
        try:
            bare = gen.Space(study, run.tasks[0].wish["making"]).shape.Volume
        finally:
            gen._swept = kept
        check(abs(bare - fresh[0]) < 1e-3 and any(abs(bare - v) < 1e-3 for v in first), "a copied room is the same room", (bare, fresh, first))
    finally:
        gen.Space._make, gen._make_room = make, room
    App.closeDocument(doc.Name)


def the_form_holds_and_the_solid_is_open():
    """A solid nobody can judge (43.35 g, 1.91 to 2.54 of 2) with a form that holds on every mesh (43.29 g, 2.59): only the yellow was
    seen. Both are said, the form is the one to take, and the solid stays yellow."""
    from fission180.ai.actions import generative_actions as ai

    doc, left, right, away, study = ready("FormHolds", materials=["aluminium"])
    tried, core.TRIES, real = core.TRIES, 1, gen.ENGINE["form"]
    ratio = [1.3]

    def lay(*args):
        out = real(*args)
        Check.ratio, STATE["doubt"] = ratio[0], None  # (what its own check will say)
        return out

    gen.ENGINE["form"] = lay
    try:
        Check.ratio, STATE["doubt"] = 0.9, 1.5
        run = gen.generate(study)
        run.wait(60)
        obj, row = gen.outcomes(study)[0], gen.rows(study)[0]
        check(row["state"] == core.UNCHECKED and core.form_state(row) == (core.MEETS, ""), "the solid is open, its form holds", (row["state"], core.form_state(row)))
        check(run.tasks[0].words == "Close to the limit: between 1.8 and 2.7. Editable form: meets the limits, safety factor 2.6", "the list says both", run.tasks[0].words)
        check(core.heading(row) == "Outcome 1: Close to the limit: between 1.8 and 2.7. Its editable form: meets the limits, safety factor 2.6", "so does the first line about it", core.heading(row))
        best, why = advised(study)
        check(best is not None and why.startswith("The editable form of Outcome 1: the only one") and "Take the editable form, not the solid body: that one is close to the limit, between 1.8 and 2.7." in why, "the form is recommended, by name", why)
        check(any(n.startswith("The editable form is stronger than asked, a safety factor of 2.6 for 2") for n in row["notes"]), "the closing words are about the form", row["notes"])
        check(core.filtered([row], meets=True) == [row], "it is not hidden with what misses the limits")
        said = ai._row(row)
        check(said["take"] == "the editable form" and said["result"] == "Close to the limit: between 1.8 and 2.7" and said["editable_form"]["result"] == "Meets the limits", "the AI reads which to take", said)
        check(gen._body_name(obj, "form") == "Design from Outcome 1" and gen.warning(row, kind="form") == "", "the form's body has no flaw", gen.warning(row, kind="form"))
        check(gen._body_name(obj).endswith("(close to the limit)") and gen.warning(row).endswith("Its editable form does: make that one instead."), "the solid's has, and points to the form", gen.warning(row))

        class Ctx:  # (what the assistant's tools get)
            need_doc = staticmethod(lambda: doc)
            change = staticmethod(lambda work: work())

        asked, real_make = [], gen.create_now
        gen.create_now = lambda obj, kind, hide: asked.append(kind) or real_make(obj, kind, hide)
        ai_study, ai.study_of = ai.study_of, lambda ctx, name: study
        try:
            for args in ({}, {"as": "solid"}):
                ai.make_outcome(Ctx, args)
        finally:
            gen.create_now, ai.study_of = real_make, ai_study
        check(asked == ["form", "solid"], "the assistant makes the form unless it is told the solid", asked)
        gen.change_settings(study, {"light": {"safety": 2.5}})
        row = gen.rows(study)[0]
        check(core.taken(row) is None and advised(study)[0] is None, "a limit it was not checked for: no form to take either", core.form_state(row))
        gen.change_settings(study, {"light": {"safety": 2.0}})

        Check.ratio, STATE["doubt"], STATE["finer"], ratio[0] = 0.9, 1.5, None, 1.05  # (close to the limit, and no finer mesh gives an answer)
        row = made(study)
        check(core.form_state(row)[0] == core.UNCHECKED and core.taken(row) is None and advised(study)[0] is None, "a form that is open too: neither", (core.form_state(row), core.heading(row)))
        Check.ratio, STATE["doubt"], STATE["finer"] = 0.9, None, 1.0
        row = made(study)
        check(row["state"] == core.BELOW and not row.get("form"), "a solid that is too weak gets no form", (row["state"], row.get("form")))
    finally:
        core.TRIES, gen.ENGINE["form"] = tried, real
        Check.ratio, STATE["doubt"], STATE["finer"] = 1.5, None, 1.0
    App.closeDocument(doc.Name)


def a_closed_design_is_let_go():
    """A design was closed while its forms were being made, and a new one with the same name was told of the old one's run: "done", and no
    outcome (the documentation's examples, 2026-12-24)."""
    from fission180.ai.actions import generative_actions as ai

    real, hold, laid = gen.ENGINE["form"], [True], []

    def lay(*args):
        laid.append(1)
        while hold and not args[-1]():
            time.sleep(0.005)
        raise ValueError("stopped")

    gen.ENGINE["form"] = lay
    real_study = ai.study_of
    try:
        doc, *_rest, study = ready("Same", materials=["aluminium"])
        name, old = doc.Name, gen.generate(study)
        for _i in range(6000):
            if laid or old.poll() != gen.WORKING:
                break
            time.sleep(0.002)
        check(old.only_forms() and gen.run_of(study) is old, "the form is being made", old.state)
        App.closeDocument(doc.Name)
        doc, *_rest, study = ready("Same", materials=["aluminium"])
        check(doc.Name == name and gen.run_of(study) is None, "the new design of that name has no run", (doc.Name, name))
        ai.study_of = lambda ctx, ident: study
        said = str(ai.generate_outcomes(None, {"timeout": 60}))
        check(len(gen.outcomes(study)) == 1 and "its solid can be used" in said and old.state != gen.WORKING, "it gets its own outcome", said[:300])
        gen.stop(study)
        gen.RUNS[doc.Name].wait(20)
        App.closeDocument(doc.Name)
    finally:
        hold.clear()
        gen.ENGINE["form"], ai.study_of = real, real_study


def the_solids_come_first():
    """A form takes ten minutes and more: every outcome's solid is in the design and can be used before the first form is made, and Cancel
    during the forms ends only them. (It threw away a solid that had passed.)"""
    from fission180.ai.actions import generative_actions as ai

    doc, left, right, away, study = ready("Later", materials=["aluminium", "steel"])
    tried, core.TRIES, real = core.TRIES, 1, gen.ENGINE["form"]
    laid = []

    def there():
        return len(gen.outcomes(study))

    def until(run, what):
        for _i in range(6000):
            if what() or run.poll() != gen.WORKING:
                return what()
            time.sleep(0.002)
        return False

    def lay(*args):
        laid.append(there())
        while hold and args[-1]():
            time.sleep(0.005)
        if hold:
            raise ValueError("stopped")
        return real(*args)

    hold = [True]
    gen.ENGINE["form"] = lay
    try:
        Check.ratio = 2.0
        run = gen.generate(study)
        check(until(run, lambda: laid) and laid == [2], "both solids are there before the first form is begun", laid)
        rows, said = gen.rows(study), [t.words for t in run.tasks]
        check(run.only_forms() and all(r["state"] == core.MEETS and not r.get("form") for r in rows), "they hold, and only the forms are missing", [r["state"] for r in rows])
        check(said[0] == "Making the editable form" and said[1] == "Meets the limits. The editable form comes later", "the list says what is done now", said)
        check(gen.no_form(gen.outcomes(study)[0]) == gen.COMING, "the form's button says why it waits", gen.no_form(gen.outcomes(study)[0]))
        best = advised(study)[0]
        body = gen.create(doc.getObject(best["name"]), "solid")
        check(best is not None and body.Shape.isValid() and run.state == gen.WORKING, "a solid can be made meanwhile", body.Label)
        run.cancel()
        run.wait(20)
        after = gen.rows(study)
        check(run.state == gen.DONE and [r["state"] for r in after] == [core.MEETS] * 2 and not any(r["stale"] for r in after), "Cancel keeps both", (run.state, [r["state"] for r in after]))
        check(laid == [2] and all(gen.no_form(o) == gen.NOT_MADE for o in gen.outcomes(study)), "no form is made, and the outcome says that it was cancelled", [gen.no_form(o) for o in gen.outcomes(study)])
        check(body.Document is doc and [r["safety"] for r in after] == [r["safety"] for r in rows], "with the numbers they had")

        # the assistant gets its answer with the solids; waiting for the forms never begins a new search
        real_study, ai.study_of = ai.study_of, lambda ctx, name: study
        try:
            del laid[:]
            said = ai.generate_outcomes(None, {"timeout": 60})
            run = gen.run_of(study)
            check(run is not None and run.only_forms() and "its solid can be used" in str(said), "the assistant's answer does not wait for the forms", str(said)[:300])
            said = ai.list_outcomes(None, {"wait": 0.2})
            check(run.only_forms() and gen.run_of(study) is run and "Making the editable form" in str(said), "it can wait a while, and the forms go on", str(said)[:300])
            hold.clear()
            run.cancel()
            said = ai.list_outcomes(None, {"wait": 60})
            check(run.state == gen.DONE and gen.run_of(study) is None and "2 outcomes" in str(said), "or until they are done", str(said)[:300])
        finally:
            ai.study_of = real_study

        run = gen.generate(study)
        until(run, lambda: run.now is not None and run.now.words.startswith("Checking the form"))
        first = run.now
        run.cancel(first)
        until(run, lambda: run.now is not first)
        row = gen.row_of(first.outcome)
        check(row["state"] == core.MEETS and core.form_state(row)[0] == core.UNCHECKED and "cancelled" in core.form_state(row)[1], "one cancelled while its form is checked: the form says it was not", core.form_state(row))
        check("its Static Stress check was cancelled" in core.form_text(row) and core.form_line(row) != "", "in the list and in the text", (core.form_line(row), core.form_text(row)))
        gone = run.tasks[1]
        name = gone.outcome.Name
        doc.removeObject(name)
        run.wait(20)
        check(run.state == gen.DONE and there() == 1 and gone.words == "Deleted", "one that is deleted meanwhile stays deleted", (there(), gone.words))

        gen.ENGINE["form"] = lambda *a: (_ for _ in ()).throw(MemoryError("full"))
        row = made(study)
        check(row["state"] == core.MEETS and not row.get("form") and gen.no_form(gen.outcomes(study)[0]).startswith("No editable form"), "a form that breaks off costs nothing else", gen.no_form(gen.outcomes(study)[0]))
        obj = gen.outcomes(study)[0]
        bodies.save_meta(obj, gen.OUT_PROP, dict(bodies.load_meta(obj, gen.OUT_PROP), no_form=gen.COMING))
        check(gen.no_form(obj) == gen.NOT_FINISHED, "a design that was closed meanwhile does not wait for ever", gen.no_form(obj))
    finally:
        core.TRIES, gen.ENGINE["form"] = tried, real
        Check.ratio = 1.5
    App.closeDocument(doc.Name)


def a_crease_nobody_can_judge():
    """1.77 of 2 with the careful bound for a steep crease, 2.1 without: not checked, not weak; other limits judge it by both numbers."""
    doc, left, right, away, study = ready("Crease", materials=["aluminium"])
    tried, core.TRIES = core.TRIES, 1
    Check.ratio, STATE["doubt"] = 0.9, 1.5
    try:
        row = made(study)
        check(row["state"] == core.UNCHECKED and "somewhere between 1.8 and 2.7" in row["why"] and core.reasons([row])[0] is None, "amber: not checked, never recommended", (row["state"], row["why"]))
        gen.change_settings(study, {"light": {"safety": 1.2}})
        row = gen.rows(study)[0]
        check(row["state"] == core.UNCHECKED and "Generate again" in row["why"], "a lower limit that even the careful number keeps, by less than twice: one mesh is no pass", (row["state"], row["why"]))
        obj = gen.outcomes(study)[0]
        saved = bodies.load_meta(obj, gen.OUT_PROP)
        bodies.save_meta(obj, gen.OUT_PROP, dict(saved, answers=2 * saved["answers"]))
        row = gen.rows(study)[0]
        check(row["state"] == core.MEETS, "... and on two that agree it holds", (row["state"], row["why"]))
        bodies.save_meta(obj, gen.OUT_PROP, saved)
        gen.change_settings(study, {"light": {"safety": 2.5}})
        row = gen.rows(study)[0]
        check(row["state"] == core.UNCHECKED and "wanted 2.5" in row["why"], "one between the two: still nobody knows", (row["state"], row["why"]))
        gen.change_settings(study, {"light": {"safety": 3.0}})
        check(gen.rows(study)[0]["state"] == core.BELOW, "above both: it does not hold", gen.rows(study)[0]["why"])
        gen.change_settings(study, {"light": {"safety": 2.0}})
        core.TRIES = 2
        row = made(study)
        check(row["tries"] == 2, "the search goes on as after any body that is not sure to hold", row["tries"])
    finally:
        core.TRIES, STATE["doubt"] = tried, None
    App.closeDocument(doc.Name)


def stopped_by_a_bound():
    """The first holds, every lighter one is stopped only by a crease's bound (1.74 of 2, 2.48 without): the closing words do not say
    that it did not hold."""
    class Bound(Check):
        def poll(self):
            state = Check.poll(self)
            if state == "done":
                first = self.shape is Check.seen[0].shape  # (on both of its meshes)
                self.result.update({"safety": 2.52} if first else {"safety": 1.74, "surely": 2.48, "open": "the crease is steep"})
            return state

    doc, left, right, away, study = ready("Bound", materials=["aluminium"])
    was, gen.ENGINE["check"] = gen.ENGINE["check"], Bound
    Check.seen.clear()
    STATE.update(follow=True, volume=20000.0, more=1.0)
    try:
        row = made(study)
        said = " ".join(row["notes"])
        check(row["state"] == core.MEETS and row["tries"] > 1, "the one that holds is kept", (row["state"], row["tries"], row["why"]))
        check("no mesh settles (a safety factor between 1.74 and 2.48)" in said and "the same goes for another shape" in said and "did not hold" not in said, "the lighter ones could not be judged", row["notes"])
    finally:
        gen.ENGINE["check"] = was
        STATE.update(follow=False)
    App.closeDocument(doc.Name)


def a_sharp_corner():
    """3.4 of 2, and 2.6 at a sharp inside corner where every finer mesh finds more: not checked; a lower limit that is far below holds."""
    doc, left, right, away, study = ready("Corner", materials=["aluminium"])
    tried, core.TRIES = core.TRIES, 1
    Check.ratio, STATE["sharp"] = 1.7, 0.76
    try:
        for STATE["kind"] in ("sharp", "own"):  # (the highest stress is there; or it is not yet)
            gen.change_settings(study, {"light": {"safety": 2.0}})
            row = made(study)
            check(row["state"] == core.UNCHECKED and "sharp inside corner" in row["why"] and ("may be" in row["why"]) == (STATE["kind"] == "own") and core.reasons([row])[0] is None, "a sharp corner: not checked, never recommended", (row["state"], row["why"]))
            gen.change_settings(study, {"light": {"safety": 1.6}})
            check(gen.rows(study)[0]["state"] == core.MEETS, "1.6 asked: far enough", gen.rows(study)[0]["why"])
            gen.change_settings(study, {"light": {"safety": 1.9}})
            check(gen.rows(study)[0]["state"] == core.UNCHECKED, "1.9 asked: not", gen.rows(study)[0]["why"])
    finally:
        STATE["kind"] = "sharp"
        core.TRIES, STATE["sharp"] = tried, None
    App.closeDocument(doc.Name)


def a_weight_missed():
    """"1.68e+04 mm3 of 1.663e+04 mm3" stood in an outcome: grams, and only when it matters."""
    class Body:
        facts = {}

    Body.facts = {"volume": 16800.0, "asked": 16630.0}
    check(gen._off({"made": Body, "mass": 0.04539}) == [], "1 % off is not worth a note")
    Body.facts = {"volume": 16800.0, "asked": 14000.0}
    said = gen._off({"made": Body, "mass": 0.048})
    check(said == ["It was to weigh 40 g and came out with 48 g: this shape gets no closer to it."], "a fifth is, in grams", said)


def looking_changes_nothing():
    """To draw a body is no change: its display mesh moved the box OCC gives, and the other outcomes were out of date."""
    doc, left, right, away, study = ready("Look", materials=["aluminium"])
    for one, x in ((left, 0), (right, 60)):  # (rings: the box of a flat body does not move)
        one.Tip.Shape = Part.makeCylinder(9, 10, V(x, 0, 0)).cut(Part.makeCylinder(4, 10, V(x, 0, 0)))
        doc.recompute()
    for item in sim.items(study):
        item.References = [hole(left if one is left else right) for one, _faces in item.References]
    row = made(study)
    key = gen.fingerprint(study)
    check(not row["stale"], "in date at first")
    for fine in (0.5, 0.02, 0.003):
        for one in (left, right, away):
            bodies.global_shape(one, copy=False).tessellate(fine)
        check(gen.fingerprint(study) == key and not gen.rows(study)[0]["stale"], "in date after it was drawn at %s mm" % fine)
    left.Tip.Shape = left.Tip.Shape.cut(Part.makeBox(1, 1, 1, V(6, -0.5, 4)))
    doc.recompute()
    check(gen.rows(study)[0]["stale"], "a real change still counts")
    App.closeDocument(doc.Name)


def nothing_left_behind():
    """9: folders of megabytes in the computer's temporary place."""
    from fission180 import shape_study_make

    real, solid, hook, count = shape_study_make.made, gen.ENGINE["solid"], [None], [0]

    def stand_in(folder, grid, density, shape, keep, volume, known, tell=None, rule=None, **_more):
        import numpy as np

        count[0] += 1
        read = [gen._from_text(t) for t in [shape] + list(keep)]
        whole = read[0].common(Part.makeBox(80, 14, 6, V(-10, -7, 2))).fuse(read[1:])
        path = os.path.join(folder, "solid.brep")
        whole.exportBrep(path)
        points, triangles = whole.tessellate(0.1)
        points, triangles = np.array([tuple(p) for p in points]), np.array(triangles)
        if hook[0]:
            hook[0]()
        return {"solid": path, "points": points, "triangles": triangles, "free": (points, triangles), "facts": {"volume": whole.Volume, "asked": whole.Volume, "pieces": 1}}

    def left():  # (this program's own: another Fission 180 beside it has folders of its own, 2026-12-24)
        return glob.glob(os.path.join(tempfile.gettempdir(), "%s%d_*" % (gen.FOLDER, os.getpid())))

    dead = os.path.join(tempfile.gettempdir(), gen.FOLDER + "999999999_old")
    os.makedirs(dead, exist_ok=True)
    before = left()
    shape_study_make.made, gen.ENGINE["solid"] = stand_in, gen._solid
    try:
        doc, _l, _r, _a, study = ready("Folders", materials=["aluminium"])
        STATE["follow"], Check.ratio = True, 0.8
        STATE.update(volume=20000.0, more=1.0)
        gen.generate(study).wait(120)
        check(not os.path.exists(dead), "the folder of a program that was killed is swept away")
        check(count[0] > 1 and set(left()) <= set(before), "none stays after a run", (count[0], left()))
        run = gen.generate(study)
        hook[0] = run.cancel
        run.wait(60)
        check(run.state == "cancelled" and set(left()) <= set(before), "nor after Cancel", (run.state, left()))
        number = count[0]
        run, hook[0] = gen.generate(study), lambda: time.sleep(0.3)
        end = time.time() + 20
        while count[0] == number and time.time() < end:
            run.poll()
            time.sleep(0.005)
        App.closeDocument(doc.Name)
        run.wait(20)
        check(set(left()) <= set(before), "nor when the design is closed meanwhile", left())
    finally:
        shape_study_make.made, gen.ENGINE["solid"] = real, solid
        STATE["follow"] = False


def cancelled_while_waiting():
    """11: cancelled while the finished outcome waited for an open command: it was written all the same."""
    doc, left, right, away, study = ready("Waiting")
    run = gen.generate(study)
    doc.openTransaction("a command")
    left.Label = "L"
    end = time.time() + 20
    while run._ready is None and time.time() < end:
        run.poll()
        time.sleep(0.005)
    check(run._ready is not None, "it waits")
    run.cancel()
    doc.abortTransaction()
    App.closeActiveTransaction(True)
    run.wait(20)
    check(run.state == "cancelled" and gen.outcomes(study) == [], "cancelled: nothing is written", (run.state, len(gen.outcomes(study))))
    App.closeDocument(doc.Name)


def undone_study():
    """10: Undo of New Study left its outcomes in the file."""
    from fission180 import design_save

    folder = tempfile.mkdtemp(prefix="fission180-gen-")
    doc, left, right, away = base.design("Undone")
    doc.openTransaction("New Study")
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    base.loaded(study, left, right)
    gen.change_settings(study, {"detail": "draft"})
    doc.commitTransaction()
    gen.generate(study).wait(60)
    doc.undo()
    check(gen.studies(doc) == [] and len(gen.orphans(doc)) == 1, "the study is undone, its outcome waits for Redo")
    doc.redo()
    check(gen.orphans(doc) == [] and len(gen.outcomes(gen.studies(doc)[0])) == 1, "and Redo has both again")
    doc.undo()
    path = os.path.join(folder, "undone.FCStd")
    design_save.save(doc, path).done()
    doc.redo()
    check(gen.rows(gen.studies(doc)[0])[0]["state"] == core.MEETS, "saved in between: Redo still has the study and its outcome")
    doc.undo()
    gen.drop_orphans(doc)
    check(len(gen.orphans(doc)) == 1, "not taken away while Redo can bring its study back")
    doc.openTransaction("Something else")
    left.Label = "Another name"
    doc.commitTransaction()
    design_save.save(doc, path).done()
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    check(len(gen.orphans(doc)) == 1, "it is in the file then")
    gen.drop_orphans(doc)  # (the window calls it once a design is opened)
    check(gen.orphans(doc) == [] and len(bodies.solid_bodies(doc)) == 3, "opened again: it is taken out, and nothing else")
    App.closeDocument(doc.Name)
    # an outcome that does not say which study it is of (from another version, say) is nobody's to take away
    doc, left, right, away, study = ready("Unsaid", materials=["aluminium"])
    made(study)
    (one,) = gen.outcomes(study)
    name = one.Name
    one.removeProperty(gen.STUDY_LINK)
    design_save.save(doc, path).done()
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    gen.drop_orphans(doc)
    check(doc.getObject(name) is not None and gen.orphans(doc) == [], "one that does not name its study stays", gen.orphans(doc))
    check(gen.row_of(doc.getObject(name)) is None and gen.rows(gen.studies(doc)[0]) == [], "and nothing stumbles over it")
    App.closeDocument(doc.Name)
    # a study deleted some other way (not by gen.delete_study, which takes the outcomes along)
    doc, left, right, away, study = ready("Deleted", materials=["aluminium"])
    made(study)
    name = study.Name
    doc.openTransaction("Delete")
    doc.removeObject(name)
    doc.commitTransaction()
    gen.drop_orphans(doc)
    design_save.save(doc, path).done()
    doc.undo()
    check(doc.getObject(name) is not None and len(gen.outcomes(doc.getObject(name))) == 1, "Undo has the study and its outcome again")
    App.closeDocument(doc.Name)
    __import__("shutil").rmtree(folder, ignore_errors=True)


def an_edge():
    """A load on an edge that the part covers in places: 8 of 20 mm were left, and nothing was said."""
    doc, left, right, away, study = ready("Edge", materials=["aluminium"])
    doc.removeObject(sim.items(study, "load")[0].Name)
    shape = bodies.global_shape(right)
    edge = next("Edge%d" % (i + 1) for i, e in enumerate(shape.Edges) if e.Length > 19 and abs(e.CenterOfMass.x - 50) < 0.01 and e.CenterOfMass.z > 9.9)
    sim.add_item(study, "load", "force", [(right, edge)], {"magnitude": 500.0, "direction": "vector", "vector": [0, 0, -1]})
    said = [t for level, t in gen.precheck(study) if level == "error"]
    check(any("an edge of Right" in t and "new material can grow over" in t for t in said), "refused before Generate", said)
    App.closeDocument(doc.Name)


ALL = (todays_limits, other_settings, its_own_material, one_sheet, clearance_kept, no_strength, weak_ones_say_so, its_form, form_too_near, bare_material, no_target, a_floor, thin_ribs, a_thin_rib_for_real, no_corner_in_a_room, each_space_once, the_form_holds_and_the_solid_is_open, the_solids_come_first, a_closed_design_is_let_go, a_crease_nobody_can_judge, stopped_by_a_bound, a_sharp_corner, a_weight_missed, looking_changes_nothing, nothing_left_behind, cancelled_while_waiting, undone_study, an_edge)


def main():
    base.stand_in()
    base.run(ALL)
