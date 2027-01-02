# SPDX-License-Identifier: LGPL-2.1-or-later
"""Parameter names and formulas in the on-screen value boxes of FreeCAD's own drawing tools
(wave 7, sketch-c).

Fusion: while a line, rectangle or circle is drawn, a parameter's name (or a formula) typed
into the length box is taken, and the dimension the tool adds follows that parameter. The
boxes of FreeCAD's Line, Rectangle, Circle, Arc, Ellipse... are C++ number fields: a letter
typed there is dropped (params' wave 7 hand-over: "FreeCAD's own drawing tools take numbers
only: draw the shape, then double-click the dimension and type the parameter").

No C++ here. While one of those boxes has the keyboard, a letter (or "_", or "=") typed into
it opens a small text box of Fission 180's own over it (NameBox, a marked value box: the list
of parameters_complete.py opens under it as in every other value box). Enter
or Tab there reads the text the one way every value box does (parameters.read_typed); the
number it works out is typed into FreeCAD's box, with its unit, and the same Enter or Tab
is handed on, so FreeCAD's tool goes on exactly as if the number had been typed. When the
tool has made its shape, the dimension it added for that box gets the formula
(parameters.bind_typed), in a step glued to the shape's own: one Ctrl+Z takes back the
shape with its dimension.

`Width=5mm` there makes the user parameter Width (its own undo step) and the dimension
follows it, as in Fission 180's own tools' boxes: any letter starts a name, a parameter's or
a new one, whatever key it is elsewhere (sketch_draw_core.field_key_starts_name; before,
only a letter that starts an existing parameter did, the others ran as tool keys). A tool's
key switches tools before the first click, or after Esc.
Never lets an exception out of an event handler (warn() and carry on).
"""

import re

from . import log, warn
from . import transactions
from .compat import QtCore, QtGui, QtWidgets
from .i18n import tr

NAME = "Fission180FieldName"
MAX_SIDES = 360  # (as the AI's polygons: more keeps FreeCAD's solver busy for minutes)
ANGLE_UNITS = ("deg", "°", "rad")


class _Typed:
    """What parameters.bind_typed needs of a value box."""

    def __init__(self, formula, typed, kind):
        self.formula = formula
        self.typed = typed
        self.kind = kind


class NameBox(QtWidgets.QLineEdit):
    """The text box over one of FreeCAD's value boxes while a name or formula is typed."""

    def __init__(self, owner, field, first, behind=""):
        super().__init__(field.parentWidget())
        self.owner = owner
        self.field = field
        self.setObjectName(NAME)
        from . import parameters_complete

        parameters_complete.mark(self)  # the list of parameter names opens under it
        self.setStyleSheet(
            "QLineEdit { background: #ffffff; color: #111111; border: 1px solid #3fa9f5;"
            " padding: 1px 3px; selection-background-color: #3fa9f5; }"
            ' QLineEdit[bad="true"] { border: 1px solid #b00020; }'
        )
        rect = field.geometry()
        self.setGeometry(rect.x(), rect.y(), max(rect.width(), 130), rect.height())
        self.setText(first + behind)
        self.show()
        self.raise_()
        self.setFocus()
        self.setCursorPosition(len(first))
        try:
            self.textEdited.emit(first)  # (the list of names for the first letter)
        except Exception:
            pass

    def event(self, event):
        try:
            if event.type() == QtCore.QEvent.KeyPress:
                key = event.key()
                if key in (QtCore.Qt.Key_Tab, QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                    self.owner.commit(self, key)
                    return True
                if key == QtCore.Qt.Key_Escape:
                    self.owner.cancel(self)
                    return True
            elif event.type() == QtCore.QEvent.ShortcutOverride:
                if event.key() in (
                    QtCore.Qt.Key_Tab,
                    QtCore.Qt.Key_Return,
                    QtCore.Qt.Key_Enter,
                    QtCore.Qt.Key_Escape,
                ):
                    event.accept()
                    return True
        except Exception as exc:
            warn("parameter name in a drawing box: %s" % exc)
        return super().event(event)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        try:
            # a click in the view goes on drawing: the half-typed name is dropped (dropped()
            # says when it is not: the pointer only moved, or another window came in front)
            if event.reason() in (QtCore.Qt.ActiveWindowFocusReason, QtCore.Qt.PopupFocusReason):
                return
            if self.owner.box is self and not self.owner.feeding:
                QtCore.QTimer.singleShot(0, lambda: self.owner.dropped(self))
        except Exception:
            pass

    def set_bad(self, on):
        if bool(self.property("bad")) != on:
            self.setProperty("bad", on)
            self.style().unpolish(self)
            self.style().polish(self)


class SidesBox(NameBox):
    """The number of sides of the polygon being drawn, beside the pointer. Autodesk's help
    ("Create polygons"): type the radius, press Tab to go on to the number of sides, type it, turn
    the polygon with the pointer and click (or Enter). FreeCAD's tool has its Sides only in the
    panel and went on to the angle: "40 Tab 8" drew six sides turned by 8 degrees without a word.
    One more Tab goes to that angle."""

    def __init__(self, owner, field, spin):
        self.spin = spin
        super().__init__(owner, field, "%d" % round(spin.property("rawValue")))
        self.setToolTip(tr("Number of sides"))
        self.selectAll()
        self.textEdited.connect(self._live)

    def sides(self):
        """The number typed; ValueError with the reason when it cannot be one."""
        text = self.text().strip()
        if not re.fullmatch(r"[0-9]+", text) or not 3 <= int(text) <= MAX_SIDES:
            raise ValueError(tr("A polygon has 3 to {most} sides: type a whole number.", most=MAX_SIDES))
        return int(text)

    def take(self):
        self.spin.setProperty("rawValue", float(self.sides()))  # (FreeCAD's own kind of number field)

    def _live(self, _text):
        try:
            self.take()
            self.set_bad(False)
        except ValueError:
            pass  # (the 1 of 12: said at Tab or Enter)
        except Exception as exc:
            warn("polygon sides: %s" % exc)


def field_kind(field):
    """ "angle" or "length": what FreeCAD's value box `field` holds (its unit)."""
    try:
        unit = str(field.property("unit") or "")
        text = field.text() if hasattr(field, "text") else ""
        if unit in ANGLE_UNITS or text.rstrip().endswith(("°", "deg")):
            return "angle"
    except Exception:
        pass
    return "length"


def _without_unit(text):
    """What was typed, without the unit FreeCAD's box puts after it ("7 5 mm": "7 5"); a
    number with one unit ("12 mm") only loses it when it is the box's own to add again."""
    match = _BOX_UNIT.search(text)
    return text[: match.start()].strip() if match else text


_BOX_UNIT = re.compile(r"\s+(?:mm|cm|m|in|ft|\u00b5m|um|nm|deg|\u00b0|rad|\"|')$|\u00b0$")


def number_text(value, kind):
    """The text typed into FreeCAD's box for `value` (mm, or degrees): with its unit, so
    that the design's units (inches) do not matter."""
    return "%.10g %s" % (value, "deg" if kind == "angle" else "mm")


class FieldNames:
    """Owned by sketch_mode.SketchSession."""

    def __init__(self, session):
        self.session = session
        self.box = None
        self.feeding = False  # our own keys are being typed into FreeCAD's box
        self.pending = []  # _Typed of the boxes that took a formula, for the next shape
        self.first = 0  # the sketch's constraint count before that shape's dimensions
        self.bound = 0  # how many dimensions the last shape's formulas were bound to (tests)
        self.reading = False  # a typed `Name = value` is being read (its own undo step)
        self._fed = False  # _settle_field put a plain number into FreeCAD's box
        self._left = None  # (FreeCAD's box, what was typed there) as it lost the keyboard

    # -- starting ---------------------------------------------------------------------------
    def wants(self, field, event):
        """A key typed into FreeCAD's value box `field` starts a name or a formula."""
        if self.feeding or self.box is not None:
            return False
        mods = event.modifiers() & ~(QtCore.Qt.ShiftModifier | QtCore.Qt.KeypadModifier)
        if mods != QtCore.Qt.NoModifier:
            return False
        try:
            from . import sketch_draw_core

            # Fusion: while a value box is shown the keys go to it, letters too: a new
            # name with its value ("Width=5mm") as well as an existing one (the rule of
            # Fission 180's own boxes)
            return sketch_draw_core.field_key_starts_name(
                event.text()[:1], self.typed_so_far(field)
            )
        except Exception as exc:
            warn("parameter name in a drawing box: %s" % exc)
            return False

    def typed_so_far(self, field):
        """What the person typed into FreeCAD's box `field` so far, or None."""
        try:
            if not self.session.typed_in(field):
                return None
            edit = field.findChild(QtWidgets.QLineEdit)
            # (the box keeps its own unit behind what is typed: "20 mm" with the caret after
            # the 20; only what is in front of the caret was typed there)
            return edit.text()[: edit.cursorPosition()] if edit is not None else None
        except Exception:
            return None

    def typed_behind(self, field):
        """What was typed behind the caret of FreeCAD's box `field` (its unit left out)."""
        try:
            edit = field.findChild(QtWidgets.QLineEdit)
            return re.sub(r"\s*[^\W\d_]*[°\"']*$", "", edit.text()[edit.cursorPosition() :])
        except Exception:
            return ""

    def start(self, field, text):
        try:
            typed, behind = self.typed_so_far(field), ""
            if typed is not None:
                text, behind = typed + text, self.typed_behind(field)
            self.box = NameBox(self, field, "" if text == "=" else text, behind)
            if not self.box.hasFocus():
                # (a half formula, "2*", in FreeCAD's box: it puts its last number back as it
                # loses the keyboard, and takes the keyboard again; the keys typed next, and
                # Enter, went there: "2*W" made 2)
                self.box.setFocus()
            log("drawing box: a parameter name or formula is being typed")
        except Exception as exc:
            self.box = None
            warn("parameter name in a drawing box: %s" % exc)

    def sides_next(self, field, event):
        """Tab in the size box of FreeCAD's polygon tool: the number of sides comes next (see
        SidesBox), once FreeCAD has taken the size and gone on to its next box."""
        if event.key() != QtCore.Qt.Key_Tab or field_kind(field) == "angle":
            return
        from . import sketch_mode

        spin = sketch_mode.sides_spin()
        if spin is not None:
            QtCore.QTimer.singleShot(0, lambda: self._ask_sides(spin))

    def _ask_sides(self, spin):
        try:
            field = self.session._focused_field()
            if self.box is None and field is not None and field_kind(field) == "angle":
                self.box = SidesBox(self, field, spin)
        except Exception as exc:
            warn("polygon sides: %s" % exc)

    def _commit_sides(self, box, key):
        """Tab: on to the angle. Enter: the polygon is drawn as it shows. None: a click will."""
        try:
            box.take()
        except ValueError as exc:
            from . import commands

            box.set_bad(True)
            box.selectAll()
            commands.tell(str(exc))
            if key is None:
                self._close(box)  # (the click draws with the sides shown)
            return
        field = box.field
        self._close(box)
        field.setFocus()
        edit = field.findChild(QtWidgets.QLineEdit)
        if edit is not None:
            edit.selectAll()  # (the angle typed next takes the place of what it shows)
        if key in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            self.session._accept_fields(field)

    # -- what FreeCAD's box cannot read ---------------------------------------------------------
    def settle(self, field, event):
        """Tab or Enter in FreeCAD's value box `field`: what was typed is read the way every
        value box does. FreeCAD's box puts its unit after whatever is typed ("2 in mm") and,
        when it cannot read that, drops it without a word: the box kept the pointer's size and
        the next number typed (the height) went into it as the width (2026-12-21 hunt: "1 1/2",
        "2 in", "7 5", 0). A value goes on into FreeCAD's box as a plain number; what is none
        is refused with the reason and the box stays. True when the key was dealt with."""
        key = event.key()
        if key not in (QtCore.Qt.Key_Tab, QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            return False
        mods = event.modifiers() & ~QtCore.Qt.KeypadModifier
        if mods != QtCore.Qt.NoModifier:
            return False
        return self._settle_field(field, key)

    def field_left(self, field):
        """FreeCAD's box is about to lose the keyboard (a click in the view takes it first of
        all): it then rewrites what it can only read in part ("1 1/2 in" becomes "1  in")."""
        if self.feeding:
            return
        text = self.typed_so_far(field)
        self._left = None if text is None else (field, text + self.typed_behind(field))

    def field_clicked(self):
        """The view is about to be clicked with something typed in FreeCAD's own box: settled as
        with Enter ("1 1/2" and a click drew 1 in, without a word: 2026-12-21). True when it is no
        value: the click then draws nothing, the reason is said and the box stays."""
        if self.box is not None:
            return False  # (view_pressed)
        field = self.session._focused_field()
        if field is None:
            return False
        return self._settle_field(field, None) and not self._fed

    def _settle_field(self, field, key):
        """settle(), for `key` or (None) a click in the view."""
        self._fed = False
        if self.feeding or self.box is not None:
            return False
        text = self.typed_so_far(field)
        if text is not None:
            text += self.typed_behind(field)
            left, self._left = self._left, None
            if key is None and left is not None:
                from . import sketch_mode

                if sketch_mode._same(left[0], field):
                    text = left[1]
        if not text or not text.strip():
            return False
        try:
            from . import commands, parameters, taskui

            kind = field_kind(field)
            stem = _without_unit(text.strip())
            plain = bool(taskui._BARE_NUMBER.match(stem))
            try:
                got = parameters.read(self.session.doc, stem, kind)
                self._limits(kind)(got)
            except ValueError as exc:
                commands.tell(str(exc))
                edit = field.findChild(QtWidgets.QLineEdit)
                if edit is not None:
                    edit.selectAll()  # (the next number typed takes its place)
                return True
            if plain:
                return False  # FreeCAD's box reads it as it is
            self._fed = True
            self._feed(field, number_text(got.value, kind), key)
            return True
        except Exception as exc:
            warn("value in a drawing box: %s" % exc)
            return False

    # -- ending -----------------------------------------------------------------------------
    def _close(self, box):
        if self.box is box:
            self.box = None
        try:
            from . import parameters_complete

            parameters_complete.hide()
            box.hide()
            box.deleteLater()
        except Exception:
            pass

    def cancel(self, box):
        """Esc: the text box goes, FreeCAD's box has the keyboard again (the next Esc is
        the tool's)."""
        field = box.field
        self._close(box)
        try:
            field.setFocus()
        except Exception:
            pass

    def dropped(self, box):
        """The text box lost the keyboard. When the pointer only moves, FreeCAD gives the
        keyboard to its own value box (or the view) at every move: the text box takes it back
        (a nudge of the mouse in the middle of "=Dia + 3" or "2 in" threw it away and nothing
        was drawn, 2026-12-21). To anything else (another window's field): the text goes. (A
        click in the view: view_pressed, before this.)"""
        try:
            if self.box is not box or box.hasFocus():
                return
            from . import sketch_mode

            now = QtWidgets.QApplication.focusWidget()
            ours = (
                now is None
                or self.session._is_field(now)
                or sketch_mode._same(now, self.session.viewer)
            )
            if ours and self._field_shows(box):
                box.setFocus()
                return
            self._close(box)
        except RuntimeError:
            self.box = None

    def window_back(self):
        """The keyboard came back to the window (another program was in front): to the text
        box, when one is open, so the half-typed formula goes on."""
        box = self.box
        if box is not None and not self.feeding:
            QtCore.QTimer.singleShot(0, lambda: self._take_back(box))

    def _take_back(self, box):
        try:
            if self.box is box and not box.hasFocus() and self._field_shows(box):
                box.setFocus()
        except RuntimeError:
            self.box = None

    @staticmethod
    def _field_shows(box):
        """FreeCAD's value box under the text box is still there (its tool still asks)."""
        try:
            return box.field.isVisible()
        except RuntimeError:  # (deleted: the shape was finished by a click)
            return False

    def passed_on(self, field, event):
        """A key that reached FreeCAD's box while the text box on it is open (typed just after
        the pointer moved, see dropped()) goes to the text box. True when it did."""
        box = self.box
        if box is None or self.feeding:
            return False
        try:
            from . import sketch_mode

            if not sketch_mode._same(box.field, field):
                return False
            box.setFocus()
            QtWidgets.QApplication.sendEvent(box, event)
            return True
        except RuntimeError:
            self.box = None
            return False

    def view_pressed(self):
        """The view is about to be clicked (sketch_mode's view filter) with a plain value in
        the text box ("20 mm", "20,5"): it goes into FreeCAD's box, so that the click draws
        with it, as with a number typed there. False when the text is anything else (a name,
        half a formula: dropped)."""
        box = self.box
        if box is None or self.feeding:
            return False
        if isinstance(box, SidesBox):
            self._commit_sides(box, None)
            return True
        try:
            from . import parameters

            kind = field_kind(box.field)
            got = parameters.read(self.session.doc, box.text(), kind)
            if not got.plain:
                raise ValueError(tr("Press Enter to use '{name}'.", name=box.text()))
            self._limits(kind)(got)
        except Exception as exc:
            # (said, not silent: the shape is drawn with the pointer's size, not this one)
            text = str(exc) if isinstance(exc, ValueError) else tr("that cannot be used.")
            self._close(box)
            try:
                from . import commands

                commands.tell(tr("What was typed was left out: {reason}", reason=text))
            except Exception:
                pass
            return False
        try:
            field = box.field
            self._close(box)
            self._feed(field, number_text(got.value, kind), None)
            return True
        except Exception as exc:
            warn("value in a drawing box: %s" % exc)
            return False

    def close(self):
        """The tool ended or the sketch closed."""
        if self.box is not None:
            self._close(self.box)
        self.pending = []

    def commit(self, box, key):
        """Enter or Tab in the text box."""
        if isinstance(box, SidesBox):
            self._commit_sides(box, key)
            return
        text = box.text().strip()
        field = box.field
        if not text:
            self.cancel(box)
            return
        session = self.session
        kind = field_kind(field)
        try:
            from . import parameters

            # `Name = value` makes the parameter in an undo step of its own, and a value
            # refused here makes none (the step is taken back: `Len=0mm` left Len behind)
            self.reading = True
            try:
                got = parameters.read_typed(session.doc, text, kind, check=self._limits(kind))
            finally:
                self.reading = False
            value = got.value
        except Exception as exc:
            box.set_bad(True)
            box.selectAll()  # (the next key typed starts over)
            try:
                from . import commands

                commands.tell(str(exc))
            except Exception:
                pass
            return
        self._close(box)
        try:
            if not self.pending:
                self.first = len(session.sketch.Constraints)
            if not got.plain:
                import math

                typed = math.radians(value) if kind == "angle" else value
                self.pending.append(_Typed(got.freecad, typed, kind))
            self._feed(field, number_text(value, kind), key)
        except Exception as exc:
            warn("parameter name in a drawing box: %s" % exc)

    @staticmethod
    def _limits(kind):
        """What FreeCAD's box refuses: a length of 0 or less (the tool would draw nothing)."""

        def check(got):
            if kind == "length" and got.value <= 1e-7:
                raise ValueError(tr("The value must be more than 0."))

        return check

    def _feed(self, field, text, key):
        """Type `text` into FreeCAD's box as a keyboard would (it replaces what the box
        shows), then hand on the Enter or Tab that ended the name (`key` None: neither, the
        view is being clicked)."""
        send = QtWidgets.QApplication.sendEvent
        field.setFocus()
        self.feeding = True
        try:
            edit = field.findChild(QtWidgets.QLineEdit)
            if edit is not None:
                edit.selectAll()
            for ch in text:
                code = QtGui.QKeySequence(ch)[0].key() if ch.strip() else QtCore.Qt.Key_Space
                for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
                    send(field, QtGui.QKeyEvent(kind, code, QtCore.Qt.NoModifier, ch))
            self.session.note_typed(field)
            self.session._typed_since_commit = True
        finally:
            self.feeding = False
        if key is None:
            return
        char = "\t" if key == QtCore.Qt.Key_Tab else "\r"
        for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            send(field, QtGui.QKeyEvent(kind, key, QtCore.Qt.NoModifier, char))

    # -- after the shape ----------------------------------------------------------------------
    def settled(self, kind):
        """The sketch committed, aborted or undid a step (from FreeCAD's signal: only a
        timer here)."""
        if not self.pending or self.reading:
            return  # (the step of a parameter typed in the next box: not the shape's)
        if kind == "commit":
            QtCore.QTimer.singleShot(0, self.bind)
        elif kind in ("abort", "undo", "redo"):
            self.pending = []

    def bind(self):
        """The shape is made: its dimensions for the boxes that took a formula follow it."""
        session = self.session
        fields, self.pending = self.pending, []
        if session.closed or not fields:
            return
        sketch, doc = session.sketch, session.doc
        try:
            if len(sketch.Constraints) <= self.first:
                # (the shape's dimensions are not there yet: a click before the tool's last
                # one committed something else; keep the formulas for the shape)
                self.pending = fields
                return
            from . import parameters, sketch_mode

            infer = session.infer
            if infer is not None:
                infer._applying = True
            doc.openTransaction(sketch_mode.INFER_STEP)
            try:
                count = parameters.bind_typed(sketch, self.first, fields)
                if count:
                    sketch.recompute()
                    sketch.solve()
            except Exception:
                transactions.close(doc, abort=True)
                raise
            finally:
                if infer is not None:
                    infer._applying = False
            if count:
                transactions.close(doc)
            else:
                from . import sketch_constrain_tools

                sketch_constrain_tools.end_step(doc, abort=True)
            self.bound = count
            if count:
                log("drawing box: %d dimension(s) follow the typed formula" % count)
            else:
                from . import commands

                commands.tell(
                    tr("The shape was drawn with the value typed, but it has no dimension to "
                    "hold the formula: add the dimension (D) and type the name there.")
                )
        except Exception as exc:
            warn("parameter name in a drawing box: %s" % exc)
