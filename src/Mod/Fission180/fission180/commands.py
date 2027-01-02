"""Fission 180's own commands plus the drop-down group commands."""

import re

import FreeCAD as App
import FreeCADGui as Gui

from . import busy, config, icon_path, log, registry, warn
from . import design_units
from . import i18n_qt
from . import pointer
from . import vr_beta  # (pure: its texts; FreeCAD and Qt only inside its functions)
from .i18n import Text, english, pair, shown, tr


def active_body():
    try:
        view = Gui.ActiveDocument.ActiveView
        return view.getActiveObject("pdbody")
    except Exception:
        return None


def find_body():
    """The active body; else a body of the active component (the one that was active
    there last, the selection's, or the oldest one), which is then made active (a
    reopened file has no active body). New work always goes into the active component:
    with no component in the design that is the whole document, as before."""
    from . import components

    doc = App.ActiveDocument
    if doc is None:
        return None
    body = active_body()
    later = None
    if body is not None and not _is_surface_body(body):
        if not not_made_yet(body):
            components.sync_part_slot(body)  # the active body's component is the active one
            return body
        if not _in_later_component(body):
            later = body  # used only when no body of its component exists at the marker
    component = components.active_component(doc)
    if body is None and component is None:
        # (beta 3 QA) a design opened again (no body active, the root the active component)
        # with a rebuild going on carries on in the rebuilt body, not in the root's first body
        try:
            from . import rebuild

            working = rebuild.working_body(doc)
        except Exception:
            working = None
        if working is not None and not not_made_yet(working):
            components.activate_body(working)
            return working
    candidates = []
    preferred = components.preferred_body(doc, component)
    if preferred is not None:
        candidates.append(preferred)
    for sel in Gui.Selection.getSelectionEx():
        parent = sel.Object.getParentGeoFeatureGroup()
        if parent is not None and parent.TypeId == "PartDesign::Body":
            candidates.append(parent)
        elif sel.Object.TypeId == "PartDesign::Body":
            candidates.append(sel.Object)
    candidates = [b for b in candidates if components.container_of(b) is component]
    candidates += components.bodies_in(doc, component)
    try:  # a used-up body (hidden: Combined into another, Tessellated) takes no new work
        from . import bodies

        used_up = bodies.consumed(doc)
        candidates = [b for b in candidates if b.Name not in used_up]
    except Exception:
        pass
    # A surface body never takes new sketches and solid features (Fusion has no such
    # thing: a solid extrude never joins a surface): they go to another body, or a new one.
    candidates = [b for b in candidates if not _is_surface_body(b)]
    # Fusion: a body whose steps all lie after the history marker does not exist there yet,
    # so a sketch made at the marker goes to a body that does (a Revolve or Join drawn
    # against the part then joins it, not the later body).
    made = [b for b in candidates if not not_made_yet(b)]
    if made:
        candidates = made
    elif later is not None:
        candidates = [later]
    if not candidates:
        return None
    components.activate_body(candidates[0])
    return candidates[0]


def nothing_to_use():
    """True when the design has nothing a feature tool could take: no sketch, no body with
    something in it and no other shape, in any component. An empty component that is active is no
    reason to refuse: a profile of any component in view is taken (Fusion). Revolve, Sweep, Loft
    and Pipe asked for a sketch there, with one in full view, and Extrude's dialog picked
    nothing (2026-12-21)."""
    doc = App.ActiveDocument
    return doc is None or not any(_usable(obj) for obj in doc.Objects)


def _usable(obj):
    """A sketch, a body with something in it (a new design has an empty one: Extrude, Revolve,
    Sweep... pressed first asked for clicks where there was nothing to click), a surface, an
    inserted part. A construction plane is none of them."""
    try:
        if obj.isDerivedFrom("Sketcher::SketchObject"):
            return True
        if obj.TypeId == "PartDesign::Body":
            return obj.BaseFeature is not None or any(
                o.isDerivedFrom("PartDesign::Feature") for o in obj.Group
            )
        if obj.isDerivedFrom("App::Link"):
            return obj.LinkedObject is not None
        if obj.isDerivedFrom("Part::Datum") or not obj.isDerivedFrom("Part::Feature"):
            return False
        return not obj.Shape.isNull()
    except Exception:
        return False


def nothing_there():
    """An open design with nothing in it a person could click: no body, sketch, surface, mesh or
    canvas."""
    try:
        doc = App.ActiveDocument
        return doc is not None and nothing_to_use() and not any(
            obj.isDerivedFrom("Mesh::Feature") or obj.isDerivedFrom("Image::ImagePlane")
            for obj in doc.Objects
        )
    except Exception as exc:
        warn("what is in the design: %s" % exc)
        return False


def not_made_yet(body):
    """True for a body that has solid steps but whose Tip is none of them: the history
    marker stands before its first step (timeline_ops.roll), so at the marker it does not
    exist. A new, empty body is made already (it takes the work it was made for). A copy
    made by a pattern of bodies does not exist while the marker stands before the pattern
    (timeline_ops hides it then)."""
    try:
        if getattr(body, "Fission180RolledHidden", False):
            return True
        if body.Tip is not None:
            return False
        return any(o.isDerivedFrom("PartDesign::Feature") for o in body.Group)
    except Exception:
        return False


def _in_later_component(body):
    """True for a body in a component made after the history marker (hidden by it)."""
    try:
        from . import timeline_ops

        return timeline_ops.hidden_by_marker(body)
    except Exception:
        return False


def _is_surface_body(body):
    """True for a body whose result is a surface (the SURFACE tools' bodies, surface.py)."""
    try:
        from . import surface

        return surface.is_surface_body(body)
    except Exception:
        return False


_FIRST = {"words": ""}


def first_words():
    """What to make before the command that is starting has anything to click ("" when there is
    something). Its dialog opens and waits, as every tool's, and says it in its message line."""
    words, _FIRST["words"] = _FIRST["words"], ""
    return words if words and nothing_there() else ""


_MAKE_A_SOLID = re.compile(r"make (?:one|a solid) first(?: \(Create Sketch, then Extrude\)|: Create Sketch, then Extrude)?", re.I)


def solid_words(msg):
    """"Make a solid first" is wrong where a body is in full view that is a mesh: a lattice, a scan.
    What to do instead, then; any other words as they are."""
    try:
        if not _MAKE_A_SOLID.search(msg):
            return msg
        from . import lattice, mesh

        found = mesh.mesh_bodies(App.ActiveDocument)
        if not found:
            return msg
        if any(mesh.is_step(obj) and mesh.kind(obj) == lattice.KIND for obj in found):
            instead = tr("The body here is a lattice, which is a mesh and no solid. Do this before the lattice: "
                         "drag the marker in the timeline to just before the Volumetric Lattice step.")
        else:
            instead = tr("The body here is a mesh and no solid. Use the tools of the MESH tab, or make a solid "
                         "of it with MESH > Convert Mesh.")
        whole = english(instead).rstrip(".")  # (`msg` has its own full stop)
        what = whole[0].lower() + whole[1:]
        said = _MAKE_A_SOLID.sub(lambda _found: what, msg)
        at = said.find(what)
        start = said[:at].strip("⚠ ")
        said = said if start else said[:at] + whole[0] + said[at + 1:]
        if not isinstance(instead, Text):
            return said
        return pair(said, ("⚠ " if said.startswith("⚠") else "") + shown(instead))
    except Exception as exc:
        warn("what a tool needs: %s" % exc)
        return msg


# The newest tell() message (an older one is not shown again), and (that message, what shows it): None once it is over
_TOLD = {"msg": None, "show": None}
AGAIN_MS = 250  # so long after tell() a message that something closed is shown once more


def preferred(name):
    """Fission 180's own version of a FreeCAD command when it exists (config.PREFERRED), else
    the command itself: Ctrl+S inside a dialog must run the same Save as the key does."""
    better = config.PREFERRED.get(name)
    try:
        if better and better in Gui.listCommands():
            return better
    except Exception:
        pass
    return name


def tell(msg):
    """A short message next to the mouse pointer (and in the log), for when a command
    cannot start: silence made it look like the keys and buttons were broken. In VR, where no
    tooltip is seen, the same words show in VR's message line (vr_messages wraps this function
    while VR runs). Its lengths are shown in the design's units."""
    msg = solid_words(msg)
    log(msg)
    msg = design_units.in_design_units(msg)
    try:
        from .compat import QtCore, QtGui, QtWidgets

        def show():
            QtWidgets.QToolTip.showText(pointer.global_pos(), msg, Gui.getMainWindow())

        def again():
            if _TOLD["msg"] is msg:
                tell_again()

        _TOLD["msg"], _TOLD["show"] = msg, (msg, show)
        show()
        # A command picked from a ribbon menu (CREATE > Sweep) runs while the menu closes; the
        # main window becoming active again then hid the tip at once, so the reason was never
        # seen. It is shown again a moment later.
        QtCore.QTimer.singleShot(AGAIN_MS, again)
    except Exception:
        pass


def tell_again():
    """The newest message is back at the pointer when something else closed it. (Another text put into _TOLD meanwhile
    is the newest: the older one stays away.)"""
    try:
        from .compat import QtWidgets

        said, show = _TOLD["show"] or (None, None)
        if show is not None and said is _TOLD["msg"] and not QtWidgets.QToolTip.isVisible():
            show()
    except Exception:
        pass


def tell_before_restart(msg):
    """tell(), where a drawing tool is about to start again (the Undo of a shape that was refused; the timer for it is
    there already). The tool's number field takes the focus with the events after that, and Qt closes a note when the
    focus moves. In a big design or on a busy computer that comes later than tell() looks at its note, and nobody saw
    why nothing was drawn. The note is shown again once the tool has the focus: two turns of the event loop from here.
    Not when the person went on meanwhile (a click, a key). To be called from a timer, not while one is handled."""
    _TOLD["show"] = None  # (an older one)
    tell(msg)
    try:
        from .compat import QtCore, QtWidgets

        app = QtWidgets.QApplication.instance()
        watch = _went_on_watch()
        app.installEventFilter(watch)

        def back():
            tell_again()
            QtCore.QTimer.singleShot(AGAIN_MS, lambda: app.removeEventFilter(watch))  # (tell() has looked by then)

        QtCore.QTimer.singleShot(0, lambda: QtCore.QTimer.singleShot(0, back))
    except Exception:
        pass


_WATCH = [None]  # the class of _went_on_watch(), made once


def _went_on_watch():
    """An event filter: the first click or key ends the message, so that nothing shows it again."""
    if _WATCH[0] is None:
        from .compat import QtCore

        class WentOn(QtCore.QObject):
            person = (
                QtCore.QEvent.MouseButtonPress,
                QtCore.QEvent.MouseButtonDblClick,
                QtCore.QEvent.ShortcutOverride,
                QtCore.QEvent.KeyPress,
            )

            def eventFilter(self, _obj, event):
                try:
                    if event.type() in self.person:
                        _TOLD["show"] = None
                except Exception:
                    pass
                return False

        _WATCH[0] = WentOn
    return _WATCH[0]()


def hush():
    """tell()'s message goes, and does not come back: a dialog that opens would lie under it."""
    _TOLD["msg"] = _TOLD["show"] = None
    try:
        from .compat import QtWidgets

        QtWidgets.QToolTip.hideText()
    except Exception:
        pass


def leave_edit():
    """Finish the edit in progress. A sketch is closed with FreeCAD's own Finish Sketch,
    which first stops the active drawing tool: a plain resetEdit() with a tool still
    running crashes FreeCAD 1.1 (SketcherGui solver update on a closing view). False when
    the person stopped the computing of what is made from the sketch."""
    gdoc = Gui.ActiveDocument
    if gdoc is None or gdoc.getInEdit() is None:
        return True
    obj = gdoc.getInEdit().Object
    sketch = obj if obj is not None and obj.TypeId == "Sketcher::SketchObject" else None
    from .preview import keys_wait

    with keys_wait():  # (F6 pressed right after Finish Sketch was thrown away)
        return _leave(gdoc, sketch)


def _leave(gdoc, sketch):
    if sketch is None:
        gdoc.resetEdit()
        if App.ActiveDocument is not None:
            App.ActiveDocument.recompute()
        return True
    from . import sketch_put_back, view_fit

    try:
        from . import sketch_mode

        session = sketch_mode.current()
        if session is not None:
            # A value typed in the dimension box is set before the sketch closes (and is
            # recomputed with it), whatever closes the sketch: a ribbon command, Finish.
            session.close_editor(commit=True)
    except Exception as exc:
        warn("dimension box: %s" % exc)
    whole = sketch_put_back.finish(sketch)
    with sketch_put_back.left_waiting(sketch.Document, stopped=not whole):
        Gui.runCommand("Sketcher_LeaveSketch")
        if App.ActiveDocument is not None:
            App.ActiveDocument.recompute()
    view_fit.after_sketch(sketch)
    return whole


def finish_open_dialog():
    """Fusion: starting a command ends the one in progress. Fission 180 dialogs are
    finished (OK, or Cancel if OK is not possible) and a sketch being edited is
    closed, also one of a design behind the one in front. Returns True when nothing is open
    any more."""
    from . import behind

    done = behind.in_its_design(_finish_open_dialog)
    behind.follow()  # (the panel, hidden with a sketch left behind, shows again)
    return done


def _finish_open_dialog():
    if not Gui.Control.activeDialog():
        try:  # (wave 7, components-2) a command without a dialog left a body of another
            # component as the active body: the active component's own body takes new work
            from . import components

            components.settle_active(App.ActiveDocument)
        except Exception as exc:
            warn("active body: %s" % exc)
        return True
    from . import taskui

    current = taskui.current()
    try:
        if current is not None:
            current.finish()
        elif Gui.ActiveDocument is not None and Gui.ActiveDocument.getInEdit() is not None:
            leave_edit()
        elif not taskui.press_dialog_button("accept"):
            # a panel of FreeCAD's own (a datum plane, a coordinate system): its OK, else its
            # Cancel, like a Fission 180 dialog's finish()
            taskui.press_dialog_button("reject")
    except Exception as exc:
        warn("could not close the open dialog: %s" % exc)
    try:  # a design without history: the finished command's bake, before the next one starts
        from . import direct_ui

        direct_ui.flush_deferred()
    except Exception as exc:
        warn("could not finish the change: %s" % exc)
    if Gui.Control.activeDialog():
        tell(tr("Finish the open command first (OK or Cancel in the panel on the right)."))
        return False
    return True


def after_positions(start_it):
    """A command whose result depends on where the components stand (Create Sketch, a
    construction plane, Combine...): with components moved since the last captured position,
    Fusion asks first whether to keep them there (Capture Position) or put them back;
    `start_it()` runs then. Nothing moved, or no history kept: it runs at once."""
    doc = App.ActiveDocument
    try:
        from . import joints_ui

        if doc is not None and joints_ui.needs_capture(doc):
            joints_ui.position_prompt(doc, start_it)
            return
    except Exception as exc:
        warn("Capture Position: %s" % exc)
    start_it()


def start_after_positions(start_it, *args):
    """after_positions for a command that opens a dialog: the open one is finished first (the
    question is about where things stand then)."""
    if finish_open_dialog():
        after_positions(lambda: start_it(*args))


def _is_sketch_command(name):
    return name.startswith("Sketcher_") or name.startswith("Fission180_Sketch")


def _in_sketch():
    try:
        gdoc = Gui.ActiveDocument
        edit = gdoc.getInEdit() if gdoc is not None else None
        return edit is not None and edit.Object.TypeId == "Sketcher::SketchObject"
    except Exception:
        return False


def _active(cmd):
    try:
        return bool(cmd.isActive()) if hasattr(cmd, "isActive") else True
    except Exception:
        return True


# Sketch commands that work with the running tool (FreeCAD's construction mode switches the
# tool being drawn to construction lines)
KEEPS_SKETCH_TOOL = (
    "Sketcher_ToggleConstruction",
    "Fission180_SketchToggleConstruction",
    # (wave 7, sketch-c) the right-click menu while a dimension is being placed: the
    # running Sketch Dimension keeps its picks and turns the dimension
    "Fission180_SketchDimensionAligned",
    "Fission180_SketchDimensionHorizontal",
    "Fission180_SketchDimensionVertical",
    "Fission180_Sketch3DDimensionX",
    "Fission180_Sketch3DDimensionY",
    "Fission180_Sketch3DDimensionZ",
)


NOTHING_TO = {"Std_Undo": tr("Nothing to undo."), "Std_Redo": tr("Nothing to redo.")}


def _own_tool_running(session, name):
    """The command's own Fission 180 tool runs already: the command decides what a second
    press does (O again ends Offset, M again keeps Move/Copy with its picks), so it is not
    stopped first."""
    tool = getattr(session, "tool", None)
    return (
        tool is not None
        and bool(getattr(tool, "active", False))
        and getattr(tool, "command", "") == name
    )


def _would_ask(name):
    """FreeCAD's own command started while a command panel is open (not a sketch being
    edited): FreeCAD would ask whether to close that panel. Fission 180's commands end it
    themselves (finish_open_dialog); view and edit commands (Std_) work beside it."""
    if name.startswith(("Std_", "Fission180_")) or _in_sketch():
        return False
    try:
        return bool(Gui.Control.activeDialog())
    except Exception:
        return False


def _undo_takes_click():
    """Undo with a shape half drawn in a sketch: that shape goes, not the one before it
    (sketch_mode.take_back_click)."""
    try:
        from . import sketch_mode

        session = sketch_mode.current()
        return session is not None and session.take_back_click()
    except Exception as exc:
        warn("undo: %s" % exc)
        return False


def _undo_would_leave_sketch():
    """Ctrl+Z in an open sketch with nothing of this sketch left to take back: said, and not
    run. Before, the step that made the sketch was undone and brought back at once
    (sketch_mode._back_into_sketch, still there for an Undo that comes another way): the sketch
    closed and opened again, and one on another component's face filled the Report view with
    errors, its Reference being gone while FreeCAD closed it."""
    try:
        from . import sketch_mode

        session = sketch_mode.current()
        if session is None or session.closed or session.undo_steps > 0:
            return False
        doc = session.doc
        if App.ActiveDocument is None or doc.Name != App.ActiveDocument.Name:
            return False  # (another design is in front: its own steps)
        if not doc.UndoCount:
            return False
        if doc.HasPendingTransaction and tuple(doc.UndoNames) != session._undo_names:
            return False  # (a step begun in this sketch; its own "Create Sketch" may be open yet)
        tell(sketch_mode.NO_MORE_UNDO)
        return True
    except Exception as exc:
        warn("undo: %s" % exc)
        return False


# FreeCAD's own commands that stop with windows of their own ("Active Body Required", "There is
# no active body") when no body is the active one: a new design, a base feature
NEEDS_BODY = ("PartDesign_CoordinateSystem",)


def _body_for(name):
    """The body such a command puts its result in, made active (and made, in an empty design),
    after what is open has ended. A body made for it goes again when the command is cancelled.
    False when there is still something open that cannot end."""
    try:
        if Gui.Control.activeDialog() and not finish_open_dialog():
            return False
        if _in_sketch():
            leave_edit()
        body = ensure_body()
        if body is None:
            return True  # (FreeCAD says why)
        made = _MADE_BODY.get(body.Document.Name)
        if made:
            _drop_body_after_edit(body.Document.Name)
    except Exception as exc:
        warn("a body for %s: %s" % (name, exc))
    return True


def _drop_body_after_edit(doc_name):
    """Once FreeCAD's dialog (opened just after this) has closed: the body made for it goes when
    nothing was put in it."""
    from .compat import QtCore
    from .edit_rollback import _EditEndWatch

    state = {"over": False}

    def look():
        if state["over"] or Gui.Control.activeDialog():
            return
        state["over"] = True
        watch.remove()
        if doc_name in App.listDocuments():
            drop_made_body(App.getDocument(doc_name))

    watch = _EditEndWatch(lambda: QtCore.QTimer.singleShot(0, begun))
    first = {"seen": False}

    def begun():  # (what happens while the command still starts does not count)
        if first["seen"]:
            look()

    def started():
        first["seen"] = True
        look()

    QtCore.QTimer.singleShot(0, started)


def make_way_for(name):
    """Fusion: any command replaces the one running. FreeCAD's own commands refuse to start
    while another command's panel is open (or, in a sketch, while a drawing tool runs), and a
    click on them did nothing at all (Luca 2026-11-09: "Selecting other tools while having a
    tool already selected sometimes does not work ... FIX IT"). So before a command that
    cannot start now: a sketch tool stops (as Esc); a command panel is finished (OK, or
    Cancel when OK is not possible); a sketch is finished when the command is not a sketch
    command (Fusion finishes the sketch for Extrude too). Returns True when the command can
    start; else tells why not."""
    from .compat import QtWidgets
    from . import beside_tool, search_core

    if name in search_core.NEVER_ASK:
        # FreeCAD crashes when it only asks this one whether it can run (search_core)
        tell(tr("{command} is a FreeCAD command that cannot run in Fission 180.", command=name))
        log("command %s not run: FreeCAD would crash" % name)
        return False
    try:
        cmd = Gui.Command.get(name)
    except Exception:
        cmd = None
    if cmd is None:
        return True
    if _on_home(cmd, name):
        return False
    try:  # the FORM workspace has its own tools (form_ui)
        from . import form_ui

        if form_ui.refuses(name):
            return False
    except Exception as exc:
        warn("%s in the FORM workspace: %s" % (name, exc))
    from . import behind, recent

    if behind.left_open() and name not in recent.NOT_REPEATABLE:
        # closed before the command runs: inside it FreeCAD keeps Finish Sketch's step open,
        # and Cancel then took it back with the command's own
        if not finish_open_dialog():
            return False
    if not _in_sketch() and sketch_draws(name) and _design_in_front():
        return _draw_in_new_sketch(name, _label_of(cmd, name))
    _FIRST["words"] = search_core.NEEDS_FIRST.get(name, "") if nothing_there() else ""
    if name in NEEDS_BODY and not _body_for(name):
        return False
    if name == "Std_AddonMgr":
        from . import scripts_ui

        if not scripts_ui.addon_manager_allowed():  # (Fission 180's own question, once)
            return False
    if name in NOTHING_TO:
        # (wave 7, modify-c) Undo / Redo with a command's dialog open: the dialog takes it
        # (Undo cancels the command, as the Ctrl+Z key does); FreeCAD's Undo must not run
        # under the open dialog (preview.dialog_takes; the book parity report's bug 18)
        try:
            from . import preview

            if preview.dialog_takes(name):
                if name == "Std_Redo":
                    tell(tr("Nothing to redo while a command is open: finish or cancel it first."))
                return False
        except Exception as exc:
            warn("%s with a dialog open: %s" % (name, exc))
    if name == "Std_Undo" and (_undo_takes_click() or _undo_would_leave_sketch()):
        return False
    if name == "Std_Undo":
        from . import workspace_switch

        if workspace_switch.undo_is_the_designs():
            return False
    if name in NOTHING_TO and not _active(cmd):
        # (wave 7, sketch-a) Undo or Redo with nothing to take back or bring back: it never
        # ends what is open to "make way". Ctrl+Y pressed once too often inside a sketch
        # finished the sketch (the book parity report: "Redo doesn't reopen it")
        tell(NOTHING_TO[name])
        return False
    if _in_sketch() and name not in KEEPS_SKETCH_TOOL and not beside_tool.stays(name):
        # any command replaces the running tool, Fission 180's own (Line, Fillet...) too:
        # FreeCAD's Rectangle started from the ribbon left Fission 180's Line chain or Fillet
        # running under it, both taking the clicks (tool switch probe, 26 of 206 switches);
        # Measure is ended by all of them, and ends all of them (beside_tool)
        try:
            from . import measure_ui, sketch_mode

            session = sketch_mode.current()
            if session is not None and not _own_tool_running(session, name):
                if _is_sketch_command(name):
                    session.give_way()
                else:  # (Extrude with a spline being drawn: the spline is made, as by Finish Sketch)
                    session.make_way()
            if name not in measure_ui.COMMANDS:  # (I again: a new measurement)
                measure_ui.end_in_sketch()
        except Exception as exc:
            warn("starting %s: %s" % (name, exc))
    if _active(cmd):
        if name in beside_tool.ENDS_PANEL and not _in_sketch() and not finish_open_dialog():
            return False
        if _would_ask(name):
            # FreeCAD's own panel command (a coordinate system, a datum) "can start", then
            # stops at FreeCAD's "A dialog is already open in the task panel" question
            # (seen in the tool switch probe): the open one finishes first
            finish_open_dialog()
            QtWidgets.QApplication.processEvents()
        return True
    try:
        if _in_sketch():
            from . import sketch_mode

            session = sketch_mode.current()
            if session is not None:
                session.give_way()
            QtWidgets.QApplication.processEvents()
            if _active(cmd):
                return True
            if _is_sketch_command(name):
                return _cannot(cmd, name)
            leave_edit()
            QtWidgets.QApplication.processEvents()
            if _active(cmd):
                return True
        if Gui.Control.activeDialog():
            finish_open_dialog()
            QtWidgets.QApplication.processEvents()
    except Exception as exc:
        warn("starting %s: %s" % (name, exc))
    if _active(cmd):
        return True
    return _cannot(cmd, name)


def _label_of(cmd, name):
    try:
        return i18n_qt.menu_text(name, cmd.getInfo().get("menuText") or name).replace("&", "")
    except Exception:
        return name


def _on_home(cmd, name):
    """The Home tab is in front: a command that works on a design has none to work on there. A
    key (or the command search) reached the design open behind Home: E put Extrude's dialog over
    Home, Ctrl+Z took back a step of a design nobody saw. Never raises."""
    try:
        from . import home_commands, home_ui

        if not home_commands.needs_design(name) or not home_ui.is_active():
            return False
    except Exception as exc:
        warn("on Home: %s" % exc)
        return False
    tell(tr("{command} works in a design: open one, or click New design.", command=_label_of(cmd, name)))
    return True


def _cannot(cmd, name):
    say_why_not(name, _label_of(cmd, name))
    log("command %s is not available now" % name)
    return False


def say_why_not(name, label, note=""):
    """Says why `name` (shown as `label`; `note`: its menu entry's) cannot start now. `name` is
    None for an entry whose command this copy does not have."""
    if not name:
        tell(tr("{command} is not part of this copy of Fission 180.", command=label))
        return
    from . import search_core

    never = search_core.why_never(name)
    if never:
        tell(tr("{command} cannot start now. {why}", command=label, why=never))
    elif App.ActiveDocument is None:
        tell(tr("{command} works in a design: open one, or click New design.", command=label))
    elif _is_sketch_command(name) and not _in_sketch():
        tell(tr("{command} works inside a sketch: click Create Sketch (or edit a sketch) first.", command=label))
    else:
        from . import search_ui

        why = search_core.why_greyed(name, note, search_ui._facts())
        tell(tr("{command} cannot start now. {why}", command=label, why=why))


def _design_in_front():
    """A design's 3D view is in front, in the DESIGN workspace: a sketch can start there."""
    try:
        from . import workspace_switch

        gdoc = Gui.ActiveDocument
        view = gdoc.ActiveView if gdoc is not None else None
        return hasattr(view, "getCamera") and workspace_switch.current() == "design"
    except Exception:
        return False


def sketch_draws(name):
    """True for the tools that draw a new curve (Line, the rectangles, circles, arcs...): the
    ones Fusion starts from the design too."""
    if not _is_sketch_command(name):
        return False
    from . import ribbon_config as cfg

    for entry in cfg.SKETCH_CREATE["items"]:
        if entry is cfg.SEP:
            continue
        inner = entry.get("submenu") or [entry]
        for one in cfg.iter_items(inner):
            if one["label"] in ("Text", "Mirror"):  # (Text brings its own way in)
                return False
            if name in cfg.command_names(one["command"]):
                return True
    return False


def _draw_in_new_sketch(name, label):
    """L, C, R... with no sketch open: Create Sketch first (a plane or face to click, or the
    flat face that is selected), then the tool starts in the new sketch (Autodesk's blog on
    keyboard shortcuts: a sketch key pressed in the modeling environment starts a new sketch and
    brings up its command). Returns False: the command itself starts later."""
    from . import sketch_ui

    def then(sketch):
        _when_sketching(sketch, lambda: _start_drawing(name, label))

    if finish_open_dialog():
        after_positions(lambda: sketch_ui.start(then))
    return False


def _when_sketching(sketch, run, tries=600):
    """Run once the sketch is open and Fission 180's sketch mode has it (a moment after)."""
    from . import sketch_mode
    from .compat import QtCore

    def look():
        try:
            session = sketch_mode.current()
            if session is not None and session.sketch is sketch and _in_sketch():
                run()
            elif tries > 0 and sketch.Document is not None:
                _when_sketching(sketch, run, tries - 1)
        except ReferenceError:
            pass  # (the design was closed meanwhile)
        except Exception as exc:
            warn("the drawing tool did not start: %s" % exc)

    QtCore.QTimer.singleShot(30, look)


def _start_drawing(name, label):
    from . import recent

    if not make_way_for(name):
        return
    recent.record(name, label)
    Gui.runCommand(name)


def ensure_body():
    """Make sure a document and an active PartDesign body exist, like Fusion
    quietly creating a component. Returns the body or None."""
    from . import components

    if App.ActiveDocument is None:
        App.newDocument("Design")
    doc = App.ActiveDocument
    body = find_body()
    if body is not None:
        _MADE_BODY.pop(doc.Name, None)  # an existing body: nothing to take back on Cancel
        return body
    component = components.active_component(doc)  # the new body goes in here
    # (wave 7, replay-d) FreeCAD's Body command takes a selected feature as the new body's
    # base, and a PartDesign feature selected there stopped everything with its modal "Bad
    # base feature: A body cannot be based on a Part Design feature" (the Hot End's Offset
    # Plane, a new component active): it runs with nothing selected, the selection is put
    # back for the command that asked (Create Sketch reads it afterwards)
    held = _hold_selection()
    steps = doc.UndoCount
    try:
        Gui.runCommand("PartDesign_Body")
        body = active_body()
    except Exception:
        body = None
    finally:
        if held:
            _give_back_selection(held)
        else:
            # (FreeCAD selects the body it makes: Delete in a new design took it away)
            Gui.Selection.clearSelection()
    if body is None:
        body = doc.addObject("PartDesign::Body", "Body")
        doc.recompute()
    try:
        # FreeCAD's Body command uses its own "part" slot, which can lag behind the active
        # component (a body-less component was just activated): put the body where it goes.
        # Bodies are numbered per component from the first one on, like Fusion (Body1,
        # Body2 ...), at the root too (wave 7: the first body was FreeCAD's "Body" while
        # Box made "Body1": the book report's "inconsistent").
        if component is not None or components.container_of(body) is not None:
            components.place(body, component, keep_position=False)  # a new, empty body
        body.Label = components.body_label_in(doc, component, exclude=body)
    except Exception as exc:
        warn("could not place the new body: %s" % exc)
    components.activate_body(body)
    try:  # (wave 7, components-2) for drop_made_body: the body, and the undo step it is in
        active = App.getActiveTransaction()
        step = active[0] if active else ""
        if not step and doc.UndoCount > steps:
            step = doc.UndoNames[0]  # (run from the ribbon FreeCAD closed the step at once)
        _MADE_BODY[doc.Name] = (body.Name, step)
    except Exception:
        pass
    return body


def _hold_selection():
    """The selection as FreeCAD keeps it (whole paths from the top), then cleared."""
    held = []
    try:
        for sel in Gui.Selection.getSelectionEx("", 0):
            subs = list(sel.SubElementNames) or [""]
            held.append((sel.DocumentName, sel.ObjectName, subs))
        if held:
            Gui.Selection.clearSelection()
    except Exception as exc:
        warn("could not set the selection aside: %s" % exc)
    return held


def _give_back_selection(held):
    for doc_name, obj_name, subs in held:
        for sub in subs:
            try:
                Gui.Selection.addSelection(doc_name, obj_name, sub)
            except Exception:
                pass


_MADE_BODY = {}  # design name -> (name of the body ensure_body() made, its undo step's name)


def keep_made_body(doc=None):
    """The command that asked ensure_body() for a body was finished: the body is its."""
    doc = doc or App.ActiveDocument
    if doc is not None:
        _MADE_BODY.pop(doc.Name, None)


def drop_unused_made_body(doc=None):
    """A command that asked ensure_body() for a body is being OK'd without putting anything
    in it (Section Analysis needs a body only to show the origin squares): the empty body
    goes, inside the command's own undo step, which is still open. (wave 7, replay-d) The
    body's step "Add a Body" was still open when the dialog opened its own, so FreeCAD made
    them one step; the dialog's close then saw no new step, took the command for a
    cancelled one and undid the step: the section went with the body (the Fire Piston's
    Section Analysis with the design's row active). True when the body went."""
    from . import components

    doc = doc or App.ActiveDocument
    if doc is None:
        return False
    made = _MADE_BODY.get(doc.Name)
    if not made:
        return False
    try:
        body = doc.getObject(made[0])
        if body is None or not components.is_unused(body):
            return False
        if not (doc.HasPendingTransaction or App.getActiveTransaction()):
            return False  # no open step to take it away in: drop_made_body's way then
        _MADE_BODY.pop(doc.Name, None)
        name = body.Name
        body.removeObjectsFromDocument()
        doc.removeObject(name)
        log("the empty body made for the command is gone again")
        return True
    except Exception as exc:
        warn("could not take the unused body away: %s" % exc)
    return False


def drop_made_body(doc=None):
    """The command that asked ensure_body() for a body was CANCELLED (Create Sketch's plane
    picker closed with Esc, a CONSTRUCT or Insert dialog cancelled): the body it made must
    not exist afterwards, and no undo step may stay open (wave 7, components-2).

    FreeCAD's Body command leaves its step "Add a Body" open when it is run from inside
    another command; nothing closed it when the plane picker was cancelled, so an empty
    body and a pending undo step stayed behind (the next change anywhere was recorded as
    "Add a Body"). Now: the open step is aborted (the body goes with it, nothing is left
    to undo or redo); when a dialog's own step closed it meanwhile, it is taken back while
    it is still the newest step. A body something was put in stays. True when the body
    went."""
    from . import components

    doc = doc or App.ActiveDocument
    if doc is None:
        return False
    made = _MADE_BODY.pop(doc.Name, None)
    if not made:
        return False
    name, step = made
    try:
        body = doc.getObject(name)
        if body is None or not components.is_unused(body):
            return False
        if doc.HasPendingTransaction:
            doc.abortTransaction()
            App.closeActiveTransaction(True)
            if doc.getObject(name) is None:
                log("the body made for the cancelled command is gone again")
                return True
        names = list(getattr(doc, "UndoNames", []) or [])
        if step and names[:1] == [step]:
            doc.undo()
            if doc.getObject(name) is None:
                log("the body made for the cancelled command is gone again")
                return True
    except Exception as exc:
        warn("could not take the unused body away: %s" % exc)
    return False


class _Command:
    title = ""
    tip = ""
    icon = ""

    def GetResources(self):
        res = {"MenuText": self.title, "ToolTip": self.tip}
        if self.icon:
            res["Pixmap"] = icon_path(self.icon)
        return res

    def IsActive(self):
        return True


class NewDesign(_Command):
    title = tr("New Design")
    tip = tr("Start a design: creates a document and a body if needed")
    icon = "design.svg"

    def Activated(self):
        ensure_body()


class NewSketch(_Command):
    title = tr("Create Sketch")
    tip = tr("Create a sketch: click an origin plane or a flat face (creates a body if needed)")
    icon = "sketch.svg"

    def Activated(self):
        try:
            from . import sketch_ui

            if finish_open_dialog():
                after_positions(sketch_ui.start)
        except Exception as exc:
            warn("Create Sketch failed to start: %s" % exc)


class CommandSearch(_Command):
    title = tr("Search Commands")
    tip = tr("Find and run any command by name")
    icon = "search.svg"

    def Activated(self):
        from . import search_ui

        search_ui.show()


class ToggleTimeline(_Command):
    title = tr("Toggle Timeline")
    tip = tr("Show or hide the feature timeline")
    icon = "timeline.svg"

    def Activated(self):
        from . import timeline_ui

        timeline_ui.toggle()


class ResetShortcuts(_Command):
    title = tr("Restore Original Shortcuts")
    tip = tr("Undo the Fusion-style shortcut map")

    def Activated(self):
        from . import shortcuts

        shortcuts.restore()


class Diagnostics(_Command):
    title = tr("Diagnostics")
    tip = tr("Show versions and any commands Fission 180 could not find")

    def Activated(self):
        from . import diagnostics

        diagnostics.show()


class VR(_Command):
    """VR (beta): the design in front goes into the VR headset, or back out (the same as the View
    workspace's VR button). VR is a mode of its own: it keeps running in any workspace until this
    command, Close VR in its menu, or the headset ends it. The first start shows what the beta
    means first (vr_beta)."""

    title = vr_beta.LABEL  # "VR (beta)"
    tip = vr_beta.TIP
    icon = "ui/workspace_view.svg"

    def IsActive(self):
        try:
            from . import vr_view

            return vr_view.available()
        except Exception:
            return False

    def Activated(self):
        try:
            from . import vr_view

            vr_beta.start(vr_view.toggle)
        except Exception as exc:
            warn("VR: %s" % exc)


class GroupCommand:
    """A toolbar drop-down that holds several existing commands."""

    def __init__(self, title, tip, commands):
        self._title = title
        self._tip = tip
        self._commands = list(commands)

    def GetCommands(self):
        return tuple(self._commands)

    def GetDefaultCommand(self):
        return 0

    def GetResources(self):
        return {"MenuText": self._title, "ToolTip": self._tip}

    def Activated(self, index=0):
        Gui.runCommand(self._commands[index])

    def IsActive(self):
        return True


FORGE_COMMANDS = {
    "Fission180_NewDesign": NewDesign,
    "Fission180_NewSketch": NewSketch,
    "Fission180_CommandSearch": CommandSearch,
    "Fission180_ToggleTimeline": ToggleTimeline,
    "Fission180_ResetShortcuts": ResetShortcuts,
    "Fission180_Diagnostics": Diagnostics,
    "Fission180_VR": VR,
}


def _feature_commands():
    """Commands implemented in their own modules (imported lazily: they need the GUI).

    Every fission180/*_ui.py module that defines a module-level
    COMMANDS = {"Fission180_Name": CommandClass, ...} (and optionally EDITORS) is registered
    automatically, so a new feature only adds its own file. Each module is loaded on its
    own: one that fails to import is reported and skipped, it never takes the other
    commands down with it."""
    import importlib
    import os

    from . import taskui

    # Older modules that expose their commands differently.
    legacy = {
        "extrude_ui": lambda m: {"Fission180_Extrude": m.ExtrudeCommand},
        "presspull_ui": lambda m: {"Fission180_PressPull": m.PressPullCommand},
        "parameters_ui": lambda m: {"Fission180_ChangeParameters": m.ChangeParametersCommand},
        "construct_ui": lambda m: m.command_classes(),
    }
    found = {}
    here = os.path.dirname(os.path.abspath(__file__))
    for filename in sorted(os.listdir(here)):
        if not filename.endswith("_ui.py"):
            continue
        name = filename[:-3]
        try:
            module = importlib.import_module("." + name, __package__)
            if name in legacy:
                found.update(legacy[name](module))
            found.update(getattr(module, "COMMANDS", {}))
            taskui.EDITORS.update(getattr(module, "EDITORS", {}))
            taskui.MENU_EXTRAS.update(getattr(module, "MENU_EXTRAS", {}))
        except Exception as exc:
            warn("could not load %s: %s" % (filename, exc))
    return found


def _said(command):
    """command.Activated, with its name on the "it is working" line while it runs (busy.py)."""
    run = command.Activated

    def activated(*args):
        try:
            resources = getattr(command, "fission180_resources", command.GetResources)  # (i18n_qt: the Texts)
            title = getattr(command, "title", "") or resources().get("MenuText", "")  # no-tr
        except Exception:
            title = ""
        with busy.command(title):
            return run(*args)

    return activated


def register_all():
    commands = dict(FORGE_COMMANDS)
    try:
        commands.update(_feature_commands())
    except Exception as exc:
        warn("could not load feature commands: %s" % exc)
    for name, cls in commands.items():
        try:
            command = cls()
            command.Activated = _said(command)  # (also from a menu, a key or the marking menu)
            Gui.addCommand(name, command)
        except Exception as exc:
            warn("could not register %s: %s" % (name, exc))


def resolve_groups(available):
    """Resolve every group to the commands that exist. {group_id: [names]}"""
    groups = {}
    for group_id, spec in config.GROUPS.items():
        found, missing = registry.resolve_many(spec["commands"], available)
        registry.MISSING.extend(missing)
        groups[group_id] = found
    return groups


def register_groups(groups):
    for group_id, found in groups.items():
        if not found:
            continue
        spec = config.GROUPS[group_id]
        try:
            Gui.addCommand(group_id, GroupCommand(spec["title"], spec["tip"], found))
        except Exception as exc:
            warn("could not register group %s: %s" % (group_id, exc))
