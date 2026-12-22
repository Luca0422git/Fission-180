# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every AI tool in a design in INCHES gives the part it gives in millimetres. In real FreeCAD
without a window; run by Fission180Tests/unit/test_inch_designs_freecad.py (nine of the tools) and
by hand for all of them (218 checks: 6 minutes in one run on a machine shared with other work,
over 15 in another, so give it half an hour):

    freecadcmd -c "from Fission180Tests.headless import ai_inch_check as c; c.main()"

The tools' documented examples (Fission180Tests/docs/tool_examples.py) are run twice: as they
are, in millimetres, and in a design in inches with every length written as an inch text (60
-> "2.3622047244"). Then the inch design is saved, opened again, switched to millimetres and
back, rebuilt each time. Every body must keep its volume, its box and its number of faces.

FISSION180_INCH_TOOLS=extrude,hole: only these tools. Prints "ai inch check BAD <what>" for
every failed one and "ai inch check done <n>" at the end."""

import os
import shutil
import tempfile

import FreeCAD as App

_count = [0]
IN = 25.4
INCH, MM = 3, 0
# what these answer has nothing to do with a part in inches, or takes minutes
SKIP = {
    "docs_search", "docs_read", "examples_search", "get_help", "list_tools", "plan_approach",
    "render", "solve_study", "study_results", "study_report", "study_probe", "study_mesh",
    "cam_simulate", "anim_publish_video",
}  # fmt: skip


def _print(ok, what):
    _count[0] += 1
    print("ai inch check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def as_inches(tool, args):
    """A tool's arguments with every length as an inch text without its unit (the design's)."""
    from fission180.ai import catalog
    from fission180.ai.catalog import kit

    if tool == "run_steps":  # (its steps are calls of other tools)
        steps = [
            (
                dict(step, args=as_inches(step.get("tool", ""), step["args"]))
                if "args" in step
                else step
            )
            for step in args.get("steps", [])
        ]
        return dict(args, steps=steps)
    item = catalog.tool(tool)
    if item is None:
        return args

    def walk(schema, value, name=None):
        if isinstance(value, bool) or not isinstance(schema, dict):
            return value
        if isinstance(value, (int, float)):
            return "%.12g" % (value / IN) if kit.is_length(schema, name) else value
        if isinstance(value, dict):
            props = schema.get("properties") or {}
            return {k: walk(props.get(k), v, k) for k, v in value.items()}
        if isinstance(value, list) and isinstance(schema.get("items"), dict):
            inner = kit.item_name(schema, name)
            return [walk(kit.item_schema(schema, name, i), v, inner) for i, v in enumerate(value)]
        return value

    return walk(item["input_schema"], args)


def bodies_of(doc):
    """{body or shape name: (volume, area, box, faces)} of the solids and surfaces shown."""
    found = {}
    for obj in doc.Objects:
        if obj.TypeId not in ("PartDesign::Body", "Part::Feature", "Mesh::Feature"):
            continue
        if obj.TypeId == "Mesh::Feature":
            box, sizes = obj.Mesh.BoundBox, (obj.Mesh.Volume, obj.Mesh.Area, obj.Mesh.CountFacets)
        else:
            shape = obj.Shape
            if shape is None or shape.isNull() or not shape.Faces:
                continue
            box, sizes = shape.BoundBox, (shape.Volume, shape.Area, len(shape.Faces))
        found[obj.Label] = sizes + tuple(
            round(v, 4) for v in (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)
        )
    return found


def differences(want, got):
    if sorted(want) != sorted(got):
        return "bodies %s, not %s" % (sorted(got), sorted(want))
    for name, sizes in want.items():
        for i, (a, b) in enumerate(zip(sizes, got[name])):
            if abs(a - b) > max(1e-3, 1e-5 * abs(a)):
                what = (
                    "volume",
                    "area",
                    "faces",
                    "x min",
                    "y min",
                    "z min",
                    "x max",
                    "y max",
                    "z max",
                )
                return "%s: %s is %.6g, not %.6g" % (name, what[i], b, a)
    return ""


def _rules_in_mm(calls):
    """The sheet metal and plastic rules of a design in mm: one in inches starts with rules in
    inches (steel 0.06 in thick), and its parts are others then."""
    from fission180 import design_units, plastic, plastic_core, sheetmetal
    from fission180.ai import catalog

    doc = App.ActiveDocument
    kinds = {(catalog.tool(c["tool"]) or {}).get("category") for c in calls}
    design_units.set_units(doc, MM)
    if "sheet_metal" in kinds:
        sheetmetal.rules_object(doc, create=True)
    if "plastic" in kinds:
        plastic.assign_rule(doc, plastic_core.DEFAULT_RULE)
    design_units.set_units(doc, INCH)


def play(example, setups, inch):
    """The example in a fresh Fission 180 -> (error text or "", the design)."""
    from Fission180Tests.headless import docs_runner

    docs_runner.reset()
    session = docs_runner.Session(gui=False)
    try:
        fixtures = os.path.join(os.path.dirname(docs_runner.DOCS_TESTS), "fixtures")
        for name, fixture in example.get("files", {}).items():
            shutil.copy(os.path.join(fixtures, fixture), os.path.join(session.folder, name))
        calls = setups[example["setup"]] + example.get("setup_extra", [])
        for call in calls + [{"tool": example["tool"], "args": example["args"]}]:
            args = call.get("args", {})
            if inch:
                args = as_inches(call["tool"], args)
                if call["tool"] == "new_design":
                    args = dict(args, units="in")
            answer = session.call(call["tool"], args)
            if answer["is_error"]:
                return "%s: %s" % (call["tool"], answer["text"][:300]), None
            if inch and call["tool"] == "new_design":
                _rules_in_mm(calls + [example])
        return "", App.ActiveDocument
    finally:
        session.close()


def there_and_back(doc, want):
    """Saved, opened again, in mm, back in inches: what moved, or ""."""
    from fission180 import design_units

    folder = tempfile.mkdtemp(prefix="fission180_inch_")
    path = os.path.join(folder, "design.FCStd")
    try:
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        if design_units.length_unit(doc) != "in":
            return "opened again it is in %s" % design_units.length_unit(doc)
        for what, schema in (("opened again", None), ("in mm", MM), ("back in inches", INCH)):
            if schema is not None:
                design_units.set_units(doc, schema)
            for obj in doc.Objects:
                obj.touch()
            doc.recompute(None, True)
            said = differences(want, bodies_of(doc))
            if said:
                return "%s: %s" % (what, said)
        return ""
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def check(key, example, setups):
    error, doc = play(example, setups, inch=False)
    if error or doc is None:
        return  # (an example of a refusal: docs_runner checks it)
    want = bodies_of(doc)
    error, doc = play(example, setups, inch=True)
    if error or doc is None:
        return _print(False, "%s is refused in an inch design: %s" % (key, error))
    said = differences(want, bodies_of(doc))
    if not said and want:
        said = there_and_back(doc, want)
    _print(not said, "%s %s" % (key, said))


def main():
    from Fission180Tests.docs import tool_examples
    from Fission180Tests.headless import docs_runner

    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    only = [t for t in os.environ.get("FISSION180_INCH_TOOLS", "").split(",") if t]
    for key, example in docs_runner.numbered(tool_examples.EXAMPLES):
        tool = example["tool"]
        if example.get("gui") or tool in SKIP or (only and tool not in only):
            continue
        try:
            check(key, example, tool_examples.SETUPS)
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (key, type(exc).__name__, exc))
    docs_runner.reset()
    print("ai inch check done %d" % _count[0], flush=True)
