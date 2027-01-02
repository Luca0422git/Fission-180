# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Combine in a pasted component that still cuts with the first component's body. No Qt.

Until 2026-12-29 a component pasted as new kept naming the first one's tool bodies in its Combine
(design_sync.aim_notes): the copy was cut by the body it was copied from, and changed with it. Designs saved
since then have it so. Which body the person wants there cannot be known (the part may be made as it is by now),
so nothing is changed: the design's log says it when it is opened, the step's tooltip as long as it is so.

Told only when there is no doubt: the component whose body is the tool has the same Combine at the same place,
with the same tools and of the same kind, and this component has a body of its own where that tool is in the
other: with the same steps, standing in the same place. A Combine that was given another component's body on
purpose has no such twin."""

from . import bodies, components, log, warn
from .i18n import tr


def _steps(body, until=None):
    """What a body is made of, by the names FreeCAD gave its steps without their numbers."""
    found = []
    for obj in body.Group:
        if "BaseFeature" in obj.PropertiesList:
            if obj is until:
                break
            found.append((obj.TypeId, obj.Name.rstrip("0123456789")))
    return found


def _operation(feature):
    return getattr(feature, "Operation", None)


def _pair(feature, own, tool):
    """The body of this component that stands for `tool`, or None."""
    from . import combine

    mine, home = components.container_of(own), components.container_of(tool)
    if mine is None or home is None or mine is home:
        return None
    here, there = components.bodies_in(feature.Document, mine), components.bodies_in(feature.Document, home)
    if own not in here or tool not in there:
        return None
    n, k = here.index(own), there.index(tool)
    if n >= len(there) or k >= len(here) or n == k:
        return None
    first, twin = there[n], here[k]
    names = list(feature.ToolBodies)
    same = [o for o in first.Group if combine.is_combine(o) and list(o.ToolBodies) == names]
    same = [o for o in same if _operation(o) == _operation(feature)]
    if not any(_steps(first, o) == _steps(own, feature) for o in same):
        return None
    if not _steps(tool) or _steps(twin)[: len(_steps(tool))] != _steps(tool):
        return None
    return twin if twin.Placement.isSame(tool.Placement, 1e-7) else None


def strayed(feature):
    """[(the first component's body it cuts with, this component's own)] of a Combine."""
    from . import combine

    try:
        if not combine.is_combine(feature) or "ToolBodies" not in feature.PropertiesList:
            return []
        own = bodies.body_of(feature)
        found = []
        for name in feature.ToolBodies if own is not None else ():
            tool = feature.Document.getObject(name)
            if tool is None or not bodies.is_body(tool):
                continue
            twin = _pair(feature, own, tool)
            if twin is not None and twin.Name not in feature.ToolBodies:
                found.append((tool, twin))
        return found
    except Exception as exc:
        log("the tool bodies of %s: %s" % (getattr(feature, "Label", "a Combine"), exc))
        return []


def words(feature):
    """What the step's tooltip says, "" for any other step."""
    found = strayed(feature)
    if not found:
        return ""
    tool, twin = found[0]
    return (
        tr("Its component is a copy, but this step still uses {tool} of {component}, the component it was copied from (an earlier "
        "version pasted it so). To use the copy's own {twin}, edit the step and pick that body instead.", tool=tool.Label, component=components.container_of(tool).Label, twin=twin.Label)
    )


def tell(doc):
    """Said once in the log when a design is opened."""
    from . import combine

    for obj in doc.findObjects("PartDesign::FeaturePython"):
        said = words(obj) if combine.is_combine(obj) else ""
        if said:
            warn("%s in %s: %s" % (obj.Label, components.container_of(bodies.body_of(obj)).Label, said))
