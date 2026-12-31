# SPDX-License-Identifier: LGPL-2.1-or-later
"""For the dialog_left_saved scenarios: designs with one step of each kind (the golden models), and what a design's file
holds, byte for byte, so that "as it was saved" is not asked of the code that is tested."""

import json
import os
import re
import tempfile
import zipfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h

MODELS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "golden", "models")
F, P = "Fission180::", "PartDesign::"

# (golden model, the kinds of its steps that are opened and cancelled)
DESIGNS = [
    ("sm_flat_rip_tube", (P + "Pad", P + "Fillet", P + "Thickness", F + "Rip")),
    ("sf_pipe_ring_hollow_cut", (F + "Pipe", P + "AdditiveBox")),
    ("surface4_split_face_merge", (F + "Patch", F + "SplitFace", F + "Stitch", F + "SurfaceExtrude",
                                   F + "SurfaceMerge")),  # fmt: skip
    ("sheetmetal_smm_fillet_chamfer", (F + "Flange", F + "SheetMetalChamfer", F + "SheetMetalFillet")),
    ("direct_align_split_onto_plane", (F + "Align", F + "MoveCopy", F + "SplitBody")),
    ("book_thread_dragged_before_chamfer", (F + "Thread", F + "ChamferSets")),
    ("pattern_adjust_post_and_round", (F + "RectangularPattern", P + "Plane")),
    ("pp_cone_side_push", (F + "PressPull", P + "Revolution")),
    ("sf_draft_then_shell", (P + "Draft",)),
    ("hardware_bearing_608_bore", (F + "Hardware", F + "HoleSketch", P + "Hole")),
    ("sheetmetal_smm_hem_after_bend", (F + "SheetMetalBend", F + "SheetMetalHem")),
    ("modify2_draft_parting_sketch_one_side", (F + "Draft",)),
    ("sm_flat_lofted_brake_k_factor", (F + "SheetMetalLoftedFlange",)),
    ("modify2_replace_face_cone", (F + "ReplaceFace",)),
    ("plastic_rule_boss_wall", (F + "Boss",)),
    ("surface4_mirror_join_scale", (F + "Mirror", F + "Scale")),
    ("sf_gear_english", (F + "Gear",)),
    ("sf_coil_basic", (F + "Coil",)),
    ("sm_flat_unfold_cut_refold_inside", (F + "Refold", F + "Unfold", P + "Pocket")),
    ("plastic2_split_enclosure", (F + "Lip", F + "LipGroove", F + "SnapFit", F + "SnapFitGroove")),
    ("direct_silhouette_faces_sphere", (F + "SilhouetteSplit", P + "AdditiveSphere")),
    ("fillet2_rule_all_edges", (F + "FilletSets",)),
    ("sf_sweep_torus_closed", (P + "AdditivePipe",)),
    ("pattern_circ_suppressed_bodies", (F + "CircularPattern",)),
    ("sf_loft_ends_direction", (F + "Loft",)),
    ("modify2_move_face_top", (F + "MoveFace",)),
    ("plastic_rest_cylinder", (F + "Rest",)),
    ("chamfer_one_edge", (P + "Chamfer",)),
    ("emboss_flat_rect", (F + "Emboss",)),
    ("sf_rib_one_side_flip", (F + "Rib",)),
    ("sheetmetal_smm_corner_closure_mitred", (F + "SheetMetalCornerClosure",)),
    ("modify2_scale_sketch", (F + "SketchScale",)),
    ("bodies_delete_face_fillet", (F + "DeleteFace",)),
    ("bodies_combine_cut_cylinder", (F + "Combine",)),
    ("sheetmetal_smm_join_bend_overlap", (F + "SheetMetalJoinBend",)),
    ("mirror_boss", (P + "Mirrored",)),
    ("flange_polar_holes", (P + "PolarPattern",)),
    ("pattern_path_bosses", (F + "PatternOnPath",)),
    ("edit_pattern_count", (P + "LinearPattern",)),
    ("modify2_scale_two_bodies", (F + "ScaleFollower",)),
    ("modify2_shell_two_bodies", (F + "ShellFollower",)),
    ("plastic_boss_fastener", (F + "BossFastener",)),
]


def assembly():
    """Three plates and an arm of a component each, with a step of each kind that is about components."""
    from fission180 import components, joints, section

    doc = App.newDocument("Saved")
    parts, picks = [], []
    for n, size in enumerate(((60, 20, 5), (40, 20, 5), (30, 20, 5), (10, 10, 20))):
        parts.append(components.new_component(doc, "Plate%d" % n))
        body = components.new_body_in(doc, parts[n], "PlateBody%d" % n)
        box = body.newObject("PartDesign::AdditiveBox", "PlateBox%d" % n)
        box.Length, box.Width, box.Height = size
        parts[n].Placement.Base = App.Vector(0, 0, 10 * n)
        picks.append(joints.Pick(parts[n], body, "Face6"))  # (the top)
        doc.recompute()
    at = [joints.snap_candidates(pick)[0] for pick in picks]
    joints.ground(parts[0])
    turns_ = [
        joints.create_joint(doc, "revolute", picks[1], at[1], picks[0], at[0]),
        joints.create_as_built_joint(doc, "revolute", parts[2], parts[0], picks[0], at[0]),
    ]
    joints.create_motion_link(doc, turns_[0], turns_[1], 360.0, 180.0)
    joints.create_joint_origin(doc, picks[0], at[0])
    joints.create_rigid_group(doc, [parts[0], parts[3]])
    joints.create_contact_set(doc, parts[:2])
    joints.create_motion_study(doc, {"keys": {}})
    joints.capture_position(doc)
    section.make(doc, (picks[0].obj, "Face6"), {"distance": -1.0})
    doc.recompute()
    return doc


ASSEMBLY = [
    (assembly, [F + kind for kind in ("Joint", "AsBuiltJoint", "JointOrigin", "RigidGroup", "MotionLink", "ContactSet",
                                      "MotionStudy", "SectionAnalysis")]),
    ("comp_move_rotate_pivot", (F + "ComponentMove",)),
    ("direct_remove_body", (F + "Remove",)),
]  # fmt: skip


def build(model):
    """The golden model as a design of its own (or what a function of this module makes)."""
    if callable(model):
        return model()
    from Fission180Tests.golden.builder import Builder

    with open(os.path.join(MODELS, model + ".json"), encoding="utf-8") as handle:
        said = json.load(handle)
    builder = Builder(App.newDocument("Saved"))
    for step in said["steps"]:
        if step["op"] != "check" and not step["op"].endswith("expect"):
            builder.run(dict(step, rules=said["rules"]) if "rules" in said and "rules" not in step else step)
    return builder.doc


def marked(doc):
    return bool(Gui.getDocument(doc.Name).Modified)


def starred(doc):
    """The star in the design's title."""
    from PySide import QtWidgets

    area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    windows = [w.widget() for w in area.subWindowList() if doc.Label in w.windowTitle()]
    h.check("the design has a window", bool(windows))
    return any(w.isWindowModified() for w in windows)


# What is no part of the design: where the camera stands, FreeCAD's tree, the picture for the file list; of a shape,
# that FreeCAD has checked it since.
_VIEW = re.compile(rb"<Camera .*?/>|</?Expand[^>]*>\s*| (expanded|treeRank)=\"-?\d+\"", re.S)
_CHECKED = re.compile(rb"^([01]{2})1([01]{4})$", re.M)


_STATUS = re.compile(rb' status="(\d+)"')  # (its last bit: written since the last recompute, also with the same value)


def held(doc):
    """{part of the file: its bytes} of the design as it is now, written beside its own file."""
    path = os.path.join(tempfile.gettempdir(), "fission180-held-%d.FCStd" % os.getpid())
    doc.saveCopy(path)
    try:
        return held_by(path)
    finally:
        os.remove(path)


def held_by(path):
    with zipfile.ZipFile(path) as packed:
        parts = {name: packed.read(name) for name in packed.namelist() if not name.startswith("thumbnails/")}
    parts["GuiDocument.xml"] = _VIEW.sub(b"", parts["GuiDocument.xml"])
    for name in ("Document.xml", "GuiDocument.xml"):
        parts[name] = _STATUS.sub(lambda m: b' status="%d"' % (int(m[1]) & ~1) if int(m[1]) & ~1 else b"", parts[name])
    for name in parts:
        if name.endswith(".brp"):
            parts[name] = _CHECKED.sub(rb"\g<1>0\g<2>", parts[name])
    return parts


def _measures(text):
    """All corners, lengths and areas of a shape's file to the last digit. (What works with a shape may note more in it,
    as where an edge runs on one more face: then the file is another one, and the shape is not.)"""
    import Part

    shape = Part.Shape()
    shape.importBrepFromString(text.decode("utf-8"))
    corners = [tuple(v.Point) for v in shape.Vertexes]
    return corners, [e.Length for e in shape.Edges], [f.Area for f in shape.Faces], shape.Volume


def differs(a, b):
    """What is not the same in two files, in words; "" when nothing is."""
    found = []
    for name in sorted(set(a) | set(b)):
        one, two = a.get(name, b""), b.get(name, b"")
        if one != two and not (name.endswith(".brp") and one and two and _measures(one) == _measures(two)):
            lines = zip(one.splitlines(), two.splitlines())
            at = next(((x[:150], y[:150]) for x, y in lines if x != y), ("length", len(one), len(two)))
            found.append("%s: %s" % (name, at))
    return "; ".join(found)[:900]


def waiting(doc):
    """The objects that wait to be computed: the next change would build them, and all that is on them, for nothing."""
    return {obj.Name for obj in doc.Objects if "Touched" in obj.State or obj.MustExecute}


def dialog_shown():
    """A dialog is open and its buttons can be clicked (on a busy machine they are shown a moment after it is there)."""
    from PySide import QtWidgets

    from fission180 import taskui

    buttons = Gui.getMainWindow().findChildren(QtWidgets.QPushButton)
    return taskui.current() is not None and any(b.text().replace("&", "") == "Cancel" and b.isVisible() for b in buttons)


def quiet():
    """Nothing follows a dialog any more."""
    from fission180 import still_saved, taskui, turns

    return taskui.current() is None and not still_saved.watching() and not turns.waiting()


def play(name, designs):
    """The scenario `name`: each kind of step of `designs` is opened as from the timeline, and cancelled."""
    s = {}

    def make(model):
        def build_it():
            s["doc"] = build(model)
            h.fit()

        build_it.done, build_it.done_what = quiet, "the design is there"
        return build_it

    def saved():
        Gui.getDocument(s["doc"].Name).Modified = False  # (as after a save)
        h.new_errors()  # (what the building of the design said)

    def opens(kind):
        def open_it():
            from fission180 import taskui

            doc = s["doc"]
            step = [o for o in doc.Objects if taskui.type_key(o) == kind][-1]
            s["before"] = (held(doc), list(doc.UndoNames), list(doc.RedoNames))
            s["waiting"] = waiting(doc)
            h.check("%s: saved as its dialog opens" % kind, not marked(doc) and not starred(doc))
            taskui.edit_object(step)

        open_it.done, open_it.done_what = dialog_shown, "the dialog of %s" % kind
        return open_it

    def cancels(kind):
        def cancel():
            s["marked"] = marked(s["doc"])
            h.task_button("Cancel")

        cancel.done, cancel.done_what = quiet, "%s cancelled" % kind
        return cancel

    def judge(kind):
        def look():
            doc = s["doc"]
            file, undo, redo = s["before"]
            h.note("table", "%s: %s while it was open" % (kind, "marked" if s["marked"] else "not marked"))
            h.check("%s: the file would be the same" % kind, not differs(file, held(doc)), differs(file, held(doc)))
            h.check("%s: Cancel leaves the design saved" % kind, not marked(doc) and not starred(doc))
            h.check("%s: nothing more to compute" % kind, waiting(doc) <= s["waiting"], waiting(doc) - s["waiting"])
            h.check("%s: Undo and Redo as before" % kind, (undo, redo) == (doc.UndoNames, doc.RedoNames), doc.UndoNames)

        return look

    def close():
        App.closeDocument(s["doc"].Name)

    steps = []
    for model, kinds in designs:
        steps += [make(model), saved]
        for kind in kinds:
            steps += [opens(kind), cancels(kind), judge(kind)]
        steps.append(close)
    h.run(name, steps, paced_by="state")
