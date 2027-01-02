# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Simulate (MANUFACTURE > ACTIONS > Simulate): the tool follows the toolpaths of a
setup (or of the picked operations) and cuts the stock away.

The player: Play / Pause, Next Move, To End, Restart, a speed slider and a position slider
(drag it to any moment; back in time too). Beside it the statistics: the machining time and
how much of it has played, the cutting and rapid distances, the volume of stock removed, and
every rapid move that went into material (a crash on a real machine), listed with its
operation and the line of its toolpath. The stock is Fission 180's own height-field model
(manufacture_sim.py); the holder is not checked. Toolpaths that are missing or out of date
are generated first. Closing the player puts the setup's see-through stock back; closing
its design (or quitting) closes the player with it.
"""

import time

import FreeCADGui as Gui

from . import commands, log, mirror, warn
from . import manufacture_core as core
from .compat import QtCore, QtWidgets
from . import layout_items
from .simulation_dialogs import FocusBack
from .i18n import tjoin, tr, trn

OPEN = {"player": None}
PLAY_SECONDS = 20.0  # at speed 1 the whole program plays in about this long
TICK_MS = 60


def _cam():
    from . import manufacture

    return manufacture


def _ui():
    from . import manufacture_ui

    return manufacture_ui


def _alive(widget):
    try:
        widget.objectName()
        return True
    except Exception:
        return False


def _first(crash):
    return tr(
        "First: {operation}, toolpath line {line}, {depth} mm deep at ({point}) mm.",
        operation=crash["label"],
        line=crash["line"],
        depth=core.fmt(crash["depth"], 2),
        point=", ".join(core.fmt(c, 1) for c in crash["point"]),
    )


def _times(part, count):
    """`part`: which part of the tool went into the stock (manufacture_sim)."""
    if part == "shoulder":
        return trn(
            "The tool's shoulder went into the stock {n} time (only the flutes cut: a crash on a "
            "machine).",
            "The tool's shoulder went into the stock {n} times (only the flutes cut: a crash on a "
            "machine).",
            count,
        )
    if part == "shaft":
        return trn(
            "The tool's shaft went into the stock {n} time (only the flutes cut: a crash on a "
            "machine).",
            "The tool's shaft went into the stock {n} times (only the flutes cut: a crash on a "
            "machine).",
            count,
        )
    return trn(
        "The tool's holder went into the stock {n} time (only the flutes cut: a crash on a machine).",
        "The tool's holder went into the stock {n} times (only the flutes cut: a crash on a machine).",
        count,
    )


class Player(FocusBack, QtWidgets.QDialog):
    def __init__(self, doc, setup, playback, labels):
        super().__init__(Gui.getMainWindow())
        self.setObjectName("Fission180CamSimulate")
        self.setWindowTitle(tr("Simulate: {setup}", setup=setup.Label))
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.Tool)
        self.doc = doc
        self.setup = setup
        self.playback = playback
        self.frame = _cam().frame(setup)
        self.playing = False
        self.last_tick = None
        self.dragging = False
        self.gone = False  # its design was closed (design_gone)
        self.compared = None  # what the finished simulation left against the part (once)
        layout = QtWidgets.QVBoxLayout(self)
        what = QtWidgets.QLabel(tr("Operations: {operations}", operations=", ".join(labels)))
        what.setWordWrap(True)
        layout.addWidget(what)
        row = QtWidgets.QHBoxLayout()
        layout_items.add_layout(layout, row)
        self.buttons = {}
        for key, text, tip, slot in (
            (
                "restart",
                tr("Restart"),
                tr("Back to the start: the whole stock again"),
                self.restart,
            ),
            ("play", tr("Play"), tr("Play or pause"), self.toggle),
            ("step", tr("Next Move"), tr("Play one move of the tool"), self.step),
            ("end", tr("To End"), tr("Cut everything at once"), self.to_end),
            (
                "close",
                tr("Close"),
                tr("Close the player: the see-through stock is back"),
                self.reject,
            ),
        ):
            button = QtWidgets.QPushButton(text)
            button.setObjectName("Fission180CamSim_" + key)
            button.setToolTip(tip)
            button.clicked.connect(slot)
            row.addWidget(button)
            self.buttons[key] = button
        form = QtWidgets.QFormLayout()
        layout_items.add_layout(layout, form)
        self.position = mirror.keep(QtWidgets.QSlider(QtCore.Qt.Horizontal))
        self.position.setObjectName("Fission180CamSim_position")
        self.position.setRange(0, 1000)
        self.position.sliderPressed.connect(self._drag_start)
        self.position.sliderReleased.connect(self._drag_end)
        self.position.valueChanged.connect(self._moved)
        form.addRow(tr("Position"), self.position)
        self.speed = mirror.keep(QtWidgets.QSlider(QtCore.Qt.Horizontal))
        self.speed.setObjectName("Fission180CamSim_speed")
        self.speed.setRange(1, 100)
        self.speed.setValue(10)
        self.speed.setToolTip(tr("Left: slow; right: fast"))
        form.addRow(tr("Speed"), self.speed)
        self.stats = QtWidgets.QLabel("")
        self.stats.setObjectName("Fission180CamSim_stats")
        self.stats.setWordWrap(True)
        layout.addWidget(self.stats)
        self.collisions = QtWidgets.QLabel("")
        self.collisions.setObjectName("Fission180CamSim_collisions")
        self.collisions.setWordWrap(True)
        layout.addWidget(self.collisions)
        note = QtWidgets.QLabel(core.SAFETY_NOTE)
        note.setWordWrap(True)
        note.setStyleSheet("color: #b8c4d0;")
        layout.addWidget(note)
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self._tick)
        self.setMinimumWidth(430)
        self.show_now()

    # -- playing ---------------------------------------------------------------------------
    def toggle(self):
        if not self.playing and self.playback.done():
            self.playback.reset()  # (Play at the end starts over)
        self.playing = not self.playing
        self.buttons["play"].setText(tr("Pause") if self.playing else tr("Play"))
        self.last_tick = time.time()
        if self.playing:
            self.timer.start()
        else:
            self.timer.stop()

    def pause(self):
        if self.playing:
            self.toggle()

    def restart(self):
        self.pause()
        self.playback.reset()
        self.show_now()

    def step(self):
        self.pause()
        self.playback.step_moves(1)
        self.show_now()

    def to_end(self):
        self.pause()
        self.playback.finish()
        self.show_now()

    def seek(self, fraction):
        """Jump to a moment of the program (0 = the start, 1 = the end)."""
        self.pause()
        self.playback.seek(max(0.0, min(1.0, float(fraction))) * self.playback.total)
        self.show_now()

    def _rate(self):
        """Machining seconds played per real second."""
        factor = 10.0 ** ((self.speed.value() - 10) / 30.0)  # 1 at the default position
        return max(self.playback.total / PLAY_SECONDS, 1e-6) * factor

    def _tick(self):
        if self.gone:
            self.timer.stop()
            return
        try:
            now = time.time()
            passed = min(now - (self.last_tick or now), 0.5)
            self.last_tick = now
            self.playback.advance(passed * self._rate())
            self.show_now()
            if self.playback.done():
                self.pause()
        except Exception as exc:
            self.timer.stop()
            warn("simulate: %s" % exc)

    def _drag_start(self):
        self.dragging = True
        self.pause()

    def _drag_end(self):
        self.dragging = False
        self.seek(self.position.value() / 1000.0)

    def _moved(self, value):
        if self.dragging:
            self.playback.seek(value / 1000.0 * self.playback.total)
            self.show_now(slider=False)

    # -- showing ---------------------------------------------------------------------------
    def show_now(self, slider=True):
        from . import manufacture_view

        play = self.playback
        try:
            manufacture_view.drop("setup")
            manufacture_view.drop("paths")
            manufacture_view.show_simulation(
                self.doc, self.frame, play.stock, play.tool(), play.position, play.walls
            )
        except Exception as exc:
            warn("simulate: %s" % exc)
        if slider and not self.dragging:
            self.position.blockSignals(True)
            self.position.setValue(int(round(1000 * play.progress())))
            self.position.blockSignals(False)
        s = play.statistics()
        op = play.operations[min(play.operation, len(play.operations) - 1)]
        self.stats.setText(
            tr(
                "Machining time {time} (played {played}); now: {operation}\n"
                "Cutting distance {cut} mm, rapid distance {rapid} mm\n"
                "Stock removed {removed} cm3 of {whole} cm3",
                time=core.time_text(s["time_s"]),
                played=core.time_text(s["played_s"]),
                operation=op.get("label", ""),
                cut=core.fmt(s["cut_length"], 0),
                rapid=core.fmt(s["rapid_length"], 0),
                removed=core.fmt(s["removed"] / 1000.0, 2),
                whole=core.fmt(s["start_volume"] / 1000.0, 2),
            )
        )
        lines = []
        if play.collisions:
            said = trn(
                "{n} rapid move went into the stock (a crash on a machine).",
                "{n} rapid moves went into the stock (a crash on a machine).",
                len(play.collisions),
            )
            lines.append(tjoin(" ", [said, _first(play.collisions[0])]))
        hits = getattr(play, "hits", [])
        if hits:
            more = tr("Use a longer tool, Multiple Depths, or a holder that stays above the stock.")
            lines.append(tjoin(" ", [_times(hits[0]["part"], len(hits)), _first(hits[0]), more]))
        gouge = self.part_check() if play.done() else None
        if gouge:
            lines.append(gouge)
        before = self.collisions.text()
        if lines:
            self.collisions.setStyleSheet("color: #ff8a80;")
            self.collisions.setText(tjoin("\n", lines))
        else:
            self.collisions.setStyleSheet("color: #7bd88f;")
            self.collisions.setText(
                tr("No rapid move into the stock, and no shoulder, shaft or holder in it, so far.")
                if not play.done()
                else tr(
                    "No rapid move went into the stock, no shoulder, shaft or holder did, and "
                    "nothing was cut into the part."
                )
            )
        if self.collisions.text() != before:
            # (a longer message: the player grows, the safety note under it is not cut off)
            self.adjustSize()

    def part_check(self):
        """The sentence when the finished simulation cut into the part, or "" (worked out once:
        Fusion's comparison with the model; before, only the AI's Simulate told it)."""
        if self.compared is None:
            self.compared = ""
            try:
                from . import manufacture_check

                cam = _cam()
                model = cam.part_heights(self.setup, self.playback.stock)
                found = cam.compare_with_part(self.playback.stock, model)["gouges"]
                if found["cells"]:
                    kinds = set()
                    for item in self.playback.operations:
                        op = self.doc.getObject(item.get("name") or "")
                        if op is not None and cam.is_op(op):
                            kinds.add(cam.op_data(op)["kind"])
                    self.compared = tr(
                        "The tool cut into the part: {how}. Check the operations' picks, heights "
                        "and stock to leave.",
                        how=manufacture_check.cut_words(
                            found["area_mm2"], found["deepest_mm"], found["at"]
                        ),
                    )
                    if kinds & set(cam.INTENDED_CUTS):
                        more = tr(
                            "(2D Chamfer, Trace and Engrave cut the part's edges on purpose: that "
                            "much of it is expected.)"
                        )
                        self.compared = tjoin(" ", [self.compared, more])
            except Exception as exc:
                warn("simulate: comparing with the part: %s" % exc)
        return self.compared

    def closeEvent(self, event):
        self._put_back()
        super().closeEvent(event)

    def reject(self):
        self._put_back()
        super().reject()

    def _put_back(self):
        try:
            self.timer.stop()
            from . import manufacture_view

            manufacture_view.drop("simulation")
            if OPEN["player"] is self:
                OPEN["player"] = None
            if not self.gone:  # (a closed design has no stock to put back)
                _ui().refresh_view(True)
        except Exception as exc:
            warn("simulate: %s" % exc)

    def design_gone(self):
        """Its design is being closed: stop at once and close, drawing nothing more (the
        timer drew the stock into the 3D view of a design that was gone)."""
        self.gone = True
        self.playing = False
        self.timer.stop()
        try:
            self.reject()
        finally:
            self.deleteLater()


def open_simulate(doc, setup=None, ops=None):
    """Simulate `setup` (default: the active one) or `ops` of it."""
    if not commands.finish_open_dialog():
        return None
    cam = _cam()
    ui = _ui()
    setup = setup or ui.active_setup(doc)
    if setup is None:
        commands.tell(tr("There is nothing to simulate yet: make a setup and an operation first."))
        return None
    if ops is None:  # the rows picked in the browser, else the whole setup
        try:
            from . import manufacture_browser

            picked = manufacture_browser.picked_ops(doc) or []
            ops = [o for o in picked if cam.setup_of(o) is setup] or None
        except Exception:
            ops = None
    chosen = cam.postable(setup, ops)
    if not chosen:
        commands.tell(
            tr(
                "{setup} has no operation to simulate: add one (2D, 3D or DRILLING), or unsuppress them.",
                setup=setup.Label,
            )
        )
        return None
    todo = [o for o in chosen if cam.state(o, setup) != "valid"]
    if todo:
        ui.generate(todo)
        if not ui.wait_generated():
            commands.tell(tr("The toolpaths are still being generated: try again in a moment."))
            return None
        failed = [o for o in todo if cam.state(o, setup) != "valid"]
        if failed:
            commands.tell(
                tr(
                    "{operation} has no toolpath ({reason}): fix it first, or suppress it.",
                    operation=failed[0].Label,
                    reason=core.kept_text(cam.result(failed[0]).get("error"))
                    or tr("it could not be generated"),
                )
            )
            return None
    close()
    try:
        playback = cam.playback(setup, chosen)
    except core.CamError as exc:
        commands.tell(str(exc))
        return None
    if playback.total <= 0:
        commands.tell(tr("These toolpaths have no moves to play."))
        return None
    player = Player(doc, setup, playback, [o.Label for o in chosen])
    OPEN["player"] = player
    _watch()
    player.show()
    try:  # at the bottom left of the 3D view, off the part
        main = Gui.getMainWindow()
        x = mirror.across(main.width(), 340, player.width())
        corner = main.mapToGlobal(QtCore.QPoint(x, main.height() - player.height() - 70))
        player.move(corner)
    except Exception:
        pass
    log(
        "simulate %s: %d operation(s), %s"
        % (setup.Label, len(chosen), core.time_text(playback.total))
    )
    return player


class _Watch:
    """A design closed (also by quitting the program) closes its Simulate player."""

    def slotDeletedDocument(self, doc):
        try:
            design_closed(doc)
        except Exception as exc:
            warn("simulate: %s" % exc)


_WATCH = [None]


def _watch():
    if _WATCH[0] is None:
        try:
            import FreeCAD as App

            _WATCH[0] = _Watch()
            App.addDocumentObserver(_WATCH[0])
        except Exception as exc:
            _WATCH[0] = None
            warn("simulate: closed designs not watched (%s)" % exc)


def design_closed(doc):
    """`doc` is being closed: its player, if one is open, closes with it."""
    found = OPEN["player"]
    if found is None or not _alive(found):
        return
    try:
        same = found.doc is doc or found.doc.Name == doc.Name
    except Exception:
        same = True  # (its design is gone already)
    if not same:
        return
    OPEN["player"] = None
    found.design_gone()
    log("simulate: the player closed with its design")


def player():
    found = OPEN["player"]
    return found if found is not None and _alive(found) and found.isVisible() else None


def close():
    found = OPEN["player"]
    OPEN["player"] = None
    if found is not None and _alive(found):
        try:
            found.reject()
        except Exception:
            pass


COMMANDS = {}
