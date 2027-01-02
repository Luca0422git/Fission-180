# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design is the same file in every language (docs/fission180/dev/languages-neutral.md), in real FreeCAD
without a window. The golden models that have every kind of step between them are built and saved by a program
in English, one in a pseudo language (every text in brackets), one in German and one in Arabic; then each opens
what another one made, rebuilds it, changes a size and saves it. Every saved file must say the same as the
English one's, every body must have the same volume, and no file may hold a translated word.

    python3 languages_check.py --out DIR -- FREECADCMD...    all of it (run_tests.sh --only headless)

Environment: FISSION180_LANG_MODELS=keys / all / a part of a name: more models than "ops", or the one."""

import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from Fission180Tests import saved_design  # noqa: E402

# One part made, looked at, drawn, milled and written to files only through the AI tools: their answers and the files
# must be word for word the English ones. {out} is the folder the files go to. (The tools' names, their parameters and
# what they say about themselves: unit/test_languages_neutral.py.)
_TOP = {"at": {"axis": "z", "value": "max"}}
SESSION = [
    ("new_design", {"name": "Bracket"}),
    ("set_parameter", {"name": "width", "value": "40 mm", "comment": "Overall"}),
    ("create_sketch", {"plane": "XY", "geometry": [{"name": "base", "rect": [0, 0, 40, 20]}]}),
    ("extrude", {"profile": "Sketch1", "distance": "width / 4"}),
    ("export", {"format": "sat", "path": "{out}/a.sat"}),
    ("fillet", {"edges": dict(_TOP, count=4), "radius": 1.5}),
    ("hole", {"at": [20, 10, 10], "depth": 6, "designation": "M6x1", "face": {"count": 1, "normal": [0, 0, 1]},
              "tap_type": "tapped"}),
    ("fillet", {"edges": {"at": {"axis": "z", "value": 77}}, "radius": 1}),  # (nothing is there: an error's words)
    ("extrude", {"profile": "Sketch9", "distance": 1}),
    ("edit_step", {"step": "Extrude1", "set": {"lenght": 60}}),
    ("new_component", {"label": "Lid"}),
    ("primitive", {"kind": "cylinder", "plane": "XY", "diameter": 12.5, "height": 7.25}),
    ("rename", {"target": "Primitive1", "name": "Knob"}),
    ("code_part", {"name": "Strip", "code": "w = param('width', 60, 'mm')\nmake(rectangle(w, 40).extrude(6))"}),
    ("edit_configurations", {"action": "create", "name": "Short", "columns": [{"kind": "parameter", "target": "width"}]}),
    ("appearance", {"color": [1, 0.5, 0], "body": "Extrude1"}),
    ("get_design", {}),
    ("get_timeline", {}),
    ("list_parameters", {}),
    ("list_configurations", {}),
    ("get_sketch", {"sketch": "Sketch1"}),
    ("physical_properties", {}),
    ("check_design", {}),
    ("list_materials", {}),
    ("cam_setup", {"post": {"comment": "plate", "program": "1001"}}),
    ("cam_operation", {"kind": "face", "tool": {"diameter": 10, "type": "flat"}}),
    ("cam_post", {"path": "{out}/plate.nc"}),
    ("cam_post", {"path": "{out}/plate-in.ngc", "post": "linuxcnc", "units": "in"}),
    ("cam_setup_sheet", {"path": "{out}"}),
    ("create_drawing", {"base_view": "Front", "projected": ["Top", "Right"]}),
    ("add_drawing_annotation", {"kind": "parts_list"}),
    ("get_drawing", {}),
    ("export_drawing", {"format": "dxf", "path": "{out}/sheet.dxf"}),
    ("export_drawing", {"format": "csv", "path": "{out}/parts.csv"}),
    ("export", {"format": "step", "path": "{out}/a.step"}),
    ("export", {"format": "iges", "path": "{out}/a.igs"}),
    ("export", {"format": "stl_ascii", "path": "{out}/a.stl"}),
    ("export", {"format": "stl", "path": "{out}/b.stl"}),
    ("export", {"format": "3mf", "path": "{out}/a.3mf"}),
    ("export", {"format": "obj", "path": "{out}/a.obj"}),
    ("export", {"format": "usda", "path": "{out}/a.usda"}),
    ("export", {"format": "dxf", "sketch": "Sketch1", "path": "{out}/sketch.dxf"}),
    ("save_as", {"path": "{out}/Bracket.FCStd"}),
    ("undo", {}),
]

LANGUAGES = ("en", "xx", "de", "ar")
# (whose designs, opened by whom): the English program's own round is what the others are compared with
ROUNDS = (("en", "en"), ("xx", "en"), ("en", "xx"), ("ar", "de"), ("de", "ar"))

# (a hole on a hollowed part's face: OpenCASCADE numbers those faces in another order at each start)
ANOTHER_EACH_TIME = ("shell_edit_thickness_own_step",)


# -- inside FreeCAD --------------------------------------------------------------------------------
def chosen_models():
    from Fission180Tests.golden import runner

    wanted = os.environ.get("FISSION180_LANG_MODELS", "ops")
    models = [m for m in runner.load_models() if not (m.get("upstream_bug") or m.get("xfail") or m["id"] in ANOTHER_EACH_TIME)]
    if wanted in ("ops", "keys"):
        return runner.covering(models, wanted)
    return [m for m in models if wanted == "all" or wanted in m["id"]]


def _sizes(doc):
    from Fission180Tests.golden import runner

    return {name: [round(s["volume"], 6), s["faces"], s["edges"]] for name, s in runner.sizes(doc).items()}


def session(out, call=None):
    """[[tool, its answer, whether it was an error]] of SESSION, this folder's name taken out. call(tool, args): how
    (the window: scenarios/languages_ai.py); None: in this program without a window."""
    os.makedirs(out, exist_ok=True)
    said = []
    if call is None:
        from fission180.ai import headless

        host = headless.HeadlessHost(allow_overwrite=True)

        def call(tool, args):
            return headless.call(tool, args, host)

    for tool, args in SESSION:
        args = {k: v.replace("{out}", out) if isinstance(v, str) else v for k, v in args.items()}
        answer = call(tool, args)
        said.append([tool, saved_design.plain(answer["text"].replace(out, "{out}")), answer["is_error"]])
    return said


def make(out):
    """Build and save every model in this program's language."""
    import FreeCAD as App
    from Fission180Tests.golden.builder import Builder

    report = {"what the AI tools said": session(os.path.join(out, "files"))}
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    for model in chosen_models():
        doc = App.newDocument("golden_" + model["id"])
        builder = None
        try:
            builder = Builder(doc)
            for step in model["steps"]:
                if step["op"] != "check":
                    builder.run(dict(step, rules=model["rules"]) if "rules" in model and "rules" not in step else step)
            report[model["id"]] = _sizes(builder.doc)
            builder.doc.saveAs(os.path.join(out, model["id"] + ".FCStd"))
        except Exception as exc:
            report[model["id"]] = "%s: %s" % (type(exc).__name__, exc)
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    return report


def change(doc):
    """One size of the design, another one: the same in every language. What was changed."""
    for obj in doc.Objects:
        if obj.TypeId in ("PartDesign::Pad", "PartDesign::Pocket") and not obj.ExpressionEngine:
            obj.Length = obj.Length.Value * 1.25
            return obj.Name
    for obj in doc.Objects:
        if obj.TypeId == "Sketcher::SketchObject":
            for i, rule in enumerate(obj.Constraints):
                if rule.Type in ("Distance", "DistanceX", "Radius", "Diameter") and rule.Driving and rule.Value > 1:
                    obj.setDatum(i, rule.Value * 1.1)
                    return "%s %d" % (obj.Name, i)
    return ""


def cross(source, out):
    """Open what another program saved, rebuild it, change it, save it."""
    import FreeCAD as App

    report = {}
    for name in sorted(os.listdir(source)):
        if not name.endswith(".FCStd"):
            continue
        row = report[name[:-6]] = {}
        try:
            doc = App.openDocument(os.path.join(source, name))
            row["opened"] = _sizes(doc)
            for obj in doc.Objects:
                obj.touch()
            doc.recompute(None, True)
            row["rebuilt"] = _sizes(doc)
            try:
                row["what"] = change(doc)
            except Exception as exc:
                row["what"] = str(exc)
            doc.recompute()
            row["changed"] = _sizes(doc)
            doc.saveAs(os.path.join(out, name))
        except Exception as exc:
            row["error"] = "%s: %s" % (type(exc).__name__, exc)
        for other in list(App.listDocuments()):
            App.closeDocument(other)
    return report


def main():
    out, source = os.environ["FISSION180_LANG_OUT"], os.environ.get("FISSION180_LANG_SOURCE")
    from fission180 import i18n

    if i18n.language() != os.environ["FISSION180_LANGUAGE"]:
        raise SystemExit("the language is %s" % i18n.language())
    report = cross(source, out) if source else make(out)
    with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as stream:
        json.dump(report, stream, indent=1, sort_keys=True)


# -- outside: the programs, and what they saved ----------------------------------------------------
def german_computer(out):
    """The environment of a German computer (days, months and numbers of the C library), as far as this one has it."""
    try:
        made = subprocess.run(["localedef", "-i", "de_DE", "-f", "UTF-8", os.path.join(out, "de_DE.UTF-8")], capture_output=True)
        if made.returncode < 2:  # (1: made, with a warning)
            return {"LOCPATH": out, "LC_ALL": "de_DE.UTF-8", "LANG": "de_DE.UTF-8"}
    except OSError:
        pass
    print("[Fission 180] languages: no German C library here, only the window's language is German")
    return {}


def start(command, out, language, source=""):
    os.makedirs(out, exist_ok=True)
    env = dict(os.environ, FISSION180_LANGUAGE=language, FISSION180_LANG_OUT=out, FISSION180_LANG_SOURCE=source)
    if language == "de":
        env.update(german_computer(out))
    if not source:
        env.pop("FISSION180_LANG_SOURCE")
    log = open(os.path.join(out, "log.txt"), "w")
    code = "from Fission180Tests.headless import languages_check as c; c.main()"
    return subprocess.Popen(command + ["-c", code], env=env, stdout=log, stderr=subprocess.STDOUT)


def read(folder):
    try:
        with open(os.path.join(folder, "report.json"), encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, ValueError) as exc:
        return {"report": "no report: %s" % exc}


def compare(name, folder, base, report):
    """What differs between a program's files and report and the English one's."""
    problems = []
    ours, theirs = read(folder), read(base)
    for key in sorted(set(ours) | set(theirs)):
        if isinstance(ours.get(key), list) and isinstance(theirs.get(key), list):
            pairs = zip(ours[key], theirs[key])
            problems += ["%s: %s answered %s, in English %s" % (name, b[0], a[1:], b[1:]) for a, b in pairs if a != b]
        elif ours.get(key) != theirs.get(key):
            problems.append("%s %s: %s, in English %s" % (name, key, ours.get(key), theirs.get(key)))
    if os.path.isdir(os.path.join(base, "files")):
        problems += ["%s: %s" % (name, p) for p in saved_design.folders(*(os.path.join(f, "files") for f in (folder, base)))]
    for file in sorted(n for n in os.listdir(base) if n.endswith(".FCStd")):
        path = os.path.join(folder, file)
        if not os.path.exists(path):
            problems.append("%s %s: not saved" % (name, file))
            continue
        problems += ["%s %s: %s" % (name, file, p) for p in saved_design.differences(path, os.path.join(base, file))]
        report["files"] += 1
    return problems


def run(command, out):
    report = {"files": 0, "problems": []}

    def folder(name):
        return os.path.join(out, name)

    def together(jobs):
        programs = [start(command, *job) for job in jobs]
        for program in programs:
            program.wait()

    together([(folder("made-" + code), code) for code in LANGUAGES])
    together([(folder("%s-in-%s" % r), r[1], folder("made-" + r[0])) for r in ROUNDS])
    for code in LANGUAGES[1:]:
        report["problems"] += compare("made in %s" % code, folder("made-" + code), folder("made-en"), report)
    for made, opened in ROUNDS[1:]:
        what = "made in %s, changed in %s" % (made, opened)
        report["problems"] += compare(what, folder("%s-in-%s" % (made, opened)), folder("en-in-en"), report)
    for name, row in read(folder("made-en")).items():
        if isinstance(row, str):
            report["problems"].append("in English %s: %s" % (name, row))
        elif isinstance(row, list) and sum(1 for one in row if one[2]) > 3:  # (three of the calls are wrong on purpose)
            wrong = ["%s: %s" % (one[0], one[1][:200]) for one in row if one[2]]
            report["problems"].append("calls that fail in English too: %s" % wrong)
    report["passed"] = bool(report["files"]) and not report["problems"]
    return report


if __name__ == "__main__":
    at = sys.argv.index("--")
    result = run(sys.argv[at + 1 :], os.path.join(sys.argv[sys.argv.index("--out") + 1], "languages"))
    for line in result["problems"][:200]:
        print("[Fission 180] languages FAIL %s" % line[:600])
    print("[Fission 180] languages summary: %d files compared, %d problems" % (result["files"], len(result["problems"])))
    sys.exit(0 if result["passed"] else 1)
