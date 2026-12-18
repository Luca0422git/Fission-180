# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch drawn on a wall of each kind of sheet metal step keeps its projected edges after
the rule's thickness is edited (FreeCAD freecadcmd, no window).

For each step kind (base, contour and edge flange, flange with corner reliefs, bend, hem,
join by bend, lofted flange, corner closure, fillet) a golden model is built, a sketch
is attached to every flat face of the step and every edge of that face is projected into
it (external geometry), then the rule's thickness goes from 1 to 1.5 and everything is
recomputed: the sketch must still be attached, without errors, with all its projected
edges. The flange steps' element names change between recomputes (26 of a mitred
flange's 90, FreeCAD's naming of Python steps), yet FreeCAD finds every reference again:
measured, so they keep their names (only the corner cuts, whose names did break a sketch,
have none; sheet_names_check).
Prints "sketch check OK/BAD ..." and "sketch check done N".
"""

import json
import os

MODELS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "golden", "models")
CASES = (
    ("base flange", "sheetmetal_base_flange_rect", "f1"),
    ("contour flange", "sheetmetal_contour_flange_l", "f1"),
    # (a contour flange drawn from a sheet edge is left out: its sketch starts at the
    # 1 mm plate's top corner, which a 1.5 mm rule moves off the edge, so the flange is
    # refused for that reason, as an unconstrained Fusion sketch would be, G)
    ("edge flange", "sheetmetal_edge_flange_l_bracket", "f2"),
    ("edge flange, mitred with reliefs", "sheetmetal_edge_flange_miter", "f2"),
    ("bend", "sheetmetal_smm_bend_center", "b1"),
    ("hem", "sheetmetal_smm_hem_open", "h1"),
    ("join by bend", "sheetmetal_smm_join_bend", "j1"),
    ("lofted flange", "sheetmetal_smm_lofted_brake", "l1"),
    ("corner closure", "sheetmetal_smm_corner_closure", "c1"),
    ("fillet", "sheetmetal_smm_fillet_chamfer", "r1"),
)


def _print(ok, text):
    print("sketch check %s %s" % ("OK" if ok else "BAD", text))
    return ok


def _errors(doc):
    bad = []
    for o in doc.Objects:
        state = list(getattr(o, "State", []))
        if "Invalid" in state or "Error" in state:
            bad.append(o.Label)
    return bad


def main():
    import FreeCAD as App

    from Fission180Tests.golden.builder import Builder
    from fission180 import sheetmetal

    done = 0
    for label, model, step_id in CASES:
        doc = App.newDocument("sketchcheck")
        try:
            with open(os.path.join(MODELS, model + ".json")) as handle:
                steps = json.load(handle)["steps"]
            b = Builder(doc)
            for step in steps:
                if step.get("op") != "check":
                    b.run(step)
            obj = b.objects[step_id]
            body = obj.getParentGeoFeatureGroup()
            faces = [
                "Face%d" % i
                for i, f in enumerate(obj.Shape.Faces, start=1)
                if f.Surface.__class__.__name__ == "Plane" and f.Area > 1.0
            ]
            sketches = []
            for face in faces:
                sketch = body.newObject("Sketcher::SketchObject", "WallSketch")
                sketch.AttachmentSupport = (obj, [face])
                sketch.MapMode = "FlatFace"
                for e in obj.Shape.getElement(face).Edges:
                    for i, other in enumerate(obj.Shape.Edges, start=1):
                        if other.isSame(e):
                            sketch.addExternal(obj.Name, "Edge%d" % i)
                            break
                sketches.append(sketch)
            doc.recompute()
            before = sum(len(k.ExternalGeo) - 2 for k in sketches)
            rule = dict(sheetmetal.rule_for_body(body))
            rule["thickness"] = "1.5"
            sheetmetal.save_rule(doc, rule)
            for o in doc.Objects:
                o.touch()
            doc.recompute()
            after = sum(len(k.ExternalGeo) - 2 for k in sketches)
            bad = _errors(doc)
            lost = []
            for k in sketches:
                lost += [sub for _o, subs in k.ExternalGeometry for sub in subs if "?" in sub]
                lost += [sub for sub in (k.AttachmentSupport[0][1] if k.AttachmentSupport else []) if "?" in sub]
            if lost:
                bad.append("lost %d: %s" % (len(lost), ", ".join(lost[:6])))
            done += 1
            _print(
                not bad and after == before,
                "%s: %d sketches, %d projected edges before, %d after a 1.5 mm rule; errors: %s"
                % (label, len(sketches), before, after, ", ".join(bad) or "none"),
            )
        except Exception as exc:
            _print(False, "%s: %s" % (label, exc))
        finally:
            App.closeDocument(doc.Name)
    print("sketch check done %d" % done)
