# SPDX-License-Identifier: LGPL-2.1-or-later
"""Bodies a Combine used up (Keep Tools off) are gone from the design, as in Fusion: not
listed, counted, drawn, exported or inserted, and nothing shows them again; they come back
when the Combine is rolled back, suppressed, deleted or keeps its tools (fission180/bodies.py
unlisted, present_bodies, solid_bodies, keep_hidden). In real FreeCAD without a window; run by
Fission180Tests/unit/test_combine_used_up_freecad.py. Prints "used up check BAD <what>" for
every failed check and "used up check done <n>" at the end.

The design: Body1 = -20..20 x -15..15 x 10, Body2 = 10..50 (overlaps Body1), Body3 = 70..100
(apart). Combine Join: Body1 + Body2, Body2 used up. A component holding Body1 and Body2, cut
by a Combine, then copied (Paste New): the copy has no Body2 either. MESH > Combine: two mesh
boxes joined. Body names (bodies.named, the AI's ids): a used-up body is found only to edit
the Combine that used it up. Sheet metal bodies. Show All (show_all.py): bodies and components
come back, not a used-up body nor the steps, sketches and origin inside.
"""

import os
import tempfile

import FreeCAD as App

_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("used up check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def main():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    for case in (
        case_solid_bodies,
        case_component_copy,
        case_mesh_combine,
        case_names,
        case_sheet_metal,
        case_show_all,
    ):
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
    print("used up check done %d" % _count[0], flush=True)


def _box_body(doc, label, x0, x1):
    from fission180 import bodies

    body = bodies.new_body(doc, label)
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = x1 - x0, 30, 10
    box.Placement = App.Placement(App.Vector(x0, -15, 0), App.Rotation())
    body.Tip = box
    doc.recompute()
    return body


def _names(found):
    return [b.Label for b in found]


def _unlisted(doc):
    from fission180 import bodies

    try:
        return sorted(doc.getObject(n).Label for n in bodies.unlisted(doc))
    except Exception as exc:
        return "raised %s: %s" % (type(exc).__name__, exc)


def _same(where, what, got, want):
    """One check that `got()` (labels) is `want`; an error in it is a failed check."""
    try:
        found = got()
    except Exception as exc:
        found = "raised %s: %s" % (type(exc).__name__, exc)
    _print(found == want, "%s: %s %s" % (where, what, found))


def _lists(doc, where, want):
    """Every list of the design's bodies agrees: `want` (labels) are there, nothing else."""
    from fission180 import bodies, design_insert, drawing, export

    _same(where, "present_bodies", lambda: _names(bodies.present_bodies(doc)), want)
    _same(where, "solid_bodies", lambda: _names(bodies.solid_bodies(doc)), want)
    drawn = lambda: _names(drawing.sources_for(doc, "Full Assembly"))  # noqa: E731
    _same(where, "a Full Assembly drawing shows", drawn, want)
    rows = lambda: [r["PartNumber"] for r in drawing.core.parts_rows(drawing.components_of(drawing.sources_for(doc, "Full Assembly")))]  # noqa: E731
    _same(where, "its parts list's rows", rows, want)
    every = [b.Name for b in bodies.list_bodies(doc)]
    chosen = lambda: _names(export.exportable_bodies(doc, names=every, meshes=False))  # noqa: E731
    _same(where, "Export takes", chosen, want)
    _same(where, "inserting the design brings", lambda: _names(design_insert.source_bodies(doc)), want)
    _same(where, "the AI's get_design lists", _ai_bodies, want)


def _ai_bodies():
    import json

    from fission180.ai import headless

    answer = headless.call("get_design", {}, headless.HeadlessHost())
    if answer.get("is_error"):
        return "error: %s" % answer.get("text")
    text = answer["text"]
    data = json.loads(text[text.index("{") :])
    labels = [row.get("label") for row in data.get("bodies", [])]
    labels += [row.get("label") for row in data.get("empty_or_surface_bodies", [])]
    return labels


def case_solid_bodies():
    from fission180 import bodies, combine

    doc = App.newDocument("UsedUpCheck")
    doc.UndoMode = 1
    b1 = _box_body(doc, "Body1", -20, 20)
    b2 = _box_body(doc, "Body2", 10, 50)
    b3 = _box_body(doc, "Body3", 70, 100)
    doc.openTransaction("Combine")
    feature = combine.build({"target": b1, "tools": [b2], "operation": "join"})
    doc.commitTransaction()
    doc.recompute()
    _print(abs(b1.Shape.Volume - 21000) < 1e-6, "Join: Body1 = %.3f (21000)" % b1.Shape.Volume)
    _print(_unlisted(doc) == ["Body2"], "Body2 is used up: %s" % _unlisted(doc))
    _lists(doc, "after the Combine", ["Body1", "Body3"])

    # a dialog open: the bodies its own steps use up stay listed, the others stay out
    bodies.pause(doc, own=lambda: [feature])
    _print(_unlisted(doc) == [], "editing the Combine: Body2 listed (%s)" % _unlisted(doc))
    bodies.pause(doc, own=lambda: [])
    _print(_unlisted(doc) == ["Body2"], "another dialog open: Body2 not listed (%s)" % _unlisted(doc))
    bodies.pause(doc)
    _print(_unlisted(doc) == ["Body2"], "a dialog that names no steps: Body2 not listed (%s)" % _unlisted(doc))
    b2.Visibility = True
    _print(bodies.keep_hidden(doc) == [], "nothing is hidden while a dialog is open")
    bodies.resume(doc)
    _print(_unlisted(doc) == ["Body2"], "dialog closed: Body2 not listed (%s)" % _unlisted(doc))

    # shown by anything (Show All): hidden again
    b2.Visibility = True
    hidden = bodies.keep_hidden(doc)
    _print(hidden == [b2.Name] and not b2.Visibility, "a shown used-up body is hidden again (%s)" % hidden)
    _print(bodies.keep_hidden(doc) == [], "nothing more to hide")
    b3.Visibility = False
    _print(bodies.keep_hidden(doc) == [] and not b3.Visibility, "a body hidden by hand is left alone")
    b3.Visibility = True

    # the history marker before the Combine: Body2 exists there
    b1.Tip = feature.BaseFeature
    doc.recompute()
    _print(_unlisted(doc) == [], "rolled back: Body2 listed (%s)" % _unlisted(doc))
    _lists(doc, "rolled back", ["Body1", "Body2", "Body3"])
    b1.Tip = feature
    doc.recompute()
    _print(_unlisted(doc) == ["Body2"], "at the end again: Body2 not listed (%s)" % _unlisted(doc))

    # suppressed, Keep Tools
    bodies.add_prop(feature, "App::PropertyBool", "Fission180Suppressed", "Base")
    feature.Fission180Suppressed = True
    _print(_unlisted(doc) == [], "suppressed: Body2 listed (%s)" % _unlisted(doc))
    feature.Fission180Suppressed = False
    feature.KeepTools = True
    doc.recompute()
    _print(_unlisted(doc) == [], "Keep Tools: Body2 listed (%s)" % _unlisted(doc))
    _lists(doc, "Keep Tools", ["Body1", "Body2", "Body3"])
    feature.KeepTools = False
    doc.recompute()
    _print(_unlisted(doc) == ["Body2"], "Keep Tools off: Body2 not listed (%s)" % _unlisted(doc))

    # deleted, then undone
    name = feature.Name
    doc.openTransaction("Delete")
    bodies.remove_step(feature)
    doc.commitTransaction()
    doc.recompute()
    _print(_unlisted(doc) == [], "Combine deleted: Body2 listed (%s)" % _unlisted(doc))
    doc.undo()
    doc.recompute()
    back = doc.getObject(name)
    _print(back is not None and _unlisted(doc) == ["Body2"], "undo: Body2 not listed (%s)" % _unlisted(doc))

    # saved and opened again (a design saved by an earlier Fission 180 is the same file: the
    # Combine's properties did not change): Body2 stays out
    path = os.path.join(tempfile.mkdtemp(), "used_up_check.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    App.setActiveDocument(doc.Name)
    doc.recompute()
    _print(_unlisted(doc) == ["Body2"], "opened again: Body2 not listed (%s)" % _unlisted(doc))
    _lists(doc, "opened again", ["Body1", "Body3"])
    App.closeDocument(doc.Name)


def case_component_copy():
    from fission180 import bodies, combine, components, instances

    doc = App.newDocument("UsedUpCopy")
    part = components.new_component(doc)
    part.Label = "Bracket"
    made = []
    for label, x0, x1 in (("Body1", -20, 20), ("Body2", 10, 50)):
        body = components.new_body_in(doc, part, label)
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = x1 - x0, 30, 10
        box.Placement = App.Placement(App.Vector(x0, -15, 0), App.Rotation())
        body.Tip = box
        made.append(body)
    doc.recompute()
    b1, b2 = made
    feature = combine.build({"target": b1, "tools": [b2], "operation": "cut"})
    doc.recompute()
    copy = instances.make_instance(part)
    doc.recompute()
    pairs = instances.copy_features(copy)
    of_tool = [body for f, body in pairs if f.Source is b2]
    of_target = [body for f, body in pairs if f.Source is b1]
    gone = bodies.unlisted(doc)
    _print(len(of_tool) == 1 and of_tool[0].Name in gone, "the copy's Body2 is used up with Body2")
    _print(len(of_target) == 1 and of_target[0].Name not in gone, "the copy's Body1 is not")
    volumes = sorted(round(b.Shape.Volume, 3) for b in bodies.solid_bodies(doc))
    _print(volumes == [9000.0, 9000.0], "the design has the cut Body1 twice: %s" % volumes)
    hidden = bodies.keep_hidden(doc)  # (shown: the copy's bodies are made shown)
    _print(of_tool and of_tool[0].Name in hidden, "the copy's Body2 is hidden (%s)" % hidden)
    feature.KeepTools = True
    doc.recompute()
    _print(not bodies.unlisted(doc), "Keep Tools: both Body2s are bodies again")
    App.closeDocument(doc.Name)


def _mesh_box(doc, label, x0, x1):
    import Mesh

    tris = []
    p = [
        (x0, -15, 0), (x1, -15, 0), (x1, 15, 0), (x0, 15, 0),
        (x0, -15, 10), (x1, -15, 10), (x1, 15, 10), (x0, 15, 10),
    ]  # fmt: skip
    for a, b, c, d in [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]:
        tris += [[p[a], p[b], p[c]], [p[a], p[c], p[d]]]
    obj = doc.addObject("Mesh::Feature", "Mesh")
    obj.Mesh = Mesh.Mesh(tris)
    obj.Label = label
    return obj


def case_mesh_combine():
    from fission180 import bodies, mesh

    doc = App.newDocument("UsedUpMesh")
    m1 = _mesh_box(doc, "Mesh1", -20, 20)
    m2 = _mesh_box(doc, "Mesh2", 10, 50)
    doc.recompute()
    step = mesh.new_step(doc, "MeshCombine", m1)
    step.Tools = [m2]
    step.Operation = "Join"
    step.KeepTools = False
    doc.recompute()
    shown = [o.Label for o in mesh.mesh_bodies(doc)]
    _print(shown == [step.Label] and abs(step.Mesh.Volume - 21000) < 1e-6, "MESH > Combine: one mesh body %s" % shown)
    gone = bodies.unlisted(doc)
    _print({m1.Name, m2.Name} <= gone, "the tool and the first mesh are used up (%s)" % sorted(gone))
    m2.Visibility = True
    hidden = bodies.keep_hidden(doc)
    _print(m2.Name in hidden and not m2.Visibility, "a shown used-up mesh tool is hidden again (%s)" % hidden)
    step.KeepTools = True
    doc.recompute()
    _print(m2.Name not in bodies.unlisted(doc), "Keep Tools: the tool is a body again")
    App.closeDocument(doc.Name)


def _ai(tool, args):
    from fission180.ai import headless

    answer = headless.call(tool, args, headless.HeadlessHost())
    return bool(answer.get("is_error")), answer.get("text", "")


def _three(name):
    """Body1, Body2 (joined into Body1 by a Combine, used up) and Body3; the Combine."""
    from fission180 import combine

    doc = App.newDocument(name)
    App.setActiveDocument(doc.Name)
    doc.UndoMode = 1
    b1 = _box_body(doc, "Body1", -20, 20)
    b2 = _box_body(doc, "Body2", 10, 50)
    b3 = _box_body(doc, "Body3", 70, 100)
    feature = combine.build({"target": b1, "tools": [b2], "operation": "join"})
    doc.recompute()
    return doc, b1, b2, b3, feature


def case_names():
    from fission180 import bodies, combine

    doc, b1, b2, b3, feature = _three("UsedUpNames")
    # the AI: another tool cannot take it, the Combine's edit can name it
    error, text = _ai("physical_properties", {"bodies": ["Body2"]})
    _print(error and "not in the design" in text, "the AI's physical_properties refuses Body2: %s" % text[:200])
    error, text = _ai("combine", {"target": b3.Name, "tools": ["Body2"]})
    _print(error and "not in the design" in text, "a new Combine refuses Body2: %s" % text[:200])
    found, why = bodies.named(doc, "Body2")
    _print(found == [] and feature.Label in why, "a used-up body is not found by name: %r" % why)
    found, why = bodies.named(doc, b2.Name)
    _print(found == [], "nor by its object name (%s): %r" % (b2.Name, why))
    _print(bodies.named(doc, "Body3")[0] == [b3], "a body in the design is found")
    found, why = bodies.named(doc, "Body2", editing=feature)
    _print(found == [b2], "editing its Combine, it is found (its own tool): %s" % _names(found))
    error, text = _ai("edit_step", {"step": feature.Name, "set": {"tools": ["Body2", "Body3"]}})
    tools = [b.Label for b in combine.tool_bodies(feature)] if bodies.alive(feature) else []
    _print(not error and tools == ["Body2", "Body3"], "the Combine's edit names its own tool Body2 and adds Body3: %s %s" % (tools, text[:200]))
    _print(_unlisted(doc) == ["Body2", "Body3"], "both used up now (%s)" % _unlisted(doc))
    # a second Combine uses Body3 up: editing the first cannot name it
    error, text = _ai("edit_step", {"step": feature.Name, "set": {"tools": ["Body2"]}})
    _print(not error, "back to Body2 alone: %s" % text[:200])
    second = combine.build({"target": b1, "tools": [b3], "operation": "join"})
    doc.recompute()
    error, text = _ai("edit_step", {"step": feature.Name, "set": {"tools": ["Body2", "Body3"]}})
    _print(error and second.Label in text, "Body3, used up by %s, cannot be named for the first: %s" % (second.Label, text[:200]))
    found, why = bodies.named(doc, "Body3", editing=feature)
    _print(found == [] and second.Label in why, "nor by bodies.named editing the first: %r" % why)
    App.closeDocument(doc.Name)


def case_sheet_metal():
    from fission180 import bodies, sheetmetal, sheetmetal_rules

    doc, b1, b2, b3, feature = _three("UsedUpSheet")
    for body in (b1, b2):
        bodies.add_prop(body, "App::PropertyString", sheetmetal.RULE_PROP, "Base")
        setattr(body, sheetmetal.RULE_PROP, "Steel (mm)")
    _same("sheet metal", "sheet_metal_bodies", lambda: _names(sheetmetal.sheet_metal_bodies(doc)), ["Body1"])
    every = lambda: _names(sheetmetal.sheet_metal_bodies(doc, used_up=True))  # noqa: E731
    _same("sheet metal", "with the used-up ones (a rule renamed follows them)", every, ["Body1", "Body2"])
    _same("sheet metal", "the rule is in use by", lambda: sheetmetal_rules.in_use(doc, "Steel (mm)"), ["Body1", "Body2"])
    App.closeDocument(doc.Name)


def case_show_all():
    from fission180 import bodies, body_visibility, components, show_all

    doc, b1, b2, b3, feature = _three("UsedUpShowAll")
    part = components.new_component(doc)
    part.Label = "Bracket"
    inner = components.new_body_in(doc, part, "Body1")
    box = inner.newObject("PartDesign::AdditiveBox", "Box")
    inner.Tip = box
    sketch = b3.newObject("Sketcher::SketchObject", "Sketch")
    doc.recompute()
    first = feature.BaseFeature  # Body1's box, before the Combine
    for obj in [b2, sketch, first, part, inner] + list(b1.Origin.OriginFeatures):
        obj.Visibility = False
    body_visibility.show_body(b3, False)
    shown = show_all.show_all(doc)
    _print(body_visibility.body_shown(b3) and b3.Tip.Visibility, "Show All: the hidden Body3 shows (%s)" % shown)
    _print(part.Visibility and body_visibility.body_shown(inner), "the hidden component and its body show")
    _print(not b2.Visibility and b2.Name not in shown, "the used-up Body2 stays hidden")
    _print(not sketch.Visibility, "a hidden sketch stays hidden")
    _print(not first.Visibility, "the step before the Combine stays hidden (Body1 shows its end)")
    origins = [o for o in b1.Origin.OriginFeatures if o.Visibility]
    _print(not origins, "the origin stays as it was: %s" % [o.Name for o in origins])
    _print(show_all.show_all(doc) == [], "Show All again: nothing more to show")
    b1.Tip = first  # the history marker before the Combine: Body2 exists there
    doc.recompute()
    _print(b2.Name in show_all.show_all(doc), "rolled back: Show All shows Body2")
    _ = bodies
    App.closeDocument(doc.Name)
