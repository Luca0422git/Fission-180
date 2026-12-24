# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Library editor (electronics_library_ui.py and its modules) without a screen: a page on a design of a document that has no
window, driven as a person does it. Run with FreeCAD's own Python by unit/test_ecad_canvas_qt.py."""

import os
import shutil
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
for _place in (os.path.join(sys.prefix, "lib"),):
    if _place not in sys.path:
        sys.path.insert(0, _place)

import FreeCAD as App  # noqa: E402
import FreeCADGui  # noqa: E402,F401
import Part  # noqa: E402

from fission180.compat import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from fission180 import electronics, electronics_library  # noqa: E402
from fission180 import electronics_library_ui as ui  # noqa: E402
from fission180.ecad import lib_ops, sch_ops  # noqa: E402

G, MM = 2_540_000, 1_000_000
SAID = []


def _warned(text):
    SAID.append(text)


class Case(unittest.TestCase):
    def setUp(self):
        SAID.clear()
        from fission180 import electronics_library_panels as panels

        for module in (ui, panels, electronics_library):
            module.warn = _warned
        self.doc = App.newDocument("LibCheck")
        self.doc.UndoMode = 1
        self.obj = electronics.create(self.doc, "Lamp")
        self.page = ui.LibraryPage(self.obj)
        self.page.resize(1400, 900)
        self.page.show()  # (offscreen: it gets its real sizes)
        APP.processEvents()
        self.canvas = self.page.canvas
        self.canvas.fit()
        self.folder = tempfile.mkdtemp(prefix="fission180-lib-")

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)
        self.page.closing()
        self.page.deleteLater()
        App.closeDocument(self.doc.Name)
        APP.processEvents()
        self.assertFalse(SAID, "\n".join(SAID))

    def take(self, window):
        """OK in a window; what it refuses."""
        window._take()
        said = "" if window.wrong.isHidden() else window.wrong.text()
        if said:
            window.reject()
        APP.processEvents()
        return said

    def type_(self, window, label, value):
        """A row of a window filled in, as by hand."""
        next(row for row in window.box.rows if row.label == label).apply(value)
        APP.processEvents()

    def new(self, name="REG1", prefix="U"):
        window = self.page.new_component()
        self.type_(window, "Name", name)
        self.type_(window, "Prefix", prefix)
        self.assertEqual(self.take(window), "")

    def cell(self, table, row, column, text):
        table.item(row, column).setText(text)
        APP.processEvents()

    def pins(self, text):
        window = self.page.panels_.PinsWindow(self.page).show_()
        window.text.setPlainText(text)
        self.assertEqual(self.take(window), "")

    def complete(self, family="soic"):
        """A part with three pins, a generated footprint, all joined."""
        self.new()
        self.pins("1 VCC power top\n2 OUT output right\n3 GND power bottom")
        window = self.page.generator()
        window.family.setCurrentIndex(window.family.findData(family))
        window._family()
        self.assertEqual(self.take(window), "")

    # -- the list
    def test_the_list(self):
        page = self.page
        heads = [page.list.tree.topLevelItem(n).text(0) for n in range(page.list.tree.topLevelItemCount())]
        self.assertTrue(heads)
        self.assertFalse(any("In this design" in one for one in heads))
        page.list.search.setText("led 0805")
        page.list.fill()
        self.assertGreater(page.list.tree.topLevelItemCount(), 0)
        page.list.search.setText("no such thing at all")
        page.list.fill()
        self.assertEqual(page.list.tree.topLevelItemCount(), 0)
        self.assertIn("Nothing found", page.list.words.text())

    def test_fissions_own_stay(self):
        page = self.page
        first = lib_ops.entries(page.design, "led")[0].name
        page.show_part(first)
        self.assertFalse(page.is_own())
        before = page.symbol.to_dict()
        page.pin()
        self.assertFalse(page.strip.isHidden())
        self.assertIsNone(page.do("Pin", lib_ops.add_pin))
        self.assertEqual(page.symbol.to_dict(), before)
        self.assertTrue(page.strip.take("Edit a Copy"))
        self.assertEqual(self.take(page.dialog), "")
        self.assertTrue(page.is_own())
        self.assertNotEqual(page.name, first)
        self.assertEqual(lib_ops.gaps(page.design, page.name), [])
        self.assertIn("In this design (1)", page.list.tree.topLevelItem(0).text(0))
        license_, source = lib_ops.origin_of(page.design, page.part)
        self.assertTrue(license_ and source)

    # -- the symbol
    def test_pins_by_the_table(self):
        page, table = self.page, self.page.pins.table
        self.new()
        self.assertEqual(page.view, "symbol")
        self.assertEqual(table.rowCount(), 1)
        self.cell(table, 0, 0, "1")
        self.cell(table, 0, 1, "VCC")
        self.cell(table, 0, 2, "Supply in")
        self.cell(table, 0, 3, "Top")
        self.cell(table, 1, 0, "2")
        pins = sorted(page.symbol.pins, key=lambda one: one.number)
        self.assertEqual([(p.number, p.name, p.kind, lib_ops.side_of(p)) for p in pins], [("1", "VCC", "power_in", "top"), ("2", "~", "passive", "left")])
        self.assertIn("It has no footprint", page.about.state.text())
        one = next(n for n, pin in enumerate(page.symbol.pins) if pin.number == "1")
        page.canvas.choose([("pin", one)])
        self.assertEqual(page.pins.box.rows[0].label, "Drawn as")
        page.pins.box.rows[0].apply("inverted")
        self.assertEqual(page.symbol.pins[one].shape, "inverted")
        self.assertEqual(self.take_name("REG1"), "There is a part REG1 already: give this one another name.")

    def take_name(self, name):
        window = self.page.new_component()
        self.type_(window, "Name", name)
        return self.take(window)

    def test_pins_by_hand(self):
        page, canvas = self.page, self.canvas
        self.new()
        page.pin()
        canvas.click(-3 * G, -G)
        canvas.click(-3 * G, 0)
        canvas.key("R")
        canvas.key("R")
        canvas.click(3 * G, 0)
        canvas.key("Esc")
        self.assertEqual([(p.number, p.x, p.y, p.angle) for p in page.symbol.pins], [("1", -3 * G, G, 0), ("2", -3 * G, 0, 0), ("3", 3 * G, 0, 180)])
        tool = page.draw("rect")
        self.assertIsNotNone(tool)
        canvas.click(-2 * G, -2 * G)
        canvas.click(2 * G, G)
        canvas.key("Esc")
        self.assertEqual([one.kind for one in page.symbol.graphics if one.points == [(-2 * G, 2 * G), (2 * G, -G)]], ["rect"])
        # a drag moves; the pin's place in the library has y up
        canvas.drag(-3 * G, 0, -3 * G, 2 * G)
        self.assertEqual((page.symbol.pins[1].x, page.symbol.pins[1].y), (-3 * G, -2 * G))
        canvas.choose([("pin", 1)])
        canvas.key("Up")
        self.assertEqual(page.symbol.pins[1].y, -2 * G + canvas.grid.fine)
        canvas.key("Del")
        self.assertEqual([p.number for p in page.symbol.pins], ["1", "3"])
        self.doc.undo()
        APP.processEvents()
        self.assertEqual([p.number for p in page.symbol.pins], ["1", "2", "3"])
        self.assertEqual(len({item.key for item in canvas.scene.items if item.key and item.key[0] == "pin"}), 3)

    # -- the footprint
    def test_pads_by_hand(self):
        page, canvas = self.page, self.canvas
        self.new("J1", "J")
        page.pad("smd")
        self.assertEqual(page.view, "footprint")
        canvas.click(-2 * MM, 0)
        canvas.click(2 * MM, 0)
        canvas.key("Esc")
        page.pad("thru")
        canvas.click(0, 3 * MM)
        canvas.key("Esc")
        page.pad("npth")
        canvas.click(0, -5 * MM)
        canvas.key("Esc")
        pads = page.footprint.pads
        self.assertEqual([(p.number, p.kind, p.x, p.y) for p in pads], [("1", "smd", -2 * MM, 0), ("2", "smd", 2 * MM, 0), ("3", "thru", 0, 3 * MM), ("", "npth", 0, -5 * MM)])
        self.assertEqual(page.footprint.library, lib_ops.OWN)
        window = page.outline()
        self.assertEqual(self.take(window), "")
        layers = {one.layer for one in page.footprint.graphics}
        self.assertTrue({"F.SilkS", "F.Fab", "F.CrtYd"} <= layers)
        canvas.choose([("pad", 0)])
        row = next(row for row in page.pads.box.rows if row.label == "Width")
        row.apply(2 * MM)
        self.assertEqual(page.footprint.pads[0].width, 2 * MM)
        window = page.pad_array("thru")
        self.type_(window, "Pads in a row", 3)
        self.assertEqual(self.take(window), "")
        self.assertEqual([p.number for p in page.footprint.pads][-3:], ["4", "5", "6"])

    def test_generator_and_existing(self):
        page = self.page
        self.complete()
        self.assertEqual(page.view, "footprint")
        self.assertEqual(len(page.footprint.pads), 8)
        self.assertEqual(page.recipe()[0], "soic")
        window = page.existing_footprint()
        window.search.setText("0805")
        self.assertGreater(window.list.count(), 0)
        name = window.list.item(0).data(QtCore.Qt.UserRole)
        self.assertEqual(self.take(window), "")
        self.assertEqual(page.part.footprint, name)

    # -- connect
    def test_connect(self):
        page = self.page
        self.complete()
        self.assertTrue(page.joins.words.text())
        page.step("Connect", lib_ops.connect, "2", [])
        self.assertIn("Not finished", page.about.state.text())
        self.assertFalse(page.about.place.isEnabled())
        self.cell(page.joins.table, 1, 2, "6, 7")
        self.assertEqual(lib_ops.connections(page.part, page.symbol, page.footprint)["2"], ["6", "7"])
        tool = page.connect_pads()
        self.assertIsNotNone(tool)
        page.joins.go_to("3")
        four = page.footprint.pads[3]
        self.canvas.click(four.x, four.y)
        self.assertEqual(lib_ops.connections(page.part, page.symbol, page.footprint)["3"], ["4"])
        self.canvas.key("Esc")
        page.connect_by_name()
        self.assertEqual(lib_ops.connections(page.part, page.symbol, page.footprint)["3"], ["3"])

    # -- the 3D model
    def test_a_model_is_kept_in_the_design(self):
        page, doc = self.page, self.doc
        self.complete()
        page.show_view("model")
        self.assertIsNotNone(page.models.box)
        image = self.canvas.render_image(700, 500)
        self.assertFalse(image.isNull())
        path = os.path.join(self.folder, "block.step")
        Part.makeBox(6, 5, 2, App.Vector(10, 10, 10)).exportStep(path)
        self.assertTrue(page.model_from_file(path), page.words.text())
        os.remove(path)
        one = page.footprint.models[0]
        self.assertTrue(one.path.startswith("design:"), one.path)
        x1, y1, z1, x2, y2, z2 = page.models.box
        for got, wanted in zip((x1, y1, z1, x2, y2, z2), (-3, -2.5, 0, 3, 2.5, 2)):
            self.assertAlmostEqual(got, wanted, places=4)
        self.assertEqual(page.model_said, [])
        # turned and lifted by the rows, moved by a drag in the view from the front
        next(row for row in page.model.box.rows if row.label == "About Z").apply(90.0)
        self.assertAlmostEqual(page.models.box[3] - page.models.box[0], 5, places=4)
        spot = page.models.spots()["front"]
        middle = (int((spot[0] + spot[2]) / 2), int((spot[1] + spot[3]) / 2))
        middle = tuple(round(v / 500_000) * 500_000 for v in middle)
        self.canvas.drag(middle[0], middle[1], middle[0], middle[1] - MM)
        self.assertAlmostEqual(page.models.box[2], 1, places=4)
        self.assertEqual(page.model_to_middle() is not None, True)
        self.assertAlmostEqual(page.models.box[2], 0, places=4)
        # undo: the shape before is there again, redo: this one
        steps = doc.UndoCount
        page.no_model()
        self.assertEqual(page.footprint.models, [])
        self.assertFalse([name for name in self.obj.PropertiesList if name.startswith("ElecModel_")])
        doc.undo()
        APP.processEvents()
        self.assertEqual(doc.UndoCount, steps)
        self.assertEqual(page.footprint.models[0].path, one.path)
        self.assertIsNotNone(page.models.box)
        self.assertAlmostEqual(page.models.box[5], 2, places=4)
        # a body of the design
        body = doc.addObject("PartDesign::Body", "Cover")
        box = doc.addObject("PartDesign::AdditiveBox", "Box")
        body.addObject(box)
        doc.recompute()
        page.model_from_body(body)
        self.assertAlmostEqual(page.models.box[5], 10, places=4)

    # -- placed, updated, saved
    def test_placed_and_updated(self):
        page, doc = self.page, self.doc
        self.complete()
        page.connect_by_name()
        self.assertTrue(page.about.place.isEnabled(), page.about.state.text())
        with electronics.edit(self.obj, "Place") as design:
            sch_ops.place_part(design, page.name, 20 * G, 20 * G)
        APP.processEvents()
        self.assertTrue(page.about.update_.isEnabled())
        page.step("Value", lib_ops.set_info, "value", "3V3")
        did = page.update_placed()
        self.assertTrue(did.changed or did.notes)
        path = os.path.join(self.folder, "lib.FCStd")
        block = os.path.join(self.folder, "block.step")
        Part.makeBox(6, 5, 2).exportStep(block)
        page.model_from_file(block)
        before = page.design.library.to_dict()
        doc.saveCopy(path)
        other = App.openDocument(path, True)
        try:
            obj = electronics.designs(other)[0]
            self.assertEqual(electronics.read(obj).library.to_dict(), before)
            one = lib_ops.footprint_of(electronics.read(obj), lib_ops.find(electronics.read(obj), "REG1")).models[0]
            shape, colours = electronics_library.kept(other, one.path).read()
            self.assertAlmostEqual(shape.Volume, 60, places=3)
            self.assertEqual(len(colours), len(shape.Faces))
        finally:
            App.closeDocument(other.Name)

    # -- KiCad's files
    def test_out_and_in(self):
        page = self.page
        self.complete()
        page.connect_by_name()
        page.step("License", lib_ops.set_info, "license", "CC0")
        page.step("Source", lib_ops.set_info, "source", "drawn here")
        window = page.export_library(self.folder)
        self.type_(window, "Library name", "mine")
        self.assertEqual(self.take(window), "")
        page.dialog.reject()
        self.assertEqual(sorted(os.listdir(self.folder)), ["mine.3dshapes", "mine.kicad_sym", "mine.pretty"])
        window = page.export_library(self.folder)  # (a library that is there is not written over unasked)
        self.type_(window, "Library name", "mine")
        window._take()
        self.assertIn("in that folder already", window.wrong.text())
        window._take()
        self.assertIsNot(page.dialog, window)
        page.dialog.reject()
        page.delete_part()
        self.assertIsNone(page.part)
        window = page.import_library(path=os.path.join(self.folder, "mine.kicad_sym"))
        self.assertEqual((window.license.text(), window.source.text()), ("", ""))  # (the footprint is Fission's and says so)
        self.assertIn("state their own", " ".join(one.text() for one in window.findChildren(QtWidgets.QLabel)))
        self.assertEqual(self.take(window), "")
        self.assertEqual(page.name, "REG1")
        self.assertEqual(lib_ops.origin_of(page.design, page.part), ("CC0", "drawn here"))
        self.assertIsNone(page.import_library(path=os.path.join(self.folder, "none.kicad_sym")))

    def test_every_look_paints(self):
        page = self.page
        self.complete()
        for view, _text in ui.VIEWS:
            page.show_view(view)
            image = self.canvas.render_image(500, 400)
            colours = {image.pixel(x, y) for x in range(0, 500, 5) for y in range(0, 400, 5)}
            self.assertGreater(len(colours), 3, view)
        self.assertTrue(page.list_menu())
        window = page.panels_.SpiceWindow(page).show_()
        window.device.setCurrentIndex(window.device.findData("X"))
        window.pins.setText("1 2 3")
        window.model.setText("REG")
        window.card.setPlainText(".subckt REG a b c\nR1 a b 1\n.ends")
        self.assertEqual(self.take(window), "")
        self.assertEqual(page.part.spice["model"], "REG")


if __name__ == "__main__":
    unittest.main()
