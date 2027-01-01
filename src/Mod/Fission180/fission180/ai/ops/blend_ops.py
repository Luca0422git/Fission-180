# SPDX-License-Identifier: LGPL-2.1-or-later
"""Design steps for history edits around Fusion-style fillets and chamfers, built with
the same code as the Fillet / Chamfer dialogs (fission180/blend.py). Registered on
core.Builder when the package is imported.

  {"op": "blend_insert", "id": "c1", "kind": "fillet" | "chamfer", <options>,
   "edges": sel, "faces": sel}
      A Fillet / Chamfer made while the timeline marker is rolled back (after a "roll"
      step): it goes in at the marker, and the blends after it keep their edges (FreeCAD
      alone lost them: "Invalid edge link"). Options as blend_fillet / blend_chamfer:
      "radius"; "distance", "chamfer_type", "distance2", "angle", "flip".

  {"op": "blend_edit", "target": "f1", "add_edges": sel, "add_faces": sel,
   "set": {"radius": 3}}
      Double-click a Fillet / Chamfer in the timeline, pick more edges / faces (selectors on
      the shape it is applied to) and/or change its options; the blends after it keep
      their edges.
"""

from . import selectors
from .core import Builder, BuildError

OPTIONS = ("radius", "chamfer_type", "distance", "distance2", "angle", "flip")


def _options(kind, step):
    from fission180 import blend

    options = blend.default_options(kind)
    for key in OPTIONS:
        if key in step:
            options[key] = step[key]
    if kind == "chamfer" and "distance2" not in step and "distance" in step:
        options["distance2"] = step["distance"]
    return options


def _picks(shape, step, edge_key="edges", face_key="faces"):
    refs = []
    if edge_key in step:
        refs += selectors.select(shape, step[edge_key], "edges")
    if face_key in step:
        refs += selectors.select(shape, step[face_key], "faces")
    return refs


def _broken(builder, what):
    broken = [
        o.Label
        for o in builder.body.Group
        if "Invalid" in list(getattr(o, "State", [])) or "Error" in list(getattr(o, "State", []))
    ]
    if broken:
        raise BuildError("%s: these steps broke: %s" % (what, ", ".join(broken)))


def _needs_own(kind, base, info, refs, options):
    """Is this a size that only Fission 180's own step holds, not FreeCAD's (fillet_robust)? Raises BlendError when
    nothing builds it. The dialogs switch to that step; the AI's edit said "too big" of a 1.5 mm round that the Fillet
    dialog makes (random part 837 of seed 22)."""
    from fission180 import blend, fillet_robust

    with fillet_robust.source(base):
        blend.check_build(kind, info, refs, options)
        return bool(fillet_robust.used())


def op_blend_insert(self, step):
    from fission180 import blend

    kind = step["kind"]
    base = self._tip()
    refs = _picks(base.Shape, step)
    if not refs:
        raise BuildError(
            "blend_insert %r: nothing picked: no edge or face of the part matches the selector "
            "(query_geometry with fewer filters lists the edges and faces there are)" % step["id"]
        )
    options = _options(kind, step)
    try:
        # what fails is refused here, in words, instead of a broken step afterwards
        # (wave 7, fix-1's finding)
        feature = blend.insert(self.body, base, refs, kind, options, step["id"])
    except blend.BlendError as exc:
        raise BuildError("blend_insert %r: %s" % (step["id"], exc))
    self.objects[step["id"]] = feature
    self.ops[step["id"]] = kind
    _broken(self, "blend_insert %r" % step["id"])
    return feature


def op_blend_edit(self, step):
    from fission180 import blend

    target = self.objects[step["target"]]
    kind = blend.kind_of(target)
    if kind is None:
        raise BuildError("blend_edit %r: not a fillet or chamfer" % step["target"])
    base, refs = blend.refs_of(target)
    info = blend.ShapeInfo(base.Shape)
    refs = list(refs) + _picks(base.Shape, step, "add_edges", "add_faces")
    options = blend.read(target)
    options.update(step.get("set", {}))
    keep = blend.References(self.body, target)
    try:
        own = _needs_own(kind, base, info, refs, options)
    except blend.BlendError as exc:
        raise BuildError("blend_edit %r: %s" % (step["target"], exc))
    blend.set_refs(target, base, blend.base_subs(info, refs))
    blend.apply(target, options)
    if own:
        from fission180 import fillet_sets

        target = self.objects[step["target"]] = fillet_sets.rescue(target) or target  # (in its place in the timeline)
    blend.recompute_keeping(self.doc, keep)
    _broken(self, "blend_edit %r" % step["target"])
    return target


Builder.op_blend_insert = op_blend_insert
Builder.op_blend_edit = op_blend_edit
