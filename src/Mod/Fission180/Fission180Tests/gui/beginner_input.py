# SPDX-License-Identifier: LGPL-2.1-or-later
"""A beginner at the PC (the first_hours_* scenarios): everything goes through the X server's
own mouse and keyboard (x_input), aimed at what the screen shows: a button by its words, a
spot of the open sketch in millimetres, a spot of the part. Nothing here changes a design from
code; reading it (volume, sketches, messages) is what the checks do.

The scenarios run with a new person's settings (h.run is told so by `beginner()`): Fission's
grid snap, the layout grid and "Scale entire sketch at first dimension" are on, as after an
install. Not a scenario itself."""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import dialog_input as di
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import x_input as x

V = App.Vector
s = {}

# X's names of the characters a person types that are not their own name
_NAMES = {
    "-": "minus", ".": "period", " ": "space", "/": "slash", ",": "comma", "=": "equal",
    "\n": "enter", "\t": "tab",
}
_SHIFTED = {"*": "8", "(": "9", ")": "0", "+": "equal", "_": "minus"}


def beginner():
    """The settings of a new install (call before h.run: the harness reads it as it starts)."""
    os.environ["FISSION180_USER_DEFAULTS"] = "1"


# -- the keyboard ------------------------------------------------------------------------
def _strokes(name, held=()):
    """[(X keysym, down)] of one key pressed and let go of, the keys in `held` around it."""
    down = [(k, True) for k in held] + [(name, True)]
    return down + [(k, False) for k, _d in reversed(down)]


def _play(strokes):
    """Real key strokes, 15 ms apart by the X server's own clock: a hand lets go of a key
    whether the program has answered or not. (Let go of only after the answer, Ctrl+Z of a slow
    step was held long enough to repeat.)"""
    x._need()
    for name, down in strokes:
        sym = x.KEYS.get(name) or x._x11.XStringToKeysym(name.encode("ascii"))
        code = x._x11.XKeysymToKeycode(x._display, sym)
        x._xtst.XTestFakeKeyEvent(x._display, code, 1 if down else 0, 15)
    x._x11.XSync(x._display, 0)  # (returns when the last one was played)
    x._pump(60)


def _strokes_of(ch):
    if ch in _SHIFTED:
        return _strokes(_SHIFTED[ch], ("shift",))
    if ch.isupper():
        return _strokes(ch.lower(), ("shift",))
    return _strokes(_NAMES.get(ch, ch))


def type_text(text):
    """Keys typed one after the other; "\\n" is Enter, "\\t" Tab. They go wherever the keyboard
    is, as a person's do."""
    for ch in text:
        _play(_strokes_of(ch))


def type_while_busy(text):
    """The keys all wait at the X server and reach the program together, as when it is still
    working (a slow PC) or somebody types fast."""
    _play([stroke for ch in text for stroke in _strokes_of(ch)])


class _LosesRelease(QtCore.QObject):
    """Drops key releases, as FreeCAD's progress bar does while the design is computed
    (Gui/ProgressBar.cpp: ProgressBar::eventFilter)."""

    lost = 0

    def eventFilter(self, _obj, event):
        if event.type() == QtCore.QEvent.KeyRelease:
            self.lost += 1
            return True
        return False


def lose_release_of(name):
    """Press and let go of a key while the program computes: only the press is seen."""
    loses = _LosesRelease()
    app = QtWidgets.QApplication.instance()
    x.key(name, True)
    app.installEventFilter(loses)
    x.key(name, False)
    app.removeEventFilter(loses)
    h.check("the release of %s was lost" % name, loses.lost > 0, loses.lost)


def finish_with(text=""):
    """Type a value and Enter, and wait until the dialog has gone, as a person sees it go (a
    large round first looks for the size that fits): a click before that is still the dialog's."""
    type_text(text + "\n")
    h.wait_for(lambda: panel() is None, "the dialog to close after %s and Enter" % text)
    h.settle()


def key(name, *held):
    """One key: "e", "escape", "delete"; key("z", "ctrl") is Ctrl+Z."""
    _play(_strokes(name, held))


def undo(times=1):
    _steps("z", times)


def redo(times=1):
    _steps("y", times)


def _steps(letter, times):
    """Ctrl+Z or Ctrl+Y, `times` times. No Undo or Redo ever hides a part that was in view and
    is still there (after a sketch edit the whole part was gone from the screen)."""
    for i in range(times):
        before = in_view()
        key(letter, "ctrl")
        h.settle()
        there = {label for label, _volume, _box in solids()}
        gone = (before & there) - in_view()
        if gone:
            h.check("Ctrl+%s number %d keeps the part in view" % (letter.upper(), i + 1), False, sorted(gone))


def in_view():
    """The labels of the bodies that are drawn now."""
    from fission180 import body_visibility

    found = set()
    for o in App.ActiveDocument.Objects if App.ActiveDocument is not None else ():
        if o.TypeId == "PartDesign::Body" and not o.Shape.isNull() and o.ViewObject.Visibility:
            if body_visibility.body_shown(o):
                found.add(o.Label)
    return found


# -- buttons, menus, fields ------------------------------------------------------------------
def _scroll_to(widget, pos):
    """A row below the end of a long dialog (Hole with a counterbore and a drill point's angle) is scrolled to first."""
    area = widget.parentWidget()
    while area is not None and not isinstance(area, QtWidgets.QScrollArea):
        area = area.parentWidget()
    if area is None or area.widget() is None or not area.widget().isAncestorOf(widget):
        return
    if not area.viewport().rect().contains(widget.mapTo(area.viewport(), pos)):
        area.ensureWidgetVisible(widget, 0, 20)
        h.settle()


def click_widget(widget, pos=None, twice=False):
    """The real pointer to a widget (its middle, or widget pixel `pos`) and a click. Another
    window over it gets the click, as from a person's mouse: that is a failed check."""
    h.settle()  # (a tab that has just got its name is still moving its x)
    _scroll_to(widget, pos if pos is not None else widget.rect().center())
    for _i in range(10):
        at_ = widget.mapToGlobal(pos if pos is not None else widget.rect().center())
        x.move_global(at_)
        # moved meanwhile (the palette's note above Finish Sketch got a second line): aim again,
        # as a person's hand does
        if widget.mapToGlobal(pos if pos is not None else widget.rect().center()) == at_:
            break
    top = QtWidgets.QApplication.widgetAt(at_)
    walk = top
    while walk is not None and walk is not widget:
        walk = walk.parentWidget()
    if walk is None:
        h.check("%s can be clicked" % h.describe(widget), False, "under " + (h.describe(top) if top else "nothing"))
    for down in (True, False) * (2 if twice else 1):
        # 40 ms apart by the X server's own clock: a double-click is as quick as the hand, not
        # as the program's answer to its first click
        x._xtst.XTestFakeButtonEvent(x._display, 1, 1 if down else 0, 40)
    x._x11.XSync(x._display, 0)
    x._pump(60)
    h.settle()


def _words(widget):
    return widget.text().replace("&", "").split("\t")[0].strip()


def buttons():
    """{words: button} of every button a person can see now (the front window's when one asks
    something)."""
    root = QtWidgets.QApplication.activeModalWidget()
    roots = [root] if root is not None else h.top_widgets()
    found = {}
    for top in roots:
        if not top.isVisible():
            continue
        for b in top.findChildren(QtWidgets.QAbstractButton):
            try:
                words = _words(b)
                if words and b.isVisible() and words not in found:
                    found[words] = b
            except RuntimeError:
                pass
    return found


def button(words):
    """Click the button with these words. False (and a failed check) when none shows."""
    b = buttons().get(words)
    if b is None:
        h.check("a button %r is on the screen" % words, False, sorted(buttons()))
        return False
    click_widget(b)
    return True


def field(widget, text):
    """Click into a value or name field, take what is there (Ctrl+A) and type over it."""
    click_widget(widget, QtCore.QPoint(min(20, widget.width() // 2), widget.height() // 2))
    key("a", "ctrl")
    type_text(text)


def ribbon(label):
    """The big ribbon button with this label, with the mouse."""
    name = "Fission180Big_" + label.replace(" ", "_")
    for b in h.ribbon_buttons():
        if b.objectName() == name:
            click_widget(b)
            return True
    return h.check("the ribbon shows %r" % label, False, [b.objectName() for b in h.ribbon_buttons()])


# -- the sketch and the part ---------------------------------------------------------------
def pixel(px, py):
    """The 3D view's pixel of a spot of the open sketch (millimetres)."""
    sk = h.in_sketch()
    return h.screen_point(sk.getGlobalPlacement().multVec(V(px, py, 0)))


def at(px, py, held=()):
    """Click a spot of the open sketch."""
    x.click(pixel(px, py), held=held)


def double_at(px, py):
    x.double_click(pixel(px, py))


def drag_at(a, b):
    """Press on one spot of the open sketch, let go on another."""
    x.press_drag_release(pixel(*a), pixel(*b))


def on_part(px, py, pz, held=()):
    """Click a spot of the part or an area (global millimetres)."""
    x.click(h.screen_point(V(px, py, pz)), held=held)


def plane(role):
    """Create Sketch and a click on that plane's square ("XY", "XZ", "YZ")."""
    ribbon("Create Sketch")
    h.settle()
    point = pl.square_point(role + "_Plane")
    if h.check("the %s square shows" % role, point is not None):
        x.click(h.screen_point(point))
        h.settle()  # (L pressed before the sketch is open does nothing)


# -- what the screen says --------------------------------------------------------------------
def panel():
    from fission180 import taskui

    return taskui.current()


def said():
    """The words an open dialog and the pointer's tip show, in one line (what a beginner
    reads when something does not work)."""
    texts = []
    p = panel()
    form = getattr(p, "form", None)
    for f in form if isinstance(form, (list, tuple)) else [form]:
        if f is None:
            continue
        try:
            texts += [l.text() for l in f.findChildren(QtWidgets.QLabel) if l.isVisible() and l.text()]
        except RuntimeError:
            pass
    from fission180 import commands

    if commands._TOLD["msg"]:  # (the last words said by the pointer: gone again after a moment)
        texts.append("TIP: " + commands._TOLD["msg"])
    return " | ".join(texts)


def broken():
    """The steps in error in the front design."""
    return [
        "%s: %s" % (o.Label, o.getStatusString())
        for o in App.ActiveDocument.Objects
        if "Invalid" in o.State or "Error" in o.State
    ]


def volume():
    """The volume of every body of the front design together, in mm3."""
    return sum(found[1] for found in solids())


def titles():
    return di.timeline_titles()


# -- the sketch, read ---------------------------------------------------------------------------
def sizes():
    """{index: value} of the open sketch's dimensions."""
    kinds = ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle")
    return {i: c.Value for i, c in enumerate(h.in_sketch().Constraints) if c.Type in kinds}


def change_size(old, new):
    """Double-click the dimension that reads `old` in the open sketch and type `new`."""
    from Fission180Tests.gui import sketch_input as si

    found = [i for i, v in sizes().items() if abs(v - old) < 1e-6]
    if not h.check("a %g dimension is in the sketch" % old, found, sizes()):
        return
    label = si.dimension_label(h.in_sketch(), found[0])
    bring_out(label)
    spot = h.screen_point(label)
    x.double_click(spot)
    h.settle()
    from fission180 import sketch_mode

    session = sketch_mode.current()
    h.check("the box of the %g dimension opens" % old, session is not None and session.editor is not None,
            (spot, h.screen_point(si.dimension_label(h.in_sketch(), found[0])), said()))
    type_text("%g\n" % new)
    h.settle()


def bring_out(point):
    """The wheel turned (smaller) until the spot lies free in the 3D view: not outside it, not
    under the Sketch Palette."""
    gl = h.gl_widget()
    for _i in range(12):
        at_ = h.screen_point(point)
        if gl.rect().adjusted(20, 20, -20, -20).contains(at_) and not h.covered(at_):
            return
        x.wheel(-1, QtCore.QPoint(gl.width() // 3, gl.height() // 2))
        h.settle()


def solids():
    """[(label, volume, exact box)] of the front design's bodies that hold something (not those
    a Combine used up)."""
    from fission180 import bodies

    found = []
    used = set(bodies.consumers(App.ActiveDocument))
    for o in App.ActiveDocument.Objects:
        if o.TypeId == "PartDesign::Body" and not o.Shape.isNull() and o.Name not in used:
            found.append((o.Label, o.Shape.Volume, o.Shape.optimalBoundingBox(False, False)))
    return found


# -- steps, tabs, files --------------------------------------------------------------------------
def step(title, twice=False):
    """Click (or double-click: edit) a step in the timeline."""
    h.settle()  # (the timeline makes its icons anew after a save: not the ones from before)
    b = di.timeline_button(title)
    if h.check("the timeline shows %s" % title, b is not None, titles()):
        click_widget(b, twice=twice)


def draw(*points):
    for p in points:
        at(*p)
        h.settle()


def start(folder_name):
    """A first start: an empty folder of designs, nothing open."""
    from Fission180Tests.gui import insert_steps, polish2_steps

    s["folder"] = tempfile.mkdtemp(prefix="fission180-%s-" % folder_name)
    polish2_steps.set_project(s["folder"])
    insert_steps.record_exports()  # (no file browser to open here: the folder is only noted)
    h.check("real input works here", x.available())


def new_design():
    """New design: Home's blue button, or the page in the top row when a design is open."""
    if App.ActiveDocument is None:
        button("New design")
    else:
        top_button("New  ")
    h.settle()


def top_button(tip):
    """The button of the top row whose tip starts with these words."""
    main = Gui.getMainWindow()
    for b in main.findChildren(QtWidgets.QToolButton):
        if b.isVisible() and b.mapTo(main, QtCore.QPoint(0, 0)).y() < 40 and b.toolTip().startswith(tip):
            click_widget(b)
            return True
    return h.check("the top row has %r" % tip, False)


def dialog():
    """The window asking something now, or None."""
    top = QtWidgets.QApplication.activeModalWidget()
    if top is not None:
        return top
    return next((w for w in h.top_widgets() if isinstance(w, QtWidgets.QDialog) and w.isVisible()), None)


def save_as_new(name):
    """Ctrl+S on a design never saved, its name, Enter."""
    key("s", "ctrl")
    h.wait_for(lambda: dialog() is not None, "the Save window")
    h.settle()
    type_text(name + "\n")
    h.wait_for(lambda: dialog() is None, "the Save window to close")
    path = os.path.join(s["folder"], name + ".FCStd")
    h.check("%s is saved" % name, os.path.isfile(path) and App.ActiveDocument.FileName == path,
            App.ActiveDocument.FileName)
    return path


def close_front():
    """The x on the front design's tab."""
    bar = h.document_tabs()
    i = bar.currentIndex()
    b = bar.tabButton(i, QtWidgets.QTabBar.RightSide)
    r = bar.tabRect(i)
    if b is not None:
        click_widget(b)
    else:
        click_widget(bar, QtCore.QPoint(r.right() - 14, r.center().y()))
    h.settle()


def open_from_home(name):
    """Double-click the design on Home's list (the test clicks it where Home drew it)."""
    from fission180 import home_ui

    home_ui.show()
    h.settle()
    for view in home_ui.view().findChildren(QtWidgets.QAbstractItemView):
        model = view.model()
        for row in range(model.rowCount() if model is not None and view.isVisible() else 0):
            index = model.index(row, 0)
            if str(index.data() or "").split("\n")[0] == name:
                view.scrollTo(index)
                QtWidgets.QApplication.processEvents()
                click_widget(view.viewport(), view.visualRect(index).center(), twice=True)
                h.wait_for(lambda: App.ActiveDocument is not None and App.ActiveDocument.Label == name,
                           "%s to open" % name)
                return True
    return h.check("Home shows %s" % name, False)


def export_stl(name):
    """The menu (three lines) > File > Export, Type STL, Export. The mesh that was written."""
    from Fission180Tests.gui import insert_steps  # noqa: F401  (record_exports ran in start())

    main = Gui.getMainWindow()
    menu = next(b for b in main.findChildren(QtWidgets.QToolButton) if b.isVisible() and b.toolTip() == "Menu")
    h.choose_from(menu.click, ["File", "Export"], "the main menu")
    h.wait_for(lambda: dialog() is not None, "the Export window")
    combo = next(c for c in dialog().findChildren(QtWidgets.QComboBox) if c.findText("STL (Binary)") >= 0)
    di.choose(combo, "STL (Binary)")
    button("Export")
    h.wait_for(lambda: dialog() is None, "the Export window to close")
    import Mesh

    path = os.path.join(s["folder"], name + ".stl")
    if not h.check("%s.stl is written" % name, os.path.isfile(path), os.listdir(s["folder"])):
        return None
    mesh = Mesh.Mesh(path)
    if len(solids()) == 1:  # (two bodies that touch share corners in one STL: no single solid)
        h.check("the STL is watertight", mesh.isSolid())
    want = volume()
    h.check("the STL holds the part", abs(mesh.Volume - want) < 0.02 * want, (mesh.Volume, want))
    return mesh


def near(a, b, tol=1e-3):
    return abs(a - b) <= tol


def choice(text):
    """Pick `text` in the drop-down of the open dialog that offers it."""
    form = panel().form
    for f in form if isinstance(form, (list, tuple)) else [form]:
        for c in f.findChildren(QtWidgets.QComboBox):
            if c.isVisible() and c.findText(text) >= 0:
                ok = di.choose(c, text)
                h.settle()
                return ok
    return h.check("the dialog offers %s" % text, False)


def say_nothing_wrong(where):
    """No step in error, nothing yellow or red in the timeline."""
    h.check("%s: nothing in error" % where, not broken() and not warnings(), (broken(), warnings()))


def warnings():
    """{step: its tip} of the timeline's yellow and red steps."""
    found = {}
    for title in titles():
        b = di.timeline_button(title)
        if b is not None and b.property("status") != "ok":
            found[title] = b.toolTip()
    return found


def close_tool():
    """Esc until nothing is open any more (a beginner's way out)."""
    for _i in range(4):
        if panel() is None and not Gui.Control.activeDialog():
            return
        key("escape")
        h.settle()
    h.check("Esc closes the open tool", panel() is None, panel())


def end_tool():
    """Esc twice: the line chain, then the drawing tool."""
    key("escape")
    key("escape")
    h.settle()


def finish():
    button("Finish Sketch")
    h.settle()
    if h.in_sketch() is not None:
        h.check("the click on Finish Sketch closed the sketch", False, said())
