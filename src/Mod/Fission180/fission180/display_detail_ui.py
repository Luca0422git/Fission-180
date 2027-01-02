# SPDX-License-Identifier: LGPL-2.1-or-later
"""Display Detail Control in the browser's right-click menu of a body or component: Adaptive, or
a fixed Low, Medium or High. display_detail.py does the work."""

from . import commands, display_detail, warn
from .i18n import tr

MENU_TEXT = tr("Display Detail Control")
ENTRIES = (
    ("adaptive", tr("Adaptive"), tr("As fine as its size asks for")),
    ("low", tr("Fixed: Low"), tr("Far fewer triangles: a heavy part turns more smoothly")),
    ("medium", tr("Fixed: Medium"), tr("Finer than normal")),
    ("high", tr("Fixed: High"), tr("Round circles from near; more work for the graphics card")),
)
NAMES = {level: text for level, text, _tip in ENTRIES}
NO_BODY = tr("There is no body in it to draw")


def add_menu(menu, objects, handlers):
    """Add the submenu for `objects` to `menu`; each entry's work goes into `handlers`
    (action -> function), run by the browser after the menu closes."""
    objects = [o for o in objects if display_detail.supports(o)]
    if not objects:
        return None
    sub = menu.addMenu(MENU_TEXT)
    sub.setObjectName("Fission180DisplayDetailMenu")
    if not any(display_detail.bodies_of(o) for o in objects):
        sub.setEnabled(False)
        sub.menuAction().setToolTip(NO_BODY)
        return sub
    sub.setToolTipsVisible(True)
    levels = {display_detail.shown(o) for o in objects}
    for level, text, tip in ENTRIES:
        action = sub.addAction(text)
        action.setToolTip(tip)
        action.setCheckable(True)
        action.setChecked(levels == {level})
        handlers[action] = lambda v=level, objs=list(objects): set_now(objs, v)
        if level == display_detail.ADAPTIVE:
            sub.addSeparator()
    return sub


def set_now(objects, level):
    if not commands.finish_open_dialog():  # an undo step of its own, never in a command's
        return
    try:
        if display_detail.set_detail(objects, level):
            names = ", ".join(o.Label for o in objects)
            commands.tell(tr("Display detail of {bodies}: {detail}.", bodies=names, detail=NAMES[level]))
    except Exception as exc:
        warn("display detail: %s" % exc)
        commands.tell(tr("The display detail could not be changed: {error}", error=str(exc)))
