# SPDX-License-Identifier: LGPL-2.1-or-later
"""Three bodies that all touch each other, with contacts of different types: a plate and two blocks side by
side on it. Each contact acts only between its own two bodies (a Separation between the blocks cut the
plate loose from one of them before). Real FreeCAD, no window; run by unit/test_sim_contacts_freecad.py.

Prints "contacts check BAD <what>" for what is wrong and "contacts check done <n>"."""

import traceback

import FreeCAD as App
import Part

from fission180 import material as materials
from fission180 import simulation as sim
from Fission180Tests.headless.sim_benchmarks import make_body, material, near, one_face

V = App.Vector
PARTS = {
    "Plate": (V(0, 0, 0), (20, 10, 5)),
    "Left": (V(0, 0, 5), (10, 10, 10)),
    "Right": (V(10, 0, 5), (10, 10, 10)),
}
ORDERS = (("Plate", "Left", "Right"), ("Right", "Left", "Plate"), ("Left", "Plate", "Right"))
COUNT = [0]


def ok(what, fine, got=""):
    COUNT[0] += 1
    if not fine:
        print("\ncontacts check BAD %s: %s" % (what, got), flush=True)


def close(what, got, want, pct=0.5):
    print("\ncontacts check  %s: %.6g (by hand %.6g)" % (what, got, want), flush=True)
    ok(what, abs(got - want) <= abs(want) * pct / 100.0, "%.6g, by hand %.6g" % (got, want))


def model(doc, order, left, right, between):
    """(study, {name: body}): the types of plate - left, plate - right and left - right."""
    parts = {}
    for name in order:
        at, size = PARTS[name]
        parts[name] = make_body(doc, Part.makeBox(*size, at), name)
        materials.assign(parts[name], "steel")
    study = sim.create_study(doc, study_bodies=list(parts.values()))
    sim.set_settings(study, {"mesh": {"size_mm": 5.0}})
    sim.set_contact(study, parts["Plate"], parts["Left"], left)
    sim.set_contact(study, parts["Plate"], parts["Right"], right)
    sim.set_contact(study, parts["Left"], parts["Right"], between)
    return study, parts


def flat(body, axis, where):
    return (body, one_face(body, lambda f: abs(abs(f.normalAt(0, 0)[axis]) - 1) < 1e-9 and near(f.CenterOfMass[axis], where)))


def solved(study):
    job = sim.Job(study)
    job.wait(600)
    if job.state != "done":
        raise RuntimeError(job.message)
    return job


def nodes_of(job, name):
    out = set()
    for index, body in enumerate(job._owners, 1):
        if body.Label == name:
            for e in job._plain.groups["Solid"][index][0]:
                out.update(job._plain.volumes[e])
    return out


def glued_to_both(doc, order):
    """The blocks glued to the plate, a Separation between them; the right one is pulled up."""
    what = " ".join(order)
    study, parts = model(doc, order, "bonded", "bonded", "separation")
    sim.add_item(study, "constraint", "fixed", [flat(parts["Plate"], 2, 0.0)])
    options = {"direction": "vector", "vector": [0, 0, 1], "magnitude": 1000.0}
    sim.add_item(study, "load", "force", [flat(parts["Right"], 2, 15.0)], options)
    job = solved(study)
    close("%s: pulled up, what holds the plate, N" % what, job.summary["reactions"]["Fixed 1"]["z"], -1000.0, 0.01)
    plate, left, right = (nodes_of(job, n) for n in ("Plate", "Left", "Right"))
    at = job._plain.nodes
    for name, block, low in (("left", left, 0.0), ("right", right, 10.0)):
        there = {n for n in block | plate if near(at[n][2], 5.0) and low - 1e-6 <= at[n][0] <= low + 10 + 1e-6}
        ok("%s: the plate and the %s block share their whole face" % (what, name), there <= block & plate, len(there - (block & plate)))
    apart = {n for n in left & right if at[n][2] > 5.0 + 1e-6}
    ok("%s: the blocks share nothing above the plate" % what, not apart, len(apart))


def straight(doc, order, left, right, between, move):
    """Both tops moved straight up or down by the same: E A move / 15 mm on each block. Everything
    keeps its place at x = 10, so nothing between the blocks disturbs it."""
    what = "%s, %s / %s / %s" % (" ".join(order), left, right, between)
    study, parts = model(doc, order, left, right, between)
    sim.add_item(study, "constraint", "frictionless", [flat(parts["Plate"], 2, 0.0)])
    sim.add_item(study, "constraint", "frictionless", [flat(b, 1, 0.0) for b in parts.values()])
    tops = {}
    for name in ("Left", "Right"):
        body = parts[name]
        edge = next(
            "Edge%d" % i
            for i, e in enumerate(body.Shape.Edges, 1)
            if near(e.CenterOfMass.x, 10) and near(e.CenterOfMass.z, 15)
        )
        sim.add_item(study, "constraint", "displacement", [(body, edge)], {"x": 0.0, "y": None, "z": None})
        way = {"x": None, "y": None, "z": move}
        tops[name] = sim.add_item(study, "constraint", "displacement", [flat(body, 2, 15.0)], way)
    job = solved(study)
    hand = material(study, parts["Plate"])["youngs_mpa"] * 100.0 * move / 15.0
    for name, item in tops.items():
        close("%s: force on the %s block, N" % (what, name.lower()), job.summary["reactions"][item.Label]["z"], hand)
    kinds = {}
    for info in job._contact_info:
        kinds[frozenset(info["label"].split(" and "))] = info["type"]
    wanted = {("Plate", "Left"): left, ("Plate", "Right"): right, ("Left", "Right"): between}
    wanted = {frozenset(k): t for k, t in wanted.items() if t != "bonded"}
    ok("%s: every contact has its own type" % what, kinds == wanted, kinds)


def main():
    cases = [(glued_to_both, (order,)) for order in ORDERS]
    cases.append((straight, (ORDERS[0], "bonded", "bonded", "separation", -0.01)))
    # (pulled: only a Sliding contact, which never opens, or a glued one carries it)
    cases += [(straight, (order, "bonded", "sliding", "separation", 0.01)) for order in ORDERS]
    cases.append((straight, (ORDERS[0], "sliding", "bonded", "rough", 0.01)))
    for function, args in cases:
        doc = App.newDocument("Contacts")
        try:
            function(doc, *args)
        except Exception as exc:
            ok("%s %s" % (function.__name__, args), False, exc)
            traceback.print_exc()
        finally:
            App.closeDocument(doc.Name)
    print("\ncontacts check done %d" % COUNT[0], flush=True)
