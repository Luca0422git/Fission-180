# SPDX-License-Identifier: LGPL-2.1-or-later
"""Design steps for Fusion's Hole and Thread, built with the same Fission 180 code as the
Hole (H) and Thread dialogs (fission180/hole.py, fission180/thread.py). Registered on
core.Builder when the package is imported.

  {"op": "hole_at", "id": "h1", "face": <face selector>, "at": [x, y, z],
   "references": [{"edge": <edge selector>, "distance": 3}, ...], <hole options>}
      Single Hole: click `face` at `at` (body coordinates); up to two straight edges of the
      part measure the hole's centre (they follow the edges when the part changes).
      "concentric": <edge selector> instead of references: a round edge of the part, level
      with the face; the hole sits at its centre and stays there when it moves or grows.

  {"op": "hole_points", "id": "h1", "sketch": "s2", <hole options>}
      From Sketch: a hole at every point and circle centre of the sketch step; the holes go
      into the part (turned round by themselves when the sketch lies under it).

  hole options (Fusion's dialog, defaults in fission180/hole.py DEFAULTS):
      "extent": "distance" | "all" | "to", "depth", "to": {"plane": "XY"} or {"face": sel},
      "hole_type": "simple" | "counterbore" | "countersink", "diameter",
      "cbore_diameter", "cbore_depth", "csink_diameter", "csink_angle",
      "drill_point": "flat" | "angle", "drill_angle",
      "tap_type": "simple" | "clearance" | "tapped" | "taper", "standard": "iso" | "ansi",
      "size", "designation" (e.g. "M6x1", "1/4-20 UNC"), "fit": "close" | "normal" | "loose",
      "fastener" (clearance: a key of hole_tables.FASTENERS: "socket_head"...), "fastener_head"
      (true: the counterbore / countersink sized for that fastener's head, as the dialog
      fills it in), "taper_kind": "npt" | "bspt", "taper_size" (e.g. "1/8"),
      "thread_class", "direction": "right" | "left", "modeled", "full_tap", "tap_depth", "flip",
      "bodies": "auto" (every shown body in its way, Fusion's Objects to Cut) or step ids (left
      out: only the body it is on)

  {"op": "thread", "id": "t1", "faces": <face selector of cylinders>, "modeled": true,
   "full_length": true, "length": 8, "offset": 2, "from_end": false, "standard": "iso",
   "designation": "M6x1", "direction": "right"}
      Thread: the size comes from the face when no designation is given; modeled cuts the
      ISO 68-1 groove (fission180/thread_core.py has the formulas), cosmetic changes nothing.

`edit` steps can change a hole's "diameter" / "depth" and a thread's "length" / "offset" /
"modeled" / "face_offset" (every face of a modeled thread moved that far, as Offset Face on
the thread does: negative makes it looser).
"""

import FreeCAD as App
import Part

from . import selectors
from .core import _one_face, _EDIT_PROPS, _PLANE_ROLE, Builder, BuildError

HOLE_OPTIONS = (
    "extent",
    "depth",
    "hole_type",
    "diameter",
    "cbore_diameter",
    "cbore_depth",
    "csink_diameter",
    "csink_angle",
    "drill_point",
    "drill_angle",
    "tap_type",
    "standard",
    "size",
    "designation",
    "fit",
    "fastener",
    "taper_kind",
    "taper_size",
    "thread_class",
    "direction",
    "modeled",
    "full_tap",
    "tap_depth",
    "flip",
)
THREAD_OPTIONS = (
    "standard",
    "size",
    "designation",
    "thread_class",
    "direction",
    "modeled",
    "full_length",
    "length",
    "offset",
    "from_end",
    "clearance",
)

_EDIT_PROPS["thread"] = {
    "length": "Length",
    "offset": "Offset",
    "modeled": "Modeled",
    # every face of the modeled thread moved (Offset Face on a thread; modify-b)
    "face_offset": "FaceOffset",
}


def _size_and_designation(options, step):
    """Make `size` and `designation` agree, as the dialog does when one of them changes.
    hole.designation_of() looks the designation up first and hole.DEFAULTS has 'M6x1', so a
    call that gives only size "8" (or "M8") would otherwise get an M6 hole."""
    from fission180 import hole
    from fission180 import thread_tables as tables

    standard = options.get("standard") or hole.DEFAULTS["standard"]

    def by_size(text):
        text = str(text).strip()
        found = tables.designations(standard, text)
        if not found and text[:1] in ("M", "m"):
            found = tables.designations(standard, text[1:].strip())
        return found[0] if found else None  # coarse pitch first, like the dialog

    if "designation" in options:
        found = tables.find(standard, options["designation"]) or by_size(options["designation"])
        what = "designation %r" % options["designation"]
    elif "size" in options:
        found = by_size(options["size"])
        what = "size %r" % options["size"]
    else:
        return
    if found is None:
        raise BuildError(
            "%s %r: unknown %s for standard %s; sizes: %s"
            % (step["op"], step["id"], what, standard, ", ".join(tables.sizes(standard)))
        )
    options["size"] = found.size
    options["designation"] = found.label


def _checked(step, given, standard, modeled):
    from .. import thread_facts

    try:
        return thread_facts.checked(given, standard, modeled)
    except thread_facts.NotOffered as exc:
        raise BuildError("%s %r: %s" % (step["op"], step["id"], exc))


def _hole_options(builder, step):
    from fission180 import hole

    options = {k: step[k] for k in HOLE_OPTIONS if k in step}
    if "thread_class" in options:
        only = {"thread_class": options["thread_class"]}
        options.update(_checked(step, only, options.get("standard") or "iso", True))
    if "tap_depth" in options and "full_tap" not in options:
        options["full_tap"] = False  # (a tap depth alone was dropped without a word)
    _size_and_designation(options, step)
    if step.get("fastener_head"):
        from fission180 import hole_tables

        if "hole_type" not in options:
            # (the head asked for says which: a countersunk screw's hole came out plain)
            given = hole.options_with_defaults(options)
            screw = hole_tables.fastener(given["standard"], given.get("fastener") or "")
            cut = screw and hole_tables.head_cut(given["standard"], screw.key, given["size"])
            if given["tap_type"] == "clearance" and cut:
                options["hole_type"] = cut["hole_type"]
        # the dialog fills the counterbore / countersink in from the fastener's head
        options = hole.with_fastener_head(options)
    if "to" in step:
        spec = step["to"]
        if "plane" in spec:
            options["to"] = (builder._origin(_PLANE_ROLE[spec["plane"]]), "")
        else:
            tip = builder._tip()
            names = selectors.select(tip.Shape, spec["face"], "faces")
            if len(names) != 1:
                raise BuildError("%s %r: 'to' must select one face" % (step["op"], step["id"]))
            options["to"] = (tip, names[0])
    return options


def _through_the_sheet(builder, feature):
    """What to say when a countersink is deeper than the sheet it is in, or ""."""
    import math

    from fission180 import hole, sheetmetal

    if not sheetmetal.is_sheet_metal_body(builder.body):
        return ""
    o = hole.read(feature)
    if o.get("hole_type") != "countersink":
        return ""
    thickness = float(sheetmetal.rule_for_body(builder.body)["thickness"])
    lean = math.tan(math.radians(o["csink_angle"]) / 2.0)
    far = o["csink_diameter"] - 2.0 * thickness * lean
    if far <= o["diameter"] + 1e-6:
        return ""
    return (
        "The countersink is deeper than the %.3g mm sheet: it opens the hole to %.4g mm on the "
        "far side instead of %.4g mm. The largest that leaves the hole its size is %.4g mm."
        % (thickness, far, o["diameter"], o["diameter"] + 2.0 * thickness * lean)
    )


def _finish(builder, step, feature, op):
    builder.objects[step["id"]] = feature
    builder.ops[step["id"]] = op  # "edit" steps use the hole / thread option names
    builder._recompute(step, feature)
    if op == "hole":
        cut_bodies(builder, step, feature)
        try:
            builder.notes.extend(filter(None, [_through_the_sheet(builder, feature)]))
        except Exception:
            pass  # (only a remark)
    return feature


def cut_bodies(builder, step, feature):
    """The other bodies the hole goes through ("bodies": "auto" or step ids; left out: its own
    body only, as every step file before 2026-12-22 means)."""
    if "bodies" not in step:
        return
    from fission180 import hole_bodies

    if hole_bodies.cut(feature, builder._extrude_bodies(step)):
        builder._recompute(step, feature)


def _on_the_face(face, step):
    """Refuse a hole whose centre is beside the face it is asked on. hole.py takes the nearest
    point of the face (a click is a little off), so it was drilled at the face's edge, half in the
    air, and reported as done (2026-12-22, found twice). Inside a hole of a flat face is fine, and
    so is a point above or under it; a curved face takes a point up to 0.5 mm off."""
    at, loose, whole = App.Vector(*step["at"]), 0.5, face
    if selectors.face_type(face) == "plane":
        normal = App.Vector(*selectors.face_normal(face))
        at = at - normal * (at - face.CenterOfMass).dot(normal)
        # (the face maker turns the outline the right way round: a wall whose outline runs the
        # other way was "everything outside it", and a hole in its middle was refused)
        loose = 0.01
        whole = Part.makeFace([face.OuterWire], "Part::FaceMakerBullseye")
    gap, points = whole.distToShape(Part.Vertex(at))[:2]
    if gap <= loose:
        return
    from .. import where_words

    raise BuildError(
        "hole_at %r: %s is not on the face picked (at %s; its nearest point is %s, %.4g mm away). "
        "Pick the face it is on, or give a point of this one"
        % (
            step["id"],
            where_words.point(at),
            where_words.ranges(face.BoundBox),
            where_words.point(points[0][0]),
            gap,
        )
    )


def op_hole_at(self, step):
    """Fusion's Single Hole (fission180/hole.py, exactly what the H dialog builds)."""
    from fission180 import hole

    base = self._tip()
    names = selectors.select(base.Shape, step["face"], "faces")
    _one_face(base.Shape, names, "hole_at %r" % step["id"])
    _on_the_face(base.Shape.getElement(names[0]), step)
    refs = []
    for ref in step.get("references", []):
        edges = selectors.select(base.Shape, ref["edge"], "edges")
        if len(edges) != 1:
            raise BuildError("hole_at %r: each reference must select one edge" % step["id"])
        refs.append(((base, edges[0]), ref["distance"]))
    centre = None
    if step.get("concentric"):
        # (one circle may be drawn in several pieces: any of them names it)
        edges = selectors.select(base.Shape, step["concentric"], "edges")
        if refs or not edges or not hole.is_round_edge((base, edges[0])):
            raise BuildError(
                "hole_at %r: 'concentric' must select one round edge, without references"
                % step["id"]
            )
        centre = (base, edges[0])
    try:
        feature = hole.make_single(
            self.body,
            base,
            names[0],
            App.Vector(*step["at"]),
            _hole_options(self, step),
            step["id"],
            refs,
            centre,
        )
    except hole.HoleError as exc:
        raise BuildError("hole_at %r: %s" % (step["id"], exc))
    if len(hole.references(feature)) != len(refs):
        raise BuildError("hole_at %r: a reference edge could not be used" % step["id"])
    return _finish(self, step, feature, "hole")


def op_hole_points(self, step):
    """Fusion's Hole > From Sketch: every point and circle centre of a sketch step."""
    from fission180 import extrude, hole

    sketch = self.objects.get(step["sketch"])
    if sketch is None or self.ops.get(step["sketch"]) != "sketch":
        raise BuildError("hole_points %r: 'sketch' must name an earlier sketch" % step["id"])
    self.doc.recompute()
    self.work_in_the_solid("drill into")
    options = _hole_options(self, step)
    if "flip" in options and extrude.new_extrude_side(sketch) < 0:
        # (flip true: the way create_sketch's answer says that an extrude goes. On the Front plane that is against
        # FreeCAD's normal, and flip false drilled into the air there; random parts, 2026-12-31)
        options["flip"] = not options["flip"]
    try:
        feature = hole.make_from_sketch(self.body, sketch, [], options, step["id"])
    except hole.HoleError as exc:
        raise BuildError("hole_points %r: %s" % (step["id"], exc))
    return _finish(self, step, feature, "hole")


def op_thread(self, step):
    """Fusion's Thread (fission180/thread.py, exactly what the Thread dialog builds)."""
    from fission180 import thread

    base = self._tip()
    names = selectors.select(base.Shape, step["faces"], "faces")
    if not names:
        raise BuildError("thread %r: the face selector picked nothing" % step["id"])
    given = {k: step[k] for k in THREAD_OPTIONS if k in step}
    given = _checked(step, given, given.get("standard") or "iso", bool(given.get("modeled")))
    try:
        feature = thread.make(
            self.body,
            base,
            names,
            given,
            step["id"],
        )
    except thread.ThreadError as exc:
        raise BuildError("thread %r: %s" % (step["id"], exc))
    return _finish(self, step, feature, "thread")


Builder.op_hole_at = op_hole_at
Builder.op_hole_points = op_hole_points
Builder.op_thread = op_thread
