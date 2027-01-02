# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's message line on the right controller, and the list behind the ≡ menu's Messages page (the
Quest finish audit: the blocker "a VR message line" and "selection read-out and a Messages page";
what shows when, and for how long: vr_messages_core.py).

A layer of the VR app (vr_view.LAYER_MODULES, name "messages"), in VR on the PC as on the Quest:
in the headset the desktop's tips, the report view and the 3D view's own little widgets are never
seen, on the PC either. While VR runs, the line shows:

- commands.tell's message, Fission's "why nothing happened" (more than 500 calls): commands.tell is
  wrapped while VR runs (as quest_mode wraps VR's ways out), and the wrapper still runs it, so the
  desktop's tip next to the mouse pointer is shown as before;
- the running sketch tool's prompt (sketch_draw's Hint beside the pointer: a child of the 3D view,
  which VR never draws) as its steady text, and the tool's refusals (orange on the desktop) as
  messages;
- the selection read-out (properties_readout_ui: an area, a length, a distance) as its steady text
  when no sketch tool runs;
- a step of the design that fails in a recompute ("Fillet1 failed: ..." in timeline_ops.problem's
  plain words; FreeCAD says it only in the report view);
- a WARNING line of Fission's own report (fission180.RECENT);
- on the Quest only (SCAN_TOOLTIPS, set by quest_mode): the text of Qt's tooltip when one is shown
  (the timeline's refusals, a dialog's "must be more than 0"). There is no mouse on the Quest, so
  every tooltip there was shown on purpose; on a PC the desk's own mouse can raise hover tips that
  have nothing to do with VR, and the tips Fission shows on purpose go through commands.tell;
- what say() is given (quest_mode's refusals of a way out of VR on the Quest).

Refusals and problems are drawn in the look's warning colour (vr_look) and give the right controller
a short dull buzz: look at the line. The line hangs under the scale label on the right controller,
static to it (Luca, 2026-12-12: floating labels "get in the way ... anchor that to the right
controller"); the laser starts at the front of the controller, so the line never covers what it
points at. It is a picture of its own, not a panel: the laser goes through it.

The ≡ menu's Messages page (vr_menus) lists history(): Fission's report lines and what the line
showed, newest first. say() lists a message there even while VR is off.

Never lets an exception out of a frame, a timer or a handler: one report line, VR goes on.
"""

import time

from . import RECENT, warn  # (RECENT: Fission's last report lines, the list log() and warn() fill)
from . import vr_messages_core as core

SOURCES_EVERY_S = 0.1  # (frame time) how often the tooltip, the sketch prompt and the report are read
READOUT_EVERY_S = 0.25  # ... and the selection read-out
LOOK_EVERY_S = 1.0  # ... and the look's colours (Preferences can change them while VR runs)
CHECK_DELAY_MS = 300  # a design is looked at for failed steps this long after its last recompute
PX_PER_M = 2000.0  # the line's picture: a line of text is 26 pixels
TEXT_PART = 0.66  # the letters' pixel size, of a line's height
BACKING_ALPHA = 225
ALPHA_STEP = 0.1  # the fade's steps (the material is not set again for less)
BUZZ = (0.03, 0.15)  # seconds, strength on the right controller: a refusal or a problem came
# QUEST HOOK (fission180/quest_mode.py sets it; False on a PC): the line reads Qt's tooltip too
# (see the module's text).
SCAN_TOOLTIPS = False

HISTORY = core.History()
STATE = {
    "layer": None,  # the running MessagesLayer (None: VR is off)
    "reader": core.RecentReader(),  # what of fission180.RECENT was read
    "tell": None,  # (the wrapper, commands.tell as it was) while VR runs
    "warned": set(),
}


def layer(ctx):
    """The messages layer for vr_view (name "messages"): update(ctx) every frame, close()."""
    return MessagesLayer(ctx)


def _warn_once(what, exc):
    key = "%s: %s" % (what, exc)
    if key in STATE["warned"]:
        return
    if len(STATE["warned"]) > 100:
        STATE["warned"].clear()
    STATE["warned"].add(key)
    warn("VR messages: %s" % key)


def _safely(what, fn, *args):
    try:
        return fn(*args)
    except Exception as exc:
        _warn_once(what, exc)
        return None


# -- what the line and the Messages page are told ---------------------------------------------------
def say(text, kind=core.INFO):
    """A message for the line (while VR runs) and the Messages page (always). kind: one of
    vr_messages_core's (REFUSAL, WARNING, ERROR are drawn in the warning colour). True when the
    line took it (False: nothing to say, the same text already there, or VR is off). Never
    raises."""
    try:
        text = core.clean(text)
        if not text:
            return False
        HISTORY.add(time.strftime("%H:%M:%S"), kind, text)
        current = STATE["layer"]
        return bool(current is not None and current.line.add(text, kind))
    except Exception as exc:
        _warn_once("a message", exc)
        return False


def history(count=None):
    """The Messages page's entries, newest first: (time "HH:MM:SS", kind, text). The report
    lines Fission wrote since the last look are read first. Never raises."""
    try:
        _read_report()
        return HISTORY.newest(count)
    except Exception as exc:
        _warn_once("the messages", exc)  # no-tr
        return []


def showing():
    """What the line shows now: (text, kind), or None (tests)."""
    current = STATE["layer"]
    return current.showing if current is not None else None


def drawn():
    """(text, kind) of the last messages the line drew, oldest first (tests)."""
    current = STATE["layer"]
    return list(current.drawn_texts) if current is not None else []


def _read_report(to_line=True):
    """Fission's report lines written since the last look (fission180.RECENT) into the Messages
    page (VR's own frames-per-second line left out); a WARNING line into the line too, while VR
    runs and to_line."""
    current = STATE["layer"] if to_line else None
    for entry in STATE["reader"].read(RECENT):
        stamp, kind, text = core.parse_recent(entry)
        if core.is_chatter(text):
            continue
        if HISTORY.add(stamp, kind, text) and current is not None and kind == core.WARNING:
            current.line.add(text, kind)


# -- commands.tell, wrapped while VR runs -------------------------------------------------------------
def _wrap_tell():
    """commands.tell also puts its message in the line (and on the Messages page) while VR runs;
    the desktop's tip next to the pointer is still shown. Every caller looks commands.tell up
    when it calls it (commands.py's own calls too), so all of them go through the wrapper."""
    from . import commands

    if STATE["tell"] is not None and commands.tell is STATE["tell"][0]:
        return
    original = commands.tell

    def tell(msg):
        """commands.tell, and the same message in VR's message line (vr_messages)."""
        try:
            return original(msg)
        finally:
            say(msg, core.tell_kind(msg))

    tell.__wrapped__ = original
    commands.tell = tell
    STATE["tell"] = (tell, original)


def _unwrap_tell():
    """VR ends: commands.tell as it was (unless something else wrapped it since: left alone)."""
    pair, STATE["tell"] = STATE["tell"], None
    if pair is None:
        return
    from . import commands

    if commands.tell is pair[0]:
        commands.tell = pair[1]


# -- the other sources ----------------------------------------------------------------------------
def _tooltip_text():
    """The text of Qt's tooltip while one is shown, else ""."""
    from .compat import QtWidgets

    tip = QtWidgets.QToolTip
    return tip.text() if tip.isVisible() else ""


def _sketch_hint():
    """(prompt, refusal) of the running sketch tool's Hint beside the pointer: the prompt it
    returns to, and the refusal it shows in orange for a moment ("" when it shows none); ("", "")
    with no sketch tool running."""
    from . import sketch_draw

    tool = sketch_draw.current_tool()
    hint = getattr(tool, "hint", None) if tool is not None else None
    if hint is None or not hint.isVisible():
        return "", ""
    refusal = hint.text() if bool(hint.property("warning")) else ""
    return getattr(hint, "prompt", "") or "", refusal or ""


def _readout_text():
    """The selection read-out's text while it shows (properties_readout_ui), else ""."""
    from . import properties_readout_ui

    return properties_readout_ui.text()


class _Recomputes:
    """A document observer while VR runs: CHECK_DELAY_MS after a design's last recompute (a
    dialog's preview recomputes at every change: looked at once it is quiet) its objects in error
    are looked at; those that were not in error at the last look are told (one message for one
    recompute: the first, and how many more). The designs open when VR starts are looked at
    then, silently: a design already broken is not told again."""

    def __init__(self):
        self.failing = {}  # document name -> {object name: (label, why, holder)}
        self.pending = set()
        self.timer = None
        self.told = 0  # messages said (tests)

    def seed(self):
        import FreeCAD as App

        for doc in list(App.listDocuments().values()):
            self.failing[doc.Name] = _failing(doc)

    def slotRecomputedDocument(self, doc):
        try:
            self.pending.add(doc.Name)
            self._later()
        except Exception as exc:
            _warn_once("a recompute", exc)

    def slotDeletedDocument(self, doc):
        try:
            self.failing.pop(doc.Name, None)
            self.pending.discard(doc.Name)
        except Exception:
            pass

    def _later(self):
        if self.timer is None:
            from .compat import QtCore

            self.timer = QtCore.QTimer()
            self.timer.setSingleShot(True)
            self.timer.setInterval(CHECK_DELAY_MS)
            self.timer.timeout.connect(self.check)
        self.timer.start()  # (started again by every recompute meanwhile)

    def check(self):
        """The designs recomputed since the last look: their new failures told. Never raises."""
        try:
            import FreeCAD as App

            names, self.pending = self.pending, set()
            docs = App.listDocuments()
            for name in names:
                doc = docs.get(name)
                if doc is None:
                    continue
                if _recomputing(doc):  # (a long recompute runs Qt's timers: looked at after it)
                    self.pending.add(name)
                    self._later()
                    continue
                now = _failing(doc)
                before = self.failing.get(name, {})
                self.failing[name] = now
                new = [failure for obj, failure in now.items() if obj not in before]
                # (a body fails because its step did, "Tip shape is empty": the step is told)
                steps = [(label, why) for label, why, holder in new if not holder]
                if new:
                    self.told += 1
                    say(core.failed_text(steps or [(label, why) for label, why, _holder in new]), core.ERROR)
        except Exception as exc:
            _warn_once("the failed steps", exc)  # no-tr

    def stop(self):
        if self.timer is not None:
            try:
                self.timer.stop()
            except Exception:
                pass
        self.timer = None


def _recomputing(doc):
    try:
        return bool(doc.Recomputing)
    except Exception:
        return False


def _failing(doc):
    """{object name: (label, why, holder)} of the design's objects in error (FreeCAD's "Invalid"
    or "Error" state), in the design's order; why in the timeline's plain words; holder: a body
    or another group (it fails when a step in it does)."""
    from . import timeline_ops

    out = {}
    for obj in doc.Objects:
        try:
            state = obj.State
            if "Invalid" not in state and "Error" not in state:
                continue
            try:
                why = timeline_ops.problem(obj)[1]
            except Exception:
                why = ""
            out[obj.Name] = (obj.Label, why, hasattr(obj, "Group"))
        except Exception:
            continue
    return out


# -- the line's picture -----------------------------------------------------------------------------
def _picture(lines, colour, backing):
    """A picture of the lines (QImage): centred, in `colour` (bold), on a rounded `backing`."""
    from .compat import QtCore, QtGui

    line_px = core.LINE_M * PX_PER_M
    pad = core.PAD_M * PX_PER_M
    font = QtGui.QFont()
    font.setPixelSize(max(8, int(line_px * TEXT_PART)))
    font.setBold(True)
    metrics = QtGui.QFontMetrics(font)
    width = int(max([metrics.horizontalAdvance(line) for line in lines] + [line_px]) + 3 * pad)
    height = int(round(len(lines) * line_px + 2 * pad))
    image = QtGui.QImage(width, height, QtGui.QImage.Format_ARGB32_Premultiplied)
    image.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(image)
    try:
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        painter.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
        fill = QtGui.QColor(backing)
        fill.setAlpha(BACKING_ALPHA)
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(fill)
        painter.drawRoundedRect(QtCore.QRectF(0.5, 0.5, width - 1.0, height - 1.0), pad * 1.5, pad * 1.5)
        painter.setPen(QtGui.QColor(colour))
        painter.setFont(font)
        for k, line in enumerate(lines):
            painter.drawText(QtCore.QRectF(0, pad + k * line_px, width, line_px), QtCore.Qt.AlignCenter, line)
    finally:
        painter.end()
    return image


class _Drawn:
    """The line's picture on the right controller (Room.right: its grip space): a flat quad
    with the text painted on it (painted again only when the text or its colours change), faded
    with its material's transparency, in front of the design as everything the controller holds."""

    def __init__(self, parent):
        from pivy import coin

        self.parent = parent
        self.switch = coin.SoSwitch()
        node = coin.SoSeparator()
        self.transform = coin.SoTransform()
        node.addChild(self.transform)
        model = coin.SoLightModel()
        model.model = coin.SoLightModel.BASE_COLOR
        node.addChild(model)
        self.material = coin.SoMaterial()
        self.material.diffuseColor.setValue(1.0, 1.0, 1.0)
        self.material.transparency.setValue(0.0)
        node.addChild(self.material)
        complexity = coin.SoComplexity()
        complexity.textureQuality = 0.4  # (as the panels: linear filtering, sharp text)
        node.addChild(complexity)
        self.texture = coin.SoTexture2()
        self.texture.model = coin.SoTexture2.MODULATE
        self.texture.wrapS = coin.SoTexture2.CLAMP
        self.texture.wrapT = coin.SoTexture2.CLAMP
        node.addChild(self.texture)
        uv = coin.SoTextureCoordinate2()
        uv.point.setValues(0, 4, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
        node.addChild(uv)
        self.corners = coin.SoCoordinate3()
        node.addChild(self.corners)
        face = coin.SoFaceSet()
        face.numVertices.setValue(4)
        node.addChild(face)
        self.switch.addChild(node)
        self.switch.whichChild = coin.SO_SWITCH_NONE
        self._none, self._all = coin.SO_SWITCH_NONE, coin.SO_SWITCH_ALL
        # (the fields set while it shows, looked up once: pivy looks a field up by name each use)
        self._which = self.switch.getField("whichChild")
        self._transparency = self.material.getField("transparency")
        self.painted = None  # (lines, colour, backing) of the picture
        self.alpha = None
        self.shown = False
        self.size = (0.0, 0.0)  # metres
        self.pose = None
        parent.addChild(self.switch)

    def show(self, lines, colour, backing, alpha):
        key = (tuple(lines), colour, backing)
        if key != self.painted:
            from . import vr_room

            image = _picture(lines, colour, backing)
            vr_room.texture_from_image(image, self.texture)
            w, h = image.width() / PX_PER_M, image.height() / PX_PER_M
            self.corners.point.setValues(0, 4, [(-w / 2, -h / 2, 0.0), (w / 2, -h / 2, 0.0), (w / 2, h / 2, 0.0),
                                                (-w / 2, h / 2, 0.0)])
            (x, y, z), (qx, qy, qz, qw) = self.pose = core.line_pose(h)
            self.transform.translation.setValue(x, y, z)
            self.transform.rotation.setValue(qx, qy, qz, qw)
            self.painted, self.size = key, (w, h)
        alpha = round(max(min(float(alpha), 1.0), 0.0) / ALPHA_STEP) * ALPHA_STEP
        if alpha != self.alpha:
            self._transparency.setValue(1.0 - alpha)
            self.alpha = alpha
        if not self.shown:
            self._which.setValue(self._all)
            self.shown = True

    def hide(self):
        if self.shown:
            self._which.setValue(self._none)
            self.shown = False

    def destroy(self):
        try:
            self.parent.removeChild(self.switch)
        except Exception:
            pass


# -- the layer ------------------------------------------------------------------------------------
def _now(ctx):
    """The frame's time (seconds: the clock the line's timing reads; a test's pretend headset
    drives it), or Python's own when there is no frame."""
    frame = getattr(ctx, "frame", None)
    if frame is None:
        return time.monotonic()
    return float(getattr(frame, "time", 0.0) or 0.0)


def _within(now, then, seconds):
    return then is not None and 0.0 <= now - then < seconds


class MessagesLayer:
    """vr_view's "messages" layer (see the module's text)."""

    name = "messages"

    def __init__(self, ctx):
        self.ctx = ctx
        self.line = core.Line()
        self.showing = None  # (text, kind) the line shows now (tests)
        self.drawn_texts = []  # (text, kind) of the last messages drawn, oldest first (tests)
        self.drawn = None
        self.looked_at = None  # frame time the sources were read last
        self.read_at = None  # ... the selection read-out
        self.look = None
        self.look_at = None
        self.tip = ""  # the tooltip's text at the last look ("" none)
        self.refusal = ""  # the sketch tool's refusal at the last look
        self.serial = 0  # the message drawn last (a new refusal or problem buzzes)
        self.wrapped = (None, [])  # (text, its lines)
        self.recomputes = None
        STATE["layer"] = self
        _safely("Fission's report", _read_report, False)  # (said before VR started: the page only)  # no-tr
        _safely("commands.tell", _wrap_tell)
        _safely("watching recomputes", self._watch)  # no-tr
        try:
            self.drawn = _Drawn(ctx.room.right)
        except Exception as exc:
            _warn_once("the line's picture", exc)  # no-tr

    def _watch(self):
        import FreeCAD as App

        watch = _Recomputes()
        watch.seed()
        App.addDocumentObserver(watch)
        self.recomputes = watch

    # -- every frame --
    def update(self, ctx):
        self.ctx = ctx
        now = _now(ctx)
        if not _within(now, self.looked_at, SOURCES_EVERY_S):
            self.looked_at = now
            self._read_sources(now)
        shown = self.line.current(now)
        self.showing = (shown[0], shown[1]) if shown is not None else None
        _safely("the line", self._draw, ctx, now, shown)  # no-tr

    def _read_sources(self, now):
        _safely("Fission's report", _read_report)  # no-tr
        if SCAN_TOOLTIPS:
            _safely("the tooltip", self._tooltip)  # no-tr
        _safely("the sketch prompt", self._sketch)  # no-tr
        if not _within(now, self.read_at, READOUT_EVERY_S):
            self.read_at = now
            _safely("the selection read-out", self._readout)  # no-tr

    def _tooltip(self):
        """A tooltip that came (or changed) is a message (said once: it stays while shown)."""
        text = core.clean(_tooltip_text())
        if text and text != self.tip:
            said = HISTORY.with_english(text)
            say(said, core.tell_kind(said))
        self.tip = text

    def _sketch(self):
        """The sketch tool's prompt is the line's steady text; a refusal it shows is a message."""
        prompt, refusal = _sketch_hint()
        refusal = core.clean(refusal)
        if refusal and refusal != self.refusal:
            say(refusal, core.REFUSAL)
        self.refusal = refusal
        self.line.set_steady(prompt=prompt)

    def _readout(self):
        self.line.set_steady(readout=_readout_text())

    def _colours(self, now):
        """The look's colours (vr_look: kept clear of a green-screen colour), read again every
        LOOK_EVERY_S."""
        if self.look is None or not _within(now, self.look_at, LOOK_EVERY_S):
            self.look_at = now
            try:
                from . import vr_look

                look = vr_look.current()
                # (refusals in the sketch tool's own orange, darker on a light backing: the VR
                # round 4's "refusal" role, readable on label_backing in every look)
                self.look = (look["panel_text"], look.get("refusal", look["warn"]), look["label_backing"])
            except Exception as exc:
                _warn_once("the look's colours", exc)  # no-tr
                if self.look is None:
                    self.look = ("#e8edf3", "#ffb000", "#101418")
        return self.look

    def _draw(self, ctx, now, shown):
        if self.drawn is None:
            return
        if shown is None:
            self.drawn.hide()
            return
        text, kind, alpha, serial = shown
        warning = core.is_warning(kind)
        if serial and serial != self.serial:  # (a new message: a refusal or a problem buzzes)
            self.serial = serial
            self.drawn_texts.append((text, kind))
            del self.drawn_texts[:-50]
            if warning:
                ctx.haptic(1, BUZZ[0], BUZZ[1])
        if self.wrapped[0] != text:
            self.wrapped = (text, core.wrap(text))
        plain, warn_colour, backing = self._colours(now)
        self.drawn.show(self.wrapped[1], warn_colour if warning else plain, backing, alpha)

    def close(self):
        if STATE["layer"] is self:
            STATE["layer"] = None
        _safely("commands.tell", _unwrap_tell)
        watch, self.recomputes = self.recomputes, None
        if watch is not None:
            watch.stop()
            try:
                import FreeCAD as App

                App.removeDocumentObserver(watch)
            except Exception as exc:
                _warn_once("watching recomputes", exc)  # no-tr
        if self.drawn is not None:
            self.drawn.destroy()
            self.drawn = None
