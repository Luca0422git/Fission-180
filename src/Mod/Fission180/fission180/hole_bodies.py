# SPDX-License-Identifier: LGPL-2.1-or-later
"""One Hole that goes through several bodies, like Fusion's (its "Objects to Cut": the shown
bodies in the hole's way; Autodesk help, Hole reference, and HoleFeatureInput.participantBodies:
"all bodies that are intersected by the hole will participate").

FreeCAD's Hole cuts its own body only: the pin hole through a hinge drilled the box's half and
stopped, without a word, at the lid's. The hole is the lead and the other bodies get the hidden
follower steps a cut by Extrude has (extrude_bodies.py); the list of bodies sits in the hole's
own meta ("bodies"). A hole without that list (made before, or by a script) cuts its own body.
The dialog's side: HoleRow below, on bodies_row_ui.BodiesRow; the AI's: cut()."""

import FreeCAD as App

from . import bodies, hole
from .i18n import tr


def tool(feature, reach=()):
    """The solid the hole takes away, in design coordinates. PartDesign sizes "All" by the
    hole's own body: it goes on to the far side of the shapes in `reach`."""
    import Part

    from . import extrude_bodies

    sub = feature.AddSubShape
    if sub.isNull() or not sub.Solids:
        raise hole.HoleError(tr("The hole has no shape yet."))
    solid = extrude_bodies._placed_tool(feature, sub)
    if not reach or feature.DepthType != "ThroughAll":
        return solid
    whole = App.BoundBox()
    for shape in reach:
        whole.add(shape.BoundBox)
    longer = []
    for point, direction in hole.centres(feature):
        far = max((whole.getPoint(i) - point).dot(direction) for i in range(8))
        have = max((solid.BoundBox.getPoint(i) - point).dot(direction) for i in range(8))
        if far > have:
            longer.append(Part.makeCylinder(feature.Diameter.Value / 2.0, far + 1.0, point, direction))
    if not longer:
        return solid
    from . import merge_faces

    return merge_faces.refined(solid.fuse(longer))


def reach_of(feature):
    """The solids an "All" hole may go on to: those of every body it could cut."""
    from . import extrude_bodies

    if feature.DepthType != "ThroughAll":
        return []
    return [shape for _body, shape in extrude_bodies.candidate_bodies(feature.Document, feature)]


def set_bodies(feature, participants):
    """Let the hole cut these bodies (its own is always one). True when anything changed."""
    from . import extrude_bodies

    home = hole.owner_body(feature)
    wanted = [home] + [b for b in participants or [] if b is not home]
    have = extrude_bodies.stored_bodies(feature)
    if have is None and len(wanted) == 1:
        return False
    if have is not None and {b.Name for b in have} == {b.Name for b in wanted}:
        return False
    waits = feature.MustExecute or "Touched" in feature.State
    extrude_bodies.sync_followers(
        feature, sorted(wanted, key=lambda b: b.ID), {"operation": "cut"}
    )
    if not waits:
        feature.purgeTouched()  # (only the list was written into it: the hole, its body and their copies stay as they are)
    return True


def cut(feature, wanted="auto"):
    """For the AI and scripts: the hole cuts `wanted` too: a list of bodies, or "auto", every shown
    body in its way (what the dialog lists by itself). The hole must be computed. True when its
    steps in other bodies changed (recompute then)."""
    from . import extrude_bodies

    if isinstance(wanted, str):
        way = extrude_bodies.bodies_in_way(
            feature.Document, tool(feature, reach_of(feature)), feature
        )
        wanted = way[0]
    return set_bodies(feature, wanted)


def make_row(panel, form, field):
    from . import extrude_bodies
    from .bodies_row_ui import BodiesRow

    def _same(some, others):
        return len(some) == len(others) and all(
            a is b and one.isSame(other) for (a, one), (b, other) in zip(some, others)
        )

    def _hole(feature):
        """All that tool() goes by."""
        home = hole.owner_body(feature)
        place = home.getGlobalPlacement() if home is not None else feature.Placement
        return feature.AddSubShape, place, (feature.Name, feature.DepthType, feature.Diameter.Value)

    def _alike(one, other):
        return one[2] == other[2] and one[0].isSame(other[0]) and one[1].isSame(other[1], 1e-12)

    class HoleRow(BodiesRow):
        """The Hole dialog's Bodies to Cut row: only there while the hole meets another body."""

        def __init__(self):
            super().__init__(_Side(panel), form, field, "hole")
            self.told_of = None  # what measure() went by: (what the hole is, the bodies there are)

        def measure(self):
            """Which bodies the hole meets now; False when it cannot be told. Asked once for the same hole and the same
            bodies (OK asked again what the preview had just shown)."""
            target = panel.target
            if target is None or not bodies.alive(target) or not target.isValid():
                self.told_of = None
                return False
            asked = _hole(target), extrude_bodies.candidate_bodies(panel.doc, target)
            if self.told_of is not None and _alike(self.told_of[0], asked[0]) and _same(self.told_of[1], asked[1]):
                return self.way is not None
            self.told_of = None
            self.update(lambda: tool(target, reach_of(target)), target)
            if self.way is not None:
                self.told_of = asked
            return self.way is not None

        def pieces(self):
            """measure(), and what is left of each other body the hole goes through, worked out in the pieces of
            this generator: the dialog takes one at a time between two events. refresh() goes on from there."""
            if not self.measure():
                return
            target = panel.target
            home = hole.owner_body(target)
            yield
            for _body in self.way.one_by_one():
                yield
            for name in self.way[0]:
                body = panel.doc.getObject(name)
                if body is not home and name not in self.excluded:
                    yield from extrude_bodies.work_ahead.pieces(target, body)
                    yield

        def refresh(self):
            """After a build: True when the hole's steps in other bodies changed (the design must be worked out
            again)."""
            if not self.measure():
                return False
            target = panel.target
            names = [n for n in self.way[0] if n not in self.excluded]
            return set_bodies(target, [panel.doc.getObject(n) for n in names])

        def look(self):
            home = hole.owner_body(panel.target) if panel.target is not None else None
            others = [n for n in self.in_way("cut") or [] if home is None or n != home.Name]
            self.show("cut", panel.active == "bodies", panel.target is not None and bool(others))

        def told(self):
            self.look()  # (whether the row is there at all may change)

        def clicked(self, obj):
            """A click on a body with the row active; what to say ("" when it worked)."""
            home = hole.owner_body(panel.target) if panel.target is not None else None
            if home is not None and bodies.body_of(obj) is home:
                return tr("The hole starts on {body}, so it always cuts it.", body=home.Label)
            return self.picked(obj, "cut")

        def none_but_home(self):
            """The row's x: the hole cuts only the body it starts on."""
            home = hole.owner_body(panel.target) if panel.target is not None else None
            self.excluded = {n for n in (self.way or [[]])[0] if home is None or n != home.Name}

    return HoleRow()


class _Side:
    """The Hole dialog as BodiesRow reads a dialog (a hole is always a cut)."""

    options = {"operation": "cut"}

    def __init__(self, panel):
        self._panel = panel

    def __getattr__(self, name):
        return getattr(self._panel, name)
