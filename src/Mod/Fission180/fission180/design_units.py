# SPDX-License-Identifier: LGPL-2.1-or-later
"""The design's units stay the design's (Document Settings > Units), and helpers that say
what they are.

Bug 2 of the book parity report (Fire Piston): "Set the design to Inch, then press Ctrl+Z on
any step: Document Settings shows mm again and every dialog takes mm. Ctrl+Y doesn't bring
inches back. It also happened without any Undo, after a Change Parameters edit and after some
Chamfer OKs."

The cause is in FreeCAD 1.1's window code, not in Undo. Whenever a property of any object
changes the way it is shown in the property editor (FreeCAD does that all the time while it
computes), Gui::Document::slotChangePropertyEditor calls
MainWindow::setUserSchema(that document's units), and setUserSchema writes them into the
*active* document. So a second document with other units overwrites the active design's
units: the hidden throw-away documents Fission 180 computes in (a fillet or chamfer with a
size per edge, a draft, an import, an export) are made with the default units (mm) while the
design stays the active document. Every rebuild of a Chamfer step (its OK, an Undo that
rebuilds, a Change Parameters edit) therefore set an inch design back to mm, and so did
another design open in a second tab. Reproduced with a hidden document and one property
write (scenario book_params_units).

The fix (Python only, no change to FreeCAD): Fission 180 keeps its own record of each
design's units, taken when the design is made or opened and changed only when the person
(or a script) sets them. A change of a design's `UnitSystem` that nobody asked for is put
back at once, and FreeCAD's application-wide unit schema (what its value boxes show) is set
to the active design's again a moment later.

Other builders: `design_is_inch(doc)` (Thread's default standard, ANSI in an inch design),
`length_unit(doc)`, `length_text(mm, doc)` and `hint(doc)` ("Type a value (in)").
"""

import FreeCAD as App
from .i18n import tr

_units = {}  # document name -> the unit schema (index) the design was made with or given
_state = {"installed": False, "observer": None, "put_back": 0, "resync": False, "said": set()}


def schema_of(doc):
    """The index of the design's unit schema (0 = mm, 3 = inch...), or None."""
    try:
        return list(doc.getEnumerationsOfProperty("UnitSystem")).index(doc.UnitSystem)
    except Exception:
        return None


def same_units(scratch, design):
    """A throw-away document takes a design's units. By their place in the list, not by name: a design from a
    FreeCAD in German has the names in German, and this one would refuse them."""
    schema = schema_of(design)
    if schema is not None and schema != schema_of(scratch):
        scratch.UnitSystem = list(scratch.getEnumerationsOfProperty("UnitSystem"))[schema]


def neutral_text(quantity):
    """A size as FreeCAD writes it for people, always as in English ("12.50 mm", never "12,50 mm" or Arabic
    digits): for an AI, a script and a file."""
    text = quantity.UserString
    try:
        from PySide import QtCore

        locale = QtCore.QLocale()
        point, zero = str(locale.decimalPoint()), str(locale.zeroDigit())
    except Exception:  # (no Qt: nothing was translated)
        return text
    if point != ".":
        text = text.replace(point, ".")
    if zero != "0":
        text = text.translate({ord(zero) + n: str(n) for n in range(10)})
    return text


def length_unit(doc=None):
    """The design's length unit: "mm", "cm", "m", "in" or "ft"."""
    from . import browser_core

    doc = doc or App.ActiveDocument
    return browser_core.doc_length_unit(doc) if doc is not None else "mm"


def design_is_inch(doc=None):
    """True for a design in inches or feet (Fusion then offers ANSI threads first, inch
    drill sizes, inch grid steps)."""
    return length_unit(doc) in ("in", "ft")


is_inch = design_is_inch


def length_text(mm, doc=None, digits=None):
    """A length in the design's units: "25.4 mm", "1 in"."""
    from . import browser_core

    return browser_core.length_text(mm, doc or App.ActiveDocument, digits)


def hint(doc=None, kind="length"):
    """What a value box's tooltip says: the unit a plain number is read in."""
    if kind == "angle":
        return tr("Type a value (deg), a parameter or a formula")
    if kind == "number":
        return tr("Type a number, a parameter or a formula")
    return tr("Type a value ({unit}), a parameter or a formula", unit=length_unit(doc))


def start_values(defaults, lengths, doc=None, remembered=None):
    """What a new step's dialog starts with: design_units_core.start_values in the design's
    units. `lengths`: the keys of `defaults` that are lengths (mm)."""
    from . import design_units_core

    return design_units_core.start_values(defaults, lengths, length_unit(doc), remembered)


def start_length(mm, doc=None):
    """One starting length (mm) as a round number of the design's units."""
    from . import design_units_core

    return design_units_core.start_length(mm, length_unit(doc))


def nice(mm, doc=None):
    """A round starting size near `mm` in the design's units (primitives.nice)."""
    from . import primitives

    return start_length(primitives.nice(mm), doc)


def remembering(options, doc=None):
    """`options` with whose units their lengths are in, for start_values(remembered=...)."""
    from . import design_units_core

    return dict(options, **{design_units_core.UNITS_KEY: length_unit(doc)})


def dragged(mm, doc=None):
    """A length an arrow was dragged to (mm), as its value box shows it."""
    from . import design_units_core

    return design_units_core.drag_round(mm, length_unit(doc))


def box_digits(doc=None):
    """The decimals a value box shows a length with, or None for FreeCAD's own two."""
    from . import design_units_core

    unit = length_unit(doc)
    return None if unit == "mm" else design_units_core.LENGTH_DIGITS.get(unit)


def set_units(doc, schema, as_default=False):
    """Give a design its units (the one way Fission 180 changes them)."""
    names = doc.getEnumerationsOfProperty("UnitSystem")
    _units[doc.Name] = int(schema)
    doc.UnitSystem = names[schema]
    App.Units.setSchema(schema)
    if as_default:
        App.ParamGet("User parameter:BaseApp/Preferences/Units").SetInt("UserSchema", schema)
    _grid_follows()


def _grid_follows():
    """The grids are in round numbers of the design's units: redrawn when they change."""
    if not App.GuiUp:
        return
    try:
        from . import grid_ui

        sketch = grid_ui.editing_sketch()
        if sketch is not None:
            grid_ui.apply_to_sketch(sketch)
        grid_ui.redraw_all()
    except Exception:
        pass


def remembered(doc):
    """The units Fission 180 holds this design to (a schema index), or None."""
    try:
        return _units.get(doc.Name)
    except Exception:
        return None


def put_back_count():
    """How often a design's units were put back since start (tests, the session log)."""
    return _state["put_back"]


def _asked_for(frame, doc=None):
    """True when the Python statement that is running sets this document's UnitSystem itself
    (`doc.UnitSystem = ...`): the person's or a script's own choice, not FreeCAD carrying
    another document's units over. `frame`: the Python frame FreeCAD was called from when
    it sent the change (the statement being executed there is looked at).

    A statement that sets ANOTHER document's units (a throw-away document made in mm while
    an inch design is active) changes the active design's too, through FreeCAD's window
    code, while that statement runs: that is no choice for this design (fix-2:
    book_params_units C, the design went to mm and was not put back). When the statement's
    document cannot be told, it is taken as this one's, as before."""
    import dis

    if frame is None:
        return False
    try:
        code = frame.f_code
        if "UnitSystem" not in code.co_names:
            return False
        last = None
        for ins in dis.get_instructions(code):
            if ins.offset > frame.f_lasti:
                break
            last = ins
        if not (last is not None and last.opname == "STORE_ATTR" and last.argval == "UnitSystem"):
            return False
        if doc is not None:
            from . import design_units_core

            known, target = design_units_core.store_target(frame)
            if known and target is not doc and getattr(target, "Name", None) != doc.Name:
                return False
        return True
    except Exception:
        return False


class _Watch:
    def slotCreatedDocument(self, doc):
        _record(doc)

    def slotActivateDocument(self, doc):
        # (a design opened from a file is activated when it is loaded; FreeCAD 1.1.4 has no
        # "finished loading" signal for Python. Its units changed while it loaded: that
        # change is taken in _changed, by doc.Restoring)
        try:
            if doc.Name not in _units:
                _record(doc)
        except Exception:
            pass

    def slotDeletedDocument(self, doc):
        try:
            _units.pop(doc.Name, None)
        except Exception:
            pass

    def slotChangedDocument(self, doc, prop):
        if prop != "UnitSystem":
            return
        try:
            import sys

            _changed(doc, sys._getframe(1))
        except Exception as exc:
            from . import warn

            warn("units: %s" % exc)


def _record(doc):
    try:
        schema = schema_of(doc)
        if schema is not None:
            _units[doc.Name] = schema
    except Exception:
        pass


def _changed(doc, frame):
    now = schema_of(doc)
    held = _units.get(doc.Name)
    if now is None:
        return
    if held is None or now == held or getattr(doc, "Restoring", False) or _asked_for(frame, doc):
        _units[doc.Name] = now
        return
    # nobody asked: FreeCAD wrote another document's units into this one
    from . import log

    names = doc.getEnumerationsOfProperty("UnitSystem")
    _state["put_back"] += 1
    if doc.Name not in _state["said"]:  # (once for a design: it happens at every rebuild)
        _state["said"].add(doc.Name)
        log(
            "units: %s stays in %s (FreeCAD carried another document's units over)"
            % (doc.Label, names[held].split(" (")[0])
        )
    doc.UnitSystem = names[held]
    _resync_later()


def _resync_later():
    """FreeCAD's application-wide schema (what value boxes show) follows the active design
    again, once FreeCAD is done with what it was doing."""
    if _state["resync"]:
        return
    if not getattr(App, "GuiUp", 0):
        resync()  # (no window: a call left for later never comes, and crashes FreeCAD as it closes)
        return
    _state["resync"] = True
    try:
        from .compat import QtCore

        QtCore.QTimer.singleShot(0, resync)
    except Exception:
        resync()


def resync():
    _state["resync"] = False
    try:
        doc = App.ActiveDocument
        schema = schema_of(doc) if doc is not None else None
        if schema is not None and App.Units.getSchema() != schema:
            App.Units.setSchema(schema)
    except Exception as exc:
        from . import warn

        warn("units: the application's units were not put back: %s" % exc)


class _Follow:
    """Without a window nothing tells FreeCAD whose units its texts are in: after an inch design
    a new one in millimetres was still told about in inches (2026-12-22)."""

    def slotActivateDocument(self, _doc):
        resync()


def follow_without_window():
    """Texts are in the active design's units without a window too (once)."""
    if _state.get("follows") or getattr(App, "GuiUp", 0):
        return
    _state["follows"] = _Follow()
    App.addDocumentObserver(_state["follows"])


def install():
    """Start holding every design to its units (once; the GUI only: FreeCAD carries units
    over in its window code)."""
    if _state["installed"]:
        return
    _state["installed"] = True
    for doc in App.listDocuments().values():
        _record(doc)
    _state["observer"] = _Watch()
    App.addDocumentObserver(_state["observer"])


def size_text(a, b, places=2, doc=None):
    """"130.79 x 20.00 mm" (two lengths in mm) in the design's units. Never raises."""
    from . import design_units_core

    try:
        unit = length_unit(doc)
    except Exception:
        unit = "mm"
    return design_units_core.size_in(a, b, unit, places)


def in_design_units(text, doc=None):
    """A message's "<number> mm" lengths in the design's units (design_units_core.mm_texts_in).
    Never raises: the text as it is when anything goes wrong."""
    try:
        from . import design_units_core

        return design_units_core.mm_texts_in(text, length_unit(doc))
    except Exception:
        return text


def follow_in_labels(widget, doc):
    """Every label of a dialog (`widget` and the labels inside it) shows the lengths of the
    texts it is given in the design's units: its setText converts them (in_design_units).
    For the dialogs whose messages are written in mm (the PLASTIC tools)."""
    from .compat import QtWidgets

    labels = [widget] if isinstance(widget, QtWidgets.QLabel) else []
    try:
        labels += list(widget.findChildren(QtWidgets.QLabel))
    except Exception:
        pass
    for label in labels:
        try:
            if getattr(label, "_fission180_units", False):
                continue
            plain = label.setText

            def converted(text, _plain=plain):
                _plain(in_design_units(text, doc))

            label.setText = converted
            label._fission180_units = True
            label.setText(label.text())  # (what it shows already)
        except Exception:
            continue

