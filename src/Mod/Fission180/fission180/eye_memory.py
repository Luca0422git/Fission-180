# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a component's eye in the Design browser hid along with it, kept in the design.

Fusion's component eye hides the component and, shown again, brings back what was shown
inside it. Fission 180's Design eye hides the rows inside a component too, so it remembers
which of them were shown (browser_ui.BrowserWidget._component_eye). Until 0.1.0-beta.4.5 that
memory lived only while the program ran: after a reopen, showing the component (or a
storyboard of the ANIMATION workspace showing it) brought back everything. Now it is also a
hidden property of the component, saved with the design:

    remember(comp, names)   the names shown inside `comp` as its eye hides it
    recall(comp)            {names} or None (not hidden by its eye, or an older design)
    forget(comp)            once its eye shows it again

The property changes nothing of the model: no recompute, no undo step of its own.
"""

from . import warn

PROP = "Fission180EyeShown"
_FLAGS = 4 | 16  # hidden, and a change asks for no recompute


def remember(comp, names):
    try:
        if PROP not in comp.PropertiesList:
            comp.addProperty(
                "App::PropertyStringList",
                PROP,
                "Fission180",
                "What its eye in the browser hid along with it (shown again with it)",
                _FLAGS,
            )
        values = sorted(str(n) for n in names)
        if list(getattr(comp, PROP)) != values:
            setattr(comp, PROP, values)
        _mark(comp, True)
    except Exception as exc:
        warn("eye memory: %s" % exc)


def recall(comp):
    try:
        if comp is None or PROP not in comp.PropertiesList or not _marked(comp):
            return None
        return set(getattr(comp, PROP))
    except Exception:
        return None


def forget(comp):
    try:
        if comp is not None and PROP in comp.PropertiesList:
            if list(getattr(comp, PROP)):
                setattr(comp, PROP, [])
            _mark(comp, False)
    except Exception as exc:
        warn("eye memory: %s" % exc)


# (an empty list is a real memory, "nothing inside was shown": a second hidden flag tells
# it from "nothing remembered")
_ON = PROP + "Set"


def _mark(comp, on):
    if _ON not in comp.PropertiesList:
        if not on:
            return
        comp.addProperty("App::PropertyBool", _ON, "Fission180", "", _FLAGS)
    if bool(getattr(comp, _ON)) != bool(on):
        setattr(comp, _ON, bool(on))


def _marked(comp):
    return _ON in comp.PropertiesList and bool(getattr(comp, _ON))
