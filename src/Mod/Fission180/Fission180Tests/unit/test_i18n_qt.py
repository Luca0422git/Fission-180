# SPDX-License-Identifier: LGPL-2.1-or-later
"""What Qt is taught about languages (fission180/i18n_qt.py), with real widgets that nobody sees: a Text shows its
translation, and every way to ask for it gives the English back. Where Python has no Qt of its own the same tests run
in FreeCAD without a window (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import io
import os
import pathlib
import re
import shlex
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
if MODULE not in sys.path:
    sys.path.insert(0, MODULE)

try:
    from PySide import QtCore, QtGui, QtWidgets
except Exception:
    QtCore = None

from fission180 import i18n  # noqa: E402

INSIDE = os.environ.get("FISSION180_I18N_QT") == "inside"


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipIf(INSIDE, "this is the run in FreeCAD")
@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class InFreeCAD(unittest.TestCase):
    def test_widgets_in_freecad(self):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.unit import test_i18n_qt as t; t.main()" % MODULE
        )
        said = {"FISSION180_I18N_QT": "inside", "FISSION180_LANGUAGE": "en"}
        run = subprocess.run(
            _command() + ["-c", code], capture_output=True, text=True, timeout=300, env=dict(os.environ, **said)
        )
        out = run.stdout + run.stderr
        self.assertRegex(out, r"i18n_qt: \d+ tests, 0 bad", out[-6000:])
        self.assertGreater(int(re.search(r"i18n_qt: (\d+) tests", out).group(1)), 20)


@unittest.skipUnless(INSIDE and QtCore, "in FreeCAD only")
class Widgets(unittest.TestCase):
    """One installation for all: Qt stays taught until the program ends. The language is the made-up one."""

    @classmethod
    def setUpClass(cls):
        from fission180 import i18n_qt

        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["test", "-platform", "offscreen"])
        cls.plain_label = QtWidgets.QLabel.setText
        i18n.use("en")
        i18n_qt.install()  # (in English: nothing)
        cls.english_left_alone = QtWidgets.QLabel.setText is cls.plain_label
        i18n.use("xx")
        i18n_qt.install()
        cls.q = i18n_qt
        cls.join, cls.cut = i18n.tr("Join"), i18n.tr("Cut")

    def same(self, got, text):
        self.assertEqual(got, text.english)
        self.assertEqual(i18n.shown(got), text.shown)

    def raw(self, thing, name, *args):
        """What Qt itself says, untaught: what is on the screen."""
        return getattr(type(thing), name).fission180_old(thing, *args)

    def test_english_changes_nothing(self):
        self.assertTrue(self.english_left_alone)

    def test_label_button_action(self):
        for thing in (QtWidgets.QLabel(self.join), QtWidgets.QPushButton(self.join), QtGui.QAction(self.join)):
            self.assertEqual(thing.property("text"), self.join.shown)
            self.same(thing.text(), self.join)
            thing.setText(self.cut)
            self.assertEqual(thing.property("text"), self.cut.shown)
            self.same(thing.text(), self.cut)
            thing.setText("Körper 1")  # (a name)
            self.assertIs(type(thing.text()), str)
            self.assertEqual(thing.text(), "Körper 1")

    def test_texts_given_by_name(self):
        box = QtWidgets.QCheckBox(text=self.join, toolTip=self.cut)
        self.same(box.text(), self.join)
        self.same(box.toolTip(), self.cut)
        self.assertEqual(box.property("toolTip"), self.cut.shown)

    def test_a_label_that_paints_itself(self):
        class Own(QtWidgets.QLabel):
            def __init__(self, text):
                super().__init__(text)
                self.drawn = None

            def paintEvent(self, event):
                self.drawn = self.fontMetrics().elidedText(self.text(), QtCore.Qt.ElideRight, 30)
                QtGui.QPainter(self).drawText(self.rect(), 0, self.drawn)

        label = Own(self.join + " two bodies that touch")
        label.resize(200, 30)
        label.grab()
        self.assertIsInstance(label.drawn, i18n.Text)
        self.assertTrue(label.drawn.shown.startswith("["))
        self.assertTrue(label.drawn.startswith("Jo"))

    def test_title_tip_group_dock(self):
        dialog = QtWidgets.QDialog()
        dialog.setWindowTitle(self.join)
        dialog.setToolTip(i18n.tr("<b>Join</b> two bodies"))
        self.same(dialog.windowTitle(), self.join)
        self.assertEqual(dialog.toolTip(), "<b>Join</b> two bodies")
        self.assertIn("<b>", dialog.property("toolTip"))
        self.same(QtWidgets.QGroupBox(self.join).title(), self.join)
        dock = QtWidgets.QDockWidget(self.join)
        self.same(dock.windowTitle(), self.join)
        self.same(dock.toggleViewAction().text(), self.join)

    def test_menu(self):
        menu = QtWidgets.QMenu(self.join)
        self.same(menu.title(), self.join)
        self.same(menu.menuAction().text(), self.join)
        entry, below = menu.addAction(self.cut), menu.addMenu(self.join)
        self.same(entry.text(), self.cut)
        self.same(below.title(), self.join)
        self.assertEqual([a.text() for a in menu.actions()], ["Cut", "Join"])
        self.assertEqual(menu.actions()[0].property("text"), self.cut.shown)
        self.same(menu.addSection(self.join).text(), self.join)
        menu.setTitle(self.cut)
        self.same(menu.menuAction().text(), self.cut)

    def test_a_button_that_shows_its_action(self):
        action = QtGui.QAction(i18n.tr("&Measure..."))
        button = QtWidgets.QToolButton()
        button.setDefaultAction(action)
        self.assertEqual(action.iconText(), "Measure")
        self.assertEqual(action.toolTip(), "Measure")
        self.assertEqual(button.text(), "Measure")
        self.assertEqual(button.toolTip(), "Measure")
        self.assertTrue(button.property("text").startswith("["))

    def test_combo_box(self):
        box = QtWidgets.QComboBox()
        box.addItem(self.join, self.join)
        box.addItems([self.cut, "Schnitt"])
        box.addItem(QtGui.QIcon(), i18n.tr("Intersect"), "Intersect")
        self.assertEqual(box.itemData(0), "Join")  # (data are compared: never translated)
        self.assertEqual(self.raw(box, "itemText", 0), self.join.shown)
        self.same(box.currentText(), self.join)
        self.same(box.itemText(1), self.cut)
        self.assertEqual([box.itemText(i) for i in range(4)], ["Join", "Cut", "Schnitt", "Intersect"])
        self.assertEqual(box.findText("Cut"), 1)
        self.assertEqual(box.findText(self.cut), 1)
        self.assertEqual(box.findText("Schnitt"), 2)
        self.assertEqual(box.findText("no such"), -1)
        box.setCurrentText("Intersect")
        self.assertEqual(box.currentIndex(), 3)
        self.assertEqual(box.model().item(1).text(), "Cut")
        box.insertItem(0, i18n.tr("New Body"))
        self.assertEqual([box.itemText(i) for i in range(3)], ["New Body", "Join", "Cut"])
        box.setItemText(1, self.cut)
        self.same(box.itemText(1), self.cut)
        box.setItemText(1, "Name")
        self.assertIs(type(box.itemText(1)), str)
        box.setItemData(1, self.join, QtCore.Qt.ToolTipRole)
        self.assertEqual(box.itemData(1, QtCore.Qt.ToolTipRole), self.join.shown)
        box.setItemData(1, self.join)
        self.assertEqual(box.itemData(1), "Join")

    def test_combo_box_signals_give_english(self):
        heard, plain, none = [], [], []

        class Panel(QtCore.QObject):
            def changed(self, text):
                heard.append(text)

            def nothing(self):
                none.append(1)

        box, panel = QtWidgets.QComboBox(), Panel()
        box.currentTextChanged.connect(panel.changed)
        box.currentTextChanged.connect(panel.nothing)
        box.currentTextChanged.connect(lambda text, more=3: plain.append((text, more)))
        box.currentIndexChanged.connect(lambda i: heard.append((i, box.currentText())))
        box.addItem(self.join)
        self.assertEqual(sorted(map(str, heard)), ["(0, 'Join')", "Join"])
        box.addItem(self.cut)
        box.setCurrentIndex(1)
        self.assertEqual(sorted(map(str, heard)), ["(0, 'Join')", "(1, 'Cut')", "Cut", "Join"])
        self.assertEqual([t for t, _more in plain], ["Join", "Cut"])
        self.assertEqual(len(none), 2)
        box.currentTextChanged.disconnect(panel.changed)
        del heard[:]
        box.setCurrentIndex(0)
        self.assertEqual(heard, [(0, "Join")])
        label = QtWidgets.QLabel()
        box.currentTextChanged.connect(label.setText)
        box.setCurrentIndex(1)
        self.same(label.text(), self.cut)
        gone = Panel()
        box.currentTextChanged.connect(gone.changed)
        del gone, heard[:]
        box.setCurrentIndex(0)
        self.assertEqual(heard, [(0, "Join")])
        said = []
        box.textActivated.connect(said.append)
        box.textActivated.emit(self.cut.shown)
        self.assertEqual(said, ["Cut"])

    def test_combo_box_that_is_typed_into(self):
        box = QtWidgets.QComboBox()
        box.setEditable(True)
        box.addItems([self.join, self.cut])
        self.same(box.currentText(), self.join)
        self.same(box.lineEdit().text(), self.join)
        box.setCurrentText("Cut")
        self.same(box.currentText(), self.cut)
        box.lineEdit().setText("M3 x 10")
        self.assertEqual(box.currentText(), "M3 x 10")
        self.assertIs(type(box.lineEdit().text()), str)

    def test_line_and_text_boxes(self):
        line = QtWidgets.QLineEdit(self.join)
        self.same(line.text(), self.join)
        line.setPlaceholderText(self.cut)
        self.same(line.placeholderText(), self.cut)
        line.selectAll()
        line.insert("typed")
        self.assertIs(type(line.text()), str)
        self.assertEqual(line.text(), "typed")
        for cls in (QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit):
            box = cls()
            box.setPlainText(self.join)
            self.same(box.toPlainText(), self.join)
            (box.append if hasattr(box, "append") else box.appendPlainText)(self.cut)
            self.assertEqual(box.toPlainText(), "Join\nCut")
            box.setPlainText("typed")
            self.assertIs(type(box.toPlainText()), str)
        page = QtWidgets.QTextBrowser()
        page.setHtml(i18n.tr("<p>Join <b>two</b></p>"))
        self.assertEqual(page.toPlainText(), "Join two")
        self.assertTrue(page.toPlainText().shown.startswith("["))

    def test_list(self):
        box = QtWidgets.QListWidget()
        box.addItem(self.join)
        box.addItems([self.cut, "Schnitt"])
        box.insertItem(0, i18n.tr("New Body"))
        self.assertEqual([box.item(i).text() for i in range(4)], ["New Body", "Join", "Cut", "Schnitt"])
        self.assertEqual(self.raw(box.item(1), "text"), self.join.shown)
        self.assertEqual(len(box.findItems("Join", QtCore.Qt.MatchExactly)), 1)
        self.assertEqual(len(box.findItems("*", QtCore.Qt.MatchWildcard)), 4)
        box.setDragDropMode(QtWidgets.QAbstractItemView.InternalMove)
        box.addItem(box.takeItem(1))
        self.assertEqual(box.item(3).text(), "Join")

    def test_tree(self):
        tree = QtWidgets.QTreeWidget()
        tree.setHeaderLabels([self.join, "Name", self.cut])
        self.assertEqual([tree.headerItem().text(i) for i in range(3)], ["Join", "Name", "Cut"])
        self.assertEqual(self.raw(tree.headerItem(), "text", 0), self.join.shown)
        row = QtWidgets.QTreeWidgetItem(tree, ["Name", self.cut])
        self.assertEqual([row.text(0), row.text(1)], ["Name", "Cut"])
        row.setText(0, self.join)
        row.setToolTip(1, self.join)
        self.same(row.text(0), self.join)
        self.same(row.toolTip(1), self.join)
        del row
        self.same(tree.topLevelItem(0).text(0), self.join)
        heard = []
        tree.itemChanged.connect(lambda item, column: heard.append(column))
        tree.topLevelItem(0).setText(1, self.join)
        self.assertEqual(heard, [1])  # (not told twice)
        self.assertEqual(len(tree.findItems("Join", QtCore.Qt.MatchExactly, 0)), 1)

    def test_table_and_model(self):
        table = QtWidgets.QTableWidget(1, 2)
        table.setHorizontalHeaderLabels([self.join, self.cut])
        self.assertEqual(table.horizontalHeaderItem(1).text(), "Cut")
        self.assertEqual(self.raw(table.horizontalHeaderItem(1), "text"), self.cut.shown)
        table.setItem(0, 0, QtWidgets.QTableWidgetItem(self.join))
        self.same(table.item(0, 0).text(), self.join)
        table.item(0, 0).setData(QtCore.Qt.DisplayRole, self.cut)
        self.same(table.item(0, 0).text(), self.cut)
        table.item(0, 0).setData(QtCore.Qt.UserRole, self.cut)
        self.assertEqual(table.item(0, 0).data(QtCore.Qt.UserRole), "Cut")
        model = QtGui.QStandardItemModel()
        model.appendRow(QtGui.QStandardItem(self.join))
        model.setHorizontalHeaderLabels([self.cut])
        self.same(model.item(0).text(), self.join)
        self.assertEqual(model.item(0).data(QtCore.Qt.DisplayRole), self.join.shown)
        self.same(model.horizontalHeaderItem(0).text(), self.cut)

    def test_who_hears_of_a_change(self):
        """(Change Parameters fills its table again when a cell is changed: the cell is gone when setText() returns.)"""
        tree, heard = QtWidgets.QTreeWidget(), []
        tree.addTopLevelItem(QtWidgets.QTreeWidgetItem(["a", "b"]))

        def changed(item, column):
            heard.append(item.text(column))
            tree.clear()

        tree.itemChanged.connect(changed)
        tree.topLevelItem(0).setText(1, self.join)
        tree.addTopLevelItem(QtWidgets.QTreeWidgetItem([self.join, self.cut]))
        tree.topLevelItem(0).setText(1, "typed")
        self.assertEqual(heard, ["Join", "typed"])

    def test_an_entry_with_a_class_of_its_own(self):
        class Look(QtWidgets.QListWidgetItem):
            def data(self, role):
                return super().data(role)

        box = QtWidgets.QListWidget()
        box.addItem(Look(self.join))
        self.same(box.item(0).text(), self.join)
        self.assertEqual(box.model().index(0, 0).data(), self.join.shown)  # (what the list paints)

    def test_tabs(self):
        tabs = QtWidgets.QTabWidget()
        tabs.addTab(QtWidgets.QWidget(), self.join)
        tabs.addTab(QtWidgets.QWidget(), QtGui.QIcon(), self.cut)
        tabs.insertTab(0, QtWidgets.QWidget(), "Bracket")
        self.assertEqual([tabs.tabText(i) for i in range(3)], ["Bracket", "Join", "Cut"])
        self.assertEqual([tabs.tabBar().tabText(i) for i in range(3)], ["Bracket", "Join", "Cut"])
        tabs.removeTab(0)
        self.assertEqual([tabs.tabText(i) for i in range(2)], ["Join", "Cut"])
        tools = QtWidgets.QToolBox()
        tools.addItem(QtWidgets.QWidget(), self.join)
        self.same(tools.itemText(0), self.join)

    def test_spin_and_progress_and_form(self):
        spin = QtWidgets.QDoubleSpinBox()
        spin.setSuffix(i18n.tr(" faces"))
        spin.setSpecialValueText(self.join)
        self.assertEqual((spin.suffix(), spin.specialValueText()), (" faces", "Join"))
        bar = QtWidgets.QProgressBar()
        bar.setFormat(self.join)
        self.same(bar.format(), self.join)
        host = QtWidgets.QWidget()
        form, field = QtWidgets.QFormLayout(host), QtWidgets.QLineEdit()
        form.addRow(self.join, field)
        self.same(form.labelForField(field).text(), self.join)
        self.assertEqual(form.labelForField(field).property("text"), self.join.shown)

    def test_message_box(self):
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Question, self.join, self.cut)
        self.same(box.windowTitle(), self.join)
        self.same(box.text(), self.cut)
        button = box.addButton(self.join, QtWidgets.QMessageBox.AcceptRole)
        self.same(button.text(), self.join)

    def test_the_buttons_qt_names_itself(self):
        kinds = QtWidgets.QDialogButtonBox
        box = kinds(kinds.Ok | kinds.Cancel)
        cancel = box.button(kinds.Cancel)
        self.assertEqual(cancel.text().replace("&", ""), "Cancel")
        self.assertTrue(cancel.property("text").startswith("["), cancel.property("text"))
        self.assertEqual(box.button(kinds.Ok).text().replace("&", ""), "OK")

    def test_shortcuts_stay_english(self):
        action = QtGui.QAction(self.join)
        action.setShortcut(QtGui.QKeySequence(i18n.tr("Ctrl+S")))
        self.assertEqual(action.shortcut().toString(), "Ctrl+S")
        host = QtWidgets.QWidget()
        self.assertEqual(QtGui.QShortcut(QtGui.QKeySequence("Ctrl+D"), host).key().toString(), "Ctrl+D")

    def test_drawn_texts(self):
        measure = QtGui.QFontMetrics(QtGui.QFont())
        self.assertEqual(measure.horizontalAdvance(self.join), measure.horizontalAdvance(self.join.shown))
        layout = QtGui.QTextLayout(self.join)
        self.assertEqual(layout.text(), self.join.shown)
        document = QtGui.QTextDocument()
        document.setHtml(i18n.tr("<b>Join</b>"))
        self.assertTrue(document.toPlainText().startswith("["))
        scene_text = QtWidgets.QGraphicsSimpleTextItem(self.join)
        self.same(scene_text.text(), self.join)
        picture = QtGui.QImage(80, 20, QtGui.QImage.Format_ARGB32)
        other = QtGui.QImage(80, 20, QtGui.QImage.Format_ARGB32)
        for image, text in ((picture, self.join), (other, self.join.shown)):
            image.fill(0)
            painter = QtGui.QPainter(image)
            painter.drawText(2, 15, text)
            painter.end()
        self.assertEqual(picture, other)

    def test_a_text_through_a_signal(self):
        class Teller(QtCore.QObject):
            words, thing = QtCore.Signal(str), QtCore.Signal(object)

        heard, teller = [], Teller()
        teller.words.connect(heard.append)
        teller.thing.connect(heard.append)
        teller.words.emit(self.join)
        teller.thing.emit(self.join)
        self.assertEqual(heard, ["Join", "Join"])
        self.same(heard[1], self.join)

    def test_a_path(self):  # (FreeCAD's Python 3.11: "can't intern Text", a dropped design did not open)
        self.assertEqual((pathlib.Path("folder") / self.join).name, "Join")

    def test_windows_that_qt_makes_itself(self):  # (who looks for them by their title reads English)
        box = QtWidgets.QMessageBox()
        box.setWindowTitle(self.join)
        box.setDetailedText(self.cut)
        self.same(box.windowTitle(), self.join)
        self.same(box.detailedText(), self.cut)
        seen = []

        def look():
            window = self.app.activeModalWidget()
            seen.extend([window.windowTitle(), window.text()])
            window.reject()

        QtCore.QTimer.singleShot(0, look)
        QtWidgets.QMessageBox.question(None, self.cut, self.join)
        self.same(seen[0], self.cut)
        self.same(seen[1], self.join)

    def test_file_windows_find_their_endings(self):  # (Qt reads them where the English has them, or offers nothing)
        pictures = i18n.tr("Pictures (*.png *.jpg);;All files (*)")
        window = QtWidgets.QFileDialog()
        window.setNameFilter(pictures)
        first, last = window.nameFilters()
        self.assertRegex(first, r"^\[P.* \(\*\.png \*\.jpg\)$")
        self.assertRegex(last, r"^.*\] \(\*\)$")
        wide = self.q._filters(i18n.pair("Pictures (*.png);;All files (*)", "图片（*.png）;;所有文件 (*)"))
        self.assertEqual((wide.english, wide.shown), ("Pictures (*.png);;All files (*)", "图片 (*.png);;所有文件 (*)"))
        lost = self.q._filters(i18n.pair("Pictures (*.png);;All files (*)", "图片"))
        self.assertEqual(i18n.shown(lost), "Pictures (*.png);;All files (*)")

    def test_a_label_in_the_3d_view(self):
        from pivy import coin

        label = coin.SoText2()
        label.string = self.join
        self.assertEqual(label.string.getValues(), [self.join.shown])
        label.string.setValue(self.cut)
        self.assertEqual(label.string.getValues(), [self.cut.shown])
        label.string.setValues([self.join, "12 mm"])
        self.assertEqual(label.string.getValues(), [self.join.shown, "12 mm"])
        label.string.set1Value(1, self.cut)
        self.assertEqual(label.string.getValues(), [self.join.shown, self.cut.shown])

    def test_plain_strings_are_told_to_tests(self):
        told = []
        self.q.watch(told.append)
        try:
            QtWidgets.QLabel("glued " + "text")
            QtWidgets.QLabel(self.join)
            QtWidgets.QMenu().addAction("menu entry")
            QtWidgets.QComboBox().addItem("choice", "data")
            QtWidgets.QTreeWidgetItem(["cell", self.cut])
        finally:
            self.q.watch(None)
        self.assertEqual(told, ["glued text", "menu entry", "choice", "cell"])


@unittest.skipUnless(INSIDE and QtCore, "in FreeCAD only")
class OwnBoxes(unittest.TestCase):
    """Qt asks a number box for its text while the box is still being made."""

    def test_every_number_box_can_be_made(self):
        from fission180 import curve_pick, length_spin, number_box

        made = {
            "RatioBox": lambda: curve_pick.RatioBox(0.5, formulas=True),
            "LengthSpin": lambda: length_spin.LengthSpin(),
            "InchFeedBox": lambda: length_spin.InchFeedBox(),
            "NumberBox": lambda: number_box.NumberBox(),
            "WholeBox": lambda: number_box.WholeBox(),
            "FormulaBox": lambda: number_box.FormulaBox(None),
        }
        for name, make in made.items():
            with self.subTest(name):
                box = make()
                box.setValue(box.minimum())
                self.assertTrue(box.text())


def main():
    """The run in FreeCAD without a window."""
    said = io.StringIO()  # (FreeCADCmd's own output may be ASCII only)
    load = unittest.defaultTestLoader.loadTestsFromTestCase
    tests = unittest.TestSuite([load(Widgets), load(OwnBoxes)])
    result = unittest.TextTestRunner(stream=said).run(tests)
    print(said.getvalue().encode("ascii", "backslashreplace").decode())
    print("i18n_qt: %d tests, %d bad" % (result.testsRun, len(result.errors) + len(result.failures)), flush=True)
    os._exit(0)


if __name__ == "__main__":
    unittest.main()
