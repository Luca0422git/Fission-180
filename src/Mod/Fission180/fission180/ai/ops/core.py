# SPDX-License-Identifier: LGPL-2.1-or-later
"""Builds design steps in a real FreeCAD document (needs FreeCAD).

A step is one JSON object, {"op": "extrude", "id": "e1", "profile": "s1", ...}: the
language of the golden models (Fission180Tests/golden/) and of the AI tools (fission180/ai/).
Both run the same code, so the golden models prove what the AI builds. Each step maps to
the Fission 180 (or PartDesign) feature the Fusion command makes; the step list is in
Fission180Tests/golden/README.md, the format checks in Fission180Tests/golden/schema.py.

Conventions (documented for model authors in Fission180Tests/golden/README.md):
  * Sketch planes are the body's origin planes. In FreeCAD the sketch normal is
    +Z for XY, -Y for XZ and +X for YZ; sketch x/y map to (X,Y), (X,Z), (Y,Z).
  * Extrude "distance" goes along the sketch normal; "flip": true goes the
    other way. That holds for both join and cut. (The app's own dialogs count
    the Front plane Fusion's way, plus is +Y, for sketches first extruded there
    since wave 7: fission180/extrude.py, FRONT. A step of rules 1 to 5 always
    counts along the normals above, also on such a sketch: _along_plane_normal,
    so the same step list builds the same solid as it always did. A step of
    rules 6, what the AI tools build with, counts the Front plane as the dialogs
    do: step_rules.py, _plane_side.)
  * Every feature gets Refine = True, because Fusion never leaves the extra
    seam faces FreeCAD keeps by default (face counts are compared exactly).
"""

import math
import re

import FreeCAD as App
import Part
import Sketcher

from . import selectors, step_rules


def _red_before(obj):
    """True when a solid step before obj in its body is red (Invalid / Error)."""
    try:
        from ... import timeline_ops

        body = timeline_ops.body_of(obj)
        group = list(getattr(body, "Group", []) or [])
        for other in group[: group.index(obj)] if obj in group else group:
            if not timeline_ops._is_solid_step(other) or timeline_ops.is_suppressed(other):
                continue
            state = list(other.State)
            if "Invalid" in state or "Error" in state:
                return True
    except Exception:
        return False
    return False


def unknown_step(name, where=""):
    """The error for a step the builder does not know: `missing` tells the executor which
    name it was, so a step or body called by its label ("Lid") is found and tried again."""
    exc = BuildError("%sunknown step %r" % (where, name))
    exc.missing = name
    return exc


def no_body(name, obj, where=""):
    """The error for something that is in no solid body: a mesh body says what does change it."""
    return BuildError(where + no_body_words(name, obj))


def no_body_words(name, obj):
    from fission180 import mesh

    if mesh.is_mesh(obj):
        return ("%r is a mesh body, which the solid tools cannot change. mesh_modify can (combine, "
                "plane_cut, move and others)" % name)
    return "%r is not in a body" % name


def not_a_sketch(name, known, where):
    """The error for a name that is no sketch; one nothing has (`known` False) is looked up by
    the executor, as unknown_step's."""
    exc = BuildError("%s: %r is not a sketch step" % (where, name))
    if not known:
        exc.missing = name
    return exc


def step_words(step):
    """A step in a refusal: "step 'Extrude1' (extrude)"; an edit has no id of its own, but
    the step it changes ("step None (sf_flange_edit) failed" named nothing)."""
    name = step.get("id") or step.get("target")
    return "step %r (%s)" % (name, step["op"]) if name else "%s" % step["op"]


class BuildError(RuntimeError):
    """A step could not be built. The message names the step and the reason."""


def _one_face(shape, names, what):
    """Refuse a selector that does not pick exactly one face, naming the ones it picks."""
    if len(names) == 1:
        return
    from .. import where_words

    if not names:
        raise BuildError("%s: 'face' picked no face (query_geometry lists them)" % what)
    raise BuildError(
        "%s: 'face' must select one face, it picks %d: %s. Say which with at (for the first: a "
        "place along an axis)" % (what, len(names), where_words.several_faces(shape, names))
    )


def _texts_for(sketches):
    """A sketch that holds nothing but text means its text (the sketch itself has no area:
    "Close the sketch's outline" was said of a sketch with only LEVEL 9 in it)."""
    from fission180 import text

    out = []
    for sketch in sketches:
        drawn = sketch.TypeId != "Sketcher::SketchObject" or any(
            not sketch.getConstruction(i) for i in range(sketch.GeometryCount)
        )
        out += [sketch] if drawn else text.texts_of(sketch) or [sketch]
    return out


def sketch_edge(sketch, spec, what, default=""):
    """The edge of `sketch` a tool names -> its element name ("Edge3"), or `default` when the
    spec names none: {"curve": i} is get_sketch's curve index (from 0, as get_sketch lists
    them); {"edge": n} the sketch's n-th edge (from 1). A number out of range, or a curve that
    is no edge of the sketch (a construction curve, a point), is refused with why (it was
    "the splitting tool no longer exists", AI report 2026-12-20 issue 7)."""
    label = getattr(sketch, "Label", "the sketch")
    edges = list(sketch.Shape.Edges) if not sketch.Shape.isNull() else []
    if "curve" in spec:
        try:
            index = int(spec["curve"])
        except (TypeError, ValueError):
            raise BuildError("%s: curve must be a number (get_sketch's index)" % what)
        count = sketch.GeometryCount
        if not 0 <= index < count:
            raise BuildError(
                "%s: curve %d is out of range: %s has curves 0 to %d (get_sketch's indexes, "
                "from 0)" % (what, index, label, count - 1)
            )
        if sketch.getConstruction(index):
            raise BuildError(
                "%s: curve %d of %s is a construction curve: it is no edge of the sketch's "
                "shape" % (what, index, label)
            )
        geo = sketch.Geometry[index]
        if isinstance(geo, Part.Point):
            raise BuildError("%s: curve %d of %s is a point, not a curve" % (what, index, label))
        name = _matching_edge(sketch, geo, edges)
        if name is None:
            raise BuildError(
                "%s: curve %d of %s is not in the sketch's shape (is the sketch solved?)"
                % (what, index, label)
            )
        return name
    if "edge" in spec:
        try:
            number = int(spec["edge"])
        except (TypeError, ValueError):
            raise BuildError("%s: edge must be a number (from 1)" % what)
        if not 1 <= number <= len(edges):
            raise BuildError(
                "%s: edge %d is out of range: %s has edges 1 to %d (edge counts from 1; to name "
                "a curve by get_sketch's index, which starts at 0, give curve: n instead)"
                % (what, number, label, len(edges))
            )
        return "Edge%d" % number
    return default


def _matching_edge(sketch, geo, edges):
    """The name of the edge of the sketch's shape that is curve `geo` (the shape's edges are
    sorted into wires, not in the curves' order): the one whose middle and length match."""
    try:
        own = geo.toShape()
        own.Placement = sketch.Placement.multiply(own.Placement)
        mid = own.valueAt((own.FirstParameter + own.LastParameter) / 2.0)
        length = own.Length
    except Exception:
        return None
    best, gap = None, None
    for i, edge in enumerate(edges, start=1):
        try:
            if abs(edge.Length - length) > 1e-6 * max(1.0, length):
                continue
            far = edge.distToShape(Part.Vertex(mid))[0]
        except Exception:
            continue
        if far < 1e-6 and (gap is None or far < gap):
            best, gap = "Edge%d" % i, far
    return best


_PLANE_ROLE = {"XY": "XY_Plane", "XZ": "XZ_Plane", "YZ": "YZ_Plane"}
_AXIS_ROLE = {"X": "X_Axis", "Y": "Y_Axis", "Z": "Z_Axis"}

# Step option name -> FreeCAD property name, per feature type, for "edit" steps.
_EDIT_PROPS = {
    "extrude": {"distance": "Length", "distance2": "Length2", "taper": "TaperAngle"},
    "revolve": {"angle": "Angle"},
    "fillet": {"radius": "Radius"},
    "chamfer": {"distance": "Size", "distance2": "Size2", "angle": "Angle"},
    "shell": {"thickness": "Value"},
    "hole": {"diameter": "Diameter", "depth": "Depth"},
    "press_pull": {"distance": "Distance"},
    "pattern_rect": {
        "count": "Occurrences",
        "spacing": "Offset",
        "count2": "Occurrences2",
        "spacing2": "Offset2",
    },
    "pattern_circ": {"count": "Occurrences", "angle": "Angle"},
}


MAX_SKETCH_FACES = 8  # faces a sketch's selector picked that are tried


class Builder:
    def __init__(self, doc):
        from fission180 import picks

        picks.install()  # what the GUI runs: picked edges / faces kept when names get lost
        self.doc = doc
        self.body = doc.addObject("PartDesign::Body", "Body")
        self.objects = {}  # step id -> FreeCAD object
        self.ops = {}  # step id -> op name
        self.notes = []  # what the tool's answer should also say (a spline that swings out)

    @classmethod
    def attach(cls, doc, body):
        """A builder on a design that is already open (the AI tools): its steps go into
        `body`, and the objects already there can be named by their Name or Label."""
        from fission180 import picks

        picks.install()
        builder = cls.__new__(cls)
        builder.doc = doc
        builder.body = body
        builder.objects = {}
        builder.ops = {}
        builder.notes = []
        builder.learn()
        return builder

    def learn(self):
        """Know every object of the design by its Name and Label (new ones keep their id)."""
        from fission180 import bodies

        for obj in self.doc.Objects:
            keys = [obj.Name, obj.Label]
            type_id = obj.TypeId  # (read once per object, not once per key: S02-09)
            if type_id == "PartDesign::Body":
                # "Body1 (Bracket)": every component's first body is called Body1
                keys.append(bodies.clear_name(obj))
            for key in keys:
                if key not in self.objects:
                    self.objects[key] = obj
                    if type_id == "Sketcher::SketchObject":
                        self.ops[key] = "sketch"
        self._names_as_they_are()

    def _names_as_they_are(self):
        """A label is the object's that has it now (one renamed since it was learnt is not),
        and one that two objects have is nobody's: the step is refused with both ids (AI
        executor.resolve) instead of taking the first (2026-12-22)."""
        by_label = {}
        for obj in self.doc.Objects:
            by_label.setdefault(obj.Label, []).append(obj)
        for label, objs in by_label.items():
            if self.doc.getObject(label) is not None:
                continue  # (it is an object's own id)
            if len(objs) == 1:
                self.objects[label] = objs[0]
                if objs[0].TypeId == "Sketcher::SketchObject":
                    self.ops[label] = "sketch"
            else:
                self.objects.pop(label, None)
                self.ops.pop(label, None)

    # -- helpers --------------------------------------------------------
    def _origin(self, role):
        for feature in self.body.Origin.OriginFeatures:
            if feature.Role == role:
                return feature
        raise BuildError("origin feature %s not found" % role)

    def _tip(self):
        tip = self.body.Tip
        if tip is None or tip.Shape.isNull():
            self.work_in_the_solid("pick edges or faces from")
            tip = self.body.Tip
        return tip

    def work_in_the_solid(self, what):
        """Go on in the body that holds the solid when the one worked in holds none: the active
        body may be one with only a sketch in it (a Boundary Fill's, a path's), and a Shell of
        the part beside it was refused: "there is no solid yet" (2026-12-22). Several of them:
        the AI says which."""
        from fission180 import bodies, rebuild

        if bodies.has_solid(self.body):
            return
        ref = rebuild.reference_for(self.body)
        if ref is not None and ref.TargetName == self.body.Name:
            # (a rebuild whose base is not built yet: the hole was drilled into the original)
            raise BuildError(
                "there is no solid in %s to %s: build its base shape first (an extrude or a "
                "revolve)" % (self.body.Label, what)
            )
        found = bodies.solid_bodies(self.doc, visible_only=True) or bodies.solid_bodies(self.doc)
        found = [b for b in found if b.Tip is not None and not b.Tip.Shape.isNull()]
        # (never the original of a rebuild that is going on: a hole asked for before the rebuilt
        # body had its base was drilled into the part being copied, 2026-12-22)
        from fission180 import rebuild

        originals = {getattr(ref, "SourceName", "") for ref in rebuild.active_references(self.doc)}
        found = [b for b in found if b.Name not in originals]
        if not found:
            raise BuildError("there is no solid yet to %s" % what)
        if len(found) > 1:
            raise BuildError(
                "%s has no solid to %s. Say which body with the activate tool first: %s"
                % (self.body.Label, what, ", ".join(b.Label for b in found))
            )
        self.body = found[0]

    def _compute(self):
        """The design, with safe points where many steps follow what was changed (ai/compute.py)."""
        from .. import compute

        compute.recompute(self.doc)

    def _recompute(self, step, obj):
        self._compute()
        state = list(getattr(obj, "State", []))
        if "Touched" in state and _red_before(obj):
            # FreeCAD skipped it: a red step earlier in the body stops its recompute. Fusion:
            # the red step adds nothing and the steps after it build (as the window shows)
            from ... import timeline_ops

            timeline_ops.recompute(self.doc)
            state = list(getattr(obj, "State", []))
        if "Invalid" in state or "Error" in state or obj.Shape.isNull():
            # the step's own words (a Press Pull that goes through the part says so), not
            # FreeCAD's state list ("['Touched', 'Invalid']")
            from ... import failed_steps

            why = ""
            try:
                why = failed_steps.why(obj).strip()
            except Exception:
                pass
            if why and why not in ("Touched", "Valid", "Invalid", "Error"):
                raise BuildError("%s failed: %s" % (step_words(step), why))
            raise BuildError("%s failed to compute: %s" % (step_words(step), state))

    def _add(self, step, type_id, name=None):
        obj = self.body.newObject(type_id, name or step.get("id", step["op"]))
        if hasattr(obj, "Refine"):
            obj.Refine = True
        # body.newObject() does not move the Tip for pattern/mirror features
        # (FreeCAD's GUI commands do it separately). In Fusion a new feature
        # always becomes the end of the timeline, so make that explicit.
        self.body.Tip = obj
        self.objects[step["id"]] = obj
        self.ops[step["id"]] = step["op"]
        return obj

    def _features(self, step):
        return [self.objects[name] for name in step["features"]]

    # -- steps ----------------------------------------------------------
    def run(self, step):
        handler = getattr(self, "op_" + step["op"], None)
        if handler is None:
            raise BuildError("op %r is not implemented by the builder yet" % step["op"])
        later = self._later_steps(step)
        result = handler(step)
        if later:
            self._follow(later)
        return result

    # A step put in with the history marker rolled back: the steps after it keep the faces and
    # edges they use (follow.py), as the window's dialogs do (pickpanel.follow_later).
    NOT_INSERTS = (
        "roll",
        "edit",
        "reopen",
        "parameter",
        "use_body",
        "suppress",
        "unsuppress",
        "delete",
        "move",
    )

    def _later_steps(self, step):
        if step["op"] in self.NOT_INSERTS:
            return None
        try:
            from fission180 import follow

            body = self.body
            group = list(body.Group)
            tip = body.Tip
            if tip is None or tip not in group or group.index(tip) == len(group) - 1:
                return None
            return follow.snapshot(body, tip) or None
        except Exception:
            return None

    def _follow(self, later):
        try:
            from fission180 import follow

            if follow.repair(self.doc, later):
                follow.recompute(self.doc, later)
        except Exception as exc:
            print("[Fission 180] later steps not followed: %s" % exc)

    def op_sketch(self, step):
        sketch = self.body.newObject("Sketcher::SketchObject", step["id"])
        self.place_sketch(sketch, step)
        full = self._full(step)
        draw(sketch, step["geometry"], notes=getattr(self, "notes", None), full=full)
        self._finish_full(sketch, step, full)
        self.objects[step["id"]] = sketch
        self.ops[step["id"]] = "sketch"
        self.doc.recompute()
        if "Invalid" in list(sketch.State):
            raise BuildError("sketch %r is invalid (over-constrained or conflicting)" % step["id"])
        return sketch

    def construction_plane(self, step, name):
        """The construction plane made earlier as `name` (CONSTRUCT > Offset Plane...)."""
        plane = self.objects.get(name)
        if plane is None or plane.TypeId not in ("PartDesign::Plane", "App::Plane"):
            exc = BuildError("%s %r: %r is no construction plane" % (step["op"], step["id"], name))
            if plane is None:
                exc.missing = name  # (looked up by the executor: "Halfway", its shown name)
            raise exc
        return plane

    def place_sketch(self, sketch, step):
        """Puts a new sketch on the step's plane, face or construction plane (on)."""
        if "face" in step and "plane" in step:  # on the face, in the plane's axes
            self._sketch_on_face_as_plane(sketch, step)
        elif "face" in step:  # Create Sketch on a flat face of the part as it is now
            tip = self._tip()
            names = selectors.select(tip.Shape, step["face"], "faces")
            _one_face(tip.Shape, names, "sketch %r" % step["id"])
            sketch.AttachmentSupport = [(tip, names[0])]
        elif "on" in step:
            sketch.AttachmentSupport = [(self.construction_plane(step, step["on"]), "")]
        else:
            sketch.AttachmentSupport = (self._origin(_PLANE_ROLE[step["plane"]]), [""])
        if "plane" not in step or "face" not in step:
            sketch.MapMode = "FlatFace"
        if step.get("auto_project"):  # the face's edges projected (fission180/sketch_auto_project)
            from fission180 import sketch_auto_project

            self.doc.recompute()
            target = sketch.AttachmentSupport[0]
            target = (target[0], target[1][0])
            if not sketch_auto_project.auto_project(sketch, target):
                raise BuildError("sketch %r: the face's edges were not projected" % step["id"])
        if step.get("offset") and not ("face" in step and "plane" in step):
            # (rules 6: a plus on XZ goes to +Y, as an Offset Plane in the dialog: step_rules)
            offset = step_rules.offset_along(step, step.get("plane"), step["offset"])
            sketch.AttachmentOffset = App.Placement(App.Vector(0, 0, offset), App.Rotation())

    def _full(self, step):
        """What makes a sketch step's shapes fully defined (outlines.Full), or None: only a
        step that asks for it (the AI's tools: dimensions "sizes" or "origin")."""
        measure = step.get("dimensions")
        if measure not in ("sizes", "origin"):
            return None
        from fission180.ai import outlines

        return outlines.Full(measure, getattr(self, "given", None), getattr(self, "notes", None))

    def _finish_full(self, sketch, step, full):
        if full is not None:
            full.finish(sketch)
            self.tied = dict(getattr(self, "tied", None) or {}, **{step["id"]: full.tied})

    def _sketch_on_face_as_plane(self, sketch, step):
        """create_sketch with plane, offset and face: the sketch is attached to the face (so
        it follows the face when the part changes: a pocket sketched on a plate's top stays
        on top when the plate gets thicker), turned and moved on it so that its axes and
        numbers are the plane's at that offset (the face's own axes may differ). When the
        face is not found, or does not lie in the plane at that offset, the sketch goes on
        the plane at the offset as without face."""
        origin = self._origin(_PLANE_ROLE[step["plane"]])
        along = step_rules.offset_along(step, step["plane"], step.get("offset"))
        wanted = origin.Placement.multiply(App.Placement(App.Vector(0, 0, along), App.Rotation()))
        tip = self._tip()
        names = []
        if tip is not None:
            try:
                names = selectors.select(tip.Shape, step["face"], "faces")
            except Exception:
                names = []
        # (several faces in one plane, four post tops: the first of them that lies in it)
        for name in names[:MAX_SKETCH_FACES]:
            try:
                sketch.AttachmentSupport = [(tip, name)]
                sketch.MapMode = "FlatFace"
                sketch.AttachmentOffset = App.Placement()
                sketch.positionBySupport()
                offset = sketch.Placement.inverse().multiply(wanted)
                normal = offset.Rotation.multVec(App.Vector(0, 0, 1))
                # (a face that looks the other way than the plane, the wall at the back of a part
                # seen from the front, lies in it too: the sketch is turned over on it)
                if abs(offset.Base.z) < 1e-6 and abs(abs(normal.z) - 1.0) < 1e-9:
                    sketch.AttachmentOffset = offset
                    if normal.z < 0 and step["plane"] == "XZ":
                        self._counts_front(sketch)
                    return
            except Exception:
                pass
        sketch.AttachmentSupport = (origin, [""])
        sketch.MapMode = "FlatFace"
        sketch.AttachmentOffset = App.Placement(App.Vector(0, 0, along), App.Rotation())
        notes = getattr(self, "notes", None)
        if notes is not None:
            notes.append(
                "%s stays on the %s plane at %g mm and does not follow the face: %s."
                % (
                    step["id"],
                    step["plane"],
                    step.get("offset") or 0.0,
                    "no face it picked lies in that plane" if names else "the selector picked none",
                )
            )

    def _counts_front(self, sketch):
        """A sketch on a face at the back (it looks to +Y) with the Front plane's axes: plus
        stays +Y, as on the plane itself (its own normal, -Y, points into the part)."""
        from fission180 import extrude

        extrude.mark_front(sketch)

    def op_extrude(self, step):
        """Fission 180's Fusion-style Extrude (fission180/extrude.py), as the E command builds it."""
        from fission180 import extrude

        distance = step.get("distance", 1.0)
        extents = {"through_all": "all", "to_object": "to_object"}
        options = {
            "operation": step.get("operation", "join"),
            "direction": step.get("direction", "one_side"),
            "extent": extents.get(step.get("extent"), "distance"),
            "distance": -distance if step.get("flip") else distance,
            "distance2": step.get("distance2", distance),
            "taper": step.get("taper", 0.0),
            "extent2": extents.get(step.get("extent2"), "distance"),
            "taper2": step.get("taper2", 0.0),
            "measurement": step.get("measurement", "whole"),
            "start": step.get("start", "profile"),
            "start_offset": step.get("start_offset", 0.0),
        }
        for key in ("extend", "extend2", "object_offset", "object_offset2"):
            if key in step:  # To Object's Extend choice and Offset (fission180/extrude.py)
                options[key] = step[key]
        if "to" in step:
            options["extent_object"] = self._extrude_ref(step, step["to"])
        if "to2" in step:
            options["extent_object2"] = self._extrude_ref(step, step["to2"])
        if "start_from" in step:
            options["start_object"] = self._extrude_ref(step, step["start_from"])
        if "bodies" in step:  # the dialog's "Bodies to Cut" row (extrude_bodies_ops.py)
            options["bodies"] = self._extrude_bodies(step)
        if "thin" in step:  # Fusion's Thin Extrude: a wall along the profile
            thin = step["thin"]
            options.update(
                thin=True,
                wall_location=thin.get("location", "side1"),
                wall_thickness=thin.get("thickness", 1.0),
                wall_location2=thin.get("location2", thin.get("location", "side1")),
                wall_thickness2=thin.get("thickness2", thin.get("thickness", 1.0)),
            )
        if "curves" in step:  # a thin extrude's open profile: sketch curves
            from .sweep_loft_ops import curves_of

            curves = curves_of(self, step["curves"], "extrude %r" % step["id"])
            if "profile" in step and "regions" in step:
                sketch = self.objects[step["profile"]]
                curves += [self._region(step, [sketch], p) for p in step["regions"]]
            options = self._plane_side(step, curves, options)
            step_rules.extrude_bodies(self, step, curves, options)
            try:
                feature = extrude.make(self.body, curves, options, step["id"])
            except extrude.ExtrudeError as exc:
                raise BuildError("extrude %r: %s" % (step["id"], exc))
            return self._extruded(step, feature)
        if "face" in step:  # Fusion: pick a flat face of the part as the profile
            tip = self.body.Tip
            names = selectors.select(tip.Shape, step["face"], "faces")
            if len(names) != 1:
                raise BuildError("extrude %r: 'face' must select one face" % step["id"])
            profile = (tip, names[0])
        else:
            sketches = [self.objects[step["profile"]]]
            sketches += [self.objects[name] for name in step.get("more_profiles", [])]
            if "regions" not in step:
                sketches = _texts_for(sketches)
            if "regions" in step:  # Fusion: click inside sketch areas
                profile = [self._region(step, sketches, point) for point in step["regions"]]
            elif len(sketches) > 1:
                profile = [(sketch, "") for sketch in sketches]
            else:
                profile = sketches[0]
            options = self._plane_side(step, sketches, options)
        step_rules.extrude_bodies(self, step, profile, options)  # (rules 7: what it reaches)
        try:
            feature = extrude.make(self.body, profile, options, step["id"])
        except extrude.ExtrudeError as exc:
            raise BuildError("extrude %r: %s" % (step["id"], exc))
        step_rules.keep_whole(step, feature)  # (rules 5: its areas, once more is drawn)
        return self._extruded(step, feature)

    @classmethod
    def _plane_side(cls, step, profiles, options):
        """The extrude's options for the side its numbers count from. Rules 6 (step_rules):
        a sketch on the Front plane counts Fusion's way, as in the dialog: one no step uses
        yet is marked so (extrude.adopt_fusion_side), and the numbers go as they are (one an
        older step already extruded keeps FreeCAD's way, as it does in the dialog). Rules 1
        and 2: along the sketch plane's own normal (_along_plane_normal)."""
        if not step_rules.front(step):
            return cls._along_plane_normal(profiles, options)
        from fission180 import extrude

        try:
            first = profiles[0]
            sketch = first[0] if isinstance(first, (tuple, list)) else first
            if extrude.is_sketch(sketch):
                extrude.adopt_fusion_side(sketch)
        except Exception:
            pass
        return options

    @staticmethod
    def _along_plane_normal(profiles, options):
        """A step counts along the sketch plane's own normal (-Y on XZ), whatever way the
        app's Extrude dialog counts on that sketch. A sketch on the Front plane that a
        person extruded in the dialog counts Fusion's way from then on (plus is +Y:
        extrude.fusion_side): for such a sketch the options are turned round here (side
        one becomes side two), so the step still builds what its numbers say."""
        from fission180 import extrude

        try:
            first = profiles[0]
            sketch = first[0] if isinstance(first, (tuple, list)) else first
            if not extrude.is_sketch(sketch) or extrude.fusion_side(sketch) > 0:
                return options
        except Exception:
            return options
        turned = dict(options)
        turned["start_offset"] = -float(options.get("start_offset", 0.0))
        if options.get("direction") == "two_sides":
            for a, b in (
                ("distance", "distance2"),
                ("extent", "extent2"),
                ("taper", "taper2"),
                ("extent_object", "extent_object2"),
                ("extend", "extend2"),
                ("object_offset", "object_offset2"),
                ("wall_location", "wall_location2"),
                ("wall_thickness", "wall_thickness2"),
            ):
                if a in options or b in options:
                    turned[a], turned[b] = options.get(b), options.get(a)
            for key in [k for k, v in turned.items() if v is None]:
                del turned[key]
        elif options.get("direction") != "symmetric":
            turned["distance"] = -float(options.get("distance", 1.0))
        return turned

    def _extruded(self, step, feature):
        from fission180 import extrude

        self.objects[step["id"]] = feature
        self.ops[step["id"]] = "extrude"
        body = extrude.owner_body(feature)
        if body is not None and body is not self.body:
            from . import step_rules

            # Fusion: a new body becomes the one you work on; a body of another component
            # the extrude cut or joined does not (rules 4: step_rules.works_in)
            self.body = step_rules.works_in(self.body, body, feature, step)
        self._recompute(step, feature)
        return feature

    def _region(self, step, sketches, point):
        """(sketch, "InternalFaceN") of the smallest sketch area containing the point
        (sketch coordinates of the first sketch), as a click inside it picks."""
        from fission180 import extrude

        where = sketches[0].getGlobalPlacement().multVec(App.Vector(point[0], point[1], 0))
        best = None
        for sketch in sketches:
            for sub, face in extrude.regions(sketch):
                if face.isInside(where, 1e-6, True) and (best is None or face.Area < best[2]):
                    best = (sketch, sub, face.Area)
        if best is None:
            raise BuildError("extrude %r: no sketch area contains %s" % (step["id"], point))
        return (best[0], best[1])

    def _extrude_ref(self, step, spec):
        """An object picked in an Extrude field: an origin plane, a face of the part as it is
        now (selector), or the solid made by an earlier step."""
        if "plane" in spec:
            return (self._origin(_PLANE_ROLE[spec["plane"]]), "")
        if "face" in spec:
            tip = self._tip()
            if "of" in spec:  # a face of another body: the one a step made
                from fission180 import extrude

                tip = extrude.owner_body(self.objects[spec["of"]]).Tip
            names = selectors.select(tip.Shape, spec["face"], "faces")
            if len(names) != 1:
                raise BuildError("extrude %r: the face selector must pick one face" % step["id"])
            return (tip, names[0])
        if "point" in spec:
            return self._corner_ref(step, spec)
        return (self.objects[spec["construct" if "construct" in spec else "step"]], "")

    def _corner_ref(self, step, spec):
        """The corner of a step, or the point of a sketch or its 3D curves, at a place in the
        design (Extent To Object on a point)."""
        from fission180 import extrude_to_point, sketch3d

        owner = self.objects[spec["of"]]
        wanted = App.Vector(*(float(v) for v in spec["point"]))
        for obj in (owner, sketch3d.curves_of(owner)):
            if obj is None:
                continue
            for n in range(1, len(obj.Shape.Vertexes) + 1):
                at = extrude_to_point.where(obj, "Vertex%d" % n)
                if at is not None and (at - wanted).Length <= 1e-4:
                    return (obj, "Vertex%d" % n)
        raise BuildError(
            "extrude %r: %s has no corner or point at %s" % (step["id"], spec["of"], spec["point"])
        )

    def op_revolve(self, step):
        operation = step.get("operation", "join")
        feature = self._add(
            step, "PartDesign::Groove" if operation == "cut" else "PartDesign::Revolution"
        )
        sketch = self.objects[step["profile"]]
        feature.Profile = sketch
        axis = step["axis"]
        if axis == "sketch_h":
            feature.ReferenceAxis = (sketch, ["H_Axis"])
        elif axis == "sketch_v":
            feature.ReferenceAxis = (sketch, ["V_Axis"])
        else:
            feature.ReferenceAxis = (self._origin(_AXIS_ROLE[axis]), [""])
        feature.Angle = step.get("angle", 360)
        self._recompute(step, feature)
        return feature

    def op_fillet(self, step):
        base = self._tip()
        edges = selectors.select(base.Shape, step["edges"], "edges")
        if not edges:
            raise BuildError("fillet %r: the edge selector picked nothing" % step["id"])
        feature = self._add(step, "PartDesign::Fillet")
        feature.Base = (base, edges)
        feature.Radius = step["radius"]
        self._recompute(step, feature)
        return feature

    def op_chamfer(self, step):
        base = self._tip()
        edges = selectors.select(base.Shape, step["edges"], "edges")
        if not edges:
            raise BuildError("chamfer %r: the edge selector picked nothing" % step["id"])
        feature = self._add(step, "PartDesign::Chamfer")
        feature.Base = (base, edges)
        if "angle" in step:
            feature.ChamferType = "Distance and Angle"
            feature.Angle = step["angle"]
        elif "distance2" in step:
            feature.ChamferType = "Two distances"
            feature.Size2 = step["distance2"]
        else:
            feature.ChamferType = "Equal distance"
        feature.Size = step["distance"]
        self._recompute(step, feature)
        return feature

    def op_shell(self, step):
        from fission180 import shelling

        base = self._tip()
        faces = selectors.select(base.Shape, step["faces"], "faces")
        direction = step.get("direction", "inside")
        if direction not in ("inside", "outside"):
            raise BuildError("shell direction must be inside or outside")
        try:
            # The checks the Shell dialog and sf_shell make first: FreeCAD's Thickness builds a
            # wall too thick for the part as a broken solid, or turns a round one inside out,
            # without an error (2026-12-16: 30 mm inside a 60 x 40 x 10 block open at the top
            # answered "Done" and left an invalid solid 30 mm high).
            shelling.trial(
                base.Shape,
                faces,
                {"direction": direction, direction: step["thickness"], "shell_type": "sharp"},
            )
        except shelling.ShellError as exc:
            raise BuildError("shell %r: %s" % (step["id"], exc))
        options = {"direction": direction, direction: step["thickness"], "shell_type": "sharp"}
        if shelling.needs_own_feature(faces, options, base.Shape):
            # FreeCAD's Thickness gives up on these walls (a rounded box open where a round
            # meets the opening): Fission 180's own shell step builds them, as the dialog does.
            feature = shelling.make(self.body, base, faces, options, name=step["id"])
            self.objects[step["id"]] = feature
            self.ops[step["id"]] = step["op"]
            self._recompute(step, feature)
            note = getattr(feature, "Fission180Warning", "")  # (a form's wall that is not quite even)
            if note:
                self.notes.append(note)
            return feature
        feature = self._add(step, "PartDesign::Thickness")
        feature.Base = (base, faces)
        feature.Value = step["thickness"]
        feature.Mode = "Skin"
        feature.Join = "Intersection"  # sharp inner corners, like Fusion's shell
        feature.Reversed = direction == "inside"
        self._recompute(step, feature)
        if not feature.Shape.isValid():  # (as the dialog's OK: never kept broken)
            raise BuildError(
                "shell %r: %s" % (step["id"], shelling.too_thick(direction, step["thickness"]))
            )
        return feature

    def _pull_thread(self, step, base, names):
        """The faces of a modeled thread: its Thread step moves them (thread_pull.py)."""
        from fission180 import thread_pull
        from fission180.thread import ThreadError

        try:
            found = thread_pull.find(base, [base.Shape.getElement(name) for name in names])
        except ThreadError as exc:
            raise BuildError("press_pull %r: %s" % (step["id"], exc))
        if found is None:
            return None
        feature = thread_pull.pull(found, step["distance"])
        self.objects[step["id"]] = feature
        self.ops[step["id"]] = "thread"
        self._recompute(step, feature)
        notes = getattr(self, "notes", None)
        if isinstance(notes, list):
            notes.append(
                "%s makes its thread with %s moved %g mm (no step of its own)."
                % (feature.Label, found.words(), feature.FaceOffset.Value)
                + (" Its %d threads all moved." % found.threads if found.threads > 1 else "")
            )
        return feature

    def op_press_pull(self, step):
        """Fission 180's Press/Pull, exactly as the Q command builds it."""
        from fission180 import presspull, presspull_core

        base = self._tip()
        if "faces" in step:
            names = selectors.select(base.Shape, step["faces"], "faces")
            pulled = self._pull_thread(step, base, names)
            if pulled is not None:
                return pulled
            # (wave 8) offset_face: Offset Face's step (the same code, its own name)
            kind = "OffsetFace" if step.get("offset_face") else "PressPull"
            obj = presspull.make(self.body, base, names, step["distance"], step["id"], kind)
            self.objects[step["id"]] = obj
            self.ops[step["id"]] = "press_pull"
            self._recompute(step, obj)
            return obj
        if "edges" in step:  # Press Pull on edges = fillet with that radius
            fillet = self._add(dict(step, op="fillet"), "PartDesign::Fillet")
            self.ops[step["id"]] = "fillet"
            fillet.Base = (base, selectors.select(base.Shape, step["edges"], "edges"))
            fillet.Radius = step["distance"]
            self._recompute(step, fillet)
            return fillet
        # Press Pull on a fillet face = edit that fillet's radius
        names = selectors.select(base.Shape, step["fillet_face"], "faces")
        face = base.Shape.getElement(names[0])
        fillet = presspull_core.owning_fillet(self.body, face, fission180=True)
        if fillet is None:
            raise BuildError("press_pull %r: the face is not made by a fillet" % step["id"])
        prop = "Radius"
        if getattr(fillet, "Fission180Type", "") in ("FilletSets", "ChamferSets"):
            from fission180 import fillet_sets  # the size of the set that made the face

            prop, _label = fillet_sets.size_of_face(fillet, face)
            if prop is None:
                raise BuildError("press_pull %r: that round has no single size" % step["id"])
        setattr(fillet, prop, step["distance"])
        self.objects[step["id"]] = fillet
        self.ops[step["id"]] = "fillet"
        self.doc.recompute()
        if "Invalid" in list(fillet.State):
            raise BuildError(
                "press_pull %r: fillet radius %g failed" % (step["id"], step["distance"])
            )
        return fillet

    def _hole_into_part(self, feature):
        """Turn the hole round when its sketch lies under the part, as Fusion's Hole and
        Fission 180's Hole dialog do (hole.auto_flip): one direction rule for every hole."""
        from fission180 import hole

        try:
            feature.Reversed = bool(hole.auto_flip(feature))
        except Exception as exc:  # the hole keeps FreeCAD's direction
            from fission180 import warn

            warn("hole %s: direction not checked: %s" % (feature.Name, exc))

    def op_hole(self, step):
        from fission180 import bodies

        if not bodies.has_solid(self.body):  # (beta 3 QA: FreeCAD said "No base set, sketch
            # support is not Part::Feature", e.g. on a rebuild whose base was not read)
            if not bodies.solid_bodies(self.doc):
                raise BuildError(
                    "hole %r: there is no solid in %s to drill into: build its base shape first "
                    "(an extrude or a revolve)" % (step["id"], self.body.Label)
                )
            self.work_in_the_solid("drill into")
        feature = self._add(step, "PartDesign::Hole")
        feature.Profile = self.objects[step["sketch"]]
        feature.Diameter = step["diameter"]
        if step.get("through_all"):
            feature.DepthType = "ThroughAll"
        else:
            feature.DepthType = "Dimension"
            feature.Depth = step["depth"]
        feature.DrillPoint = "Flat"
        self._hole_into_part(feature)
        if "counterbore" in step:
            feature.HoleCutType = "Counterbore"
            feature.HoleCutCustomValues = True
            feature.HoleCutDiameter = step["counterbore"]["diameter"]
            feature.HoleCutDepth = step["counterbore"]["depth"]
        elif "countersink" in step:
            feature.HoleCutType = "Countersink"
            feature.HoleCutCustomValues = True
            feature.HoleCutDiameter = step["countersink"]["diameter"]
            feature.HoleCutCountersinkAngle = step["countersink"].get("angle", 90)
        self._recompute(step, feature)
        if "bodies" in step:
            from . import hole_ops

            hole_ops.cut_bodies(self, step, feature)
        return feature

    def op_pattern_rect(self, step):
        feature = self._add(step, "PartDesign::LinearPattern")
        feature.Originals = self._features(step)
        feature.Direction = (self._origin(_AXIS_ROLE[step["direction"]]), [""])
        feature.Mode = "Spacing"
        feature.Offset = step["spacing"]
        feature.Occurrences = step["count"]
        if "direction2" in step:
            feature.Direction2 = (self._origin(_AXIS_ROLE[step["direction2"]]), [""])
            feature.Mode2 = "Spacing"
            feature.Offset2 = step["spacing2"]
            feature.Occurrences2 = step["count2"]
        self._recompute(step, feature)
        return feature

    def op_pattern_circ(self, step):
        feature = self._add(step, "PartDesign::PolarPattern")
        feature.Originals = self._features(step)
        feature.Axis = (self._origin(_AXIS_ROLE[step["axis"]]), [""])
        feature.Angle = step.get("angle", 360)
        feature.Occurrences = step["count"]
        self._recompute(step, feature)
        return feature

    def op_mirror(self, step):
        feature = self._add(step, "PartDesign::Mirrored")
        feature.Originals = self._features(step)
        feature.MirrorPlane = (self._origin(_PLANE_ROLE[step["plane"]]), [""])
        self._recompute(step, feature)
        return feature

    def _text_parameter(self, name, text, comment):
        from fission180 import parameters

        if name in parameters.own_names(self.doc):
            parameters.set_unit(self.doc, name, "text")
            parameters.set_user(self.doc, name, text)
        else:
            parameters.add_user(self.doc, name, "text", text, comment)
        self.ops[name] = "parameter"
        self.doc.recompute()
        self.notes.append(
            "%s is the text %r. Use it in a sketch text: 'Rev ' + %s."
            % (name, parameters.parameters_text.value(self.doc, name), name)
        )

    def op_parameter(self, step):
        """A user parameter (Change Parameters > +): value may be an expression."""
        from fission180 import parameters

        name, text = step["name"], str(step["value"])
        # (hunt 2026-12-21) the unit: the one given, else the one the value is typed in
        # ("70 deg"), else mm for a new parameter. An existing parameter given another unit
        # is changed to it first (Fusion's Unit column), as before it was silently kept, so
        # {"name": "angle", "value": 70, "unit": "deg"} left a 70 mm "angle" and "70 deg"
        # was refused as "an angle, not a length".
        unit = step.get("unit")
        if unit is not None and step.get("several"):
            unit = _unit_typed(text) or unit  # (one unit for all of them, but "70 deg")
        texts = parameters.parameters_text.names(self.doc)
        if unit == "text" or (unit is None and name in texts):
            self._text_parameter(name, text, step.get("comment", ""))
            return
        if unit is None:
            unit = _unit_typed(text)
            if name in parameters.user_names(self.doc):
                # ("100 mm" typed for a parameter in inches: it stays in inches)
                now = parameters.unit_of_parameter(self.doc, name)
                lengths = parameters.core.LENGTH_UNITS
                if unit in lengths and now in lengths:
                    unit = None
            elif unit is None and isinstance(step["value"], str):
                # (a text without a unit is in the design's units, as in every other tool)
                unit = parameters.design_unit(self.doc)
        if unit is not None and unit not in core_units():
            raise BuildError(
                "unit %r is not one Fission 180 knows: use mm, cm, m, in, ft, deg, rad, "
                'text or "" (a plain number)' % unit
            )
        old = name in parameters.user_names(self.doc)
        if old:
            was = self.__dict__.setdefault("_values_were", {})
            was.setdefault(name, _parameter_said(self.doc, name))
            if unit is not None and unit != parameters.unit_of_parameter(self.doc, name):
                parameters.set_unit(self.doc, name, unit)
            parameters.set_user(self.doc, name, text)
            if "comment" in step:  # (it was dropped without a word)
                parameters.set_comment(self.doc, name, step["comment"])
        else:
            parameters.add_user(
                self.doc, name, "mm" if unit is None else unit, text, step.get("comment", "")
            )
        self.ops[name] = "parameter"
        if step.get("several") == "more":  # (one call: the design is computed once, at the end)
            return
        self._compute()
        were = self.__dict__.pop("_values_were", {})
        said = [(n, _parameter_said(self.doc, n), was) for n, was in were.items()]
        said = ["%s = %s (was %s)" % row for row in said if row[1] != row[2]]
        if said:  # (what the change was: blind round 3)
            self.notes.append(", ".join(said[:12]) + ".")
        if old and not parameters.users_of(self.doc, name):
            self.notes.append(unused_text([name]))
        now = parameters.unit_of_parameter(self.doc, name)
        words = {"deg": "in degrees", "rad": "in radians", "": "a plain number (no unit)"}
        words.update({"in": "in inches", "ft": "in feet", "m": "in metres"})
        if step.get("several"):
            if step.get("unit") is not None:
                self.notes.append(self._read_as(step["names"]))
        elif now not in ("mm", "deg", "rad", ""):  # (in inches: the value read, both ways)
            self.notes.append("%s is %s: %s" % (name, words[now], self._read_as([name])))
        elif not old or now != "mm" or step.get("unit") is not None:
            self.notes.append("%s is %s." % (name, words.get(now, "in " + now)))
        if now not in ("deg", "rad") and _ANGLE_NAME.search(name):
            self.notes.append(
                'Its name says an angle but it is %s: give unit "deg" for an angle.'
                % words.get(now, "in " + now)
            )

    def _read_as(self, names):
        """'width = 2 in (50.8 mm), n = 4.': what the parameters came to."""
        from fission180.ai import person_units
        from fission180 import parameters

        rows = {row["name"]: row for row in parameters.user_parameters(self.doc)}
        said = []
        for name in names[:20]:
            row = rows[name]
            text = "%s = %s" % (
                name,
                person_units.shown(row.get("shown"))
                or parameters.value_text(row["value"], row["unit"]),
            )
            said.append(
                text
                + (" (%.6g mm)" % row["value"] if row.get("shown") and row["unit"] == "mm" else "")
            )
        return (
            ", ".join(said) + (" and %d more" % (len(names) - 20) if len(names) > 20 else "") + "."
        )

    def _edit_shell(self, step, target):
        """A shell's thickness, changed the way the Shell dialog does it (shelling.update): the
        step may be FreeCAD's Thickness or Fission 180's own shell (made by the dialog, or
        switched to after an earlier edit: shell_rescue), and the new wall may need the other."""
        from fission180 import shelling

        base, names, options, formulas = shelling.read(target)
        key = "outside" if options.get("direction") == "outside" else "inside"
        options[key] = float(step["set"]["thickness"])
        formulas[key] = ""
        try:
            shelling.trial(base.Shape, names, options)
            new = shelling.update(target, base, names, options, formulas)
        except shelling.ShellError as exc:
            raise BuildError("edit %r: %s" % (step["target"], exc))
        self.objects[step["target"]] = new
        self._compute()
        broken = [o.Label for o in self.body.Group if "Invalid" in list(getattr(o, "State", []))]
        if broken:
            raise BuildError(
                "after editing %r these features broke: %s" % (step["target"], ", ".join(broken))
            )
        return new

    def op_edit(self, step):
        """Change an earlier step, like double-clicking it in Fusion's timeline."""
        target = self.objects[step["target"]]
        op = self.ops[step["target"]]
        if op == "shell" and set(step.get("set", {})) == {"thickness"} and "constraint" not in step:
            return self._edit_shell(step, target)
        if "constraint" in step:
            if op != "sketch":
                raise BuildError("edit %r: 'constraint' needs a sketch target" % step["target"])
            try:
                target.setDatum(step["constraint"], App.Units.Quantity("%r mm" % step["value"]))
            except Exception as exc:
                raise BuildError(
                    "edit %r: cannot set %s = %r: %s"
                    % (step["target"], step["constraint"], step["value"], exc)
                )
        for key, text in step.get("expressions", {}).items():
            # Fusion-style expression on a dimension: key is a step option ("distance") or,
            # for sketches, a constraint name ("base.width").
            from fission180 import parameters

            if op == "sketch":
                index = [i for i, c in enumerate(target.Constraints) if c.Name == key]
                if not index:
                    raise BuildError("edit %r: no constraint named %r" % (step["target"], key))
                path = ".Constraints[%d]" % index[0]
            elif op == "parameter":
                path = None
            else:
                path = _EDIT_PROPS.get(op, {}).get(key)
                if path is None:
                    raise BuildError(
                        "edit %r: cannot set %r on a %s step" % (step["target"], key, op)
                    )
            parameters._set(target, path, str(text), parameters.user_names(self.doc))
        for key, value in step.get("set", {}).items():
            prop = _EDIT_PROPS.get(op, {}).get(key)
            if prop is None:
                raise BuildError("edit %r: cannot set %r on a %s step" % (step["target"], key, op))
            setattr(target, prop, value)
        self._compute()
        _rescue_shells(self)
        from fission180 import timeline_ops

        if timeline_ops.mend_drafts(self.doc):  # a Draft the change broke (drafting.mend)
            self.doc.recompute()
        broken = [o.Label for o in self.body.Group if "Invalid" in list(getattr(o, "State", []))]
        if broken:
            raise BuildError(
                "after editing %r these features broke: %s" % (step["target"], ", ".join(broken))
            )
        return target

    # -- timeline (the same code as the timeline's menus and drags) ------------
    def _step_name(self, step_id):
        obj = self.objects.get(step_id)
        if obj is None:
            raise BuildError("step %r does not exist (deleted?)" % step_id)
        return obj.Name

    def op_suppress(self, step):
        """Right-click a timeline step > Suppress Features."""
        from fission180 import timeline_ops

        timeline_ops.suppress(self.doc, self._step_name(step["target"]))

    def op_unsuppress(self, step):
        from fission180 import timeline_ops

        timeline_ops.unsuppress(self.doc, self._step_name(step["target"]))

    def op_delete(self, step):
        """Right-click a timeline step > Delete."""
        from fission180 import timeline_ops

        timeline_ops.delete(self.doc, [self._step_name(step["target"])])
        self.objects.pop(step["target"], None)

    def op_move(self, step):
        """Drag a timeline step before/after another one."""
        from fission180 import timeline_ops

        name = self._step_name(step["target"])
        ref = step.get("before", step.get("after"))
        names = timeline_ops.timeline(self.doc).names()
        slot = names.index(self._step_name(ref)) + (0 if "before" in step else 1)
        try:
            timeline_ops.move(self.doc, name, slot)
        except timeline_ops.TimelineError as exc:
            raise BuildError("move %r: %s" % (step["target"], exc))

    def op_roll(self, step):
        """Drag the history marker after a step (or to the end, or to the start)."""
        from fission180 import timeline_core, timeline_ops

        tl = timeline_ops.timeline(self.doc)
        if step.get("start"):
            # Fusion's Move to Beginning: before every step, an empty design.
            tips, before = timeline_core.marker_for_slot(tl, 0)
            timeline_ops.roll(self.doc, tips, before=before)
            return
        if "before" in step:
            # the marker dropped right before a step (a component's step, its captured move:
            # components-2)
            slot = tl.names().index(self._step_name(step["before"]))
            tips, before = timeline_core.marker_for_slot(tl, slot)
            timeline_ops.roll(self.doc, tips, before=before)
            return
        if step.get("end"):
            tips = timeline_core.tips_for_count(tl, len(tl.items))
        else:
            tips = timeline_core.tips_for_item(tl, tl.names().index(self._step_name(step["after"])))
        if tips:
            timeline_ops.roll(self.doc, tips)
            _rescue_shells(self)

    def shape(self):
        return self.body.Shape

    def op_blend_fillet(self, step):
        """Fusion's Fillet dialog (fission180/blend.py, exactly what the F command builds)."""
        return self._blend(step, "fillet", {"radius": step["radius"]})

    def op_blend_chamfer(self, step):
        """Fusion's Chamfer dialog: equal / two distances (+ flip) / distance and angle."""
        options = {
            "chamfer_type": step.get("chamfer_type", "equal"),
            "distance": step["distance"],
            "distance2": step.get("distance2", step["distance"]),
            "angle": step.get("angle", 45.0),
            "flip": bool(step.get("flip", False)),
        }
        return self._blend(step, "chamfer", options)

    def _blend(self, step, kind, options):
        from fission180 import blend

        base = self._tip()
        info = blend.ShapeInfo(base.Shape)
        refs = []
        for key, what in (("edges", "edges"), ("faces", "faces")):
            if key in step:
                refs += selectors.select(base.Shape, step[key], what)
        for name in step.get("features", []):
            if name not in self.objects:
                raise BuildError("%s %r: unknown feature %r" % (kind, step["id"], name))
            refs += blend.feature_edges(self.objects[name], info)
        if not refs:
            raise BuildError(
                "%s %r: nothing picked: no edge or face of the part matches the selector "
                "(query_geometry with fewer filters lists the edges and faces there are, with "
                "their type, size and where they are)" % (kind, step["id"])
            )
        try:
            # the dialog refuses what fails here; Fission 180's own step where only another
            # route than the kernel's one run builds it (after a modeled thread)
            feature = blend.make_best(self.body, base, refs, kind, options, step["id"])
        except blend.BlendError as exc:
            raise BuildError("%s %r: %s" % (kind, step["id"], exc))
        self.objects[step["id"]] = feature
        self.ops[step["id"]] = kind  # "edit" steps then use the fillet/chamfer option names
        self._recompute(step, feature)
        return feature


# -- sketch geometry with Fusion-like dimensions --------------------------
def draw(sketch, geometry, first_index=0, notes=None, full=None):
    """Add create_sketch geometry items (rect, center_rect, circle, polyline, polygon, slot,
    line, ellipse, spline_loop, segments) to a sketch, with Fusion-style named dimensions.
    Used by the "sketch" step and by the AI tool that draws in an existing sketch. notes: a
    list that gets what the answer should also say (a spline that swings out). full (an
    outlines.Full): the shapes without dimensions of their own are left to it (full.finish)."""
    # (wave 8, ai-speed) the circles' dimensions are added together, before the next item
    # (so every constraint keeps its number): FreeCAD solves the whole sketch after each
    # constraint added alone, and a sketch of 320 circles took 216 s to draw (0.2 s a solve);
    # the circles are drawn where their dimensions put them, so nothing moves without it
    pending = []
    fitted = []  # the splines whose points are shown as fit points, once all is drawn
    shared = _Middles(full, notes)
    for i, item in enumerate(geometry):
        name = item.get("name", "g%d" % (i + first_index))
        if "circle" in item:
            made = _circle_constraints(sketch, name, *item["circle"])
            pending += shared.circle(sketch, i, name, item["circle"], made)
            continue
        if "rect" in item:
            x0, y0, x1, y1 = item["rect"]
            pending += _rect_constraints(
                sketch, name, min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)
            )
            continue
        if "center_rect" in item:
            pending += _center_rect_constraints(sketch, name, *item["center_rect"])
            continue
        _add_named(sketch, pending)
        if "circle" in item:
            _circle(sketch, name, *item["circle"])
        elif "polyline" in item:
            if full is None:
                _polyline(sketch, item["polyline"])
            else:
                pts = item["polyline"]
                if len(pts) > 3 and _same_place(pts[0], pts[-1]):
                    pts = pts[:-1]
                start = len(sketch.Geometry)
                for a, b in zip(pts, pts[1:] + pts[:1]):
                    sketch.addGeometry(Part.LineSegment(_v(*a), _v(*b)))
                full.chain(start, len(pts), name, i)
        elif "polygon" in item:
            spec = item["polygon"]
            cx, cy = spec["center"]
            r, n = spec["radius"], spec["sides"]
            start = math.radians(spec.get("rotation", 0))
            pts = [
                [
                    cx + r * math.cos(start + 2 * math.pi * k / n),
                    cy + r * math.sin(start + 2 * math.pi * k / n),
                ]
                for k in range(n)
            ]
            # (its corners joined only: two of a hexagon's six sides held level stay behind as
            # construction lines when a Fillet uses them up)
            start = _lines_closed(sketch, pts)
            if full is not None:
                full.others.append(("polygon", (start, n, name)))
        elif "slot" in item:
            _slot(sketch, name, *item["slot"], shared=shared.slot(i, name, item["slot"]))
        elif "line" in item:  # one open line (a line across a face to find its middle)
            x0, y0, x1, y1 = item["line"]
            curve = sketch.addGeometry(Part.LineSegment(_v(x0, y0), _v(x1, y1)))
            if full is not None:
                full.line(curve, name, i)
        elif "ellipse" in item:  # [cx, cy, major radius (along X), minor radius]
            cx, cy, major, minor = item["ellipse"]
            if minor > major:  # (taller than wide: its long axis is along Y)
                shape = Part.Ellipse(_v(cx, cy + minor), _v(cx + major, cy), _v(cx, cy))
            else:
                shape = Part.Ellipse(_v(cx, cy), major, minor)
            curve = sketch.addGeometry(shape)
            if full is not None:
                full.others.append(("ellipse", (curve, cx, cy, major, minor, name)))
        elif "spline_loop" in item:  # a closed smooth B-spline through the points
            pts = item["spline_loop"]
            if len(pts) > 3 and _same_place(pts[0], pts[-1]):
                pts = pts[:-1]  # (it closes by itself)
            if _centripetal(item):
                curve = _fit_spline(pts, closed=True)
            else:
                curve = Part.BSplineCurve()
                curve.interpolate([_v(x, y) for x, y in pts], PeriodicFlag=True)
            index = sketch.addGeometry(curve)
            if _centripetal(item):
                fitted.append(index)
            if full is not None:
                full.others.append(("hold", (index,)))
        elif "control_spline" in item:  # a spline by its control points (spline_def)
            index = sketch.addGeometry(_control_spline(item["control_spline"]))
            if full is not None:
                full.others.append(("hold", (index,)))
        elif "segments" in item:  # a closed chain of lines, arcs and open splines
            start = len(sketch.Geometry)
            pieces = [_segment(segment, notes) for segment in item["segments"]]
            for piece, segment in zip(pieces, item["segments"]):
                index = sketch.addGeometry(piece)
                if _centripetal(segment):
                    fitted.append(index)
            if notes is not None:
                loose = _loose_ends(pieces)
                if loose:
                    notes.append(loose)
            if full is None:
                join_curves(sketch, start)
            else:
                full.chain(start, len(pieces), name, i)
    _add_named(sketch, pending)
    show_fit_points(sketch, fitted)


MOST_FIT_POINTS = 60  # a spline of more points keeps them to itself (each is a curve to solve)


def show_fit_points(sketch, indexes):
    """The points these splines run through shown in the sketch, to be dragged (sketch_fit_points;
    the curves stay exactly as they are)."""
    from fission180 import sketch_fit_points

    for index in indexes:
        curve = sketch.Geometry[index]
        if curve.NbKnots <= MOST_FIT_POINTS and curve.Degree > 1:
            sketch_fit_points.show(sketch, index)


def _centripetal(spec):
    """A spline asks for the curve of spline_fit.py ("fit": "centripetal")."""
    kind = spec.get("fit")
    if kind in (None, "chord"):
        return False
    if kind != "centripetal":
        raise BuildError('spline: "fit" is "centripetal" or left out, not %r' % (kind,))
    if "tangents" in spec:
        raise BuildError('spline: "fit": "centripetal" finds its own ends: leave tangents out')
    return True


def _fit_spline(points, closed=False):
    """The curve through the points with centripetal spacing (fission180/ai/spline_fit.py)."""
    from fission180.ai import spline_def, spline_fit

    try:
        return spline_def.build(spline_fit.through(points, closed), lambda p: _v(p[0], p[1]))
    except (spline_fit.FitError, spline_def.SplineError) as exc:
        raise BuildError("spline: %s" % exc)


def _same_place(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1]) <= 1e-7


def _loose_ends(pieces):
    """A sentence when the pieces of a "segments" chain, meant to be closed, leave ends that
    meet nothing (no area is made there), else None."""
    try:
        ends = []
        for piece in pieces:
            a, b = piece.StartPoint, piece.EndPoint
            if (a - b).Length > 1e-4:
                ends += [a, b]
        loose = [
            p
            for i, p in enumerate(ends)
            if not any(i != j and (p - q).Length <= 1e-4 for j, q in enumerate(ends))
        ]
        if not loose:
            return None
        return "Careful: the segments do not close: %s." % (
            "the end at [%g, %g] meets nothing" % (loose[0].x, loose[0].y)
            if len(loose) == 1
            else "the ends at %s meet nothing"
            % ", ".join("[%g, %g]" % (p.x, p.y) for p in loose[:4])
        )
    except Exception:
        return None


def _add_named(sketch, pending):
    """Add [(constraint, name)] in one go (one solve at the next recompute), then name them;
    empties the list."""
    if not pending:
        return
    indexes = sketch.addConstraint([c for c, _name in pending])
    for index, (_c, name) in zip(indexes, pending):
        if name:
            sketch.renameConstraint(index, name)
    del pending[:]


def _circle_constraints(sketch, name, cx, cy, r):
    """The circle drawn, its dimensions as _circle gives them, not added yet."""
    g = sketch.addGeometry(Part.Circle(_v(cx, cy), App.Vector(0, 0, 1), r))
    return [
        (Sketcher.Constraint("Diameter", g, 2.0 * r), name + ".diameter"),
        (Sketcher.Constraint("DistanceX", -1, 1, g, 3, cx), name + ".x"),
        (Sketcher.Constraint("DistanceY", -1, 1, g, 3, cy), name + ".y"),
    ]


def _v(x, y):
    return App.Vector(x, y, 0)


def _lines_closed(sketch, pts):
    first = sketch.GeometryCount
    n = len(pts)
    for i in range(n):
        sketch.addGeometry(Part.LineSegment(_v(*pts[i]), _v(*pts[(i + 1) % n])))
    sketch.addConstraint(
        [Sketcher.Constraint("Coincident", first + i, 2, first + (i + 1) % n, 1) for i in range(n)]
    )
    return first


def _named(sketch, constraint, name):
    index = sketch.addConstraint(constraint)
    sketch.renameConstraint(index, name)
    return index


def _rect_constraints(sketch, name, x0, y0, x1, y1):
    """Rectangle dimensioned like Fusion: <name>.width, <name>.height, and its
    corner located from the origin by <name>.x / <name>.y. Drawn; what holds it is not added
    yet: FreeCAD solves the whole sketch each time something is (49 rectangles: 25 s)."""
    g, out = _box_drawn(sketch, x0, y0, x1, y1)
    return out + [
        (Sketcher.Constraint("DistanceX", g, 1, g, 2, x1 - x0), name + ".width"),
        (Sketcher.Constraint("DistanceY", g + 1, 1, g + 1, 2, y1 - y0), name + ".height"),
        (Sketcher.Constraint("DistanceX", -1, 1, g, 1, x0), name + ".x"),
        (Sketcher.Constraint("DistanceY", -1, 1, g, 1, y0), name + ".y"),
    ]


def _box_drawn(sketch, x0, y0, x1, y1):
    """(its first line, [(constraint, None)] that keep it a box)"""
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    g = sketch.GeometryCount
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(_v(*pts[i]), _v(*pts[(i + 1) % 4])))
    held = [Sketcher.Constraint("Coincident", g + i, 2, g + (i + 1) % 4, 1) for i in range(4)]
    held += [Sketcher.Constraint("Horizontal", g), Sketcher.Constraint("Horizontal", g + 2)]
    held += [Sketcher.Constraint("Vertical", g + 1), Sketcher.Constraint("Vertical", g + 3)]
    return g, [(c, None) for c in held]


def _center_rect_constraints(sketch, name, cx, cy, w, h):
    """Center rectangle: editing width/height keeps the centre fixed, as in Fusion."""
    x0, y0, x1, y1 = cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0
    g, out = _box_drawn(sketch, x0, y0, x1, y1)
    center = sketch.addGeometry(Part.Point(_v(cx, cy)), True)
    return out + [
        (Sketcher.Constraint("Symmetric", g, 1, g + 1, 2, center, 1), None),
        (Sketcher.Constraint("DistanceX", g, 1, g, 2, w), name + ".width"),
        (Sketcher.Constraint("DistanceY", g + 1, 1, g + 1, 2, h), name + ".height"),
        (Sketcher.Constraint("DistanceX", -1, 1, center, 1, cx), name + ".x"),
        (Sketcher.Constraint("DistanceY", -1, 1, center, 1, cy), name + ".y"),
    ]


def _circle(sketch, name, cx, cy, r):
    g = sketch.addGeometry(Part.Circle(_v(cx, cy), App.Vector(0, 0, 1), r))
    _named(sketch, Sketcher.Constraint("Diameter", g, 2.0 * r), name + ".diameter")
    _named(sketch, Sketcher.Constraint("DistanceX", -1, 1, g, 3, cx), name + ".x")
    _named(sketch, Sketcher.Constraint("DistanceY", -1, 1, g, 3, cy), name + ".y")


def _segment(spec, notes=None):
    """One piece of a "segments" chain: {"line": [x0, y0, x1, y1]}, {"arc": [cx, cy, r, a0,
    a1]} (degrees, counter-clockwise) or {"spline": [[x, y], ...], "tangents": [[tx, ty],
    [tx, ty]]} (an open B-spline through the points, optionally with its end tangents: their
    directions; their lengths do not matter), or {"spline": ..., "fit": "centripetal"} (the curve
    of spline_fit.py). notes: a list that gets a sentence when the
    spline swings out between two of its points."""
    if "line" in spec:
        x0, y0, x1, y1 = spec["line"]
        return Part.LineSegment(_v(x0, y0), _v(x1, y1))
    if "arc" in spec:
        cx, cy, r, a0, a1 = spec["arc"]
        circle = Part.Circle(_v(cx, cy), App.Vector(0, 0, 1), r)
        return Part.ArcOfCircle(circle, math.radians(a0), math.radians(a1))
    if "spline" in spec:
        if _centripetal(spec):
            return _fit_spline(spec["spline"])
        points = [_v(x, y) for x, y in spec["spline"]]
        curve = Part.BSplineCurve()
        if "tangents" in spec:
            # Directions, made unit length and not scaled by OpenCASCADE (Luca's NREAL
            # benchmark: with Scale=True reversing the chain changed the curve by 9 um, and an
            # unscaled tangent of any other length than 1 made a loop)
            ends = []
            for tx, ty in spec["tangents"]:
                direction = _v(tx, ty)
                if direction.Length < 1e-12:
                    raise BuildError("segment spline: a tangent of length 0 has no direction")
                ends.append(direction.normalize())
            tangents = [ends[0]] + [_v(0, 0)] * (len(points) - 2) + [ends[1]]
            flags = [True] + [False] * (len(points) - 2) + [True]
            curve.interpolate(points, Tangents=tangents, TangentFlags=flags, Scale=False)
        else:
            curve.interpolate(points)
        if notes is not None:
            said = _swings_out(curve, points, "tangents" in spec)
            if said:
                notes.append(said)
        return curve
    if "control_spline" in spec:
        return _control_spline(spec["control_spline"])
    raise BuildError("segment %r: expected 'line', 'arc', 'spline' or 'control_spline'" % (spec,))


def _control_spline(spec):
    """A spline by its definition (fission180/ai/spline_def: what get_sketch and query_geometry
    give; control points alone: clamped, evenly spaced knots, degree 3)."""
    from fission180.ai import spline_def

    try:
        return spline_def.build(spec, lambda p: _v(p[0], p[1]))
    except (spline_def.SplineError, TypeError, IndexError, ValueError) as exc:
        raise BuildError(str(exc))


def _swings_out(curve, points, tangents):
    """A sentence when the spline bends away where its points do not ask for it; None
    otherwise. Two tests: an end tangent that fights its points (the curve leaves the spline
    the same points make without tangents by more than half the end's gap: with points 0.03
    mm apart at an end, a tangent 20 to 60 degrees off them swung the curve 0.15 to 0.34 mm
    out, which compare's sample grid did not see), and a hook between any two neighbouring
    points (more than half their distance off the straight line between them)."""
    try:
        params = [curve.parameter(p) for p in points]

        def samples(curve_, u0, u1, n=24):
            return [curve_.value(u0 + (u1 - u0) * k / float(n)) for k in range(1, n)]

        if tangents and len(points) > 2:
            free = Part.BSplineCurve()
            free.interpolate(points)
            free_edge = free.toShape()
            for end, (i0, i1, near) in enumerate(
                ((0, 2, 1), (len(points) - 3, len(points) - 1, len(points) - 2))
            ):
                gap = (points[near] - points[0 if end == 0 else -1]).Length
                if gap <= 0:
                    continue
                far = max(
                    free_edge.distToShape(Part.Vertex(p))[0]
                    for p in samples(curve, params[i0], params[i1], 48)
                )
                if far > 0.5 * gap and far > 1e-3:
                    side = "first" if end == 0 else "last"
                    return (
                        "Careful: the %s tangent does not point along the %s points (%.3g mm "
                        "apart): the spline bends up to %.3g mm away from where the points alone "
                        "put it, which compare's sample grid may not see. Leave that tangent out "
                        "or check its direction." % (side, side, gap, far)
                    )
        worst = None
        for i in range(len(points) - 1):
            a, b = points[i], points[i + 1]
            chord = (b - a).Length
            if chord <= 0:
                continue
            far = 0.0
            for p in samples(curve, params[i], params[i + 1]):
                t = max(0.0, min(1.0, (p - a).dot(b - a) / (chord * chord)))
                far = max(far, (p - (a + (b - a) * t)).Length)
            if far > 0.5 * chord and far > 1e-3 and (worst is None or far / chord > worst[0]):
                worst = (far / chord, i, far, chord)
        if worst is None:
            return None
        _ratio, i, far, chord = worst
        return (
            "Careful: the spline swings %.3g mm away from the straight line between its points "
            "%d and %d (%.3g mm apart), a hook compare's sample grid may not see."
            % (far, i + 1, i + 2, chord)
        )
    except Exception:
        return None


def _polyline(sketch, pts):
    """A closed outline whose level and upright sides stay so, with a corner drawn on the origin
    held there, as the Line tool ties them while drawing. (Hunt of 2026-12-21: an L outline's
    thickness changed from 5 to 8 tilted every side of the bracket: only its corners were
    joined.)"""
    if len(pts) > 3 and _same_place(pts[0], pts[-1]):
        pts = pts[:-1]  # (the outline closes by itself: its first corner given again at the end)
    pts = [tuple(p) for p in pts]
    first = _lines_closed(sketch, pts)
    count = len(pts)
    level = [abs(pts[i][1] - pts[(i + 1) % count][1]) < 1e-7 for i in range(count)]
    upright = [abs(pts[i][0] - pts[(i + 1) % count][0]) < 1e-7 for i in range(count)]
    ties = [Sketcher.Constraint("Horizontal", first + i) for i in range(count) if level[i]]
    ties += [Sketcher.Constraint("Vertical", first + i) for i in range(count) if upright[i]]
    for i, (x, y) in enumerate(pts):
        if math.hypot(x, y) < 1e-7:
            ties.append(Sketcher.Constraint("Coincident", first + i, 1, -1, 1))
            break
    if all(level) or all(upright):  # (no outline at all: nothing to hold)
        return
    _tie(sketch, ties)


def _tie(sketch, ties):
    """Add constraints to curves just drawn that already fit them. When the solver finds one
    too many, or would move the drawing, they are left out: it stays exactly as given."""
    if not ties:
        return False
    first = len(sketch.Constraints)
    before = [_ends(g) for g in sketch.Geometry]
    sketch.addConstraint(ties)
    good = sketch.solve() == 0 and not list(getattr(sketch, "RedundantConstraints", []))
    if good:
        for old, geo in zip(before, sketch.Geometry):
            if any((a - b).Length > 1e-5 for a, b in zip(old, _ends(geo))):
                good = False
                break
    if not good:
        for index in range(len(sketch.Constraints) - 1, first - 1, -1):
            sketch.delConstraint(index)
        sketch.solve()
    return good


def _ends(geo):
    """The end points of a curve (a circle's centre)."""
    if hasattr(geo, "StartPoint"):
        return [geo.StartPoint, geo.EndPoint]
    return [geo.Center] if hasattr(geo, "Center") else []


# More curves than this in one chain (a traced picture, a gear's teeth) are not tied: the
# solver works on all of them at every change
CHAIN_LIMIT = 80


def join_curves(sketch, first, count=None):
    """The curves just drawn (from curve `first`: an outline of `segments`, a path): the ends
    that meet joined, smoothly where they run on smoothly, level and upright lines kept so, an
    end drawn on the origin held there. Without it the first dimension on a side pulled the
    outline or path open, and the extrude or pipe of it failed (hunt of 2026-12-21)."""
    if count is None:
        count = len(sketch.Geometry) - first
    if count > CHAIN_LIMIT:
        return
    lines, plain, smooth = [], [], []
    held = []  # (point, curve, which end) of the ends so far
    origin = False
    for a in range(first, first + count):
        geo = sketch.Geometry[a]
        if not hasattr(geo, "StartPoint"):
            continue  # (a circle, a point)
        for pos in (1, 2):
            try:
                point = sketch.getPoint(a, pos)
            except Exception:
                continue
            twin = next((h for h in held if (h[0] - point).Length < 1e-6), None)
            if twin is None:
                held.append((point, a, pos))
                if not origin and point.Length < 1e-7:
                    lines.append(Sketcher.Constraint("Coincident", a, pos, -1, 1))
                    origin = True
            elif twin[1] != a:
                ends = (twin[1], twin[2], a, pos)
                plain.append(Sketcher.Constraint("Coincident", *ends))
                runs_on = _runs_on(sketch, *ends)
                smooth.append(Sketcher.Constraint("Tangent", *ends) if runs_on else plain[-1])
        if isinstance(geo, Part.LineSegment):
            step = geo.EndPoint - geo.StartPoint
            if abs(step.y) < 1e-7:
                lines.append(Sketcher.Constraint("Horizontal", a))
            elif abs(step.x) < 1e-7:
                lines.append(Sketcher.Constraint("Vertical", a))
    if not _tie(sketch, lines + smooth) and not _tie(sketch, lines + plain):
        _tie(sketch, plain)


def _runs_on(sketch, a, pos_a, b, pos_b):
    """Two curves meet without a corner, one of them an arc (two lines in a row are not tied:
    FreeCAD's tangent of two lines makes them one line for good)."""
    geos = (sketch.Geometry[a], sketch.Geometry[b])
    if not any(isinstance(g, Part.ArcOfCircle) for g in geos):
        return False
    if not all(isinstance(g, (Part.ArcOfCircle, Part.LineSegment)) for g in geos):
        return False
    ways = []
    for geo, pos in zip(geos, (pos_a, pos_b)):
        way = geo.tangent(geo.FirstParameter if pos == 1 else geo.LastParameter)[0]
        ways.append(way.normalize() * (1.0 if pos == 2 else -1.0))  # (out of the curve's end)
    return (ways[0] + ways[1]).Length < 1e-6


class _Middles:
    """The middles of the circles and slots of one call, for a sketch that comes fully defined:
    a circle in the middle of a slot's end (or of another circle) is held on that middle, so one
    pair of dimensions places both. (Each had its own: a bar made longer left its hole behind,
    blind round 1.) Not when a middle is given as a parameter: it follows that."""

    def __init__(self, full, notes):
        self.full, self.notes, self.places = full, notes, []

    def _own(self, i, kind, slots):
        """Whether one of these numbers of the item is a formula."""
        given = getattr(self.full, "given", None) or {}
        return any("geometry[%d].%s[%d]" % (i, kind, n) in given for n in slots)

    def _find(self, x, y):
        return next((p for p in self.places if _same_place(p[0], (x, y))), None)

    def _say(self, name, other):
        if self.notes is not None:
            self.notes.append("%s sits on the middle of %s: they move together." % (name, other))

    def circle(self, sketch, i, name, values, made):
        """The constraints to add for a circle just drawn (made: _circle_constraints')."""
        if self.full is None or self._own(i, "circle", (0, 1)):
            return made
        curve, place = made[0][0].First, self._find(*values[:2])
        if place is None:
            self.places.append((tuple(values[:2]), curve, "%s (%s.x, %s.y)" % (name, name, name)))
            return made
        self._say(name, place[2])
        return [made[0], (Sketcher.Constraint("Coincident", curve, 3, place[1], 3), "")]

    def slot(self, i, name, values):
        """{end (0, 1): the curve whose middle it sits on}; its own middles are kept."""
        if self.full is None:
            return None
        found = {}
        for end, n in ((0, 0), (1, 2)):
            if self._own(i, "slot", (n, n + 1)):
                continue
            place = self._find(values[n], values[n + 1])
            if place is not None:
                found[end] = place[1]
                self._say("%s's %s end" % (name, "first" if end == 0 else "second"), place[2])
        return _SlotEnds(self, name, values, found, i)


class _SlotEnds:
    """What _slot needs to know of the middles, and tells when its ends are drawn."""

    def __init__(self, middles, name, values, found, i):
        self.middles, self.name, self.values, self.found, self.i = middles, name, values, found, i

    def drawn(self, near, far):
        for end, n, curve, tag in ((0, 0, near, ""), (1, 2, far, "2")):
            if end in self.found or self.middles._own(self.i, "slot", (n, n + 1)):
                continue
            words = "%s (%s.x%s, %s.y%s)" % (self.name, self.name, tag, self.name, tag)
            self.middles.places.append((tuple(self.values[n : n + 2]), curve, words))


def _slot(sketch, name, x1, y1, x2, y2, width, shared=None):
    """Straight slot between two centre points, as Fusion's centre-to-centre slot: the sides
    tangent to the ends, with the dimensions <name>.width, <name>.x / .y (the first centre)
    and <name>.x2 / .y2 (the second)."""
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    if length < 1e-9:
        raise BuildError("slot needs two different centre points")
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux
    r = width / 2.0
    theta = math.atan2(uy, ux)
    z = App.Vector(0, 0, 1)
    first = len(sketch.Geometry)
    sketch.addGeometry(Part.LineSegment(_v(x1 + nx * r, y1 + ny * r), _v(x2 + nx * r, y2 + ny * r)))
    sketch.addGeometry(
        Part.ArcOfCircle(Part.Circle(_v(x2, y2), z, r), theta - math.pi / 2, theta + math.pi / 2)
    )
    sketch.addGeometry(Part.LineSegment(_v(x2 - nx * r, y2 - ny * r), _v(x1 - nx * r, y1 - ny * r)))
    sketch.addGeometry(
        Part.ArcOfCircle(
            Part.Circle(_v(x1, y1), z, r), theta + math.pi / 2, theta + 3 * math.pi / 2
        )
    )
    # (side 1 from end 1 to end 2, the arc round centre 2, side 2 back, the arc round centre 1)
    top, far, low, near = first, first + 1, first + 2, first + 3
    tied = _tie(
        sketch,
        [
            Sketcher.Constraint("Tangent", top, 2, far, 2),
            Sketcher.Constraint("Tangent", low, 1, far, 1),
            Sketcher.Constraint("Tangent", low, 2, near, 2),
            Sketcher.Constraint("Tangent", top, 1, near, 1),
            Sketcher.Constraint("Equal", far, near),
        ],
    )
    if tied:
        ends = [
            [
                (Sketcher.Constraint("DistanceX", -1, 1, curve, 3, x), name + ".x" + tag),
                (Sketcher.Constraint("DistanceY", -1, 1, curve, 3, y), name + ".y" + tag),
            ]
            for curve, x, y, tag in ((near, x1, y1, ""), (far, x2, y2, "2"))
        ]
        if shared is not None:
            for end, curve in shared.found.items():
                own = far if end else near
                ends[end] = [(Sketcher.Constraint("Coincident", own, 3, curve, 3), "")]
            shared.drawn(near, far)
        _add_named(
            sketch,
            [(Sketcher.Constraint("Diameter", near, width), name + ".width")] + ends[0] + ends[1],
        )


from . import sketch_ops  # noqa: E402,F401  (registers Builder.op_sketch_* steps)
from . import hole_ops  # noqa: E402,F401  (registers op_hole_at, op_hole_points, op_thread)
from . import revolve_ops  # noqa: E402,F401  (registers Builder.op_sf_revolve* steps)
from . import pattern_ops  # noqa: E402,F401  (registers the Fusion pattern / mirror steps)
from . import shell_draft_ops  # noqa: E402,F401  (registers op_sf_shell, op_sf_draft, op_sf_scale)
from . import bodies_ops  # noqa: E402,F401  (registers the body-tool steps: combine...)
from . import blend_ops  # noqa: E402,F401  (registers op_blend_insert, op_blend_edit)
from . import inspect_ops  # noqa: E402,F401  (registers op_construct*, op_body_material)
from . import primitive_ops  # noqa: E402,F401  (registers Box/Cylinder/Sphere/Torus/Coil/Pipe)
from . import sweep_loft_ops  # noqa: E402,F401  (registers the sweep / loft / rib / web steps)
from . import extrude_bodies_ops  # noqa: E402,F401  (extrudes through several bodies)
from . import emboss_ops  # noqa: E402,F401  (registers op_emboss)
from . import direct_ops  # noqa: E402,F401  (history on/off and the Modify tools)
from . import surface_ops  # noqa: E402,F401  (registers op_sf_surface, op_sf_surface_edit)
from . import fillet2_ops  # noqa: E402,F401  (radius sets, rule, full round: fillet_sets.py)
from . import component_ops  # noqa: E402,F401  (whole components: move, paste, patterns)
from . import modify2_ops  # noqa: E402,F401  (Modify part 2: compute option, draft, ...)
from . import gear_ops  # noqa: E402,F401  (registers op_sf_gear, op_sf_gear_edit)
from . import hardware_ops  # noqa: E402,F401  (registers op_sf_hardware, op_sf_hardware_edit)
from . import sheetmetal_ops  # noqa: E402,F401  (SHEET METAL forming: rules, Flange, Hem, Bend)
from . import flatpattern_ops  # noqa: E402,F401  (SHEET METAL flat: Unfold, Refold, Rip)
from . import plastic_ops  # noqa: E402,F401  (PLASTIC: rules, Boss, Rest)
from . import plastic2_ops  # noqa: E402,F401  (PLASTIC: Snap Fit, Lip)
from . import surface3_ops  # noqa: E402,F401  (SURFACE part 3)
from . import manufacture_ops  # noqa: E402,F401  (MANUFACTURE: setups, operations, post)
from . import animation_ops  # noqa: E402,F401  (ANIMATION: storyboards, explode, transform)


def _rescue_shells(builder):
    """FreeCAD Thickness steps an earlier change broke become Fission 180's shell, as in the
    window (fission180/shell_rescue.py); the steps' ids follow the new objects."""
    from fission180 import shell_rescue

    labels = {}
    for key, obj in builder.objects.items():
        try:
            labels[key] = obj.Label
        except Exception:
            pass
    for new in shell_rescue.repair(builder.doc):
        for key, label in labels.items():
            if label != new.Label:
                continue
            try:
                builder.objects[key].Name
            except Exception:  # (the old step was removed: the id now names the new one)
                builder.objects[key] = new


_ANGLE_NAME = re.compile(r"(?i)(angle|tilt|taper|draft|slope|lean|incline|deg)")
_UNIT_TYPED = re.compile(  # (also "1 1/2 in", 3/4")
    r"^\s*[-+]?[\d.]+(?:\s+\d+/\d+)?(?:\s*[-+*/]\s*[\d.]+)*\s*(mm|cm|m|in|ft|deg|rad|°|\"|')\s*$"
)


UNUSED = (
    'Nothing uses %s yet, so no size changed: give its name as a value ("distance": "%s"), '
    "or tie a size to it with set_model_parameter or set_sketch_dimension (expression)."
)
_UNUSED_SAID = re.compile(
    r" *" + re.escape(UNUSED).replace("%s", r"([^:\"]+?)", 1).replace("%s", r"[^\"]+?")
)


def unused_text(names):
    """The note for parameters that were changed while nothing uses them."""
    return UNUSED % (", ".join(names), names[0])


def unused_once(rows, still=lambda name: True):
    """The answers of a run of steps with that note said once, for all the parameters nothing
    uses at the end of it (`still`): (rows, the note or "")."""
    names = []

    def take(found):
        names.extend(n for n in found.group(1).split(", ") if n not in names)
        return ""

    rows = [_UNUSED_SAID.sub(take, row) for row in rows]
    names = [n for n in names if still(n)]
    return rows, unused_text(names) if names else ""


def core_units():
    from fission180 import parameters_core

    return parameters_core.PARAMETER_UNITS


def _parameter_said(doc, name):
    """ "34 mm", "3/8 in": the value a user parameter has now."""
    from fission180 import parameters
    from fission180.ai import person_units

    row = next((r for r in parameters.user_parameters(doc) if r["name"] == name), None)
    if row is None:
        return ""
    return person_units.shown(row.get("shown") or parameters.value_text(row["value"], row["unit"]))


def _unit_typed(text):
    """The unit a plain value is typed in ("70 deg" -> "deg", "10 mm" -> "mm"), else None (a
    bare number or a formula of other parameters)."""
    found = _UNIT_TYPED.match(str(text))
    if not found:
        return None
    return {"°": "deg", '"': "in", "'": "ft"}.get(found.group(1), found.group(1))
