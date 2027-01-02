# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 2D PCB of an electronics design as a tab of its document (docs/fission180/parity/electronics.md, section 4).

    open_editor(obj) -> PcbPage     its tab comes to the front
    page_of(obj)                    the open one, or None
    current()                       the one in front, or None

The editor itself is electronics_pcb_editor.BoardEditor. Here: how it hangs together with FreeCAD (the design in the document,
undo, other editors, the schematic's choice, the settings that are kept), the pours, and the ribbon's commands."""

import json
import time

import FreeCAD as App

from . import electronics, electronics_probe, electronics_tabs, electronics_ui, mirror, warn
from . import electronics_pcb_dialogs as dialogs
from . import electronics_pcb_tools as tools
from .compat import QtCore
from .ecad import board_ops, drc
from .ecad.model import Fact, told
from .electronics_canvas import design_unit
from .electronics_pcb_editor import SECTIONS, BoardEditor
from .i18n import tfmt, tr, trn

KIND = "elec_pcb"
PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180"  # no-tr
LOOK, ROUTING = "ElecPcbLook", "ElecPcbRouting"
QUICK = 0.25  # s: pours that are filled faster are filled with every edit, in the same undo step


class Held:
    """The design in the document, as the editor wants it."""

    def __init__(self, obj):
        self.obj = obj
        self.unit = design_unit(obj.Document)

    def design(self):
        return electronics.read(self.obj)

    def edit(self, name, sections=None):
        return electronics.edit(self.obj, name, sections)

    def say_chosen(self, parts, nets):
        electronics_probe.say(self.obj, "board", parts, (), nets)


def _pour():
    """The module that fills pours; None in a copy without it."""
    try:
        from .ecad import pour

        return pour
    except ImportError:
        return None


class PcbPage(BoardEditor):
    def __init__(self, obj, parent=None):
        self.obj = obj
        self.whose = obj.Document.Name, obj.Name
        self.closed = False
        self.windows = []
        self._pour_time = 0.0  # what the last filling took
        super().__init__(Held(obj), parent=parent)
        self._kept()
        self.commands = {
            "pour": self.fill_pours, "show_in_schematic": self.show_in_schematic, "replace": self.replace, "outline_linked": self.edit_outline_sketch,
        }
        if electronics_ui._module("electronics_sketch", "link") is not None:
            self.commands["outline_from_sketch"] = self.outline_from_sketch
        self.on_open = lambda kind, one: self.open_window(dialogs.pour_form(self, one)) if kind == "zone" and not one.keepout else None
        self.on_edited = self._quick_pours
        electronics.watch(self._told)
        electronics_probe.hear(self._heard)
        self._say_waiting()

    # -- others change the design
    def _told(self, obj, sections):
        try:
            if self.closed or self.own_change or (obj.Document.Name, obj.Name) != self.whose:
                return
            if sections is None or set(sections) & set(SECTIONS + ("rules", "design")):
                self.reload()
        except (ReferenceError, RuntimeError):
            pass

    def _heard(self, obj, source, chosen):
        try:
            if source != "board" and not self.closed and (obj.Document.Name, obj.Name) == self.whose:
                self.hear(chosen.parts, chosen.nets, chosen.zoom)
        except (ReferenceError, RuntimeError):
            pass
        except Exception as exc:
            warn("electronics, the schematic's choice: %s" % exc)

    def in_front(self, on):
        if on and self.found is None:
            self._say_waiting()

    def _say_waiting(self):
        """An empty board says what to do first."""
        board = self.board
        if not board.footprints:
            self.say(tr("No parts yet: Update from Schematic brings them.") if self.design.schematic.top.symbols
                     else tr("Draw the schematic first (Ctrl+1): its parts come to the board by themselves."))
        elif board_ops.outline_box(self.design) is None:
            self.say(tr("The board has no outline yet: Board Shape draws one."))

    # -- what is kept of how it looks
    def _kept(self):
        params = App.ParamGet(PARAMS)
        for name, take in ((LOOK, self.look.take), (ROUTING, self._take_routing)):
            try:
                text = params.GetString(name, "")
                if text:
                    take(json.loads(text))
            except (ValueError, TypeError, KeyError, AttributeError) as exc:
                warn("electronics, the board's kept settings: %s" % exc)
        if self.look.active not in self.board.copper:
            self.look.active = self.board.copper[0]
        self.look.below = False
        self._arrange()
        self._layer_box()

    def _take_routing(self, held):
        for name in ("mode", "corner", "loops"):
            if name in held:
                self.routing[name] = held[name]

    def _keep(self):
        params = App.ParamGet(PARAMS)
        params.SetString(LOOK, json.dumps(self.look.to_dict()))
        params.SetString(ROUTING, json.dumps({name: self.routing[name] for name in ("mode", "corner", "loops")}))

    # -- pours
    def _stale(self, design):
        return [zone for zone in design.board.zones if zone.keepout is None and not zone.fresh]

    def _quick_pours(self, design):
        """Inside an edit: pours that are out of date are filled with it, when that is quick."""
        pour = _pour()
        if pour is None or self._pour_time > QUICK or not self._stale(design):
            return
        began = time.monotonic()
        try:  # (longer than expected: it stops, nothing of it is kept, and Ratsnest fills them)
            pour.fill(design, cancel=lambda: time.monotonic() - began > 3 * QUICK)
        except Exception as exc:
            warn("electronics, the pours: %s" % exc)
        self._pour_time = time.monotonic() - began

    def fill_pours(self):
        """All pours anew, with progress; one undo step. True when they are."""
        pour = _pour()
        if pour is None:
            self.say(tr("This copy of Fission 180 cannot fill pours."))
            return False
        if not self._stale(self.design):
            return True
        from .progress_window import ProgressWindow

        window = ProgressWindow(tr("Filling the copper pours..."), cancel=tr("Cancel"), name="Fission180ElecPouring", after_ms=400)
        stopped, notes = [], []

        def tell(done, whole, text=""):
            window.set(done / whole if whole else 0)
            window.pump()

        def change(design):
            report = pour.fill(design, progress=tell, cancel=window.cancelled)
            notes.extend(report.notes)
            if report.stopped:
                stopped.append(True)
            return list(report.zones)

        began = time.monotonic()
        keep, self.on_edited = self.on_edited, None
        try:
            done = self.edit(tr("Fill Copper Pours"), change, ("board_zones",))
        finally:
            self.on_edited = keep
            window.close()
        self._pour_time = time.monotonic() - began
        if stopped:
            self.say(tr("Stopped: the pours are as they were."))
        elif notes:
            self.say(tfmt("{note} {more}", note=notes[0], more=tr("(and {count} more)", count=len(notes) - 1)) if len(notes) > 1 else notes[0])
        return done is not None and not stopped

    def ratsnest(self):
        """Fusion's Ratsnest: airwires and pours as the board is now, and how much is left to route."""
        if self._stale(self.design) and not self.fill_pours():
            return
        self.look.airwires = True
        self.read()
        self._arrange()
        count = self.open_count
        self.say(Fact(tr("Ratsnest: nothing left to do.")) if not count else trn("Ratsnest: {n} connection still to be routed.", "Ratsnest: {n} connections still to be routed.", count))

    # -- windows
    def open_window(self, window):
        """A window of electronics_pcb_dialogs; what it leaves to do afterwards (`then`) is done."""
        self.windows.append(window)  # (kept while it is open)

        def finished(_result):
            if self.closed:
                return  # (the editor went, and its window with it)
            try:
                self.window().activateWindow()  # (the keys are the board's again)
                self.canvas.setFocus()
                if window.result() and getattr(window, "then", None):
                    window.then()
            except ValueError as exc:
                self.say(str(exc))
            except Exception as exc:
                warn("electronics, %s: %s" % (window.windowTitle(), exc))
            if window in self.windows:
                self.windows.remove(window)
            window.deleteLater()

        window.finished.connect(finished)
        window.setModal(True)
        window.show()
        return window

    def pour(self):
        zones = [one for uid in self.chosen_uids() for kind, one in [self.table()[uid]] if kind == "zone" and not one.keepout]
        return self.open_window(dialogs.pour_form(self, zones[0] if len(zones) == 1 else None))

    def pour_outline(self):
        return self.open_window(dialogs.pour_form(self, from_outline=True))

    def keepout(self):
        return self.open_window(dialogs.keepout_form(self))

    def stitching(self):
        return self.open_window(dialogs.stitch_form(self))

    def replace(self):
        """Replace: another footprint with the same pins for the chosen parts."""
        uids = [uid for uid in self.chosen_uids() if self.kind_of(uid) == "footprint"]
        if not uids:
            return self.say(tr("Choose the parts to replace first."))
        from .electronics_pcb_replace import ReplaceWindow

        return self.open_window(ReplaceWindow(self, uids))

    def array(self):
        uids = self._needs()
        return self.open_window(dialogs.array_form(self, uids)) if uids else None

    def fanout(self, signal=False):
        if signal:
            return self.open_window(dialogs.fanout_form(self))
        uids = [uid for uid in self.chosen_uids() if self.table()[uid][0] == "footprint"]
        if not uids:
            return self.say(tr("Choose the parts whose pads get a via first."))
        return self.open_window(dialogs.fanout_form(self, uids))

    def grid_settings(self):
        self._grid_entries()
        self.grid_menu.popup(mirror.below(self.grid_button, self.grid_menu, -self.grid_menu.sizeHint().height()))

    def rules(self, tab=0):
        return self.open_window(dialogs.RulesWindow(self, tab))

    def stack(self):
        return self.open_window(dialogs.StackWindow(self))

    def update_from_schematic(self):
        """The parts and nets of the schematic come to the board, after a look at what changes."""
        from .ecad import sync

        changes = sync.board_from_schematic(self.design)
        if not changes and not changes.problems:
            return self.say(Fact(tr("The board has everything the schematic has.")))
        return self.open_window(dialogs.UpdateWindow(self, changes))

    # -- the check
    def drc(self):
        from .progress_window import ProgressWindow

        if self._stale(self.design) and not self.fill_pours():
            return self.say(tr("The check needs the pours filled."))
        window = ProgressWindow(tr("Checking the board..."), cancel=tr("Cancel"), name="Fission180ElecChecking", after_ms=400)

        def tell(done, what=""):
            window.set(done)
            window.pump()

        try:
            found = self.check(progress=tell, cancel=window.cancelled)
        finally:
            window.close()
        if getattr(found, "stopped", False):
            return self.say(tr("Stopped: not everything was checked."))
        bad = sum(one.severity == "error" for one in found)
        self.say(Fact(tr("DRC: nothing wrong.")) if not found else tr(
            "DRC: {errors}, {warnings}.", errors=trn("{n} error", "{n} errors", bad), warnings=trn("{n} warning", "{n} warnings", len(found) - bad)))

    def show_errors(self):
        self.show_panel(self.errors)

    def show_layers(self):
        self.show_panel(self.layers)

    def show_info(self):
        self.show_panel(self.inspector)

    def select(self):
        self.canvas.stop()
        self.canvas.setFocus()

    # -- the schematic and the 3D design
    def show_in_schematic(self):
        paths = [one.path for uid in self.chosen_uids() for kind, one in [self.table()[uid]] if kind == "footprint" and one.path]
        if electronics_ui.open_editor("elec_schematic", self.obj) and paths:
            electronics_probe.say(self.obj, "board", paths, (), (), zoom=True)

    # -- the autorouter
    def _nets_chosen(self):
        """The nets of the traces, vias and parts that are chosen."""
        out = set()
        for uid in self.chosen_uids():
            kind, one = self.table()[uid]
            out |= {one.net} if kind in ("track", "via", "zone") else {pad.net for pad in one.pads} if kind == "footprint" else set()
        return sorted((net for net in out if net), key=board_ops.natural)

    def autorouter(self, nets=None, ends=None, at_once=False):
        if not self.open_count:
            return self.say(Fact(tr("Everything is routed already.")))
        nets = self._nets_chosen() if nets is None else nets
        return self.open_window(dialogs.AutorouterWindow(self, nets, ends, at_once=at_once or ends is not None))

    def quick_route(self, whole=False):
        """QuickRoute: a click on an airwire routes it, or its whole net."""
        def put(x, y):
            wire = self.airwire_at(x, y, 8 / self.canvas.view.scale)
            if wire is None:
                return self.say(tr("Click on an airwire."))
            net, _a, _b, *uids = wire
            if whole:
                return self.autorouter([net], at_once=True)
            pads = {}
            for piece in self.live.wires.pieces.values():
                if piece.uid in uids and piece.kind == "pad" and piece.owner is not None:
                    pads.setdefault(piece.uid, (piece.owner, piece.thing))
            if len(pads) < 2:
                return self.say(tr("This airwire begins at a trace: QuickRoute Signal routes the whole net, Route Manual goes on from there."))
            return self.autorouter([net], [[pad] for pad in pads.values()])

        return self.canvas.start(tools.SpotTool(self, tr("QuickRoute Signal") if whole else tr("QuickRoute Airwire"),
                                                tr("Click an airwire: its whole net is routed") if whole else tr("Click an airwire: it is routed"), put, exact=True))

    def quick_route_many(self):
        """QuickRoute Multiple: the signals of what is chosen, or of the airwires clicked until Enter."""
        nets = [] if not self.open_count else self._nets_chosen()
        if nets or not self.open_count:
            return self.autorouter(nets, at_once=True)
        return self.canvas.start(tools.GatherTool(self, tr("QuickRoute Multiple"), tr("Click airwires one after the other, then press Enter: their signals are routed"),
                                                  lambda nets: self.autorouter(nets, at_once=True)))

    def outline_from_sketch(self):
        """The board's outline follows a sketch of the design, or is made from it once (electronics_sketch)."""
        module = electronics_ui._module("electronics_sketch", "link")
        sketches = [one for one in self.obj.Document.findObjects("Sketcher::SketchObject") if not module.problem(one)]
        self.canvas.stop()
        if not sketches:
            return self.say(tr("No sketch of this design is a closed outline yet: draw one in Design first."))
        how = {"sketch": sketches[0], "follow": True}

        def rows():
            return [dialogs.Row(tr("Sketch"), "choice", how["sketch"], lambda v: how.update(sketch=v), [(one, one.Label) for one in sketches]),
                    dialogs.Row(tr("The board follows the sketch"), "bool", how["follow"], lambda v: how.update(follow=v),
                                hint=tr("Change the sketch and the board changes. Off: its outline as it is now"))]

        def done():
            (module.link if how["follow"] else module.copy)(self.obj, how["sketch"])
            self.reload()

        return self.open_window(dialogs.Form(self, "Fission180ElecFromSketch", tr("Board Shape from a Sketch"), rows, done))

    def edit_outline_sketch(self):
        """The outline follows a sketch: where it is changed."""
        module = electronics_ui._module("electronics_sketch", "linked")
        sketch = module.linked(self.obj) if module is not None else None
        name = sketch.Label if sketch is not None else self.design.link.options.get("sketch_label") or self.design.link.outline

        def done():
            module.unlink(self.obj)
            self.reload()

        if module is None:
            return self.say(tr("The outline follows the sketch {name}, which this copy of Fission 180 cannot change.", name=name))
        return self.open_window(dialogs.Form(
            self, "Fission180ElecOutlineLink", tr("Board Shape"), lambda: [
                dialogs.Row(tr("The outline follows the sketch"), "info", name),
                dialogs.Row(tr("The link"), "info", tr("the sketch and the board follow each other. Broken, the outline is the board's own.")),
            ], done, tr("Break Link")))

    def closing(self):
        self.closed = True
        electronics.unwatch(self._told)
        electronics_probe.deaf(self._heard)
        self._keep()
        super().closing()


def open_editor(obj):
    """The board of an electronics design, in its tab. The first time the schematic's parts come to it (parity D3)."""
    said = _first_parts(obj)
    _look_ahead(obj)
    page = electronics_ui.open_tab(obj, KIND, lambda: PcbPage(obj))
    if said and current() is not None:
        current().say(said)
    return page


BIG = 1500  # tracks and parts from which the connections take long enough to be worked out beside the window


def _look_ahead(obj):
    """A big board's connections take seconds: worked out while the window stays alive, before the editor is made."""
    try:
        design = electronics.read(obj)
        if electronics_tabs.page_of(obj, KIND) is not None or len(design.board.tracks) + len(design.board.footprints) < BIG:
            return
        from . import electronics_files

        unit = "in" if design_unit(obj.Document) == "inch" else "mm"
        live = electronics_files.beside(tr("Opening the board of {design}", design=obj.Label), lambda _tell: drc.Live(design, unit), cancel=None)
        BoardEditor.ahead = design, live
    except Exception as exc:  # (the editor works it out itself then)
        warn("electronics board, looking ahead: %s" % exc)


def _first_parts(obj):
    """A board without parts gets the schematic's, side by side and joined by airwires, as one undo step. What to say then."""
    from .ecad import sync

    try:
        design = electronics.read(obj)
        if design.board.footprints or not any(sheet.symbols for sheet in design.schematic.sheets.values()):
            return ""
        with electronics.edit(obj, tr("Push to 2D PCB")) as design:
            done = sync.follow(design)
        count = len(design.board.footprints)
        if not count and not done.problems:
            return ""
        said = Fact(trn("{n} part came from the schematic.", "{n} parts came from the schematic.", count))
        return told([said] + done.problems[:3] + ([tr("{count} more could not come: Update from Schematic lists them.", count=len(done.problems) - 3)]
                                                      if len(done.problems) > 3 else []))
    except Exception as exc:
        warn("electronics, the board's first parts: %s" % exc)
        return ""


def page_of(obj):
    page = electronics_tabs.page_of(obj, electronics_ui.EDITORS[KIND][1])
    return page if isinstance(page, PcbPage) else None


def current():
    page = electronics_ui.editor(KIND)
    return page if isinstance(page, PcbPage) else None


# ------------------------------------------------------------------------------------------------- the commands
class _Command(electronics_ui.Command):
    """A command of the 2D PCB tab: `method` of the page in front."""

    needs = KIND
    method = ""
    args = ()

    def run(self):
        page = current()
        if page is not None:
            # (from a menu or a button: when that is gone, so that a tool or a box to type in has the keys)
            QtCore.QTimer.singleShot(0, lambda: self._do(page))

    def _do(self, page):
        try:
            if page.canvas.tool is page.canvas.idle:
                page.canvas.setFocus()
            getattr(page, self.method)(*self.args)
        except ValueError as exc:
            page.say(str(exc))
        except Exception as exc:
            if page.closed:
                return  # (the tab was closed meanwhile)
            warn("%s failed: %s" % (self.label, exc))


def _command(label_, tip_, icon_, method_, *args_):
    return type("Pcb%sCommand" % label_.replace(" ", "").replace("-", ""), (_Command,),
                dict(label=label_, tip=tip_, icon=icon_, method=method_, args=args_))


def _no_autorouter():
    from .ecad import autoroute

    return "" if hasattr(autoroute, "propose") else tr("The autorouter is not in this copy of Fission 180.")


def _auto(*args):
    made = _command(*args)
    made.why = lambda self: _no_autorouter() or super(made, self).why()
    return made


COMMANDS = {
    "Fission180_ElecPcbAuto": _auto(tr("Autorouter"), tr("Find traces for what is open: all of it, or the nets of what is chosen"), "elec_autorouter", "autorouter"),
    "Fission180_ElecPcbQuickWire": _auto(tr("QuickRoute Airwire"), tr("Click an airwire: it is routed"), "elec_quick_wire", "quick_route"),
    "Fission180_ElecPcbQuickNet": _auto(tr("QuickRoute Signal"), tr("Click an airwire: its whole net is routed"), "elec_quick_net", "quick_route", True),
    "Fission180_ElecPcbQuickMany": _auto(tr("QuickRoute Multiple"), tr("Route several signals in one go: click their airwires, then Enter"), "elec_quick_many", "quick_route_many"),
    "Fission180_ElecPcbUpdate": _command(tr("Update from Schematic"), tr("Bring the schematic's new parts, values and nets to the board"), "elec_update", "update_from_schematic"),
    "Fission180_ElecPcbShape": _command(tr("Board Shape"), tr("Draw the board's outline or a cutout, or take it from a sketch"), "elec_board_shape", "start_outline"),
    "Fission180_ElecPcbMove": _command(tr("Move"), tr("Move parts; a right click turns them, the middle button turns them over, their airwires follow"), "move", "start_move"),
    "Fission180_ElecPcbHole": _command(tr("Hole"), tr("A hole for a screw, bare or with a copper ring"), "elec_hole", "start_hole"),
    "Fission180_ElecPcbLock": _command(tr("Lock"), tr("What is chosen cannot be moved; again: it can"), "elec_lock", "lock_chosen_or_not"),
    "Fission180_ElecPcbLockAll": _command(tr("Lock All"), tr("No part can be moved; again: they can"), "elec_lock_all", "lock_all"),
    "Fission180_ElecPcbRoute": _command(tr("Route Manual"), tr("Draw traces along the airwires. Space: a via and the next layer"), "elec_route", "start_route"),
    "Fission180_ElecPcbPair": _command(tr("Route Differential Pair"), tr("Two traces side by side for a pair of signals (CLK_P and CLK_N, D+ and D-)"), "elec_pair", "start_bundle"),
    "Fission180_ElecPcbMultiple": _command(tr("Route Multiple"), tr("Several traces beside each other: click their pads, then Enter"), "elec_multiple", "start_bundle", True),
    "Fission180_ElecPcbVia": _command(tr("Via"), tr("A via of a net"), "elec_via", "start_via"),
    "Fission180_ElecPcbStitch": _command(tr("Via Stitching"), tr("A grid of vias that joins the pours of a net on two layers"), "elec_stitch", "stitching"),
    "Fission180_ElecPcbRatsnest": _command(tr("Ratsnest"), tr("Fill the pours again and count what is still to be routed"), "elec_ratsnest", "ratsnest"),
    "Fission180_ElecPcbRipup": _command(tr("Ripup"), tr("Take traces and vias back: click them, or choose them first"), "elec_ripup", "start_ripup"),
    "Fission180_ElecPcbRipupPath": _command(tr("Ripup Part to Part"), tr("Take a connection back, from pad to pad"), "elec_ripup_path", "start_ripup", "path"),
    "Fission180_ElecPcbRipupNet": _command(tr("Ripup Connected"), tr("Take everything routed of a net back"), "elec_ripup_net", "start_ripup", "net"),
    "Fission180_ElecPcbRipupAll": _command(tr("Ripup All"), tr("Take all traces and vias back"), "elec_ripup_all", "unroute_all"),
    "Fission180_ElecPcbPour": _command(tr("Copper Pour"), tr("Fill an area with the copper of a net"), "elec_pour", "pour"),
    "Fission180_ElecPcbPourOutline": _command(tr("Copper Pour from Outline"), tr("Fill the whole board with the copper of a net"), "elec_pour_outline", "pour_outline"),
    "Fission180_ElecPcbKeepout": _command(tr("Copper Pour Cutout"), tr("An area without pours, traces or vias"), "elec_keepout", "keepout"),
    "Fission180_ElecPcbRotate": _command(tr("Rotate"), tr("Turn by 90 degrees"), "elec_rotate", "turn_chosen"),
    "Fission180_ElecPcbFlip": _command(tr("Flip", about="turn a part over to the other side of the board"), tr("Turn parts over to the other side of the board"), "elec_flip", "flip_chosen"),
    "Fission180_ElecPcbAlignLeft": _command(tr("Align Left"), tr("Left edges in line"), "elec_align_left", "align", "left"),
    "Fission180_ElecPcbAlignRight": _command(tr("Align Right"), tr("Right edges in line"), "elec_align_right", "align", "right"),
    "Fission180_ElecPcbAlignTop": _command(tr("Align Top"), tr("Top edges in line"), "elec_align_top", "align", "top"),
    "Fission180_ElecPcbAlignBottom": _command(tr("Align Bottom"), tr("Bottom edges in line"), "elec_align_bottom", "align", "bottom"),
    "Fission180_ElecPcbAlignColumn": _command(tr("Align in a Column"), tr("Middles below each other"), "elec_align_column", "align", "middle_x"),
    "Fission180_ElecPcbAlignRow": _command(tr("Align in a Row"), tr("Middles beside each other"), "elec_align_row", "align", "middle_y"),
    "Fission180_ElecPcbSpreadX": _command(tr("Distribute Across"), tr("The same distance between them, across"), "elec_spread_x", "distribute", "x"),
    "Fission180_ElecPcbSpreadY": _command(tr("Distribute Down"), tr("The same distance between them, down"), "elec_spread_y", "distribute", "y"),
    "Fission180_ElecPcbArray": _command(tr("Array"), tr("Copies in rows and columns, or round a point"), "elec_array", "array"),
    "Fission180_ElecPcbName": _command(tr("Name"), tr("The name of a part, or the net of a trace"), "elec_name", "name_chosen"),
    "Fission180_ElecPcbValue": _command(tr("Value"), tr("The value of a part"), "elec_value", "name_chosen", True),
    "Fission180_ElecPcbSplit": _command(tr("Split"), tr("Give a trace a corner"), "elec_split", "start_split"),
    "Fission180_ElecPcbSlice": _command(tr("Slice"), tr("Draw a line across traces: each is cut in two"), "elec_slice", "start_slice"),
    "Fission180_ElecPcbMiter": _command(tr("Miter"), tr("Cut or round the corner of a trace"), "elec_miter", "start_miter"),
    "Fission180_ElecPcbOptimize": _command(tr("Optimize"), tr("Take pieces of a trace that go straight on together"), "elec_optimize", "optimize"),
    "Fission180_ElecPcbFanout": _command(tr("Fanout Device"), tr("A short trace and a via for every surface pad of the chosen parts"), "elec_fanout", "fanout"),
    "Fission180_ElecPcbFanoutNet": _command(tr("Fanout Signal"), tr("A short trace and a via for every surface pad of a signal"), "elec_fanout_net", "fanout", True),
    "Fission180_ElecPcbGrid": _command(tr("Grid Settings"), tr("The grid that things snap to"), "elec_grid", "grid_settings"),
    "Fission180_ElecPcbDelete": _command(tr("Delete"), tr("Take away what is chosen"), "delete", "delete_chosen"),
    "Fission180_ElecPcbLine": _command(tr("Line"), tr("Lines on the silkscreen or another layer"), "sk_line", "start_drawing", "line"),
    "Fission180_ElecPcbArc": _command(tr("Arc"), tr("An arc through three points"), "sk_arc", "start_drawing", "arc"),
    "Fission180_ElecPcbCircle": _command(tr("Circle"), tr("A circle on the silkscreen or another layer"), "sk_circle", "start_drawing", "circle"),
    "Fission180_ElecPcbRectangle": _command(tr("Rectangle"), tr("A rectangle on the silkscreen or another layer"), "sk_rectangle", "start_drawing", "rectangle"),
    "Fission180_ElecPcbPolygon": _command(tr("Polygon Shape"), tr("A closed shape with straight edges"), "elec_polygon", "start_drawing", "polygon"),
    "Fission180_ElecPcbText": _command(tr("Text"), tr("Words on the silkscreen or another layer"), "sk_text", "start_text"),
    "Fission180_ElecPcbDimension": _command(tr("Dimension"), tr("Write a distance on the board: two places, then where the line goes"), "elec_dimension", "start_dimension"),
    "Fission180_ElecPcbReplace": _command(tr("Replace"), tr("Give the chosen parts another footprint with the same pins"), "elec_replace", "replace"),
    "Fission180_ElecPcbMeasure": _command(tr("Measure"), tr("The distance between two places"), "elec_measure", "start_measure"),
    "Fission180_ElecPcbRules": _command(tr("Design Rules"), tr("What the board's maker can make, and what the check reports"), "elec_rules", "rules"),
    "Fission180_ElecPcbClasses": _command(tr("Net Classes"), tr("Widths and clearances of groups of nets"), "elec_classes", "rules", 1),
    "Fission180_ElecPcbDrc": _command(tr("DRC"), tr("Check the whole board against the rules"), "elec_erc", "drc"),
    "Fission180_ElecPcbErrors": _command(tr("Errors"), tr("The list of the last check"), "elec_errors", "show_errors"),
    "Fission180_ElecPcbStack": _command(tr("Layer Stack Manager"), tr("Two or four copper layers, and how thick everything is"), "elec_stack", "stack"),
    "Fission180_ElecPcbSelect": _command(tr("Select"), tr("Back to choosing with the pointer"), "select", "select"),
    "Fission180_ElecPcbInfo": _command(tr("Info"), tr("Everything about what is chosen"), "elec_info", "show_info"),
    "Fission180_ElecPcbShow": _command(tr("Show", about="find a part or a net and light it up"), tr("Find a part or a net by its name"), "elec_show", "show_by_name"),
    "Fission180_ElecPcbLayers": _command(tr("Display Layers"), tr("Which layers show, and in which colour"), "elec_layers", "show_layers"),
    "Fission180_ElecPcbBelow": _command(tr("View from Below"), tr("The board from the other side, as it lies on the table turned over"), "elec_below", "turn_over"),
}
