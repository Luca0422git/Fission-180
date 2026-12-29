# SPDX-License-Identifier: LGPL-2.1-or-later
"""What builds on a body with a step in error follows the body as it is without that step (2026-12-29).

FreeCAD leaves everything that depends on a failed step out of a recompute, and says so nowhere. The same design
is changed twice, once so that a rounding fails with the change, once without that rounding: every analysis, view,
picture and step made on the body must come out the same. Run by unit/test_red_step_users_freecad.py."""

import os
import struct
import tempfile
import traceback
import zlib

import FreeCAD as App
import Part

V = App.Vector
KEEP = {}


def bad(text):
    print("\nred step users BAD " + text, flush=True)


def picture():
    path = os.path.join(tempfile.mkdtemp(prefix="red_users_"), "dot.png")
    rows = b"".join(b"\0" + b"\xff\0\0" * 4 for _ in range(4))

    def part(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    with open(path, "wb") as out:
        out.write(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0)))
        out.write(part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b""))
    return path


def far_face(body):
    """Its flat face farthest along x."""
    faces = [(f.CenterOfMass.x, "Face%d" % (i + 1)) for i, f in enumerate(body.Shape.Faces) if abs(f.normalAt(0, 0).x) > 0.99]
    return max(faces)[1]


def design(name):
    from fission180 import analysis, decal, drawing, drawing_breakout, manufacture, section, surface_analysis as sa

    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Cover")
    block = body.newObject("PartDesign::AdditiveBox", "Block")
    block.Length, block.Width, block.Height = 20, 20, 20
    rounding = body.newObject("PartDesign::Fillet", "Rounding")
    rounding.Base, rounding.Radius = (block, ["Edge1"]), 1.0
    other = doc.addObject("Part::Box", "Other")
    other.Length = other.Width = other.Height = 10
    other.Placement.Base = V(15, 5, 5)
    doc.recompute()
    made = {"body": body, "block": block, "rounding": rounding, "other": other}
    made["interference"] = analysis.make_interference(doc, [body, other])
    made["centre"] = analysis.make_com(doc, [body])
    made["section"] = section.make(doc, (body, far_face(body)), {"distance": -3})
    for kind in sa.KINDS:
        one = made[kind] = sa.make(doc, kind)
        picks = {"bodies": [], "faces": [far_face(body)], "edges": ["Edge1"]}[sa.picks(kind)]
        sa.set_targets(one, [(body, picks)])
    cut = doc.addObject("Part::Cut", "Cutaway")
    cut.Base, cut.Tool = body, other
    made["cut"] = cut
    made["setup"] = manufacture.create_setup(doc, None, [body])
    try:
        made["decal"] = decal.make(body, far_face(body), V(20, 10, 10), KEEP.setdefault("picture", picture()), (4, 4))
    except Exception as exc:
        bad("no decal: %s" % exc)
    page = made["page"] = drawing.create_drawing(doc, [body])
    base = made["front"] = drawing.add_base_view(page, [body], 60, 60, "Front", scale=1.0)
    made["side"] = drawing.add_projected(base, "Right", 120, 60)
    doc.recompute()
    try:
        made["trimmed"] = drawing_breakout.add_breakout(made["side"], [(-4, -4), (4, -4), (4, 4), (-4, 4)], 5.0)
    except Exception as exc:
        print("no breakout: %s" % exc)
    doc.recompute()
    return doc, made


def box(shape):
    b = shape.BoundBox
    return [round(v, 3) for v in (b.XMin, b.XMax, b.YMin, b.YMax, b.ZMin, b.ZMax)]


def view_box(view):
    edges = view.getVisibleEdges(True)
    return box(Part.Compound(edges)) if edges else None


def facts(made):
    from fission180 import analysis, export, manufacture, mass_exact, section, surface_analysis as sa

    out = {"body": box(made["body"].Shape)}
    out["interference"] = [round(r[2], 3) for r in analysis.results(made["interference"])], analysis.problem(made["interference"])
    out["centre"] = round(made["centre"].Volume, 3), [round(v, 3) for v in made["centre"].Position]
    out["section"] = [round(v, 3) for v in made["section"].CutPlacement.Base], section.problem(made["section"])
    for kind in sa.KINDS:
        one = made[kind]
        out[kind] = one.Problem, [(o.Name, list(n)) for o, n in sa.targets(one)], [round(v, 3) for v in getattr(one, "PullVector", V())]
    out["cut"] = box(made["cut"].Shape), round(made["cut"].Shape.Volume, 3)
    if "decal" in made:
        out["decal"] = {
            p: str(getattr(made["decal"], p)) for p in made["decal"].PropertiesList
            if made["decal"].getTypeIdOfProperty(p) in ("App::PropertyVector", "App::PropertyPlacement", "App::PropertyString")
            and p not in ("Label", "Label2", "ExpressionEngine", "FaceRecord")
        }  # fmt: skip
    out["mass"] = round(mass_exact.volume(made["body"].Shape), 3)
    out["stock"] = [round(v, 3) for v in manufacture.frame(made["setup"]).stock_box]
    path = os.path.join(tempfile.mkdtemp(prefix="red_users_"), "body.step")
    export.export_step([made["body"]], path)
    out["step file"] = box(Part.read(path))
    for name in ("front", "side"):
        if name in made:
            out[name] = view_box(made[name])
    return out


def change(made, red):
    if red:
        made["rounding"].Radius = 1000.0
    made["block"].Length = 30
    from fission180 import timeline_ops

    doc = made["body"].Document
    doc.recompute()
    timeline_ops.settle(doc)  # (the window settles after every recompute, whoever started it)


def without(made):
    body, rounding = made["body"], made.pop("rounding")
    body.removeObject(rounding)
    body.Document.removeObject(rounding.Name)
    body.Tip = made["block"]


def held(name, red):
    """Where a block stands that is joined to the far side of the body."""
    from fission180 import timeline_ops
    from Fission180Tests.headless import mechanisms_check as m

    doc = App.newDocument(name)
    parts = []
    for label, at in (("Arm", 0), ("Block", 60)):
        part = doc.addObject("App::Part", label)
        body = doc.addObject("PartDesign::Body", label + "Body")
        part.addObject(body)
        cube = body.newObject("PartDesign::AdditiveBox", label + "Cube")
        cube.Length, cube.Width, cube.Height = 20, 20, 20
        part.Placement.Base = V(at, 0, 0)
        parts.append((part, body, cube))
    (arm, body, cube), (block, _body, _cube) = parts
    rounding = body.newObject("PartDesign::Fillet", "Rounding")
    rounding.Base, rounding.Radius = (cube, ["Edge1"]), 1.0
    doc.recompute()
    from fission180 import joints

    joints.ground(arm)
    m.joint(doc, "rigid", m.face(block, (-1, 0, 0)), m.face(arm, (1, 0, 0)))
    if red:
        rounding.Radius = 1000.0
    else:
        without({"body": body, "rounding": rounding, "block": cube})
    cube.Length = 30
    doc.recompute()
    timeline_ops.settle(doc)
    joints.repair_references(doc)  # (what the window does after a recompute: joints_ui.Watch)
    joints.follow_geometry(doc)
    return [round(v, 3) for v in block.Placement.Base]


def compare(later=lambda doc: None):
    """[what differs]."""
    doc, made = design("Red")
    before = facts(made)
    change(made, True)
    if "Invalid" not in made["rounding"].State:
        bad("the rounding did not fail")
    later(doc)
    got = facts(made)
    left = [o.Name for o in doc.Objects if "Touched" in o.State and "Invalid" not in o.State]
    plain, same = design("Plain")
    without(same)
    change(same, False)
    later(plain)
    want = facts(same)
    wrong = []
    for key in want:
        moved = "" if want[key] != before.get(key) else " (same as before the change)"
        if got.get(key) != want[key]:
            wrong.append(key)
            one, two = got.get(key), want[key]
            if isinstance(two, dict):
                one, two = ({k: v for k, v in x.items() if one.get(k) != two.get(k)} for x in (one, two))
            print("\nDIFF %s: %s, should be %s" % (key, one, two), flush=True)
        else:
            print("\nok %s%s" % (key, moved), flush=True)
    print("\nLEFT %s" % left, flush=True)
    return wrong, left


def main():
    from fission180 import timeline_ops

    timeline_ops.install_guard()
    if os.environ.get("RED_USERS_OFF"):  # (to see that this check notices it)
        from fission180 import left_out

        left_out.catch_up = lambda *_a: []
    try:
        wrong, left = compare()
        if wrong:
            bad("not worked out beside a red step: %s" % ", ".join(wrong))
        there, meant = held("HeldRed", True), held("HeldPlain", False)
        print("\njoined to the body: %s, should be %s" % (there, meant), flush=True)
        if there != meant or abs(meant[0] - 30) > 1e-6:
            bad("what is joined to a body with a red step does not follow it: %s, should be %s" % (there, meant))
        print("\nred step users done %d" % 1, flush=True)
    except Exception:
        bad(traceback.format_exc())
    os._exit(0)
