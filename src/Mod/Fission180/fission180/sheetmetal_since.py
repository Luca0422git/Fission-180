# SPDX-License-Identifier: LGPL-2.1-or-later
"""Saved sheet metal designs keep the shape they were made with when Fission 180 learns to bend
better. No Qt.

Since 2026-12-22 a flange or hem that ends beside standing sheet (in a notch, at the inside corner
of an L) gets the rule's bend relief there. A design saved before has flanges without it, and its
next recompute, whatever for, would have cut into parts that may be made already. So each flange
and hem knows the rules it was made by (a hidden number saved with it): one from an older design
goes on as it was, Fission 180 says so once, and editing it in its dialog brings it up to date.
"""

import FreeCAD as App

from . import log

PROP = "Fission180SheetRules"
OLD, TOLD, NOW = 0, 1, 2  # without that relief, the person knows / with it
_pending = {}  # {design: [labels]} said together, a moment after the recompute

TEXT = (
    "%s: there is standing sheet beside the bend and no bend relief. Made by an earlier version, "
    "%s stay%s as %s. To add the relief, edit %s and press OK."
)


def _set(obj, value):
    if PROP not in obj.PropertiesList:
        # hidden, saved, and no reason to compute the step again
        flags = 4 | 8 | 16
        obj.addProperty("App::PropertyInteger", PROP, "Base", "The rules it was made by", flags)
    if getattr(obj, PROP) != value:
        setattr(obj, PROP, value)


def made(obj):
    """A new step, or one edited in its dialog: today's rules."""
    _set(obj, NOW)


def opened(obj):
    """A step read from a file: one that does not say is from before there was a number."""
    if PROP not in obj.PropertiesList:
        _set(obj, OLD)


def rule_for(obj, rule):
    """`rule` as `obj` is bent by it (sheetmetal_form._side_reliefs asks "side_reliefs")."""
    if getattr(obj, PROP, NOW) >= NOW:
        return rule
    return dict(rule, side_reliefs=lambda: _without(obj))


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
    one = len(labels) == 1
    words = ("it", "s", "it was", "it") if one else ("they", "", "they were", "each")
    text = TEXT % ((", ".join(labels),) + words)
    try:
        if App.GuiUp:
            from .commands import tell

            tell(text)  # (in the Report view too)
        else:
            log(text)
    except Exception:
        log(text)
