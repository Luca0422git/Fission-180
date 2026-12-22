# SPDX-License-Identifier: LGPL-2.1-or-later
"""FBX, USD and SAT in and out of a design, in real FreeCAD without a window (gap G-65).

    freecadcmd -c "from Fission180Tests.headless import exchange_formats_check as c; c.main()"

  in      blender_parts.fbx / .usdc and pixar_assembly.usdz (fixtures/exchange, made by Blender
          and Pixar's library): Insert Mesh's reader gives the size in mm whatever the file's unit
          and up axis, and File > Open's kinds take them
  out     a 40 x 20 x 10 plate with a 10 mm hole beside an L-shaped body, written as FBX, USDZ and
          USDA, one file or one per body, read again: the same size and volume
  sat     the L-shaped body with a square hole through it and a hollow box: written, inserted
          again: solids of the same volume; the plate with the round hole is refused by name and
          leaves no file, and a SAT with a cone surface is refused in words
  ai      the AI tools take and write them; a DWG without a converter is refused in words

Prints "[Fission 180] formats check ok|BAD <what>", then "[Fission 180] formats check done <n>".
"""

import os
import tempfile

import FreeCAD as App
import Part

V = App.Vector
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(HERE, "fixtures", "exchange")
_count = [0]


def _say(ok, what):
    _count[0] += 1
    print("[Fission 180] formats check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _near(a, b, part=1e-4):
    return abs(a - b) <= part * max(1.0, abs(b))


def _mesh(path):
    """(low corner, high corner, volume) in mm of a file as Insert Mesh brings it in."""
    from fission180 import insert

    doc = App.newDocument("In")
    try:
        mesh = insert.read_mesh(path)
        unit = insert.mesh_file_unit(path)
        body = insert.make_mesh_body(doc, mesh, path, unit)
        box = body.Mesh.BoundBox
        return (
            (box.XMin, box.YMin, box.ZMin),
            (box.XMax, box.YMax, box.ZMax),
            body.Mesh.Volume,
            unit,
        )
    finally:
        App.closeDocument(doc.Name)


def _same(found, low, high, volume):
    ok = all(abs(a - b) < 2e-2 for a, b in zip(found[0] + found[1], low + high))
    return ok and _near(found[2], volume, 2e-3)


def check_in():
    from fission180 import exchange_core

    blender = (-55.0, -10.0, -20.0), (115.0, 10.0, 505.0), 25000.0
    inch = 25.4
    pixar = (0.0, 0.0, -inch), (12 * inch, 12 * inch, 3 * inch), 45 * inch**3
    for name, want, unit in (
        ("blender_parts.fbx", blender, "Centimeter"),
        ("blender_parts.usda", blender, "Meter"),
        ("blender_parts.usdc", blender, "Meter"),
        ("pixar_assembly.usdz", pixar, "Inch"),
    ):
        path = os.path.join(FIXTURES, name)
        found = _mesh(path)
        _say(_same(found, *want) and found[3] == unit, "in: %s %s" % (name, found))
        _say(exchange_core.file_kind(path) == "mesh", "in: File > Open takes %s" % name)
    from fission180 import insert

    insert.read_mesh(os.path.join(FIXTURES, "pixar_assembly.usdz"))
    _say("1 Sphere" in insert.READ_NOTE["text"], "in: what is left out is said")
    folder = tempfile.mkdtemp(prefix="fission180-formats-")
    for name in ("broken.fbx", "broken.usdz"):
        path = os.path.join(folder, name)
        with open(path, "wb") as handle:
            handle.write(b"PK\x03\x04 nothing")
        try:
            insert.read_mesh(path)
            _say(False, "in: %s was read" % name)
        except insert.InsertError as exc:
            _say("could not be read" in str(exc), "in: %s: %s" % (name, exc))


def _body(doc, name, shape):
    body = doc.addObject("PartDesign::Body", name)
    base = doc.addObject("Part::Feature", name + "Shape")
    base.Shape = shape
    feature = body.newObject("PartDesign::FeatureBase", name + "Base")
    feature.BaseFeature = base
    body.Tip = feature
    doc.recompute()
    return body


def _design():
    doc = App.newDocument("Formats")
    plate = Part.makeBox(40, 20, 10).cut(Part.makeCylinder(5, 10, V(20, 10, 0)))
    corners = [(0, 0), (30, 0), (30, 10), (10, 10), (10, 30), (0, 30), (0, 0)]
    ell = Part.Face(Part.makePolygon([V(x + 100, y, 0) for x, y in corners])).extrude(V(0, 0, 10))
    ell = ell.cut(Part.makeBox(4, 4, 10, V(103, 3, 0)))  # 500 * 10 - 160 = 4840
    hollow = Part.makeBox(20, 20, 20, V(0, 0, 50)).cut(Part.makeBox(10, 10, 10, V(5, 5, 55)))
    return doc, _body(doc, "Plate", plate), _body(doc, "Ell", ell), _body(doc, "Hollow", hollow)


def check_out(folder):
    from fission180 import export

    doc, plate, ell, _hollow = _design()
    want = plate.Shape.Volume + ell.Shape.Volume
    for fmt, unit in (
        ("FBX", "Millimeter"), ("FBX", "Inch"), ("USDZ", "Millimeter"), ("USDA", "Millimeter"),
    ):  # fmt: skip
        path = os.path.join(folder, "Two" + export.extension_of(fmt))
        written = export.export_mesh_files(doc, [plate, ell], fmt, path, level="High", unit=unit)
        found = _mesh(written[0][0])
        ok = _same(found, (0.0, 0.0, 0.0), (130.0, 30.0, 10.0), want)
        _say(ok, "out: %s in %s: %s, wanted %.1f" % (fmt, unit, found, want))
        written = export.export_mesh_files(doc, [plate, ell], fmt, path, unit=unit, per_body=True)
        ok = len(written) == 2 and _near(_mesh(written[1][0])[2], 4840)
        _say(ok, "out: %s one file per body: %s" % (fmt, written))
    App.closeDocument(doc.Name)


def check_sat(folder):
    from fission180 import exchange, exchange_core, step_import

    doc, plate, ell, hollow = _design()
    path = os.path.join(folder, "flat.sat")
    exchange.export_cad(doc, "sat", path, "bodies", chosen=[ell, hollow])
    again = App.newDocument("Again")
    made = step_import.import_file(again, path, exchange_core.INSERT)
    volumes = [b.Shape.Volume for b in made.bodies]
    _say(len(volumes) == 2 and _near(volumes[0], 4840) and _near(volumes[1], 7000), "sat: %s" % volumes)
    ok = all(b.Shape.isValid() and len(b.Shape.Solids) == 1 for b in made.bodies)
    _say(ok, "sat: whole solids")
    box = made.bodies[0].Shape.BoundBox
    _say(_near(box.XMin, 100) and _near(box.XMax, 130) and _near(box.ZMax, 10), "sat: in place")
    App.closeDocument(again.Name)
    path = os.path.join(folder, "round.sat")
    try:
        exchange.export_cad(doc, "sat", path, "design")
        _say(False, "sat: the plate with the round hole was written")
    except exchange_core.ExchangeError as exc:
        _say("Plate" in str(exc) and "STEP" in str(exc), "sat: %s" % exc)
    _say(not os.path.exists(path), "sat: no file is left of it")
    with open(os.path.join(folder, "flat.sat")) as handle:
        text = handle.read().replace("plane-surface", "cone-surface", 1)
    path = os.path.join(folder, "cone.sat")
    with open(path, "w") as handle:
        handle.write(text)
    try:
        step_import.read_tree(path)
        _say(False, "sat: a cone was read")
    except exchange_core.ExchangeError as exc:
        _say("cylinders or cones" in str(exc), "sat: %s" % exc)
    App.closeDocument(doc.Name)


def check_report():
    from fission180 import export_report

    doc, plate, ell, _hollow = _design()
    for fmt in ("FBX", "USDA", "SAT"):
        keys = [e["key"] for e in export_report.losses(doc, None, fmt)]
        _say("looks" not in keys or fmt == "SAT", "report: %s %s" % (fmt, keys))
        _say(("names" in keys) == (fmt == "SAT"), "report: the names, %s" % fmt)
    App.closeDocument(doc.Name)


def check_ai(folder):
    """The AI tools import_file and export (as fission180-cli convert uses them)."""
    from fission180.ai import headless

    host = headless.HeadlessHost()
    source = os.path.join(FIXTURES, "blender_parts.fbx")
    for name in ("usda", "fbx", "usdz"):
        doc = App.newDocument("Ai")
        answer = headless.call("import_file", {"path": source}, host)
        _say(not answer["is_error"], "ai: import_file %s" % answer["text"][:80])
        target = os.path.join(folder, "ai." + name)
        answer = headless.call("export", {"format": name, "path": target}, host)
        ok = not answer["is_error"] and os.path.isfile(target)
        _say(ok and _near(_mesh(target)[2], 25000, 1e-3), "ai: export %s" % answer["text"][:80])
        App.closeDocument(doc.Name)
        source = target
    flat = os.path.join(folder, "flat.sat")  # (check_sat wrote it)
    answer = headless.convert(flat, os.path.join(folder, "ai.sat"))
    _say(not answer["is_error"], "ai: SAT to SAT: %s" % answer["text"][:80])
    with open(os.path.join(folder, "a.dwg"), "w") as handle:
        handle.write("AC1015")
    from fission180 import dwg

    dwg._usual_places, was = (lambda: []), dwg._usual_places
    try:
        answer = headless.call(
            "import_file", {"path": os.path.join(folder, "a.dwg")}, headless.HeadlessHost()
        )
    finally:
        dwg._usual_places = was
    _say(answer["is_error"] and "free program" in answer["text"], "ai: DWG: %s" % answer["text"][:160])


def main():
    folder = tempfile.mkdtemp(prefix="fission180-formats-")
    checks = [check_in, lambda: check_out(folder), lambda: check_sat(folder), check_report]
    for check in checks + [lambda: check_ai(folder)]:
        try:
            check()
        except Exception:
            import traceback

            _say(False, "stopped: %s" % traceback.format_exc())
    print("[Fission 180] formats check done %d" % _count[0], flush=True)
