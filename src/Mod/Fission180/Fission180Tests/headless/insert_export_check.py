# SPDX-License-Identifier: LGPL-2.1-or-later
"""Insert STEP's timeline, a canvas on a face in a moved component and the unit of a sketch's
DXF, in real FreeCAD without a window (insert / export hunt, 2026-12-18).

    freecadcmd -c "from Fission180Tests.headless import insert_export_check as c; c.main()"

  steps   two_parts.step inserted: the timeline holds its components and one Insert STEP
          step per body, not the imported shapes the bodies start from ("Body1 (imported)"
          was a step of its own); an imported shape of a design saved before (without the
          timeline note) is no step either
  canvas  the frame of the top face of a box in a component placed at (100, 0, 0) and
          turned 90 degrees: centred on the face as it stands in the design (85, 20, 10),
          not where it would be with the component at the origin (20, 15, 10); a canvas made
          there belongs to the component and moves with it
  dxf     Save As DXF of a 1 x 2 in rectangle: in an inch design the file counts in inches
          (its numbers 1 and 2, $INSUNITS 1; FreeCAD wrote 25.4 and 50.8 in mm whatever the
          design's units), read again it is 25.4 x 50.8 mm; in a mm design it stays in mm

Prints "[Fission 180] insert check ok|BAD <what>", then "[Fission 180] insert check done <n>".
"""

import os
import tempfile

import FreeCAD as App

V = App.Vector
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_count = [0]


def _say(ok, what):
    _count[0] += 1
    print("[Fission 180] insert check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def check_steps():
    from fission180 import exchange_core, step_import, timeline_ops

    doc = App.newDocument("InsertSteps")
    path = os.path.join(HERE, "fixtures", "two_parts.step")
    made = step_import.import_file(doc, path, exchange_core.INSERT)
    doc.recompute()
    found = [(o.Name, o.TypeId, o.Label) for o, _b in timeline_ops.steps(doc)]
    shapes = [f for f in found if f[1] == "Part::Feature"]
    _say(not shapes, "no imported shape is a step %s" % shapes)
    marked = [f for f in found if f[1] == "PartDesign::FeatureBase"]
    _say(len(marked) == len(made.bodies) == 2, "one Insert STEP step per body %s" % marked)
    # a design saved before: its imported shapes have no timeline note
    bases = [o for o in doc.Objects if o.Name.startswith("ImportedShape")]
    _say(len(bases) == 2, "two imported shapes %s" % [o.Label for o in bases])
    for base in bases:
        if "Fission180Timeline" in base.PropertiesList:
            base.removeProperty("Fission180Timeline")
    found = [(o.Name, o.TypeId) for o, _b in timeline_ops.steps(doc)]
    shapes = [f for f in found if f[1] == "Part::Feature"]
    _say(not shapes, "saved before: still no imported shape step %s" % shapes)
    App.closeDocument(doc.Name)


def check_canvas():
    from fission180 import components, insert

    doc = App.newDocument("CanvasFrame")
    part = components.new_component(doc, "Holder")
    part.Placement = App.Placement(V(100, 0, 0), App.Rotation(V(0, 0, 1), 90))
    body = components.new_body_in(doc, part)
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 30, 10
    doc.recompute()
    top = None
    for index, face in enumerate(box.Shape.Faces, 1):
        if face.normalAt(0, 0).z > 0.9:
            top = "Face%d" % index
    frame = insert.plane_frame((box, top))
    _say(
        (frame.Base - V(85, 20, 10)).Length < 1e-6,
        "the canvas sits on the face in the design (85, 20, 10): %s" % frame.Base,
    )
    normal = frame.Rotation.multVec(V(0, 0, 1))
    _say(abs(normal.z - 1) < 1e-9, "facing out of the part (up) %s" % normal)
    # the canvas belongs to the component and moves with it
    picture = os.path.join(HERE, "fixtures", "canvas.png")
    canvas = insert.make_canvas(doc, picture, (80, 40), frame, (52, 26), container=part)
    doc.recompute()
    _say(components.component_of(canvas) is part, "the canvas is in Holder")
    _say(
        (canvas.getGlobalPlacement().Base - V(85, 20, 10)).Length < 1e-6,
        "standing on the face %s" % canvas.getGlobalPlacement().Base,
    )
    _say(
        (insert.canvas_frame(canvas).Base - V(85, 20, 10)).Length < 1e-6,
        "its plane in the design %s" % insert.canvas_frame(canvas).Base,
    )
    part.Placement = App.Placement(V(150, 0, 0), part.Placement.Rotation)
    doc.recompute()
    _say(
        (canvas.getGlobalPlacement().Base - V(135, 20, 10)).Length < 1e-6,
        "Holder moved 50: the canvas with it %s" % canvas.getGlobalPlacement().Base,
    )
    App.closeDocument(doc.Name)


def check_dxf():
    import re

    import Part

    from fission180 import design_units, exchange, insert

    folder = tempfile.mkdtemp(prefix="fission180 dxf ")
    for schema, unit, code, size in ((3, "in", 1, (1.0, 2.0)), (0, "mm", 4, (25.4, 50.8))):
        doc = App.newDocument("Dxf%s" % unit)
        design_units.set_units(doc, schema)
        sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
        corners = [V(0, 0, 0), V(25.4, 0, 0), V(25.4, 50.8, 0), V(0, 50.8, 0)]
        for k in range(4):
            sketch.addGeometry(Part.LineSegment(corners[k], corners[(k + 1) % 4]))
        doc.recompute()
        App.setActiveDocument(doc.Name)
        path = exchange.export_dxf((sketch, ""), os.path.join(folder, "plate %s" % unit))
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        found = re.search(r"\$INSUNITS\s*\n\s*70\s*\n\s*(\d+)", text)
        _say(
            found is not None and int(found.group(1)) == code,
            "%s design: $INSUNITS %d (%s)" % (unit, code, found and found.group(1)),
        )
        entities = text[text.find("ENTITIES") :]
        found_x = re.findall(r"\n\s*1[01]\s*\n\s*(-?[\d.]+)", entities)
        numbers = sorted({round(float(v), 6) for v in found_x})
        _say(
            numbers == [0.0, size[0]],
            "%s design: X numbers 0 and %s in the file %s" % (unit, size[0], numbers),
        )
        edges = [e for _layer, found_edges in insert.read_curves(path) for e in found_edges]
        box = insert.curves_bounds(edges)
        _say(
            box is not None and abs(box[1][0] - 25.4) < 1e-6 and abs(box[1][1] - 50.8) < 1e-6,
            "%s design: read again 25.4 x 50.8 mm %s" % (unit, box),
        )
        App.closeDocument(doc.Name)
    design_units.set_units(App.newDocument("Back"), 0)


def main():
    for name, run in (("steps", check_steps), ("canvas", check_canvas), ("dxf", check_dxf)):
        try:
            run()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _say(False, "%s: %r" % (name, exc))
    print("[Fission 180] insert check done %d" % _count[0], flush=True)
