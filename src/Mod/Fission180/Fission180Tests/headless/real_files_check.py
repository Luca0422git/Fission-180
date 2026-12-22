# SPDX-License-Identifier: LGPL-2.1-or-later
"""Files other programs wrote (fixtures/exchange: ezdxf, lib3mf, trimesh, the OCCT of CadQuery),
brought in at the size they have, in real FreeCAD without a window.

    freecadcmd -c "from Fission180Tests.headless import real_files_check as c; c.main()"

  dxf    every layer of ezdxf_layers.dxf (text and binary; dxf_read_cases.SIZES, in inches): its
         curves' box and number; the same through the sketch geometry Insert DXF makes
  svg    a 30 x 20 mm rectangle written as mm, as cm, as pixels, and in an SVG whose width is
         "100%" (it came in 100 times too big; one in cm 100 times too small)
  cad    a 50.8 x 25.4 x 12.7 mm box as STEP in inches and in cm, as IGES in inches and in metres
  mesh   lib3mf's 3MF in inches with two copies of an object, trimesh's 3MF of two boxes

Prints "[Fission 180] real files ok|BAD <what>", then "[Fission 180] real files done <n>".
"""

import os
import tempfile

import FreeCAD as App

from Fission180Tests.fixtures.dxf_read_cases import SIZES

FIXTURES = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures", "exchange"
)
_count = [0]


def _say(ok, what):
    _count[0] += 1
    print("[Fission 180] real files %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _near(found, want, tol=2e-3):
    return len(found) == len(want) and all(abs(a - b) <= tol for a, b in zip(found, want))


def _box(edges):
    box = App.BoundBox()
    for edge in edges:
        box.add(edge.optimalBoundingBox(False))
    return (box.XMin, box.YMin, box.XMax, box.YMax)


def check_dxf():
    from fission180 import insert

    for name in ("ezdxf_layers.dxf", "ezdxf_layers_binary.dxf"):
        path, notes = os.path.join(FIXTURES, name), {}
        _say(insert.dxf_file_unit(path) == 25.4, "dxf: %s is in inches" % name)
        layers = dict(insert.read_curves(path, notes))
        _say(sorted(layers) == sorted(SIZES), "dxf: the layers of %s" % name)
        for layer, (want, count) in SIZES.items():
            edges = layers.get(layer, [])
            want = [v * 25.4 for v in want]
            _say(_near(_box(edges), want) and len(edges) == count, "dxf: %s %s" % (layer, _box(edges)))
            made = [g.toShape() for g in insert.curves_to_geometry(edges)]
            _say(_near(_box(made), want) and len(made) == count, "dxf: %s in a sketch" % layer)
        _say(notes.get("unsupported") == {"HATCH": 1}, "dxf: the hatch is said %s" % notes)
        _say((notes["texts"], notes["points"]) == (1, 1), "dxf: and the text and the point")


SVG = '<svg xmlns="http://www.w3.org/2000/svg" %s><rect x="%s" y="%s" width="%s" height="%s"/></svg>'


def check_svg():
    from fission180 import insert

    px = 96 / 25.4
    folder = tempfile.mkdtemp(prefix="fission180-svg-")
    page = 'width="100mm" height="100mm" viewBox="0 0 100 100"'
    whole = 'width="100%%" height="100%%" viewBox="0 0 %r %r"' % (100 * px, 100 * px)
    for name, head, sizes in (
        ("millimetres", page, (5, 5, 30, 20)),
        ("pixels", "", (5 * px, 5 * px, 30 * px, 20 * px)),
        ("centimetres", "", ("0.5cm", "0.5cm", "3cm", "2cm")),
        ("100 percent", whole, (5 * px, 5 * px, 30 * px, 20 * px)),
    ):
        path = os.path.join(folder, name + ".svg")
        with open(path, "w") as handle:
            handle.write(SVG % ((head,) + sizes))
        edges = [e for _layer, found in insert.read_curves(path) for e in found]
        x0, y0, x1, y1 = _box(edges)
        _say(_near((x1 - x0, y1 - y0), (30, 20), 0.01), "svg: %s: %s x %s" % (name, x1 - x0, y1 - y0))


def check_cad():
    from fission180 import exchange_core, step_import

    for name in ("occt_inch.step", "occt_cm.step", "occt_inch.igs", "occt_m.igs"):
        doc = App.newDocument("In")
        made = step_import.import_file(doc, os.path.join(FIXTURES, name), exchange_core.INSERT)
        shape = made.bodies[0].Shape
        b = shape.optimalBoundingBox(False)
        found = (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)
        ok = len(made.bodies) == 1 and _near(found, (10, 0, 0, 60.8, 25.4, 12.7))
        _say(ok and _near([shape.Volume], [50.8 * 25.4 * 12.7], 0.1), "cad: %s %s" % (name, found))
        App.closeDocument(doc.Name)


def check_mesh():
    from fission180 import insert

    inch = 25.4
    for name, unit, want, volume in (
        (
            "lib3mf_inch.3mf",
            "Inch",
            (-10.5 * inch, 4 * inch, -1.5 * inch, 10.5 * inch, 6 * inch, 1.5 * inch),
            12 * inch**3,
        ),
        ("trimesh_two.3mf", "Millimeter", (-5, -15, -20, 60, 15, 20), 25000),
    ):
        path = os.path.join(FIXTURES, name)
        mesh = insert.read_mesh(path)
        found = insert.mesh_file_unit(path)
        body = insert.make_mesh_body(App.newDocument("Mesh"), mesh, path, found or "Millimeter")
        b = body.Mesh.BoundBox
        box = (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)
        ok = found == unit and _near(box, want, 0.01) and _near([body.Mesh.Volume / volume], [1], 1e-4)
        _say(ok, "mesh: %s %s %s %s" % (name, found, box, body.Mesh.Volume))
        App.closeDocument(body.Document.Name)


def main():
    for check in (check_dxf, check_svg, check_cad, check_mesh):
        try:
            check()
        except Exception:
            import traceback

            _say(False, "%s stopped: %s" % (check.__name__, traceback.format_exc()))
    print("[Fission 180] real files done %d" % _count[0], flush=True)
