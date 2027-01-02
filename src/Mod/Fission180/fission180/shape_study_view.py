# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shape Optimization on the screen: the material going away while it solves, the new body inside its see-through original,
and the card with the numbers (original, target, new part; the verdict in red when it is too weak; Create Body; Try again).

Nothing here changes the design: the shapes are Coin nodes of this module, the design's own bodies are switched off in the
view only, as on the RESULTS tab of the other studies (simulation_results_ui.Session)."""

import re
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, log, shape_study, warn
from . import shape_study_core as score
from . import simulation_results_ui as results_ui
from . import simulation_results_view as view_mod
from .compat import QtCore, QtWidgets
from .i18n import pair, shown, tjoin, tr
from .saved_words import known_words

STEEL = (0.45, 0.62, 0.82)
KEPT = (0.36, 0.78, 0.50)
PLANES = ((0.90, 0.42, 0.42), (0.42, 0.78, 0.46), (0.42, 0.58, 0.95))
STATE = {"card": None, "preview": None, "timer": None}
EVERY = 0.35  # s between two pictures of the growing shape


# -- nodes ---------------------------------------------------------------------------------------------
def surface(points, faces, colour, transparency=0.0, values=None, crease=0.6):
    """An SoSeparator of triangles or quads. values: 0..1 for each point, drawn in the results' colours."""
    from pivy import coin

    np = view_mod._np()
    root = coin.SoSeparator()
    hints = coin.SoShapeHints()
    hints.vertexOrdering = coin.SoShapeHints.COUNTERCLOCKWISE
    hints.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE if transparency else coin.SoShapeHints.SOLID
    hints.creaseAngle = crease
    root.addChild(hints)
    material = coin.SoMaterial()
    material.diffuseColor.setValue(*(colour if values is None else (0.92, 0.92, 0.92)))
    material.ambientColor.setValue(*[c * 0.4 for c in colour])
    material.specularColor.setValue(0.12, 0.12, 0.12)
    material.transparency.setValue(transparency)
    root.addChild(material)
    faces = np.asarray(faces, np.int32)
    index = np.hstack([faces, np.full((len(faces), 1), -1, np.int32)]).ravel()
    if values is not None:
        from . import simulation_results_core as rcore

        texture = coin.SoTexture2()
        texture.wrapS = texture.wrapT = coin.SoTexture2.CLAMP
        texture.model = coin.SoTexture2.MODULATE
        texture.image.setValue(coin.SbVec2s(rcore.TEXELS, 2), 3, rcore.texture_rows())
        root.addChild(texture)
        places = coin.SoTextureCoordinate2()
        view_mod._floats(places.point, np.column_stack([np.clip(values, 0, 1), np.full(len(values), 0.25)]), 2)
        root.addChild(places)
        binding = coin.SoTextureCoordinateBinding()
        binding.value = coin.SoTextureCoordinateBinding.PER_VERTEX_INDEXED
        root.addChild(binding)
    coords = coin.SoCoordinate3()
    view_mod._floats(coords.point, np.asarray(points, float), 3)
    root.addChild(coords)
    shape = coin.SoIndexedFaceSet()
    view_mod._ints(shape.coordIndex, index)
    if values is not None:
        view_mod._ints(shape.textureCoordIndex, index)
    root.addChild(shape)
    return root


def of_shape(shape, colour, transparency, crease=0.5):
    points, faces = shape.tessellate(max(shape.BoundBox.DiagonalLength / 600.0, 1e-3))
    return surface([tuple(p) for p in points], faces, colour, transparency, crease=crease)


class Overlay:
    """Something drawn in place of the design in the 3D views of one document."""

    def __init__(self, doc_name):
        from pivy import coin

        self.doc_name = doc_name
        self.hidden = {}  # (as simulation_results_ui.Session, whose two methods are used)
        self.root = coin.SoSeparator()
        self.views = []

    @property
    def doc(self):
        return App.listDocuments().get(self.doc_name)

    def attach(self):
        gui = Gui.getDocument(self.doc_name)
        for view in results_ui._views_of(gui, gui.ActiveView):
            graph = view.getSceneGraph()
            if graph.findChild(self.root) < 0:
                graph.addChild(self.root)
            self.views.append(view)
        results_ui.Session._hide_design(self)

    def keep(self):
        """The design stays switched off when FreeCAD shows something again."""
        results_ui.Session._keep_design_hidden(self)

    def remove(self):
        for view in self.views:
            try:
                graph = view.getSceneGraph()
                if graph.findChild(self.root) >= 0:
                    graph.removeChild(self.root)
            except Exception:
                continue  # (its window closed)
        self.views = []
        results_ui.Session._show_design(self)


def _in_front(study):
    """Whether the study's design is in front, in the SIMULATION workspace."""
    from . import simulation_ui

    return App.ActiveDocument is study.Document and simulation_ui.active() and simulation_ui.in_workspace(study.Document)


# -- while it solves -----------------------------------------------------------------------------------
class Preview(Overlay):
    def __init__(self, job):
        super().__init__(job.doc.Name)
        from pivy import coin

        self.shown, self.last = None, 0.0
        turn = coin.SoMatrixTransform()
        turn.matrix.setValue(coin.SbMatrix(*job.setup.placement().toMatrix().transposed().A))
        self.now = coin.SoSeparator()
        turned = coin.SoSeparator()
        turned.addChild(turn)
        turned.addChild(self.now)
        self.root.addChild(turned)
        self.root.addChild(of_shape(job.setup.shape, (0.75, 0.78, 0.82), 0.86))
        self.attach()

    def draw(self, job):
        density = job.density
        if density is self.shown or time.time() - self.last < EVERY:
            return
        corners, quads = score.skin(density)
        self.now.removeAllChildren()
        if len(quads):
            self.now.addChild(surface(job.grid.origin + job.grid.step * corners, quads, STEEL, crease=0.2))
        self.shown, self.last = density, time.time()


def preview(job):
    """Called at every turn of a solve (shape_study.ShapeJob.poll): the shape as it is now, while its design is in front."""
    now = STATE["preview"]
    try:
        going = job.state == "running" and job.density is not None and job.setup is not None and _in_front(job.study)
        if now is not None and (not going or now.job is not job):
            now.remove()
            STATE["preview"] = now = None
            sync()
        if not going:
            return
        if now is None:
            _drop_card()
            now = STATE["preview"] = Preview(job)
            now.job = job
        now.draw(job)
    except Exception as exc:
        warn("shape optimization preview: %s" % exc)
        if now is not None:
            now.remove()
        STATE["preview"] = None


# -- the result ----------------------------------------------------------------------------------------
class Result(Overlay):
    """The new body in the colours of how hard each place works, inside its see-through original."""

    def __init__(self, study):
        super().__init__(study.Document.Name)
        np = view_mod._np()
        self.study_name = study.Name
        self.stamp = _stamp(study)
        self.done = shape_study.found(study)
        self.highest = 0.0
        points, triangles, stress = shape_study.mesh_of(study)
        if stress.max() > 0:
            self.highest = float(np.percentile(stress, 99.5)) or 1.0
        self.body = surface(points, triangles, STEEL, values=stress / self.highest if self.highest else None)
        self.root.addChild(self.body)
        from pivy import coin

        self.ghost = coin.SoSwitch()
        original = self.doc.getObject(self.done.get("body") or "")
        if original is not None:
            from . import bodies

            self.ghost.addChild(of_shape(bodies.global_shape(original, copy=False), (0.75, 0.78, 0.82), 0.82))
        self.ghost.whichChild = coin.SO_SWITCH_ALL
        self.root.addChild(self.ghost)
        self.attach()

    def show_original(self, on):
        from pivy import coin

        self.ghost.whichChild = coin.SO_SWITCH_ALL if on else coin.SO_SWITCH_NONE


def _stamp(study):
    from . import simulation

    return simulation.summary(study).get("solved"), study.Document.Name


WIDTH = 344
CARD_STYLE = view_mod.LEGEND_STYLE.replace("Fission180SimLegend", "Fission180ShapeCard")
ROWS = {"weight": tr("Weight"), "share": tr("Of the original"), "safety": tr("Safety factor"), "movement": tr("Moves")}
GOOD_COLOUR, BAD_COLOUR = ("#7ee0a0", "#1b7f3f"), ("#ff8a80", "#c62828")
AMBER = ("#ffd666", "#9a6b00")  # (strong enough, but a poor shape; or out of date)
STALE = tr("Out of date, solve again. As it was solved: %s")


class Card(QtWidgets.QFrame):
    """The numbers over the 3D view, at its top left."""

    def __init__(self, study, overlay):
        self.gl = view_mod.gl_widget_of(study.Document.Name)
        super().__init__(view_mod.overlay_parent(self.gl))
        self.setObjectName("Fission180ShapeCard")
        self.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        self.setStyleSheet(CARD_STYLE)
        self.overlay, self.study_name, self.doc_name = overlay, study.Name, study.Document.Name
        box = QtWidgets.QVBoxLayout(self)
        box.setContentsMargins(10, 8, 10, 10)
        box.setSpacing(6)
        self.title = self._label(box, study.Label, "dim")
        self.verdict = self._label(box, "")
        self.verdict.setObjectName("Fission180ShapeVerdict")
        self.doubt = self._label(box, "", "warning")
        self.table = QtWidgets.QGridLayout()
        self.table.setHorizontalSpacing(14)
        self.table.setVerticalSpacing(3)
        view_mod.layout_items.add_layout(box, self.table)
        self.colours = self._label(box, "", "dim")
        self.notes = self._label(box, "", "dim")
        self.warning = self._label(box, tr("The design or the study changed after the solve."), "warning")
        self.original = QtWidgets.QCheckBox(tr("Show the original"))
        self.original.setChecked(True)
        self.original.setStyleSheet("QCheckBox { color: #f5f5f5; background: transparent; }")
        self.original.toggled.connect(self.overlay.show_original)
        box.addWidget(self.original)
        self.again = self._button(box, "Fission180ShapeAgain", "", self._again)
        self.create = self._button(box, "Fission180ShapeCreate", tr("Create Body"), lambda: _command("Fission180_SimShapeCreate"))
        self.create.setToolTip(tr("Put the new shape in the design, with the Static Stress study that checked it"))
        self.setFixedWidth(WIDTH)
        self.fill()
        self.show()
        self.place()

    def _label(self, box, text, role=None):
        label = QtWidgets.QLabel(text)
        label.setWordWrap(True)
        if role:
            label.setProperty("role", role)
        box.addWidget(label)
        return label

    def _button(self, box, name, text, fn):
        button = QtWidgets.QPushButton(text)
        button.setObjectName(name)
        button.clicked.connect(lambda: _guarded(fn))
        box.addWidget(button)
        return button

    @property
    def study(self):
        doc = App.listDocuments().get(self.doc_name)
        return doc.getObject(self.study_name) if doc is not None else None

    def fill(self):
        study = self.study
        done = shape_study.found(study)
        light = _light()
        good = done["state"] == score.GOOD
        colour = {"green": GOOD_COLOUR, "amber": AMBER, "red": BAD_COLOUR}[score.tone(done)][light]
        self.said = (done["text"], colour)
        while self.table.count():
            self.table.takeAt(0).widget().deleteLater()
        for column, text in enumerate((tr("Original"), tr("Target", about="what a study aims at"), tr("New part")), 1):
            self._cell(0, column, text, "dim")
        for row, (name, *values) in enumerate(table_rows(study), 1):
            self._cell(row, 0, name, "dim")
            for column, text in enumerate(values, 1):
                bad = column == 3 and not good and name in ("Safety factor", "Moves") and _misses(done, name)
                self._cell(row, column, text, colour=colour if bad else None, bold=column == 3)
        self.colours.setText(
            tr("Colours: how hard each place works, blue (little) to red ({stress}). An estimate from the cubes.", stress=_stress(study, self.overlay.highest)))
        self.colours.setVisible(self.overlay.highest > 0)
        from . import simulation

        self.doubt.setText(done.get("doubt") or "")
        self.doubt.setVisible(bool(done.get("doubt")))
        notes = [known_words(n) for n in simulation.summary(study).get("notes") or [] if n != done.get("doubt")]
        self.advice = done.get("advice") or {}
        offered, why = _offer(self.advice.get("text", ""))
        notes += [self.advice["text"]] if why else []  # (the button has room for the offer only)
        self.notes.setText(tjoin("\n", notes))
        self.notes.setVisible(bool(notes))
        offer = self.advice.get("percent") or self.advice.get("detail")
        self.again.setText(offered if offer else "")
        self.again.setVisible(bool(offer))
        if self.advice and not offer:
            self.said = (tjoin(" ", [done["text"], self.advice["text"]]), colour)
        self.refresh()

    def _cell(self, row, column, text, role=None, colour=None, bold=False):
        label = QtWidgets.QLabel(text)
        if role:
            label.setProperty("role", role)
        if colour or bold:
            label.setStyleSheet("QLabel { %s%s }" % ("color: %s; " % colour if colour else "", "font-weight: bold;" if bold else ""))
        label.setAlignment((QtCore.Qt.AlignLeft if column == 0 else QtCore.Qt.AlignRight) | QtCore.Qt.AlignVCenter)
        self.table.addWidget(label, row, column)

    def refresh(self):
        from . import simulation

        study = self.study
        if study is not None:
            stale = simulation.out_of_date(study)
            text, colour = self.said
            # (a green sentence about a part that is another one by now is read before the warning under it)
            self.verdict.setText(STALE % text if stale else text)
            self.verdict.setStyleSheet("QLabel { color: %s; font-weight: bold; }" % (AMBER[_light()] if stale else colour))
            self.warning.setVisible(stale)
            self.place()

    def _again(self):
        """The heavier part, or the finer detail, the advice names, solved at once."""
        from . import shape_study_ui

        shape_study_ui.try_again(self.study, self.advice.get("percent"), self.advice.get("detail"))

    def place(self):
        self.layout().activate()
        self.setFixedHeight(self.layout().totalHeightForWidth(WIDTH))  # (its texts wrap)
        view_mod.Legend.place(self)

    def remove(self):
        try:
            self.hide()
            self.setParent(None)
            self.deleteLater()
        except RuntimeError:
            pass


def _offer(text):
    """An advice ("Try 40 % of the weight: ...") as (what its button offers, why), in both languages."""
    offered, _colon, why = str(text).rstrip(".").partition(": ")
    there = re.split(r": |\uff1a", shown(text), maxsplit=1)
    return pair(offered, there[0]) if len(there) > 1 else offered, why


def _safety_text(number, value):
    return tr("{number} or more", number=number) if value == 15 else number


def _misses(done, name):
    if name == "Safety factor":
        safety = done["new"].get("safety")
        return safety is None or safety < done["wanted"]
    most = done["target"].get("movement") or 0.0
    return bool(most) and (done["new"].get("movement") or 0.0) > most


def table_rows(study):
    """[(name, original, target, new)] as text in the design's units."""
    from . import simulation_setup_core as setup_core

    done = shape_study.found(study)
    units, imperial = _units(study.Document)
    show = {
        "weight": lambda v: score.weight_text(v, imperial),
        "share": lambda v: "%s %%" % score.fmt(v, 3),
        "safety": lambda v: _safety_text(score.shown(v, done.get("wanted")), v),
        "movement": lambda v: setup_core.format_quantity(v, "length", 3, units["length"]),
    }
    return [(ROWS[key],) + tuple("-" if v is None else show[key](v) for v in values)
            for key, *values in score.compare(done["original"], done["target"], done["new"])]


def _units(doc):
    from . import simulation_panels

    units = simulation_panels.doc_units(doc)
    return units, units.get("mass") == "lb"


def _stress(study, value):
    from . import simulation_setup_core as setup_core

    return setup_core.format_quantity(value, "pressure", 3, _units(study.Document)[0]["pressure"])


def _light():
    try:
        from . import theme

        return bool(theme.is_light())
    except Exception:
        return False


def _guarded(fn):
    try:
        fn()
    except Exception as exc:
        warn("shape optimization: %s" % exc)


def _command(name):
    from . import simulation_ui

    simulation_ui.COMMANDS[name]().Activated()


# -- on and off the screen -----------------------------------------------------------------------------
def show(study):
    """A solve ended, or somebody asks for its result: the RESULTS tab with the new shape. True when this shows it."""
    if not shape_study.is_shape(study):
        return False
    if not shape_study.found(study):
        commands.tell(tr("{study} has no result yet: Solve it first.", study=study.Label))
        return True
    results_ui._select_results_tab()
    results_ui.sync()
    sync()
    return True


def wanted():
    """The study whose new shape belongs on the screen now, or None."""
    ribbon = results_ui._ribbon()
    if STATE["preview"] is not None or ribbon is None or not results_ui._sim_on():
        return None
    if results_ui._current_tab(ribbon) != results_ui.RESULTS_TAB or App.ActiveDocument is None:
        return None
    study = results_ui.active_study(App.ActiveDocument)
    return study if has_result(study) else None


def has_result(study):
    return study is not None and shape_study.is_shape(study) and bool(shape_study.found(study))


def sync():
    """The card and the shape of the active study while its RESULTS tab is in front; nothing otherwise
    (simulation_results_ui.sync calls it)."""
    try:
        study, card = wanted(), STATE["card"]
        if card is not None and (study is None or card.study is not study or card.overlay.stamp != _stamp(study)):
            _drop_card()
            card = None
        if study is not None and card is None:
            overlay = Result(study)
            try:
                STATE["card"] = Card(study, overlay)
            except Exception:
                overlay.remove()
                raise
            _timer(True)
            log("shape optimization result shown: %s" % study.Label)
        elif card is not None:
            card.refresh()
    except Exception as exc:
        warn("shape optimization result: %s" % exc)


def _drop_card():
    card, STATE["card"] = STATE["card"], None
    _timer(False)
    if card is not None:
        card.overlay.remove()
        card.remove()


def hide():
    """Off the screen: the workspace is left, or Fission 180 ends."""
    _drop_card()
    now, STATE["preview"] = STATE["preview"], None
    if now is not None:
        now.remove()


def _timer(on):
    timer = STATE["timer"]
    if on and timer is None:
        timer = STATE["timer"] = QtCore.QTimer()
        timer.setInterval(700)
        timer.timeout.connect(lambda: _guarded(_look))
    if timer is not None:
        timer.start() if on else timer.stop()


def _look():
    card = STATE["card"]
    if card is None:
        return
    if card.study is None or wanted() is not card.study:
        sync()
        return
    card.overlay.keep()
    card.refresh()


# -- what the person sets, drawn on the part --------------------------------------------------------------
def region_nodes(study, opts, elements, colour=KEPT, transparency=0.45):
    """An SoSeparator with a Preserve Region: its faces, or its box, cylinder or sphere."""
    import Part
    from pivy import coin

    from . import shape_setup

    root = coin.SoSeparator()
    if opts["shape"] == "faces":
        offset = coin.SoPolygonOffset()
        offset.factor, offset.units = -2.0, -2.0
        root.addChild(offset)
        for face in elements:
            root.addChild(of_shape(face, colour, transparency))
        return root
    region = shape_setup.region_shape(opts, elements[0])
    axes = [App.Vector(*row) for row in region["axes"]]
    if region["shape"] == "box":
        a, b, c = region["sizes"]
        solid = Part.makeBox(a, b, c, App.Vector(-a / 2, -b / 2, -c / 2))
    elif region["shape"] == "cylinder":
        solid = Part.makeCylinder(region["radius"], region["length"], App.Vector(0, 0, -region["length"] / 2))
    else:
        solid = Part.makeSphere(region["radius"])
    u, v, w = axes
    m = region["centre"]
    solid = solid.transformed(App.Matrix(u.x, v.x, w.x, m[0], u.y, v.y, w.y, m[1], u.z, v.z, w.z, m[2], 0, 0, 0, 1))
    root.addChild(of_shape(solid, colour, transparency))
    return root


def symmetry_nodes(shape, frame, on):
    """The chosen middle planes as see-through sheets a little larger than the part."""
    from pivy import coin

    root = coin.SoSeparator()
    np = view_mod._np()
    points, _t = shape.tessellate(max(shape.BoundBox.DiagonalLength / 100.0, 0.01))
    axes = np.asarray(frame, float)
    local = np.array([tuple(p) for p in points]) @ axes.T
    low, high = local.min(0), local.max(0)
    middle, half = score.middle_of(local), 0.6 * (high - low)
    for axis in range(3):
        if not on[axis]:
            continue
        u, v = (axis + 1) % 3, (axis + 2) % 3
        corners = np.tile(middle, (4, 1))
        for row, (su, sv) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
            corners[row, u] += su * half[u]
            corners[row, v] += sv * half[v]
        root.addChild(surface(corners @ axes, [(0, 1, 2, 3)], PLANES[axis], 0.7))
    return root


class Drawn:
    """Nodes over the model while a dialog is open."""

    def __init__(self, doc):
        from pivy import coin

        self.root = coin.SoSeparator()
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE  # (clicks go through to the part)
        self.root.addChild(pick)
        gui = Gui.getDocument(doc.Name)
        self.views = results_ui._views_of(gui, gui.ActiveView)
        for view in self.views:
            view.getSceneGraph().addChild(self.root)

    def show(self, node=None):
        while self.root.getNumChildren() > 1:
            self.root.removeChild(1)
        if node is not None:
            self.root.addChild(node)

    def remove(self):
        for view in self.views:
            try:
                view.getSceneGraph().removeChild(self.root)
            except Exception:
                continue
        self.views = []
