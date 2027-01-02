# SPDX-License-Identifier: LGPL-2.1-or-later
"""One rule for what the ANIMATION, SIMULATION and MANUFACTURE workspaces share (wave 7).

Each of the three was built to remember for itself what it took away from Design while it
showed (the design timeline, the design's keys) and to watch for the others. That only held
for the routes its builder thought of: a command of another workspace run from the command
search entered that workspace without leaving the first, the second found nothing left to
hide, and Design came back without its timeline (or a workspace showed with the design's
keys on). Now:

- **One workspace at a time**: whoever enters calls `leave_others` first, so a workspace is
  always left by its own code, whatever the route (the workspace menu, a command, a tab).
- **The design timeline** is away while any of them holds it (`hold_timeline`: the same
  `timeline_ui.hold` the Home tab and a drawing's tab use) and comes back when the last one
  lets go, in any order.
- **The design's keys** (`DESIGN_KEYS`: the shortcuts that change the design) are off while
  any of them holds them (`hold_design_keys`) and on again when the last one lets go.

No Qt widgets of its own; needs the program's window only for the shortcuts."""

import functools

from . import warn
from .i18n import known_text, tr

# (and Fission 180's own VIEW workspace, view_ui: nothing but the visible bodies on black)
WORKSPACES = ("animation", "simulation", "manufacture", "view", "render", "generative", "electronics")

# Keys that change the design (Fusion's design shortcuts do nothing in another workspace):
# Press Pull, Extrude, Fillet, Hole, Move, Joint, Toggle Visibility, Appearance, copy / paste, Compute All,
# Delete and the sketch tools.
DESIGN_KEYS = (
    "Del",
    "Backspace",
    "Q",
    "E",
    "F",
    "H",
    "M",
    "J",
    "Shift+J",
    "V",
    "A",
    "Ctrl+C",
    "Ctrl+V",
    "Ctrl+B",
    "D",
    "L",
    "C",
    "R",
    "T",
    "X",
    "O",
    "P",
)

_KEY_HOLDS = {}  # workspace -> True while it wants the design's keys off
_HELD = []  # the shortcuts switched off


def module(name):
    """The workspace's module (fission180.<name>_ui)."""
    return __import__("fission180.%s_ui" % name, fromlist=["STATE"])


def current(doc=None):
    """The workspace the design (default: the one in front) is in: "animation", "simulation",
    "manufacture", "view", "render", "electronics", or "design"."""
    for name in WORKSPACES:
        try:
            if module(name).in_workspace(doc):
                return name
        except Exception as exc:
            warn("workspace %s: %s" % (name, exc))
    return "design"


def other(but, doc=None):
    """The workspace other than `but` the design is in, or None."""
    for name in WORKSPACES:
        if name == but:
            continue
        try:
            if module(name).in_workspace(doc):
                return name
        except Exception as exc:
            warn("workspace %s: %s" % (name, exc))
    return None


def leave_others(but):
    """Before `but` is entered: the design in front leaves any other workspace, through
    that workspace's own leaving (its dialogs closed, its display put away, the timeline and
    the keys let go). False when one could not be left (a dialog of it stays open and said
    why), or while a form is open (its clay is drawn in the design's view alone, and came back
    unseen): `but` is then not entered."""
    try:
        from . import form_ui

        if form_ui.holds_design():
            return False
    except Exception as exc:
        warn("workspace, an open form: %s" % exc)
    for name in WORKSPACES:
        if name == but:
            continue
        try:
            mod = module(name)
            if mod.in_workspace() or mod.STATE.get("on"):
                if not mod.leave_workspace() or mod.in_workspace():
                    return False
        except Exception as exc:
            warn("workspace %s: %s" % (name, exc))
    return True


def hold_timeline(reason, on):
    """The design timeline away while `reason` (a workspace) shows; back when the last one
    that holds it lets go (Home and a drawing's tab hold it the same way)."""
    try:
        from . import timeline_ui

        timeline_ui.hold(reason, bool(on))
    except Exception as exc:
        warn("workspace timeline (%s): %s" % (reason, exc))


@functools.lru_cache(maxsize=None)
def _own_commands(workspace):
    """The commands the ribbon tabs of a workspace list."""
    from . import ribbon_config as cfg, search_core

    return {
        name
        for tab in cfg.TABS
        if search_core.tab_workspace(tab["id"]) == workspace
        for group in tab["groups"]
        for item in cfg.iter_items(group["items"])
        if item.get("command")
        for name in cfg.command_names(item["command"])
    }


def is_off(name, workspace):
    """Whether a key bound to the command `name` is off in `workspace`: a command that changes
    the design, on the key Fission 180 gives it (DESIGN_KEYS) or on one the person chose (Change
    Keyboard Shortcut), or a command of another workspace; never one this workspace has itself."""
    from . import config, search_core

    if name in _own_commands(workspace):
        return False
    held = {_normal(key) for key in DESIGN_KEYS}
    defaults = {config.PREFERRED.get(n, n): key for n, key in config.SHORTCUTS.items()}
    defaults.update(config.SHORTCUTS)
    if name in defaults:
        return _normal(defaults[name]) in held
    others = [w for w in search_core.WORKSPACE_TABS if w != workspace]
    return any(name in _own_commands(w) for w in others)


def _normal(key):
    from . import shortcuts

    return shortcuts.normalise(key)


def hold_design_keys(reason, on):
    """The design's keys off while `reason` (a workspace) shows; on again when the last one
    that holds them lets go. Calling it again with on True also switches off shortcuts bound
    since (the interface switched off and on)."""
    try:
        from . import shortcuts

        _follow_steps(reason, on)
        if on:
            _KEY_HOLDS[reason] = True
            for name, shortcut in shortcuts._bound.values():
                if shortcut.isEnabled() and is_off(name, reason):
                    shortcut.setEnabled(False)
                    _HELD.append(shortcut)
            return
        _KEY_HOLDS.pop(reason, None)
        if _KEY_HOLDS:
            return
        held = list(_HELD)
        del _HELD[:]
        for shortcut in held:
            try:
                shortcut.setEnabled(True)
            except RuntimeError:
                pass  # (rebound meanwhile: the new one is on)
    except Exception as exc:
        warn("workspace keys (%s): %s" % (reason, exc))


# -- Undo stays in the workspace ----------------------------------------------------------------
def _in_front(doc):
    """The workspace the window shows: "drawing" when a drawing's sheet is in front (whatever
    the design behind it is in)."""
    from . import drawing_ui

    return "drawing" if drawing_ui.is_on() else current(doc)


_ENTERED = {}  # document name -> (workspace, the undo steps there were when it was entered)
_MADE = {"New Drawing", "Push to 2D PCB"}  # names of the undo steps made in a workspace in this session  # no-tr


def _follow_steps(workspace, on):
    """The design in front entered a workspace, or is back in Design."""
    try:
        import FreeCAD as App

        doc = App.ActiveDocument
        if doc is not None:
            _follow_steps_of(doc, workspace, on)
    except Exception as exc:
        warn("workspace undo steps (%s): %s" % (workspace, exc))


def _follow_steps_of(doc, workspace, on):
    known = _ENTERED.get(doc.Name)
    here = _in_front(doc) if on or known is not None else "design"
    if known is not None and known[0] != here:
        steps = list(doc.UndoNames)
        _MADE.update(steps[: own_steps(known[1], steps) or 0])
        del _ENTERED[doc.Name]
        known = None
    if on and known is None and here == workspace:
        _watch_closing()
        _ENTERED[doc.Name] = (workspace, list(doc.UndoNames))


class _Closing:
    """A design that closes is forgotten: another one, or the same opened again, can have its
    name (its first own step on a sheet was then taken for the design's)."""

    def slotDeletedDocument(self, doc):
        try:
            _ENTERED.pop(doc.Name, None)
        except Exception as exc:
            warn("workspace undo steps: %s" % exc)


_WATCH = []


def _watch_closing():
    if not _WATCH:
        import FreeCAD as App

        _WATCH.append(_Closing())
        App.addDocumentObserver(_WATCH[0])


FORGOTTEN = 90  # (theme.py sets MaxUndoSize 100: with that many, the old ones may be gone)


def own_steps(before, now):
    """How many of the undo steps `now` (the latest first) came after the steps `before` were
    there. (FreeCAD forgets the oldest ones when there are too many.) None when they do not fit
    together: then nobody can tell, and Undo is not held back."""
    for count in range(len(now)):
        if now[count:] == before[: len(now) - count]:
            return count
    return len(now) if not before or len(now) >= FORGOTTEN else None


def undo_is_the_designs():
    """Ctrl+Z in Simulation, Manufacture, View or on a drawing's sheet with only steps of the design left: it says so
    and nothing is undone (a part jumped back in the design behind the person's back; Animation
    has its own rule: animation_ui)."""
    try:
        import FreeCAD as App

        doc = App.ActiveDocument
        where = _in_front(doc) if doc is not None else "design"
        if where in ("design", "animation") or doc.Name not in _ENTERED:
            return False
        if where == "electronics" and module(where).three_d():  # (the 3D PCB is the design's own view)
            return False
        steps = list(doc.UndoNames)
        if not steps or steps[0] in _MADE or own_steps(_ENTERED[doc.Name][1], steps) != 0:
            return False
        from . import commands

        step = known_text(steps[0])
        commands.tell(
            tr(
                "Nothing more of the drawing to undo. The next step back is the design's (\"{step}\"): go to "
                "the design's tab to undo it.",
                step=step,
            )
            if where == "drawing"
            else tr(
                "Nothing more of this workspace to undo. The next step back is the design's (\"{step}\"): go to "
                "the Design workspace to undo it.",
                step=step,
            )
        )
        return True
    except Exception as exc:
        warn("undo in a workspace: %s" % exc)
        return False


def keys_held():
    """The workspaces that hold the design's keys off now (for tests)."""
    return sorted(_KEY_HOLDS)
