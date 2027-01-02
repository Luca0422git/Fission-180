# SPDX-License-Identifier: LGPL-2.1-or-later
"""Saved sheet metal designs keep the shape they were made with when Fission 180 learns to bend
better. No Qt.

Since 2026-12-22 a flange or hem that ends beside standing sheet (in a notch, at the inside corner
of an L) gets the rule's bend relief there, and a corner relief narrower than the gap between two
flanges is carried on to both bends' ends (small teeth of the plate stood there). A design saved
before has flanges without either, and its next recompute, whatever for, would have cut into parts
that may be made already. So each flange and hem knows the rules it was made by (a hidden number
saved with it): one from an older design goes on as it was, Fission 180 says so once, and editing
it in its dialog brings it up to date.
"""

import FreeCAD as App

from . import log
from .i18n import trn

PROP = "Fission180SheetRules"
OLD, TOLD, NOW = 0, 1, 2  # as it was, the person knows / with both
_pending = {}  # {design: [labels]} said together, a moment after the recompute


def _set(obj, value):
    if PROP not in obj.PropertiesList:
        # hidden, saved, and no reason to compute the step again
        flags = 4 | 8 | 16
        obj.addProperty("App::PropertyInteger", PROP, "Base", "The rules it was made by", flags)
    if getattr(obj, PROP) != value:
        setattr(obj, PROP, value)


def made(obj):
    """A new step, or one edited in its dialog: today's rules."""
    old = getattr(obj, PROP, NOW) < NOW
    _set(obj, NOW)
    if old:
        obj.touch()  # (OK without a change must bring it up to date too)


def opened(obj):
    """A step read from a file: one that does not say is from before there was a number."""
    if PROP not in obj.PropertiesList:
        _set(obj, OLD)


def rule_for(obj, rule):
    """`rule` as `obj` is bent by it (sheetmetal_form._side_reliefs asks "side_reliefs",
    sheetmetal_relief "corner_tips": both call it when there would be something to cut)."""
    if getattr(obj, PROP, NOW) >= NOW:
        return rule
    return dict(rule, side_reliefs=lambda: _without(obj), corner_tips=lambda: _without(obj))


def _without(obj):
    """`obj` would have a relief by today's rules: said once."""
    if getattr(obj, PROP, NOW) != OLD:
        return
    _set(obj, TOLD)
    labels = _pending.setdefault(obj.Document.Name, [])
    labels.append(obj.Label)
    if not App.GuiUp:
        say(obj.Document.Name)
    elif len(labels) == 1:
        from .compat import QtCore

        QtCore.QTimer.singleShot(300, lambda name=obj.Document.Name: say(name))


def say(doc_name):
    labels = _pending.pop(doc_name, [])
    if not labels:
        return
    text = trn(
        "{names}: made by an earlier version, it stays as it was. The reliefs are a little better now (free of "
        "the sheet beside a bend, no small teeth in a corner). To get them, edit it and press OK.",
        "{names}: made by an earlier version, they stay as they were. The reliefs are a little better now (free of "
        "the sheet beside a bend, no small teeth in a corner). To get them, edit each and press OK.",
        len(labels),
        names=", ".join(labels),
    )
    try:
        if App.GuiUp:
            from .commands import tell

            tell(text)  # (in the Report view too)
        else:
            log(text)
    except Exception:
        log(text)
