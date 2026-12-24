# SPDX-License-Identifier: LGPL-2.1-or-later
"""My Library's electronic half and the libraries on this computer in the editors, without a screen: the Place panel finds and places
from them, "Copy to My Library", a zip through the Import window, the window that switches libraries. Run with FreeCAD's own Python
by unit/test_ecad_canvas_qt.py. Every file is made here, in a folder of its own."""

import os
import re
import shutil
import sys
import tempfile
import unittest
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
for _place in (os.path.join(sys.prefix, "lib"),):
    if _place not in sys.path:
        sys.path.insert(0, _place)

import FreeCAD as App  # noqa: E402
import FreeCADGui  # noqa: E402,F401

from fission180.compat import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from fission180 import electronics, my_library, my_library_core  # noqa: E402
from fission180 import electronics_library_ui as lib_ui  # noqa: E402
from fission180 import electronics_my_library as elec  # noqa: E402
from fission180 import electronics_my_library_ui as elec_ui  # noqa: E402
from fission180 import electronics_sch_ui as sch_ui  # noqa: E402
from fission180.ecad import lib_ops  # noqa: E402
from fission180.ecad import model as m  # noqa: E402
from Fission180Tests.headless.elec_my_library_check import made  # noqa: E402

G = 2_540_000


class Case(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="fission180-elec-shelf-")
        os.environ["FISSION180_MY_LIBRARY"] = os.path.join(self.folder, "My Library")
        self.kept = App.ParamGet(elec.PREFS).GetString("Libraries", "")
        os.environ["FISSION180_KICAD"] = os.path.join(self.folder, "kicad")
        App.ParamGet(elec.PREFS).SetString("Libraries", "")
        elec._state["places"].clear()
        os.makedirs(os.path.join(self.folder, "kicad", "symbols"))
        made(os.path.join(self.folder, "make"), "REG8", 5, "REG8.step")
        for one, where in (("REG8.kicad_sym", "symbols"), ("REG8.pretty", "footprints"), ("REG8.step", "")):
            os.makedirs(os.path.join(self.folder, "kicad", where), exist_ok=True)
            shutil.move(os.path.join(self.folder, "make", one), os.path.join(self.folder, "kicad", where, one))
        one = os.path.join(self.folder, "kicad", "symbols", "REG8.kicad_sym")
        with open(one, encoding="utf-8") as file:
            text = re.sub(r'\(generator_version "[^"]*"\)', "", file.read(), count=1)
        with open(one, "w", encoding="utf-8") as file:
            file.write(text.replace("(generator ", '(generator_version "9.0") (generator ', 1))
        self.doc = App.newDocument("ShelfCheck")
        self.doc.UndoMode = 1
        self.obj = electronics.create(self.doc, "Lamp")
        self.pages = []

    def tearDown(self):
        for page in self.pages:
            page.closing()
            page.deleteLater()
        App.closeDocument(self.doc.Name)
        os.environ.pop("FISSION180_KICAD")
        App.ParamGet(elec.PREFS).SetString("Libraries", self.kept)
        elec._state["places"].clear()
        os.environ.pop("FISSION180_MY_LIBRARY")
        shutil.rmtree(self.folder, ignore_errors=True)
        APP.processEvents()

    def page(self, kind=sch_ui.SchematicPage):
        page = kind(self.obj)
        page.resize(1400, 900)
        self.pages.append(page)
        return page

    @property
    def design(self):
        return electronics.read(self.obj)

    def mine(self):
        return sorted(one.name for one in elec.PROVIDER.search("") if one.origin == my_library_core.MINE)

    def files(self):
        top = my_library.electronics_folder()
        return sorted(os.path.relpath(os.path.join(root, one), top).replace(os.sep, "/") for root, _d, many in os.walk(top) for one in many) if os.path.isdir(top) else []


class Place(Case):
    def look_for(self, panel, text):
        panel.search.setText(text)
        panel.fill()
        return [panel.tree.topLevelItem(n).text(0) for n in range(panel.tree.topLevelItemCount())]

    def test_from_a_library_of_this_computer(self):
        page = self.page()
        panel = page.place_panel
        elec.look()
        self.assertTrue(any("Type to search" in one for one in self.look_for(panel, "")))
        self.assertIn("KiCad 9.0: REG8 (1)", self.look_for(panel, "reg8"))
        self.assertEqual(panel.part.title, "REG8")
        self.assertTrue(panel.button.isEnabled() and panel.symbol.scene is not None and panel.footprint.scene is not None)
        self.assertIn("not stated", panel.words.text())
        panel.place()
        steps = self.doc.UndoCount
        page.canvas.click(20 * G, 20 * G)
        page.canvas.click(40 * G, 20 * G)
        page.canvas.cancel()
        self.assertEqual(self.doc.UndoCount, steps + 2)
        self.assertEqual([one.name for one in self.design.library.parts], ["REG8"])
        self.assertEqual(len(page.design.schematic.top.symbols), 2)
        self.assertTrue(self.design.library.footprints[0].models[0].path.startswith("design:"))
        self.assertIn("In this design (1)", self.look_for(panel, ""))

    def test_a_library_that_tells_stories(self):
        """The part that is called so comes first; a long description leaves room for the list."""
        with electronics.edit(self.obj, "x") as design:
            for name, words in (("A HEADER", "Smaller " + "story " * 200), ("SMA PLUG", "For cables"), ("SMA", "A plug")):
                lib_ops.new_part(design, name, "J", words)
                lib_ops.set_pins(design, name, lib_ops.read_pins("1\tA\tpassive\tleft"))
        panel = self.page().place_panel
        self.look_for(panel, "sma")
        head = panel.tree.topLevelItem(0)
        self.assertEqual([head.child(n).text(0) for n in range(3)], ["SMA", "SMA PLUG", "A HEADER"])
        panel.choose("A HEADER")
        self.assertLess(len(panel.words.text()), 260)
        self.assertGreater(len(panel.words.toolTip()), 1000)

    def test_switched_off(self):
        panel = self.page().place_panel
        elec.look()
        key = elec.places()[1].key
        elec.switch(key, False)
        self.assertEqual(self.look_for(panel, "reg8"), [])
        elec.switch(key, True)
        elec.switch(key, False, "REG8")
        self.assertEqual(self.look_for(panel, "reg8"), [])
        elec.switch(key, True, "REG8")
        self.assertEqual(len(self.look_for(panel, "reg8")), 1)
        self.assertEqual(elec._settings()["off"], {})


class Mine(Case):
    def test_copied_from_a_design_and_placed_in_another(self):
        with electronics.edit(self.obj, "x") as design:
            lib_ops.new_part(design, "LDO 5", "U", "A regulator of mine")
            lib_ops.set_pins(design, "LDO 5", lib_ops.read_pins("1\tVIN\tpower_in\tleft\n2\tGND\tpower_in\n3\tVOUT\tpower_out"))
            lib_ops.use_family(design, "LDO 5", "sot23", {})
            lib_ops.set_spice(design, "LDO 5", "Q", "1 2 3", "MYQ", ".model MYQ NPN")
        page = self.page(lib_ui.LibraryPage)
        page.show_part("LDO 5")
        form = elec_ui.copy_form(page)
        form._take()
        self.assertEqual(self.mine(), ["LDO 5"], form.wrong.text())
        self.assertIn("LDO 5.kicad_sym", self.files())
        self.assertTrue(any(one.startswith("LDO 5.3dshapes/") for one in self.files()), self.files())
        self.assertFalse(any(one.startswith(".new") for one in os.listdir(my_library.electronics_folder())))
        # the same once more: nothing new; another one of that name: only when it is said
        _entries, notes = elec.keep(self.obj, ["LDO 5"])
        self.assertIn("already", " ".join(notes))
        with electronics.edit(self.obj, "x") as design:
            lib_ops.set_info(design, "LDO 5", "description", "A better one")
        with self.assertRaises(elec.Different):
            elec.keep(self.obj, ["LDO 5"])
        other = electronics.create(self.doc, "Radio")
        with electronics.edit(other, "Place") as design:
            lib_ops.sch_ops.place_part(design, elec.fetch(elec.SHELVES.find("LDO 5")), 0, 0)
        part = electronics.read(other).library.parts[0]
        self.assertEqual((part.name, part.spice.get("model"), part.description), ("LDO 5", "MYQ", "A regulator of mine"))
        # a full disk in the middle of the change: what is in My Library stays whole, wherever it stops
        from fission180 import os_files

        was, move, count = self.files(), os_files.move_path, [0]
        try:
            for stop in range(1, 7):
                count[0] = 0

                def failing(src, dst):
                    count[0] += 1
                    if count[0] == stop:
                        raise OSError(28, "No space left on device")
                    move(src, dst)

                os_files.move_path = failing
                with self.assertRaises(elec.LibraryError):
                    elec.keep(self.obj, ["LDO 5"], replace=True)
                self.assertEqual((self.files(), self.mine()), (was, ["LDO 5"]), "stopped at %d" % stop)
        finally:
            os_files.move_path = move
        # Update Design from All Libraries brings the new one
        elec.keep(self.obj, ["LDO 5"], replace=True, supplier="Shop", number="L-5")
        work = lib_ui._all_new(electronics.read(other))
        with electronics.edit(other, "Update") as design:
            work(design)
        part = electronics.read(other).library.parts[0]
        self.assertEqual((part.description, part.fields.get("Supplier"), part.fields.get("MPN")), ("A better one", "Shop", "L-5"))
        entry = elec.PROVIDER.search("ldo")[0]
        self.assertEqual((entry.supplier, entry.number, entry.kind, entry.origin), ("Shop", "L-5", "electronic", "mine"))
        elec.PROVIDER.remove(entry)
        self.assertEqual((self.mine(), self.files()), ([], []))

    def test_a_zip_through_the_window(self):
        parts, path = os.path.join(self.folder, "parts"), os.path.join(self.folder, "REG7.zip")
        with zipfile.ZipFile(path, "w") as box:
            for one, inside in zip(made(parts, "REG7", 4), ("REG7.kicad_sym", "REG7.kicad_mod", "REG7.step")):
                box.write(one, inside)
        page = self.page(lib_ui.LibraryPage)
        window = page.import_library(path=path)
        window.source.setText("a website")
        window.into.setCurrentIndex(1)
        window._take()
        self.assertEqual((self.mine(), window.wrong.text()), (["REG7"], ""))
        self.assertEqual(self.design.library.parts, [])
        with open(os.path.join(my_library.electronics_folder(), [one for one in self.files() if one.endswith(".step")][0]), "rb") as a, open(os.path.join(parts, "REG7.step"), "rb") as b:
            self.assertEqual(a.read(), b.read())  # (the maker's file as it came)
        self.assertEqual(elec.PROVIDER.search("reg7")[0].category, my_library_core.OTHER)
        window = page.import_library(path=path)
        window._take()
        self.assertEqual([one.name for one in self.design.library.parts], ["REG7"])
        self.assertTrue(self.design.library.footprints[0].models[0].path.startswith("design:"))

    def test_one_of_several_goes(self):
        design = m.new_design()
        for name in ("AA1", "AA2"):
            lib_ops.new_part(design, name, "U")
            lib_ops.set_pins(design, name, lib_ops.read_pins("1\tA\tinput\tleft"))
        library = lib_ops.to_write(design, ["AA1", "AA2"], "two")
        elec.add_library(library, "two")
        self.assertEqual(self.mine(), ["AA1", "AA2"])
        self.assertEqual({one.category for one in elec.PROVIDER.search("aa") if one.origin == "mine"}, {"two"})  # (the library they are in)
        elec.PROVIDER.remove(next(one for one in elec.PROVIDER.search("aa1") if one.origin == "mine"))
        self.assertEqual(self.mine(), ["AA2"])

    def test_pictures_and_places(self):
        elec.look()
        self.assertEqual(elec.PROVIDER.search(""), [])  # (only one's own without a word)
        self.assertEqual([one.name for one in elec.PROVIDER.search("", "KiCad 9.0")], ["REG8"])
        self.assertIn("LED 0805", [one.name for one in elec.PROVIDER.search("", "Optoelectronics")])
        found = elec.PROVIDER.search("reg8")
        self.assertEqual((found[0].origin, found[0].category), ("KiCad 9.0", "KiCad 9.0/REG8"))
        theirs = next(one for one in elec.PROVIDER.search("led 0805") if one.origin == my_library_core.FISSION)
        for one in (found[0], theirs):
            image = elec.PROVIDER.picture(one, 128)
            colours = {image.pixel(x, y) for x in range(0, 128, 3) for y in range(0, 128, 3)}
            self.assertTrue(image.width() == 128 and len(colours) > 2, one.name)
        self.assertIn("KiCad 9.0", elec.PROVIDER.categories())


class Window(Case):
    def test_the_list(self):
        window = elec_ui.LibrariesWindow(QtWidgets.QWidget())
        tree = window.tree
        self.assertEqual([tree.topLevelItem(n).text(0) for n in range(tree.topLevelItemCount())], ["My Library", "KiCad 9.0"])
        self.assertEqual([tree.topLevelItem(n).text(1) for n in range(2)], ["empty", "1"])
        made(os.path.join(self.folder, "Team"), "REG6", 3)
        window.add_folder(os.path.join(self.folder, "Team"))
        self.assertEqual((tree.topLevelItem(2).text(0), tree.topLevelItem(2).text(1)), ("Team", "1"))
        tree.topLevelItem(2).setExpanded(True)
        self.assertEqual(tree.topLevelItem(2).child(0).text(0), "REG6")
        tree.topLevelItem(2).child(0).setCheckState(0, QtCore.Qt.Unchecked)
        APP.processEvents()
        self.assertEqual(tree.topLevelItem(2).checkState(0), QtCore.Qt.PartiallyChecked)
        self.assertIsNone(elec.SHELVES.find("REG6:REG6"))
        tree.topLevelItem(2).setCheckState(0, QtCore.Qt.Unchecked)
        APP.processEvents()
        self.assertEqual(tree.topLevelItem(2).text(1), "off")
        shutil.rmtree(os.path.join(self.folder, "Team"))
        elec.switch(elec.places()[2].key, True)
        elec.look()
        window.fill()
        self.assertEqual(tree.topLevelItem(2).text(1), "not there")
        self.assertIn("is not there", tree.topLevelItem(2).toolTip(0))
        self.assertIsNotNone(elec.SHELVES.find("REG8"))
        tree.setCurrentItem(tree.topLevelItem(2))
        self.assertTrue(window.keys["Off"].isEnabled())
        window.drop()
        self.assertEqual(tree.topLevelItemCount(), 2)
        window._run(lambda: window.add_folder(os.path.join(self.folder, "nowhere")))
        self.assertIn("not there", window.wrong.text())
        window.done(0)


if __name__ == "__main__":
    unittest.main()
