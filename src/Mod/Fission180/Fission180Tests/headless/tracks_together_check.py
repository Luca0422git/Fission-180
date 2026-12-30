# SPDX-License-Identifier: LGPL-2.1-or-later
"""The tracks together (2026-12-23): what one track makes, taken up by another. Lattices, configurations,
studies, drawings, parts by code and files in one design, through the AI connector's own tools in real FreeCAD
without a window. Run by Fission180Tests/unit/test_tracks_together_freecad.py, each case in a FreeCAD of its
own (TOGETHER_CASES). Prints "together ok|BAD <what>" and "together done <n>".

Volumes are worked out by hand; files are read back by FreeCAD's STEP reader or print_files_check's own."""

import json
import math
import os
import shutil
import tempfile

import FreeCAD as App
import Part

from Fission180Tests.headless import print_files_check as files

_count = [0]
_HOST = []


def _print(ok, what):
    _count[0] += 1
    print("\ntogether %s %s" % ("ok" if ok else "BAD", what), flush=True)


def near(a, b, share=1e-6):
    return abs(a - b) <= share * max(abs(a), abs(b), 1e-9)


def call(tool, **args):
    """(ok, text) of an AI tool, as an AI app would call it."""
    from fission180.ai import headless

    if not _HOST:
        _HOST.append(headless.HeadlessHost(allow_overwrite=True))
    answer = headless.call(tool, args, _HOST[0])
    return not answer["is_error"], answer["text"]


def must(tool, **args):
    ok, text = call(tool, **args)
    if not ok:
        raise RuntimeError("%s: %s" % (tool, text))
    return text


def step_volume(path):
    shape = Part.Shape()
    shape.read(path)
    return sum(s.Volume for s in shape.Solids)


def triangles(path):
    """Every triangle of a 3MF file, by the tests' own reader."""
    return [t for _name, part in files.read(path)[0] for t in part]


def check_lattice_off():
    """A lattice turned off gives its solid back: to the list of bodies, to every file, to a study and a
    drawing; by hand and by a configuration."""
    from fission180 import bodies, export, mesh

    folder = tempfile.mkdtemp()
    must("new_design", name="Block")
    must("set_parameter", parameters={"long": 40})
    must("primitive", kind="box", size=["long", 20, 10], name="Block")
    must("appearance", body="Block", color=[0.7, 0.1, 0.1])
    must("lattice", cell_size=8, solidity=20, refinement="low", name="Light")
    doc = App.ActiveDocument
    step = next(o for o in doc.Objects if getattr(o, "Fission180Type", "") == "Lattice")

    def there():
        return [b.Label for b in export.exportable_bodies(doc)]

    _print(there() == ["Light"], "with the lattice only it is exported: %s" % there())
    ok, text = call("export", format="step", path=os.path.join(folder, "no.step"))
    _print(not ok and "lattice" in text and "Convert Mesh" not in text, "no STEP of it, and why: %s" % text)
    text = must("inspect_design")
    _print('"mesh_bodies"' in text and "1 mesh body" in text, "inspect_design tells of it: %s" % text[:80])
    from fission180 import render

    must("appearance", body="Light", look="chrome")
    own = render.looks_of(step, None, 0)[0]["label"]
    must("undo")
    _print(own == "Chrome" and render.looks_of(step, None, 0)[0]["color"][0] > 0.6,
           "a look of its own, and without it the solid's: %s" % own)
    must("suppress_step", step=step.Name)
    _print(there() == ["Block"], "off: the solid is exported: %s" % there())
    _print(not mesh.mesh_bodies(doc), "off: no mesh body is left in the list")
    path = os.path.join(folder, "off.step")
    must("export", format="step", path=path)
    _print(near(step_volume(path), 8000), "its STEP: %.3f of 8000 mm3" % step_volume(path))
    must("undo")
    _print(there() == ["Light"], "undo: %s" % there())
    must("redo")
    _print(there() == ["Block"], "redo: %s" % there())
    must("suppress_step", step=step.Name, suppress=False)
    _print(there() == ["Light"], "on again: %s" % there())
    must("edit_step", step=step.Name, set={"Solidity": 30})
    _print(step.Solidity == 30, "edit_step changes it, by the names get_step shows")
    must("undo")

    # a table: two lengths with the lattice, one row of the solid part
    must("edit_configurations", action="create", name="40",
         columns=[{"kind": "parameter", "target": "long"}, {"kind": "suppress", "target": step.Name}])
    must("edit_configurations", action="add", name="60", values={"long": 60})
    text = must("list_configurations")
    column = next(c for c in ("Light: Suppress", "Volumetric Lattice 1: Suppress") if c in text)
    must("edit_configurations", action="add", name="60 solid", values={"long": 60, column: True})
    out = os.path.join(folder, "all")
    text = must("export_configurations", folder=out, format="STEP")
    made = sorted(os.listdir(out))
    _print(len(made) == 1 and near(step_volume(os.path.join(out, made[0])), 12000),
           "STEP of the table: the row of the solid part alone, 12000 mm3: %s" % made)
    must("export_configurations", folder=out, format="3MF")
    prints = {n: triangles(os.path.join(out, n)) for n in sorted(os.listdir(out)) if n.endswith(".3mf")}
    solid = [n for n, t in prints.items() if near(files.volume(t), 12000, 1e-4)]
    _print(len(prints) == 3 and len(solid) == 1 and "solid" in solid[0],
           "3MF of all three rows, the solid part in its own only: %s" % {
               n: round(files.volume(t)) for n, t in prints.items()})
    must("create_drawing", automatic=True, sheet="A4", configuration="60 solid")
    views = [v for v in doc.Objects if v.isDerivedFrom("TechDraw::DrawViewPart")
             and abs(abs(v.Direction.y) - 1) < 1e-6]  # (from the front)
    xs = [p.x / v.Scale for v in views for p in v.getVisibleVertexes()] or [0]
    _print(near(max(xs) - min(xs), 60, 1e-3), "a drawing of that row while the lattice shows: %.3f mm long" % (
        max(xs) - min(xs)))
    must("edit_configurations", action="activate", configuration="60 solid")
    must("create_study", type="modal")
    must("add_constraint", kind="fixed", on=[{"face": {"normal": [-1, 0, 0], "count": 1}}])
    _print('"can solve"' in must("precheck_study") or '"error"' not in must("precheck_study"),
           "a study takes the solid row")
    must("edit_configurations", action="activate", configuration="60")
    text = must("precheck_study")
    _print("Static Stress study only" in text and "suppress it" in text and "imported STL" not in text and "leaves out" not in text,
           "in the lattice's row it says what to do: %s" % text[-420:-120].replace("\n", " "))
    _print(bodies.is_shown(step), "and the lattice shows")
    App.closeDocument(doc.Name)
    shutil.rmtree(folder, ignore_errors=True)


FINS = """fins = param("fins", 9, min=2, max=20)
gap = (60 - fins * 1.5) / (fins - 1)
part = box(60, 50, 5)
fin = box(1.5, 50, 26).move(x=-58.5 / 2, z=4)
make(part + fin.repeat(fins, x=58.5 / (fins - 1)))
"""


def hottest(fins, watts=10.0, film=40.0, conductivity=167.0):
    """The foot of a heat sink of 60 x 50 x 5 mm with fins of 1.5 x 50 x 25 mm in air of 20 degrees, by the
    textbook's fin formula (efficiency tanh(mL)/mL, the tip as half a thickness more), the foot taken
    as equally warm all over."""
    m = math.sqrt(2 * film / (conductivity * 1.5e-3))
    long = (25 + 0.75) * 1e-3
    whole = fins * (2 * 50 * 25 + 2 * 1.5 * 25) + 60 * 50 + 2 * 5 * (60 + 50)
    on_fins = fins * (2 * 50 * 25.75 + 2 * 1.5 * 25)
    works = math.tanh(m * long) / (m * long) * on_fins + whole - on_fins
    return 20 + watts / (film * works * 1e-6)


def temperatures():
    text = must("study_results")
    data = json.loads(text[text.index("{"):])["results"]["temperature"]
    return data["min"], data["max"]


def check_fins():
    """A heat sink by code, its number of fins a configuration, and a heat study of it: the air has to reach
    the fins that come later (before: 13 fins came out hotter than 11, without a word)."""
    must("new_design", name="Sink")
    must("code_part", code=FINS, name="Heat sink")
    must("physical_material", material="aluminium_6061")
    must("edit_configurations", action="create", name="9", columns=[{"kind": "parameter", "target": "fins"}])
    for n in (5, 13):
        must("edit_configurations", action="add", name=str(n), values={"fins": n})
    must("create_study", type="thermal")
    must("add_load", kind="heat_source", magnitude=10, on=[{"face": {"normal": [0, 0, -1], "count": 1}}])
    must("add_load", kind="convection", options={"film": 40, "ambient": 20}, on=[{"body": "Code1"}])
    for n in (9, 5, 13):
        must("edit_configurations", action="activate", configuration=str(n))
        must("solve_study")
        low, high = temperatures()
        _print(low < hottest(n) and abs(high - hottest(n)) < 0.05 * (hottest(n) - 20),
               "%d fins: %.2f to %.2f degrees, by hand %.2f" % (n, low, high, hottest(n)))
    must("edit_step", step="Code1", set={"fins": 4})
    _print(near(App.ActiveDocument.getObject("Body").Shape.Volume, 60 * 50 * 5 + 4 * 1.5 * 50 * 25),
           "edit_step changes a program's value")
    must("undo")
    # the faces picked one by one: those that come later are not in it, and it says so
    must("edit_configurations", action="activate", configuration="9")
    must("create_study", type="thermal")
    must("add_load", kind="heat_source", magnitude=10, on=[{"face": {"normal": [0, 0, -1], "count": 1}}])
    must("add_load", kind="convection", options={"film": 40, "ambient": 20},
         on=[{"face": {"normal": n}} for n in ([1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1])])
    _print("more than when" not in must("precheck_study"), "faces picked: nothing to say at first")
    must("edit_configurations", action="activate", configuration="13")
    text = must("precheck_study")
    _print("16 faces more than when Convection 2" in text, "13 fins: it says that new ones are left out: %s" % (
        text[text.index("messages"):][:260].replace("\n", " ")))
    must("edit_configurations", action="activate", configuration="5")
    _print("more than when" not in must("precheck_study"), "fewer faces: nothing to say")
    App.closeDocument(App.ActiveDocument.Name)


def check_wavy():
    """A part by code with a rim of 8 waves and a round hole: plain FreeCAD's TechDraw shows the rim as a circle; the
    sheet must not call it one, and must still give the hole. Our own program shows the waves (core patch 80), and then
    nothing is said."""
    from fission180 import drawing

    must("new_design", name="Knob")
    must("code_part", name="Knob", code="""rim = polygon([((20 + cos(8 * a)) * cos(a), (20 + cos(8 * a)) * sin(a))
               for a in [i * 3.75 for i in range(96)]], smooth=True)
make(rim.extrude(10) - cylinder(8, 10))""")
    text = must("create_drawing", automatic=True, dimensions=True, sheet="A4")
    _print("\u23008" in text, "the hole's size is there: %s" % text[-420:-200])
    _print("\u230042" not in text and "R42" not in text and "R21" not in text, "the wavy rim gets no diameter")
    text = must("get_drawing")
    view = next(v for v in drawing.all_views(App.ActiveDocument.getObject("Drawing")) if v.Label == "Top View")
    rim = max(view.getVisibleEdges(), key=lambda edge: edge.Length)
    far = [math.hypot(p.x, p.y) / view.Scale for p in rim.discretize(200)]
    waves = abs(min(far) - 19) < 0.05 and abs(max(far) - 21) < 0.05
    _print(("the part's outline is wavy" in text) != waves,
           "it says that the view shows it wrong, or the view shows the waves: %.2f to %.2f" % (min(far), max(far)))
    App.closeDocument(App.ActiveDocument.Name)


def check_snaps():
    """An enclosure of 100 x 60 x 30 mm with a lid on snap hooks and vents by code: a hook that only touches the wall is
    told of; hooks placed by a formula follow the box; those placed by numbers say when they lose it."""
    vents = "make(slot(30, 2.5).turn(90).extrude(4).move(x=-20, z=27).repeat(9, x=5))"
    must("run_steps", steps=[
        {"tool": "new_design", "args": {"name": "Case"}},
        {"tool": "set_parameter", "args": {"parameters": {"wide": 60, "wall": 2}}},
        {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"center_rect": [0, 0, 100, "wide"]}]}},
        {"tool": "extrude", "args": {"profile": "$3", "distance": 28, "operation": "new_body", "name": "Box"}},
        {"tool": "shell", "args": {"faces": {"normal": [0, 0, 1], "count": 1}, "thickness": "wall", "body": "Box"}},
        {"tool": "create_sketch", "args": {"plane": "XY", "offset": 28,
                                           "geometry": [{"center_rect": [0, 0, 100, "wide"]}]}},
        {"tool": "extrude", "args": {"profile": "$6", "distance": 2, "operation": "new_body", "name": "Lid"}},
        {"tool": "code_part", "args": {"name": "Vents", "operation": "cut", "body": "Lid", "code": vents}}])
    doc = App.ActiveDocument

    def volume(label):
        return next(b for b in doc.Objects if b.TypeId == "PartDesign::Body" and b.Label == label).Shape.Volume

    empty = 100 * 60 * 28 - 96 * 56 * 26
    slots = 9 * 2 * (27.5 * 2.5 + math.pi * 1.25 ** 2)
    _print(near(volume("Box"), empty) and near(volume("Lid"), 12000 - slots), "box and vented lid by hand")
    snap = dict(offset=28, hook_body="Lid", groove_body="Box", rotation="independent", angles=[90, -90], name="Snaps")
    text = must("snap_fit", points=[[0, 27], [0, -27]], **snap)
    _print("does not hold" in text and "0.9 mm toward the wall" in text, "a catch that only touches: %s" % text[-190:])
    must("undo")
    text = must("snap_fit", points=[[0, "wide/2 - wall - 0.1"], [0, "-(wide/2 - wall - 0.1)"]], **snap)
    grooves = empty - volume("Box")
    _print("does not hold" not in text and grooves > 40, "at the wall it holds: grooves of %.1f mm3" % grooves)
    text = must("set_parameter", name="wide", value=70)
    wider = 100 * 70 * 28 - 96 * 66 * 26
    _print(near(wider - volume("Box"), grooves, 1e-4) and "Look at" not in text, "a wider box: the hooks went along")
    must("set_parameter", name="wide", value=60)
    must("delete_step", steps=["SnapFit1"])
    must("snap_fit", points=[[0, 27.9], [0, -27.9]], **snap)
    text = must("set_parameter", name="wide", value=70)
    _print("Look at" in text and "found nothing of this body" in text, "hooks by numbers: the answer says it: %s" % (
        text[text.index("Look at"):][:110] if "Look at" in text else text))
    App.closeDocument(doc.Name)


def check_halves():
    """A drawing of a sculpted body split in two, from above. Seen exactly from above FreeCAD never finished with these
    two (drawing_sight.py): without the repair this case runs into the test's time limit."""
    import gzip
    import tempfile

    import Part
    import TechDraw

    from fission180 import drawing_sight

    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with gzip.open(os.path.join(here, "fixtures", "two_sculpted_halves.brep.gz")) as packed:
        path = os.path.join(tempfile.mkdtemp(), "halves.brep")
        with open(path, "wb") as plain:
            plain.write(packed.read())
    both = Part.Shape()
    both.read(path)
    doc, parts = App.newDocument("Halves"), []
    for solid in both.Solids:
        parts.append(doc.addObject("Part::Feature", "Half"))
        parts[-1].Shape = solid
    above, front = ((0, 0, 1), (1, 0, 0)), ((0, -1, 0), (1, 0, 0))
    way = drawing_sight.look(parts, *above)
    _print(0 < (way - App.Vector(0, 0, 1)).Length < 1e-5, "two halves from above: a hair beside it")
    _print(tuple(drawing_sight.look(parts, *front)) == front[0] and tuple(drawing_sight.look(parts[:1], *above)) == above[0],
           "from the front, and one half alone: exactly there")
    boxes = [doc.addObject("Part::Box", "Box") for _ in range(2)]
    boxes[1].Placement.Base.z = 10
    doc.recompute()
    _print(tuple(drawing_sight.look(boxes, *above)) == above[0], "two boxes on each other: exactly from above")
    xs = [v.Point.x for x in TechDraw.projectEx(both, way) for v in x.Vertexes]
    _print(len(xs) > 20 and max(abs(x) for x in xs) < 70.01, "their lines are there: %d ends, %.3f to %.3f mm" % (
        len(xs), min(xs), max(xs)))
    App.closeDocument(doc.Name)


CASES = {"halves": check_halves, "snaps": check_snaps, "wavy": check_wavy, "lattice_off": check_lattice_off, "fins": check_fins}


def main(names=None):
    for name in names or os.environ.get("TOGETHER_CASES", "").split() or CASES:
        print("\ntogether start %s" % name, flush=True)
        try:
            CASES[name]()
        except Exception:
            import traceback

            _print(False, "%s: %s" % (name, traceback.format_exc().replace("\n", " | ")))
    print("\ntogether done %d" % _count[0], flush=True)
