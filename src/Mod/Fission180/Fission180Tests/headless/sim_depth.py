# SPDX-License-Identifier: LGPL-2.1-or-later
"""Simulation in depth (report simulation-depth), in real FreeCAD without a window; run by
Fission180Tests/unit/test_sim_depth_freecad.py. Prints "sim depth BAD <what>" for every failed
check and "sim depth done <n>" at the end. Every number is worked out by hand in its case."""

import math
import traceback

import FreeCAD as App
import Part

from fission180 import configurations as conf
from fission180 import simulation as sim
from fission180 import simulation_results as results
from fission180 import simulation_setup_core
from Fission180Tests.headless.sim_benchmarks import _gapped, make_body, near, one_face

_count = [0]
ONLY = []  # (steps to run alone, by hand)
V = App.Vector


def check(ok, what, detail=""):
    _count[0] += 1
    print("sim depth %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def close(got, wanted, what, percent=1.0, floor=1e-6):
    got = list(got) if hasattr(got, "__iter__") else [got]
    wanted = list(wanted) if hasattr(wanted, "__iter__") else [wanted]
    allowed = max(percent / 100.0 * max(abs(w) for w in wanted), floor)
    off = max(abs(a - b) for a, b in zip(got, wanted))
    check(off <= allowed, what, "%s, not %s" % (got, wanted))


def face(body, axis, at):
    return (body, one_face(body, lambda f: near(getattr(f.CenterOfMass, axis), at)))


def study_of(doc, body, fixed=("x", 0.0)):
    study = sim.create_study(doc)
    if fixed:
        sim.add_item(study, "constraint", "fixed", [face(body, *fixed)])
    return study


def load(study, kind, refs, **opts):
    return sim.add_item(study, "load", kind, refs, opts)


def balance():
    """A 100 x 20 x 10 mm bar held at x 0, one load of each kind: the constraint takes it, and
    the moment it takes about its own middle (0, 10, 5) is the hand calculation."""
    doc = App.newDocument("SimBalance")
    body = make_body(doc, Part.makeBox(100, 20, 10))
    end, top = face(body, "x", 100), face(body, "z", 10)
    cases = [
        # (kind, picks, options, force on the bar, moment about (0, 10, 5))
        (
            "force",
            [end],
            {"magnitude": 100, "direction": "vector", "vector": [0, 0, -1]},
            (0, 0, -100),
            (0, 10000, 0),
        ),
        (
            "force",
            [end, top],
            {"magnitude": 60, "direction": "normal", "per_entity": True},
            (-60, 0, -60),
            (0, 60 * 50, 0),
        ),
        # 0.1 MPa on the top, 100 x 20 mm: 200 N down in the middle
        ("pressure", [top], {"magnitude": 0.1}, (0, 0, -200), (0, 200 * 50, 0)),
        (
            "moment",
            [end],
            {"magnitude": 500, "direction": "vector", "vector": [1, 0, 0]},
            (0, 0, 0),
            (500, 0, 0),
        ),
        # 50 N along Y acting at (100, 10, 105): 50 x 100 about Z, 50 x 100 about X
        (
            "remote_force",
            [end],
            {"magnitude": 50, "vector": [0, 1, 0], "point": [100, 10, 105]},
            (0, 50, 0),
            (-5000, 0, 5000),
        ),
    ]
    for kind, refs, opts, force, moment in cases:
        study = study_of(doc, body)
        load(study, kind, refs, **opts)
        found = sim.solve(study)
        took = (
            found["reactions"]["Fixed 1"]
            if "Fixed 1" in found["reactions"]
            else list(found["reactions"].values())[0]
        )
        check(
            found["balance"] and found["balance"]["ok"], "A: %s balances" % kind, found["balance"]
        )
        close(
            (took["x"], took["y"], took["z"]),
            [-c for c in force],
            "A: %s, the force" % kind,
            1.0,
            0.2,
        )
        close(took["moment"], [-c for c in moment], "A: %s, the moment" % kind, 2.0, 5.0)
        sim.delete_study(study)
    study = study_of(doc, body)
    sim.set_case_gravity(study, sim.active_case(study), {"on": True, "direction": [0, 0, -1]})
    found = sim.solve(study)
    check(found["balance"]["ok"], "A: gravity balances", found["balance"])
    App.closeDocument(doc.Name)


def out_of_balance():
    """What used to pass without a word."""
    doc = App.newDocument("SimOut")
    bar = make_body(doc, Part.makeBox(100, 20, 10), "Bar")
    study = study_of(doc, bar, None)
    sim.set_settings(study, {"remove_rigid": True})
    left, right = face(bar, "x", 0), face(bar, "x", 100)
    load(study, "force", [left], magnitude=100, direction="vector", vector=[-1, 0, 0])
    load(study, "force", [right], magnitude=100, direction="vector", vector=[1, 0, 0])
    found = sim.solve(study)
    check(found["balance"]["ok"], "B: pulled at both ends balances", found["balance"])
    load(study, "force", [right], magnitude=30, direction="vector", vector=[1, 0, 0])
    found = sim.solve(study)
    said = " ".join(found["notes"])
    check(not found["balance"]["ok"] and "30 N is left over" in said, "B: 30 N too much", said)
    sim.delete_study(study)

    # a 40 x 10 mm block glued on the bar's top covers 400 of its 2000 mm2: 0.1 MPa on the
    # top is 200 N, 160 N act
    block = make_body(doc, Part.makeBox(40, 10, 10, V(30, 5, 10)), "Block")
    study = study_of(doc, bar)
    load(study, "pressure", [face(bar, "z", 10)], magnitude=0.1)
    found = sim.solve(study)
    said = " ".join(found["notes"])
    check(not found["balance"]["ok"], "B: a covered pressure does not balance", found["balance"])
    check("160 N of the 200 N" in said, "B: and it says how much acts", said)
    App.closeDocument(doc.Name)
    assert block is not None


def refused(fn, words, what):
    try:
        fn()
    except Exception as exc:
        check(words in str(exc), what, "said: %s" % exc)
        return
    check(False, what, "not refused")


def took_by(study):
    """(force, moment about the middle of the held face) the one constraint takes."""
    found = sim.solve(study)
    row = list(found["reactions"].values())[0]
    check(bool(found["balance"] and found["balance"]["ok"]), "F: it balances", found["balance"])
    return (row["x"], row["y"], row["z"]), row["moment"]


def new_loads():
    """Water against a wall 20 x 100 x 100 mm standing on a held foot: density x g x h^2 / 2 x
    width = 1e-9 x 9806.65 x 100^2 / 2 x 100 = 4.9033 N, a third of the height up (33.33 mm):
    163.4 N mm about the foot. Half full: a quarter of it, 16.67 mm up, 20.4 N mm. A force on a
    circle, and a remote moment."""
    doc = App.newDocument("SimLoads")
    wall = make_body(doc, Part.makeBox(20, 100, 100), "Wall")
    wet = face(wall, "x", 20)
    for level, force, arm in ((100, 4.90333, 33.333), (50, 1.22583, 16.667)):
        study = study_of(doc, wall, ("z", 0.0))
        load(study, "hydrostatic", [wet], magnitude=1000, point=[0, 0, level])
        got, turn = took_by(study)
        close(got, (force, 0, 0), "F: water to %d mm, its push" % level, 1.0)
        close(turn[1], force * arm, "F: water to %d mm, where it pushes" % level, 1.5)
        sim.delete_study(study)
    study = study_of(doc, wall, ("z", 0.0))
    load(study, "hydrostatic", [wet], magnitude=1000, point=[0, 0, -5])
    refused(lambda: sim.solve(study), "above the fluid's surface", "F: dry faces are refused")
    App.closeDocument(doc.Name)

    doc = App.newDocument("SimSpot")
    bar = make_body(doc, Part.makeBox(100, 20, 10), "Bar")
    top = face(bar, "z", 10)
    down = {"magnitude": 50, "direction": "vector", "vector": [0, 0, -1], "limit": 4}
    study = study_of(doc, bar)
    load(study, "force", [top], point=[80, 10, 10], **down)
    got, turn = took_by(study)
    close(got, (0, 0, 50), "F: 50 N on a spot", 0.5)
    close(turn, (0, -50 * 80, 0), "F: at x 80", 1.0)
    check(abs(turn[0]) < 1.0, "F: about the middle of the held face, not beside it", turn)
    sim.delete_study(study)
    # a post beside another body: a mesh that is not the same on both sides
    post = make_body(doc, Part.makeBox(20, 20, 30, V(190, 0, 0)), "Post")
    study = sim.create_study(doc)
    for body in (bar, post):
        sim.add_item(study, "constraint", "fixed", [face(body, "z", 0)])
    spot = dict(down, magnitude=100, point=[200, 10, 30])
    load(study, "force", [face(post, "z", 30)], **spot)
    held = sim.solve(study)["reactions"]["Fixed 2"]
    check(max(abs(c) for c in held["moment"]) < 1.0, "F: 100 N through the middle of a post", held)
    sim.delete_study(study)
    doc.removeObject(post.Name)
    # half over the edge y 0: a half circle's middle is 4 r / (3 pi) = 1.698 mm in from it
    study = study_of(doc, bar)
    load(study, "force", [top], point=[80, 0, 10], **down)
    got, turn = took_by(study)
    close(got, (0, 0, 50), "F: half over the edge it is still 50 N", 0.5)
    close(turn[0], 50 * (1.698 - 10), "F: in the middle of the half circle", 3.0)
    sim.delete_study(study)
    study = study_of(doc, bar)
    load(study, "force", [top], point=[80, 60, 10], **down)
    refused(lambda: sim.solve(study), "does not touch", "F: a circle off the face is refused")
    refused(
        lambda: load(study, "force", [top], magnitude=5, direction="normal", limit=4),
        "needs a direction",
        "F: Limit Target along the normal is refused",
    )
    sim.delete_study(study)
    study = study_of(doc, bar)
    load(study, "remote_moment", [face(bar, "x", 100)], magnitude=800, vector=[0, 0, 1])
    got, turn = took_by(study)
    close(turn, (0, 0, -800), "F: a remote moment", 1.0)
    App.closeDocument(doc.Name)


def basis_per_body():
    """Two bars of steel, 100 N pulling each (area 200 mm2, 0.5 MPa... at the held end more): the
    first is judged by its yield strength, the second by its ultimate strength."""
    doc = App.newDocument("SimBasis")
    one = make_body(doc, Part.makeBox(100, 20, 10), "One")
    two = make_body(doc, Part.makeBox(100, 20, 10, V(0, 50, 0)), "Two")
    study = sim.create_study(doc)
    for body in (one, two):
        sim.add_item(study, "constraint", "fixed", [face(body, "x", 0)])
        load(study, "force", [face(body, "x", 100)], magnitude=-2e4, direction="normal")
    sim.set_body_basis(study, two, "ultimate")
    found = sim.solve(study)
    props = sim.study_material(study, one)[1]
    rows = {r["body"]: r for r in results.body_rows(study)}
    check([rows[b]["basis"] for b in ("One", "Two")] == ["yield", "ultimate"], "G: a basis each", rows)
    wanted = props["yield_mpa"] / found["bodies"]["One"]["von_mises_max"]
    close(found["bodies"]["One"]["safety_min"], wanted, "G: yield / von Mises", 0.1)
    tension = found["stats"]["principal_1"]["max"]
    close(found["bodies"]["Two"]["safety_min"], props["ultimate_mpa"] / tension,
          "G: ultimate / 1st principal", 3.0)
    check(not sim.out_of_date(study), "G: solved, up to date")
    sim.set_body_basis(study, two, "yield")
    check(sim.out_of_date(study), "G: another basis: out of date")
    again = sim.clone_study(study)
    sim.set_body_basis(study, two, "ultimate")
    check(sim.body_basis(again, two) == "yield", "G: a clone has its own")
    App.closeDocument(doc.Name)


def angle_follows():
    """A force of Direction Type Angle (counted from the face's normal), and then its component
    is turned 30 degrees: the force turns with the face, as Normal does, in the results and in
    Load Case Attributes. A face of another slope is refused ("pick again")."""
    from fission180 import simulation_dialogs, simulation_panels

    doc = App.newDocument("SimAngle")
    bar = make_body(doc, Part.makeBox(20, 20, 100), "Bar")
    part = doc.addObject("App::Part", "Holder")
    part.addObject(bar)
    doc.recompute()
    study = study_of(doc, bar, ("z", 0.0))
    # Angle 0, 0, 0: straight into the face, down
    top = [face(bar, "z", 100)]
    item = load(study, "force", top, magnitude=100, direction="vector", vector=[0, 0, -1])
    simulation_panels.keep_angles(item, [0.0, 0.0, 0.0])
    got, _turn = took_by(study)
    close(got, (0, 0, 100), "H: down", 0.5)
    part.Placement = App.Placement(V(), App.Rotation(V(0, 1, 0), 30))
    doc.recompute()
    check(sim.out_of_date(study), "H: turned: the results are out of date")
    got, _turn = took_by(study)
    lean = math.radians(30)
    close(got, (100 * math.sin(lean), 0, 100 * math.cos(lean)), "H: the force turns too", 1.0)
    text = simulation_dialogs._direction_text(sim.item_data(item), item)
    check("-0.5" in text, "H: and Load Case Attributes says so", text)
    App.closeDocument(doc.Name)


def bearing_directions():
    """A Bearing Load of 500 N in a hole along Z: straight along a side face's normal
    (Reference), then with the component turned 30 degrees about Z; by an angle from the default
    direction (-Y); and with the face it was taken from gone."""
    doc = App.newDocument("SimBearing")
    plate = Part.makeBox(60, 30, 10).cut(Part.makeCylinder(5, 10, V(45, 15, 0)))
    lug = make_body(doc, plate, "Lug")
    part = doc.addObject("App::Part", "Holder")
    part.addObject(lug)
    doc.recompute()
    study = study_of(doc, lug)
    hole = (lug, one_face(lug, lambda f: "Cylinder" in f.Surface.TypeId))
    end = face(lug, "x", 60)
    into = sim.reference_direction(end)
    close(into, (-1, 0, 0), "J: a face gives the way into its body")
    item = load(study, "bearing", [hole], magnitude=500, vector=into)
    sim.keep_direction(item, reference=end)
    got, _turn = took_by(study)
    close(got, (500, 0, 0), "J: along the face's normal", 1.0)
    copy = sim.clone_study(study)
    part.Placement = App.Placement(V(), App.Rotation(V(0, 0, 1), 30))
    doc.recompute()
    a = math.radians(30)
    for which, what in ((study, "turned with the part"), (copy, "in a cloned study too")):
        got, _turn = took_by(which)
        close(got, (500 * math.cos(a), 500 * math.sin(a), 0), "J: %s" % what, 1.0)
    # by an angle: from -Y, 90 degrees about Z: +X
    vector = simulation_setup_core.turned(sim.angle_base("bearing", [hole]), [0, 0, 90])
    close(vector, (1, 0, 0), "J: an angle from across the hole")
    sim.update_item(item, opts={"vector": [0, 1, 0]})
    check(
        sim.direction_reference(item, sim.item_data(item)["options"]) is None,
        "J: a vector given since is what counts",
    )
    sim.update_item(item, opts={"vector": into})
    setattr(item, sim.REFERENCE_PROP, [(lug, "Edge999")])
    check([i.Label for i in sim.lost_items(study)] == [item.Label], "J: its face gone: lost")
    refused(lambda: sim.solve(study), "", "J: and the study is not solved")
    App.closeDocument(doc.Name)


def remote_free():
    """A Remote that holds the movement only leaves the bar free to turn about its point: the
    pre-check says so."""
    doc = App.newDocument("SimRemote")
    bar = make_body(doc, Part.makeBox(100, 10, 10), "Bar")
    study = study_of(doc, bar, None)
    load(study, "force", [face(bar, "x", 100)], magnitude=10, direction="normal")
    item = sim.add_item(study, "constraint", "remote", [face(bar, "x", 0)], {"point": [-20, 5, 5]})
    errors = lambda: [t for level, t in sim.precheck(study) if level == "error"]  # noqa: E731
    check(not errors(), "K: all held: nothing to say", errors())
    sim.update_item(item, opts={"rx": False, "ry": False, "rz": False})
    check(any("turn" in t for t in errors()), "K: free to turn: refused", errors())
    refused(
        lambda: sim.update_item(item, opts={"x": False, "y": False, "z": False}),
        "holds nothing",
        "K: nothing held at all is refused",
    )
    App.closeDocument(doc.Name)


def linear_elements():
    """A bar bent by 100 N, solved with 4-node elements: its stress is a quarter of M c / I, and
    the result says it is not to be trusted; with 10-node elements it does not."""
    doc = App.newDocument("SimLinear")
    bar = make_body(doc, Part.makeBox(200, 10, 10), "Bar")
    study = study_of(doc, bar)
    load(study, "force", [face(bar, "x", 200)], magnitude=100, direction="vector", vector=[0, 0, -1])
    for order, doubted in (("linear", True), ("parabolic", False)):
        sim.set_settings(study, {"mesh": {"order": order}})
        sim.solve(study)
        said = results.doubt(study)
        check(("Parabolic" in said) == doubted, "I: %s elements: the result says so" % order, said)
    App.closeDocument(doc.Name)


def moves_far():
    """A 300 x 20 x 1 mm steel strip, 4 N at its tip: F L^3 / (3 E I) with E 210000 and I 20 / 12
    is 103 mm, a third of its length: no result to call fine."""
    doc = App.newDocument("SimFar")
    strip = make_body(doc, Part.makeBox(300, 20, 1))
    study = study_of(doc, strip)
    load(study, "force", [face(strip, "x", 300)], magnitude=4, direction="vector", vector=[0, 0, -1])
    found = sim.solve(study)
    close(found["stats"]["displacement"]["max"], 102.9, "C: bent as beam theory says", 6.0)
    check("% of its size" in results.doubt(study), "C: and not called fine", results.doubt(study))
    App.closeDocument(doc.Name)


def glued_across_a_gap():
    """Two blocks glued across 0.5 mm (Offset Bonded), the top one pushed 0.01 mm sideways, both
    resting against smooth walls that meet the glued faces. The solver's force at a corner that
    is held and glued is both together (3342 N too much on a wall): the study says that those
    reactions are not exact, and is not called wrong for it."""
    doc = App.newDocument("SimGap")
    study, a, b, _youngs = _gapped(doc, 0.5, 0.0, 0.01)
    sim.set_contact(study, a, b, "offset_bonded")
    found = sim.solve(study)
    said = " ".join(found["notes"])
    check(found["balance"] is None and "not exact" in said, "E: glue at a support is told", said)
    check(results.doubt(study) == "", "E: the results are not called wrong", results.doubt(study))
    App.closeDocument(doc.Name)


def of_a_configuration():
    """A bar with a rib on it that one configuration hides: without the rib it is a 10 mm deep
    beam, with it glued on a 20 mm one, eight times as stiff."""
    doc = App.newDocument("SimConfiguration")
    bar = make_body(doc, Part.makeBox(100, 20, 10), "Bar")
    rib = make_body(doc, Part.makeBox(100, 20, 10, V(0, 0, 10)), "Rib")
    study = study_of(doc, bar)
    load(study, "force", [face(bar, "x", 100)], magnitude=100, direction="vector", vector=[0, 0, -1])
    conf.create(doc)
    eye = conf.add_columns(doc, [conf.aspect_for(doc, "visible", rib)])[0]
    plain = conf.add_rows(doc, 1)[0]
    conf.set_cell(doc, plain, eye, False)
    check(len(sim.study_bodies(study)) == 2, "D: the rib is in the study")
    sim.solve(study)
    conf.activate(doc, plain)
    check(sim.study_bodies(study) == [bar], "D: not where the configuration has none")
    check(sim.out_of_date(study), "D: the other configuration's results are out of date")
    found = sim.solve(study)
    # F L^3 / (3 E I), I = 20 x 10^3 / 12, E 210000 MPa: 0.0952 mm
    close(found["stats"]["displacement"]["max"], 0.0952, "D: the bar alone bends as it should", 5.0)
    App.closeDocument(doc.Name)


def shear_strain():
    """A bar pushed sideways at its end: the angle a right corner changes by is the shear stress
    divided by G = E / (2 (1 + nu)) at every node."""
    doc = App.newDocument("SimShearStrain")
    body = make_body(doc, Part.makeBox(40, 20, 10))
    study = study_of(doc, body)
    load(study, "force", [face(body, "x", 40)], magnitude=500, direction="vector", vector=[0, 1, 2])
    sim.solve(study)
    data = results.ResultData(study)
    youngs, nu, _density = props_of(study, body)
    for strain, stress in (("exy", "sxy"), ("eyz", "syz"), ("ezx", "szx")):
        g = youngs / (2.0 * (1.0 + nu))
        got, want = data.values(strain), data.values(stress) / g
        off = float(abs(got - want).max())
        check(
            off <= 0.01 * float(abs(want).max()) and float(abs(want).max()) > 0,
            "F: %s is %s / G" % (strain, stress),
            (off, float(abs(want).max())),
        )
    App.closeDocument(doc.Name)


def props_of(study, body):
    from Fission180Tests.headless.sim_extras_check import props

    return props(study, body)


def half_held_piece():
    """Two blocks in one body, the first fixed, the second only kept from going along Z: the
    pre-check says that this piece could still slide along X and Y; held at a second face and a
    third it may be solved."""
    doc = App.newDocument("SimHalfHeld")
    two = Part.makeCompound([Part.makeBox(20, 10, 10), Part.makeBox(20, 10, 10, V(40, 0, 0))])
    body = make_body(doc, two)

    def at(axis, value, x):
        return (
            body,
            one_face(
                body,
                lambda f: near(getattr(f.CenterOfMass, axis), value)
                and abs(f.CenterOfMass.x - x) <= 10.0 + 1e-6,
            ),
        )

    study = sim.create_study(doc)
    sim.add_item(study, "constraint", "fixed", [at("z", 0, 10)])

    def errors():
        return [text for level, text in sim.precheck(study) if level == "error" and "pieces" in text]

    check(any("held by nothing" in t for t in errors()), "G: nothing holds the second", errors())
    sim.add_item(study, "constraint", "frictionless", [at("z", 0, 50)])
    said = " ".join(errors())
    check(
        "one of them is not held enough" in said and "slide along X" in said and "slide along Y" in said,
        "G: held in part",
        said,
    )
    sim.add_item(study, "constraint", "frictionless", [at("y", 0, 50)])
    sim.add_item(study, "constraint", "frictionless", [at("x", 60, 60)])
    check(not errors(), "G: held at three faces it is enough", errors())
    App.closeDocument(doc.Name)


def main():
    for step in ONLY or (balance, out_of_balance, new_loads, basis_per_body, angle_follows, bearing_directions, remote_free, linear_elements, moves_far, of_a_configuration, glued_across_a_gap, shear_strain, half_held_piece):
        try:
            step()
        except Exception as exc:
            check(False, "%s ran" % step.__name__, "%s\n%s" % (exc, traceback.format_exc()))
    print("sim depth done %d" % _count[0], flush=True)
