# SPDX-License-Identifier: LGPL-2.1-or-later
"""Dialog base for INSPECT commands that pick whole bodies (Center of Mass, Interference):
the body under the pointer lights up whole (body_hover.py), a click on any face, edge or
corner of a body picks the body (it lights up whole), a click on a picked body drops it
again, like Fusion's body selection filter; a box drawn round bodies adds each of them once.
Also draws things over the part (on_top) for the analyses' view providers.
"""
import FreeCADGui as Gui

from . import analysis, bodies, components, construct, hole_common, pickpanel, warn
from .i18n import tr, trn


class _Gate:
    def __init__(self, panel):
        self.panel = panel

    def allow(self, doc, obj, sub):
        try:
            panel = self.panel
            if panel is None or panel._closed or obj is None:
                return True
            from .construct_ui import _resolve_gate

            leaf, _short = _resolve_gate(obj, sub)
            return bool(panel.allow(leaf, ""))
        except Exception:
            return False


HINT_STYLE = "color: #b8c4d0;"
ERROR_STYLE = "color: #ff8a80;"


class Tones:
    """Dialog messages in two tones: hint() for what to do next (plain), say() for a
    problem (red, like every Fission 180 dialog's errors)."""

    def hint(self, text):
        self.message.setStyleSheet(HINT_STYLE)
        self.message.setText(text)

    def say(self, text):
        self.message.setStyleSheet(ERROR_STYLE)
        self.message.setText(text)


def bodies_of_pick(obj):
    """The bodies a pick stands for: its body, or every body on the screen in a component
    clicked in the browser (Autodesk help, "Detect interferences": bodies or components)."""
    if obj is not None and obj.TypeId == "App::Part":
        try:
            found = components.present_bodies_in(obj.Document, obj, recursive=True)
        except Exception:
            return []
        return [b for b in found if bodies.has_solid(b) and bodies.on_screen(b)]
    body = analysis.body_of(obj)
    return [body] if body is not None else []


class BodyPickPanel(Tones, pickpanel.PickPanel):
    """Subclasses call start_picking() and implement bodies_changed()."""

    def __init__(self, doc, transaction):
        super().__init__(doc, transaction)
        self.picked = []

    def start_picking(self):
        super().start_picking()
        try:
            if self.gate is not None:
                hole_common.remove_gate(self.gate)
            self.gate = _Gate(self)
            Gui.Selection.addSelectionGate(self.gate)
        except Exception as exc:
            warn("%s: selection filter unavailable: %s" % (self.title, exc))

    def allow(self, obj, short):
        if obj is None or construct.is_helper(obj):
            return False
        if getattr(obj, "Fission180Type", "").endswith("Analysis"):
            return False
        return bool(bodies_of_pick(obj))

    def shown(self):
        return [(b, []) for b in self.picked if construct.alive(b)]

    def picks_bodies(self):
        """The one box takes whole bodies: the body under the pointer lights up whole."""
        return True

    def takes_body(self, body):
        return bool(self.allow(body, ""))

    def picks_changed(self, added, dropped):
        """A click toggles its body; a box (several picks at once) adds each body it meets
        once and keeps the ones picked already (before, each face and edge in the box
        toggled its body, so some bodies dropped out again)."""
        toggled = []
        for obj, _short, _point in dropped:
            body = analysis.body_of(obj)
            if body is not None and body not in toggled:
                toggled.append(body)
        many = len(added) > 1
        for obj, _short, _point in added:
            if obj is not None and obj.TypeId == "App::Part":
                # a component: its bodies are added; clicked with all of them picked: out
                held = [b for b in bodies_of_pick(obj) if b not in toggled]
                missing = [b for b in held if b not in self.picked]
                toggled += missing or ([] if many else held)
                continue
            body = analysis.body_of(obj)
            if body is None or body in toggled:
                continue
            if many and body in self.picked:
                continue
            toggled.append(body)
        if not toggled:
            return False
        for body in toggled:
            if body in self.picked:
                self.picked.remove(body)
            else:
                self.picked.append(body)
        self.bodies_changed()
        return True

    def bodies_changed(self):
        pass

    def picked_text(self, empty=tr("Select")):
        if not self.picked:
            return empty
        if len(self.picked) == 1:
            return self.picked[0].Label
        return trn("{n} body", "{n} bodies", len(self.picked))


def on_top(root):
    """Draw what follows in `root` over the part (seen through it, like Fusion's markers)."""
    try:
        from pivy import coin

        depth = coin.SoDepthBuffer()
        depth.test.setValue(False)
        root.insertChild(depth, 0)
    except Exception:
        pass
