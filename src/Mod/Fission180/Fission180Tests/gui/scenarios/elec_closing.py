# SPDX-License-Identifier: LGPL-2.1-or-later
"""An electronics editor goes while something in it is not finished: a wire or a part in the hand, a number being typed, a window
that is open, a simulation, the autorouter. It goes in four ways: its tab is closed, the design is closed, the electronics design
is deleted, Undo takes it back to before it was there. No error, nothing left behind, and the program goes on working (the
harness fails on every error that is printed)."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h

G, MM = 2_540_000, 1_000_000
LEFT = QtCore.Qt.LeftButton
LAMP = [
    {"do": "place", "part": "Pin header 1x02", "ref": "J1", "nets": {"1": "+5V", "2": "GND"}},
    {"do": "place", "part": "Resistor 0805", "ref": "R1", "value": "330", "nets": {"1": "+5V", "2": "LED_A"}},
    {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "LED_A", "K": "GND"}},
]


def elec():
    from fission180 import electronics

    return electronics


def lamp():
    """(the document, the electronics design) with its 3D board."""
    from fission180 import electronics_board3d
    from fission180.ecad import script_board, script_sch

    doc = App.newDocument("Closing")
    obj = elec().create(doc, "Lamp")
    with elec().edit(obj, "Draw") as design:
        script_sch.run(design, LAMP)
        design.simulation = {"kind": "tran", "tran": {"stop": "100", "step": "1u"}, "supplies": {"+5V": {"kind": "dc", "v": "5"}}}
    with elec().edit(obj, "Arrange") as design:
        script_board.run(design, [{"do": "arrange"}])
    electronics_board3d.update(obj)
    return doc, obj


def schematic(obj):
    from fission180 import electronics_sch_ui

    electronics_sch_ui.open_editor(obj)
    h.settle()
    return electronics_sch_ui.current()


def board(obj):
    from fission180 import electronics_pcb_ui

    electronics_pcb_ui.open_editor(obj)
    h.settle()
    return electronics_pcb_ui.current()


def drag(page, x, y):
    """The button goes down there and the pointer away; it is not let go."""
    canvas = page.canvas
    here = QtCore.QPoint(*(round(v) for v in canvas.view.to_px(x, y)))
    h.pointer_to(canvas, here)
    QtTest.QTest.mousePress(canvas, LEFT, QtCore.Qt.NoModifier, here)
    for step in (15, 30, 45):
        h.pointer_to(canvas, here + QtCore.QPoint(step, step))


def part_place(page):
    one = next(iter(page.design.schematic.top.symbols))
    return one.x, one.y


# ------------------------------------------------------------------------------------------------- what is not finished
def a_wire(obj):
    page = schematic(obj)
    page.net()
    x, y = part_place(page)
    page.canvas.click(x + 4 * G, y + 4 * G)
    page.canvas.move(x + 9 * G, y + 9 * G)


def a_part_in_the_hand(obj):
    page = schematic(obj)
    page.place_component("LED 0805")
    page.canvas.move(20 * G, 20 * G)


def a_part_dragged(obj):
    page = schematic(obj)
    drag(page, *part_place(page))


def a_value(obj):
    page = schematic(obj)
    page.canvas.choose([next(one.uid for one in page.design.schematic.top.symbols if one.symbol.endswith(":R"))])
    page.value_it()
    box = page.canvas.box
    h.check("the value is being typed", box is not None)
    if box is not None:
        QtTest.QTest.keyClicks(box, "47")


def a_simulation(obj):
    page = schematic(obj)
    page.simulation()
    h.settle()
    page.sim.run()
    h.check("the simulation runs", page.sim.work is not None)


def a_board_part_dragged(obj):
    page = board(obj)
    part = page.board.footprints[0]
    drag(page, part.x, part.y)


def a_trace(obj):
    page = board(obj)
    page.start_route()
    part = next(one for one in page.board.footprints if one.reference == "R1")
    page.canvas.click(part.x + part.pads[0].x, part.y + part.pads[0].y)
    page.canvas.move(part.x + 3 * MM, part.y + 3 * MM)


def an_outline(obj):
    page = board(obj)
    page.start_outline("polygon")
    page.canvas.click(0, 0)
    page.canvas.move(9 * MM, 9 * MM)


def the_autorouter(obj):
    page = board(obj)
    window = page.autorouter()
    window._take()
    h.check("the autorouter works", window.work is not None)


def the_rules(obj):
    board(obj).rules()


def both_editors(obj):
    schematic(obj)
    a_trace(obj)


UNFINISHED = [a_wire, a_part_in_the_hand, a_part_dragged, a_value, a_simulation, a_board_part_dragged, a_trace, an_outline, the_autorouter,
              the_rules, both_editors]


# ------------------------------------------------------------------------------------------------------- how it goes
def by_tab(doc, obj):
    from fission180 import electronics_tabs

    for _obj, kind, _page in electronics_tabs.pages(doc):
        electronics_tabs.close_tab(obj, kind)


def by_design(doc, _obj):
    App.closeDocument(doc.Name)


def by_delete(_doc, obj):
    elec().remove(obj)


def by_undo(doc, _obj):
    for _n in range(20):
        if not elec().designs(doc):
            break
        doc.undo()


ENDS = [by_tab, by_design, by_delete, by_undo]


def steps():
    out = []
    for start in UNFINISHED:
        for end in ENDS:
            def step(start=start, end=end):
                from fission180 import electronics_tabs

                what = "%s, %s" % (start.__name__.replace("_", " "), end.__name__.replace("_", " "))
                doc, obj = lamp()
                name, was = doc.Name, elec().texts_of(obj)
                start(obj)
                end(doc, obj)
                h.settle()
                QtTest.QTest.mouseRelease(Gui.getMainWindow(), LEFT)
                h.settle()
                there = name in App.listDocuments()
                h.check("%s: no editor is left" % what, not (electronics_tabs.pages(App.getDocument(name)) if there else electronics_tabs.pages()))
                h.check("%s: no undo step is open" % what, App.getActiveTransaction() is None, App.getActiveTransaction())
                h.check("%s: no window is left" % what, QtWidgets.QApplication.activeModalWidget() is None, QtWidgets.QApplication.activeModalWidget())
                if there:
                    if end is by_tab:
                        h.check("%s: the design is as it was" % what, elec().texts_of(obj) == was)
                    App.closeDocument(name)
                h.settle()

            step.__name__ = "%s_%s" % (start.__name__, end.__name__)
            out.append(step)
    return out


# ------------------------------------------------------------------------------------------------- the panels beside the 3D view
def things(doc):
    return sorted(one.Name for one in doc.Objects), [elec().texts_of(one) for one in elec().designs(doc)]


def sketch(doc, points, closed=True):
    import Part

    doc.openTransaction("Sketch")
    made = doc.addObject("Sketcher::SketchObject", "Sketch")
    spots = [App.Vector(x, y, 0) for x, y in points]
    for a, b in list(zip(spots, spots[1:])) + ([(spots[-1], spots[0])] if closed else []):
        made.addGeometry(Part.LineSegment(a, b), False)
    doc.recompute()
    doc.commitTransaction()
    return made


def panels_cancelled():
    """Cancel of each panel leaves nothing, and no undo step."""
    from fission180 import electronics_board3d_ui, electronics_enclosure_ui, electronics_ui

    doc, obj = lamp()
    sketch(doc, [(0, 0), (60, 0), (60, 40), (0, 40)])
    electronics_ui.show_board3d(obj)
    h.settle()
    for name, make in (
        ("Create PCB", lambda: electronics_board3d_ui.CreatePCBPanel(doc)), ("Link", lambda: electronics_board3d_ui.CreatePCBPanel(doc, obj)),
        ("Settings", lambda: electronics_board3d_ui.SettingsPanel(doc, obj)), ("Hole", lambda: electronics_board3d_ui.HolePanel(doc, obj)),
        ("Enclosure", lambda: electronics_enclosure_ui.EnclosurePanel(doc, obj)),
    ):
        was, steps = things(doc), doc.UndoCount
        panel = make()
        Gui.Control.showDialog(panel)
        h.settle()
        panel._tick()
        h.settle()
        panel.reject()
        h.settle()
        h.check("Cancel of %s leaves nothing" % name, things(doc) == was and doc.UndoCount == steps and App.getActiveTransaction() is None,
                (doc.UndoCount - steps, set(things(doc)[0]) ^ set(was[0])))
    App.closeDocument(doc.Name)


def a_refused_outline():
    """A sketch that is open is refused; the next one is taken: one design, one undo step."""
    from fission180 import electronics_board3d_ui

    doc = App.newDocument("Refused")
    wrong = sketch(doc, [(0, 0), (60, 0), (60, 40)], closed=False)
    right = sketch(doc, [(0, 0), (60, 0), (60, 40), (0, 40)])
    was, steps = things(doc), doc.UndoCount
    panel = electronics_board3d_ui.CreatePCBPanel(doc)
    Gui.Control.showDialog(panel)
    h.settle()
    panel.outline.setCurrentIndex(panel._offer(wrong.Label, wrong, ""))
    h.check("an open outline is refused in words", not panel.accept() and "⚠" in panel.message.text(), panel.message.text())
    panel.outline.setCurrentIndex(panel._offer(right.Label, right, ""))
    h.check("then the closed one is taken", panel.accept())
    h.settle()
    h.check("there is one electronics design", len(elec().designs(doc)) == 1, [one.Label for one in elec().designs(doc)])
    h.check("and one undo step", doc.UndoCount == steps + 1, doc.UndoNames)
    doc.undo()
    h.settle()
    h.check("Undo takes all of it back", things(doc) == was, set(things(doc)[0]) ^ set(was[0]))
    App.closeDocument(doc.Name)


def a_panel_whose_design_closes():
    from fission180 import electronics_enclosure_ui

    doc, obj = lamp()
    Gui.Control.showDialog(electronics_enclosure_ui.EnclosurePanel(doc, obj))
    h.settle()
    App.closeDocument(doc.Name)
    h.settle()
    h.check("the panel went with its design", not Gui.Control.activeDialog())


def recovery_copies():
    """A change of the schematic or the board alone makes the design a changed one: its recovery copy holds it."""
    import os
    import tempfile
    import zipfile

    from fission180 import versions_ui
    from fission180.ecad import script_board

    def holds(text):
        found = versions_ui.recovery()
        with zipfile.ZipFile(os.path.join(found.folder, next(one for one in os.listdir(found.folder) if one.endswith(".FCStd")))) as box:
            return text in box.read("Document.xml").decode("utf-8")

    doc, obj = lamp()
    page = schematic(obj)
    doc.saveAs(os.path.join(tempfile.mkdtemp(prefix="fission180-elec-recovery-"), "Lamp.FCStd"))
    Gui.getDocument(doc.Name).Modified = False  # (as the Save command leaves it)
    page.refresh()
    board(obj)
    h.settle()
    h.check("saved: nothing to copy", versions_ui.recovery().save_all() == 0)
    uid = next(one.uid for one in page.design.schematic.top.symbols if one.symbol.endswith(":R"))
    with elec().edit(obj, "Value", ["schematic"]) as design:
        from fission180.ecad import sch_ops

        sch_ops.set_value(design, uid, "471 ohm")
    h.settle()
    h.check("a value is in the copy", versions_ui.recovery().save_all() == 1 and holds("471 ohm"))
    with elec().edit(obj, "Hole") as design:
        script_board.run(design, [{"do": "text", "text": "Lamp 471", "at": [2, 2]}])
    h.settle()
    h.check("and what came after it", versions_ui.recovery().save_all() == 1 and holds("Lamp 471"))
    h.check("once", versions_ui.recovery().save_all() == 0)
    was = elec().texts_of(obj)
    doc.save()
    doc.undo()
    h.settle()
    h.check("Undo after Save goes back, and there is something to save", elec().texts_of(obj) != was and versions_ui.is_modified(doc))
    doc.redo()
    h.settle()
    h.check("Redo brings it again", elec().texts_of(obj) == was)
    App.closeDocument(doc.Name)


def workspace():
    Gui.activateWorkbench("Fission180Workbench")


h.run("elec_closing", [workspace, recovery_copies, panels_cancelled, a_refused_outline, a_panel_whose_design_closes] + steps(), paced_by="state")
