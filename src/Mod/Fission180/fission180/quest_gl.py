# SPDX-License-Identifier: LGPL-2.1-or-later
"""One OpenGL context on the Quest: only VR's may draw Coin (Quest mode's part of the
Quest-native plan's section 2b "One GL context only"; docs/fission180/quest-native/gl-audit.md
risk 2, qt-on-quest.md 5; what was found and done: docs/fission180/quest-native/quest-mode.md
section 11). quest_mode.py calls in; on a PC nothing here ever runs.

Why: on the Quest, gl4es turns Coin's and FreeCAD's desktop OpenGL into OpenGL ES and keeps ONE
global state for the whole program. Coin drawing in a second OpenGL context (an off-screen
picture, a self-test, the desktop 3D view's own) disturbs that state under VR's feet. So on the
Quest:

- FreeCAD's save thumbnail is off (its preference Document/SaveThumbnail: on every save
  Gui::Document::Save -> Thumbnail::SaveDocFile -> View3DInventorViewer::imageFromFramebuffer
  draws the design in the context current then: on a PC the 3D view's own, in Quest mode some
  other one, as the 3D view never made its own; src/Gui/Thumbnail.cpp:99,
  src/Gui/Document.cpp:1880; measured: quest-mode.md section 11): at_init, before any design
  is opened;
- what makes a context of its own or has Coin draw off screen is turned off with a plain
  sentence (quest_mode_core.no_pictures), or reads through VR's own context:
  Capture Image (capture_ui.save / show), the AI's screenshot (bridge.GuiHost.screenshot; the
  AI's render tool takes its software renderer when it may choose: "auto"), Export Everything's
  picture (export.export_everything gets no picture function: the other files are written),
  Publish Video (animation_video.check refuses), a simulation's animation and its report's
  pictures (simulation_results_panels), the Neon rim-light self-test (neon_shader.check answers
  "not tried": Hologram is the flat see-through look) and the Neon self-check
  (neon_selfcheck.run / gpu_string), the report's OpenGL line (report_ui: read through VR's
  context). Every such place in Fission's Python is listed in quest_mode_core.GL_SITES, and a
  unit test finds them all in the source;
- a guard: an SoCallback at the end of each design's scene (each 3D view's scene graph, which
  VR draws too) sees every picture Coin draws of a design and the OpenGL context it draws in;
  one drawn in a context that is not VR's gives one "[Fission 180]" log line
  (quest_mode_core.CoinWatch). It sees what FreeCAD's own C++ draws of a design too (its
  screenshot command, a TechDraw view of the 3D view, the 3D view if it ever drew). It cannot see
  a scene of its own that FreeCAD draws off screen: MeshGui's 3MF thumbnail
  (src/Mod/Mesh/Gui/ThumbnailExtension.cpp:88, on every 3MF export) is not registered on Android
  (core-patches.md #26: 3MF files are written without that picture there); MeshGui's
  visible-facets pick (src/Mod/Mesh/Gui/ViewProvider.cpp:1559) still needs a FreeCAD patch on
  Android (quest-mode.md section 11).

The modules are wrapped when they are imported (quest_mode_core.AfterImport): nothing is
loaded early for this (start-up memory). Every wrapper keeps the original as __wrapped__.
Never lets an exception out of a hook, a wrapper's own work or the guard's callback.
"""

import sys

from . import log, warn
from . import quest_mode_core as core
from .i18n import tr

THUMBNAIL = ("User parameter:BaseApp/Preferences/Document", "SaveThumbnail")  # no-tr
# FLAT HOOK (fission180/flat_mode.py sets it on a phone or tablet): a function() -> the one
# QOpenGLContext Coin may draw in (the flat screen's); None: VR's (the Quest)
ALLOWED_CONTEXT = None
GUARD_NODE = "Fission180QuestGlGuard"

STATE = {
    "thumbnail_was": None,  # the preference before Quest mode turned it off
    "wrapped": [],  # "module:function" wrapped
    "missing": [],  # what could not be wrapped (renamed?)
    "refused": {},  # what -> times refused / turned off
    "told": set(),
    "finder": None,  # the AfterImport finder in sys.meta_path
    "scenes": {},  # scene address -> the guard's SoCallback node
    "watch": core.CoinWatch(),
    "calls": 0,  # the guard's callback: every action through a design's scene
    "vr_reads": 0,  # OpenGL strings read through VR's context
    "box": None,  # the last message box shown (Capture Image's refusal)
    "warned": set(),
}


def _warn_once(what, exc):
    key = "%s: %s" % (what, exc)
    if key in STATE["warned"]:
        return
    STATE["warned"].add(key)
    warn("Quest mode (one OpenGL context): %s" % key)


def _refused(what, tell_once=True):
    """Counts a refusal; logs its sentence the first time (the dialog or the AI says it each
    time itself)."""
    STATE["refused"][what] = STATE["refused"].get(what, 0) + 1
    text = core.no_pictures(what)
    logged = text
    if ALLOWED_CONTEXT is not None:  # (flat mode: a phone or tablet's words)
        from . import flat_mode_core

        logged = flat_mode_core.flat_words(text)  # (the log keeps the technical reason)
        text = flat_mode_core.flat_sentence(what, text)  # (plain words where a person reads it)
    if tell_once and what not in STATE["told"]:
        STATE["told"].add(what)
        log("Quest mode: %s" % logged)
    return text


# -- Init.py: before any design is opened ---------------------------------------------------------
def at_init():
    """FreeCAD's save thumbnail off (it draws the design in the 3D view's own context on every
    save). From quest_mode.at_init, Quest mode only."""
    import FreeCAD as App

    group = App.ParamGet(THUMBNAIL[0])
    STATE["thumbnail_was"] = group.GetBool(THUMBNAIL[1], True)
    group.SetBool(THUMBNAIL[1], False)
    log("Quest mode: FreeCAD's save thumbnail is off (it would draw the design in a second "
        "OpenGL context on every save)")


# -- the wrappers -----------------------------------------------------------------------------------
def _missing(label):
    if label not in STATE["missing"]:
        STATE["missing"].append(label)
        warn("Quest mode: %s could not be guarded (renamed?): it may draw in a second OpenGL context"
             % label)


def _wrap(module, name, make):
    """module.name = make(original), the original kept as __wrapped__; once."""
    label = "%s:%s" % (getattr(module, "__name__", "?").rsplit(".", 1)[-1], name)
    original = getattr(module, name, None)
    if original is None or not callable(original):
        _missing(label)
        return
    if getattr(original, "_quest_gl", False):
        return
    wrapper = make(original)
    wrapper.__wrapped__ = original
    wrapper._quest_gl = True
    setattr(module, name, wrapper)
    STATE["wrapped"].append(label)


def _message(title, text):
    """A plain message box (not waited for: open()), on the Quest a panel in VR. Never raises."""
    try:
        import FreeCADGui as Gui
        from PySide6 import QtWidgets

        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Information, title, text, QtWidgets.QMessageBox.Ok,
                                    Gui.getMainWindow())
        box.setObjectName("Fission180QuestMessage")
        box.open()
        STATE["box"] = box  # (kept: Python would drop it)
        return box
    except Exception as exc:
        _warn_once("a message", exc)
        return None


def _guard_capture(module):
    """Capture Image (and the AI's screenshot, which calls capture_ui.save)."""

    def make_save(original):
        def save(*args, **kwargs):
            """Quest mode: no pictures of the 3D view (one OpenGL context: VR's)."""
            raise IOError(_refused("capture"))

        return save

    def make_show(original):
        def show(*args, **kwargs):
            """Quest mode: Capture Image says why it is not there, before its dialog: in a
            message box, which VR shows as a panel (Fission's usual short message is a tooltip,
            and VR shows no tooltips yet: vr-only-gaps.md gap 2)."""
            _message(tr("Capture Image"), _refused("capture"))
            return None

        return show

    _wrap(module, "save", make_save)
    _wrap(module, "show", make_show)


def _guard_bridge(module):
    """The AI's screenshot tool (GuiHost.screenshot): refused with what to use instead."""
    host = getattr(module, "GuiHost", None)
    if host is None:
        _missing("bridge:GuiHost")
        return

    def make(original):
        def screenshot(self, doc, width, height):
            """Quest mode: the 3D view takes no pictures; the AI is told to use the software
            renderer."""
            from .ai import executor

            raise executor.UserError(_refused("ai_screenshot"))

        return screenshot

    _wrap(host, "screenshot", make)


def _guard_actions(module):
    """The AI's render tool: "auto" takes the software renderer on the Quest (a picture without
    OpenGL); "window" asks for the 3D view's, which the screenshot guard refuses."""
    actions = getattr(module, "ACTIONS", None)
    original = actions.get("render") if isinstance(actions, dict) else None
    if original is None:
        _missing("actions:render")
        return
    if getattr(original, "_quest_gl", False):
        return

    def render(ctx, args):
        """Quest mode: renderer auto is the software one (no second OpenGL context)."""
        args = dict(args or {})
        if str(args.get("renderer") or "auto") == "auto":
            args["renderer"] = "software"
            STATE["refused"]["ai_render_auto"] = STATE["refused"].get("ai_render_auto", 0) + 1
        return original(ctx, args)

    render.__wrapped__ = original
    render._quest_gl = True
    actions["render"] = render
    STATE["wrapped"].append("actions:render")


def _guard_export(module):
    """Export Everything (the menu's and the AI's): no picture; the files are written."""

    def make(original):
        def export_everything(doc, folder, body_list=None, screenshot=None, base=None):
            """Quest mode: the picture is left out (one OpenGL context: VR's)."""
            if screenshot is not None:
                _refused("export_picture")
            return original(doc, folder, body_list, None, base)

        return export_everything

    _wrap(module, "export_everything", make)


def _guard_video(module):
    """Publish Video (its dialog and the AI's): check() refuses, so no frame is rendered."""

    def make(original):
        def check(doc, settings):
            """Quest mode: no video (the 3D view renders no frames on the Quest)."""
            error = getattr(getattr(module, "core", None), "AnimationError", ValueError)
            raise error(_refused("video"))

        return check

    _wrap(module, "check", make)


def _guard_simulation(module):
    """A simulation's animation (refused) and its report (no pictures)."""

    def make_animation(original):
        def save_animation(*args, **kwargs):
            """Quest mode: no animation pictures (one OpenGL context: VR's)."""
            raise ValueError(_refused("sim_animation"))

        return save_animation

    def make_pictures(original):
        def pictures(*args, **kwargs):
            """Quest mode: the report has no pictures of the 3D view."""
            _refused("sim_report")
            return []

        return pictures

    _wrap(module, "save_animation", make_animation)
    for name in ("_setup_picture", "_pictures_of", "_pictures"):
        _wrap(module, name, make_pictures)


def _guard_neon_shader(module):
    """The rim light's self-test draws a test picture in a context of its own: not tried."""

    def make(original):
        def check():
            """Quest mode: the self-test is not tried (Hologram is the flat see-through look)."""
            return False, _refused("neon_self_test")

        return check

    _wrap(module, "check", make)


def _guard_neon_selfcheck(module):
    """The Neon self-check orbits the desktop 3D view (which never draws on the Quest) and reads
    the graphics card in a context of its own."""

    def make_run(original):
        def run(progress=None):
            """Quest mode: not run (it measures the desktop 3D view)."""
            text = _refused("neon_self_check")
            return "\n".join(["Neon self-check (paste this back to Claude)", "=" * 44, text + "."])  # no-tr  # stays-english

        return run

    def make_gpu(original):
        def gpu_string(view=None):
            """Quest mode: no context of its own; VR's says what the graphics are when it runs."""
            text = vr_gl_strings(_strings)
            return text if text else _refused("gpu", tell_once=False)

        return gpu_string

    _wrap(module, "run", make_run)
    _wrap(module, "gpu_string", make_gpu)


def _guard_report(module):
    """The report's OpenGL line (Help > Report a problem): read through VR's own context."""

    def make_read(original):
        def _read_gl():
            """Quest mode: the OpenGL strings through VR's own context ("" while VR is off)."""
            return vr_gl_strings(getattr(module, "_gl_strings", _strings)) or ""

        return _read_gl

    def make_info(original):
        def gl_info():
            """Quest mode: read through VR's context once VR runs (not kept before)."""
            state = getattr(module, "_state", None)
            if isinstance(state, dict) and state.get("gl") is not None:
                return state["gl"]
            try:  # a phone or tablet (flat mode): read on the flat screen's context at its start
                from . import flat_mode

                said = flat_mode.STATE.get("gl_strings")
                if said:
                    return said
            except Exception:
                pass
            text = vr_gl_strings(getattr(module, "_gl_strings", _strings))
            if text is None:
                return "the Quest's (read through VR's OpenGL once VR runs)"  # no-tr
            if isinstance(state, dict):
                state["gl"] = text or "unknown"
            return text or "unknown"

        return gl_info

    _wrap(module, "_read_gl", make_read)
    _wrap(module, "gl_info", make_info)


# module name -> its guard (run when the module is imported, or at once if it already is)
GUARDS = {
    "fission180.capture_ui": _guard_capture,
    "fission180.ai.bridge": _guard_bridge,
    "fission180.ai.actions": _guard_actions,
    "fission180.export": _guard_export,
    "fission180.animation_video": _guard_video,
    "fission180.simulation_results_panels": _guard_simulation,
    "fission180.neon_shader": _guard_neon_shader,
    "fission180.neon_selfcheck": _guard_neon_selfcheck,
    "fission180.report_ui": _guard_report,
}


def _safely(guard, name):
    def call(module):
        try:
            guard(module)
        except Exception as exc:
            _warn_once("guarding %s" % name, exc)  # no-tr

    return call


def install():
    """The wrappers above: modules already imported now, the others as they are imported.
    From quest_mode.at_gui_init, Quest mode only."""
    hooks = {name: _safely(guard, name) for name, guard in GUARDS.items()}
    if STATE["finder"] is None:
        finder = core.AfterImport(hooks)
        sys.meta_path.insert(0, finder)
        STATE["finder"] = finder
    for name, call in hooks.items():
        module = sys.modules.get(name)
        if module is not None:
            call(module)
    log("Quest mode: one OpenGL context (VR's): off-screen pictures of the 3D view, the Neon "
        "self-tests and their contexts are off; the report reads OpenGL through VR's context")


def remove():
    """Takes the import finder away (quitting)."""
    finder, STATE["finder"] = STATE["finder"], None
    if finder is not None and finder in sys.meta_path:
        sys.meta_path.remove(finder)


# -- VR's own context -------------------------------------------------------------------------------
def _strings(functions):
    out = []
    for code in (0x1F01, 0x1F00, 0x1F02):  # RENDERER, VENDOR, VERSION
        value = functions.glGetString(code)
        if isinstance(value, (bytes, bytearray)):
            value = bytes(value).decode("utf-8", "replace")
        out.append(str(value or "").strip("\x00 "))
    return " / ".join(part for part in out if part)


def _vr_gl():
    """VR's own OpenGL context (vr_view's _Context) while VR runs, else None."""
    try:
        from . import vr_view

        return vr_view.STATE.get("gl") if vr_view.running() else None
    except Exception:
        return None


def vr_gl_strings(read):
    """read(QOpenGLFunctions) with VR's own context current (the one context that may be used
    on the Quest); None while VR is not running. Never raises."""
    gl = _vr_gl()
    if gl is None or getattr(gl, "context", None) is None:
        return None
    try:
        gl.makeCurrent()
        try:
            text = read(gl.context.functions())
        finally:
            gl.doneCurrent()
        STATE["vr_reads"] += 1
        return text
    except Exception as exc:
        _warn_once("reading OpenGL through VR's context", exc)  # no-tr
        return None


# -- the guard: Coin's pictures of a design, and the context they are drawn in ----------------------
def _address(obj):
    if obj is None:
        return None
    try:
        import shiboken6

        return int(shiboken6.getCppPointer(obj)[0])
    except Exception:
        return id(obj)


def _vr_context_address():
    if ALLOWED_CONTEXT is not None:  # (flat mode: the flat screen's context, not VR's)
        try:
            return _address(ALLOWED_CONTEXT())
        except Exception:
            return None
    gl = _vr_gl()
    return _address(getattr(gl, "context", None)) if gl is not None else None


def _seen(data, action):
    """The guard's SoCallback (Coin calls it for every action through a design's scene: render,
    pick, bounding box...). A GL render is judged by its OpenGL context. Never raises."""
    try:
        STATE["calls"] += 1
        if not action.isOfType(data[0]):
            return
        from PySide6 import QtGui

        current = _address(QtGui.QOpenGLContext.currentContext())
        vr = _vr_context_address()
        if STATE["watch"].render(current, vr):
            log(core.coin_outside_vr("0x%x" % current if current else None, "0x%x" % vr if vr else None))
    except Exception as exc:
        _warn_once("the OpenGL guard", exc)  # no-tr


def _scenes():
    """[(scene graph, document name)] of every 3D view now."""
    import FreeCAD as App
    import FreeCADGui as Gui

    found = []
    for name in list(App.listDocuments()):
        gdoc = Gui.getDocument(name)
        if gdoc is None:
            continue
        for view in gdoc.mdiViewsOfType("Gui::View3DInventor"):
            scene = view.getSceneGraph() if hasattr(view, "getSceneGraph") else None
            if scene is not None:
                found.append((scene, name))
    return found


def guard_views():
    """The guard on every design's scene that has none yet (Quest mode's watch calls this every
    second; quest_mode also does at once when VR starts). Number of scenes guarded now."""
    try:
        from pivy import coin

        data = (coin.SoGLRenderAction.getClassTypeId(),)
        kept = {}
        for scene, _name in _scenes():
            key = int(scene.this)
            node = STATE["scenes"].get(key)
            if node is None or scene.findChild(node) < 0:  # (a new scene, or one at a reused address)
                node = coin.SoCallback()
                node.setName(GUARD_NODE)
                node.setCallback(_seen, data)
                scene.addChild(node)  # (last: no child before it changes its place)
            kept[key] = node
        STATE["scenes"] = kept
        return len(kept)
    except Exception as exc:
        _warn_once("guarding the designs' scenes", exc)  # no-tr
        return len(STATE["scenes"])


def status():
    """What the guards did (tests, diagnostics)."""
    watch = STATE["watch"]
    return {
        "thumbnail_was": STATE["thumbnail_was"],
        "wrapped": list(STATE["wrapped"]),
        "missing": list(STATE["missing"]),
        "refused": dict(STATE["refused"]),
        "scenes": len(STATE["scenes"]),
        "calls": STATE["calls"],
        "renders": watch.renders,
        "renders_in_vr": watch.in_vr,
        "renders_outside_vr": watch.outside,
        "told_outside": watch.told,
        "vr_reads": STATE["vr_reads"],
    }
