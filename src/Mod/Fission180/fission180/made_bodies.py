# SPDX-License-Identifier: LGPL-2.1-or-later
"""Bodies that a step of another body made: the other pieces of a Split Body or Silhouette Split,
the separate solids of one Extrude, the copies of a body's Mirror, Pattern or Move/Copy. No Qt.

Such a body is there because of that step, so it goes with it (Fusion): the step suppressed, by
hand or by a configuration, leaves no body behind, and the steps in it go off along. Until
2026-12-23 the step went off and its bodies stayed, whole: a block whose split was off was there
twice, once in one piece and once more as the piece cut off it, in exports and in the mass too.
instances.follow_suppressed empties them and fills them again.
"""


def maker(body):
    """The timeline step that made `body` out of another one, or None."""
    base = getattr(body, "BaseFeature", None)
    if base is None:
        return None
    from . import extrude_pieces, move, pattern, split

    if split.is_piece(base):
        step = base.Split
        # (the hidden step after an Extrude: the person's step is the Extrude before it)
        return step.BaseFeature if extrude_pieces.is_pieces(step) else step
    if pattern.is_body_copy(base):
        return base.Pattern
    return base if move.is_copy(base) else None


def is_off(body):
    """True for a body whose maker is suppressed: the design does not have it now."""
    from .timeline_ops import is_suppressed

    step = maker(body)
    return step is not None and is_suppressed(step)


def off_of(feature):
    """is_off for the first, hidden step of a made body, asked while it is computed: it holds
    nothing then. Never raises."""
    from . import bodies

    try:
        return any(
            is_off(obj)
            for obj in feature.InList
            if bodies.is_body(obj) and obj.BaseFeature is feature
        )
    except Exception:
        return False


def made(doc):
    """[(body, its hidden first step, its maker)] of the made bodies of a design."""
    from . import bodies

    found = []
    for body in bodies.list_bodies(doc):
        step = maker(body)
        if step is not None:
            found.append((body, body.BaseFeature, step))
    return found


def makers_used(obj, linked):
    """Names of the makers of the bodies that step `obj` stands in or takes something from
    (`linked`: the objects it links to). Never raises."""
    from . import bodies

    found = set()
    try:
        for other in [obj] + list(linked):
            body = bodies.body_of(other)
            step = maker(body) if body is not None else None
            if step is not None and step is not obj:
                found.add(step.Name)
    except Exception:
        pass
    return found


def empty_steps(doc):
    """{names} of the hidden steps of the bodies that are off: empty on purpose, none of them fails.
    Never raises."""
    found = set()
    try:
        for body, first, _maker in made(doc):
            if is_off(body):
                found.add(first.Name)
                found |= {o.Name for o in body.Group if o.TypeId == "PartDesign::FeatureBase"}
    except Exception:
        pass
    return found
