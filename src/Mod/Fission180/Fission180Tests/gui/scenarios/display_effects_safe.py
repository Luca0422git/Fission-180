# SPDX-License-Identifier: LGPL-2.1-or-later
"""Display Settings > Effects on graphics cards that cannot draw them: each failure is forced, and
each time the effect is off again (unticked, with one sentence), the picture is the plain one,
and the other effects go on. Choosing it again tries again.

  A  a shader the driver does not compile
  B  one that compiles and draws nonsense (black)
  C  a function the driver does not have
  D  a mistake in the middle of a real frame, with Anti-Aliasing on
  E  pictures that take a second each, on a clock the test drives
  F  Fission 180 went down while an effect was first tried
  G  three more Fission 180s, with Mesa told to be an old driver (OpenGL 2.0), one that
     cannot draw off screen, and one whose settings hold a crash's mark (display_safe_child.py)

The parts and points are display_effects': dark at (33, 30) under Object Shadow, 0.55 of the colour."""

import json
import os
import shutil
import tempfile

import FreeCAD as App
from PySide import QtCore

from Fission180Tests.gui import analysis_steps as a
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import nav_input as n

V = App.Vector
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DS = "Display Settings"
DARK, LIT = V(33, 30, 6), V(62, 30, 6)
st = {"told": [], "undo": []}


def ui():
    from fission180 import display_ui

    return display_ui


def gl():
    from fission180 import view_effects_gl

    return view_effects_gl


def shade(point):
    return sum(a.color_at(point))


def swap(module, name, value):
    """A forced fault, put back by mend()."""
    st["undo"].append((module, name, getattr(module, name)))
    setattr(module, name, value)


def mend():
    while st["undo"]:
        module, name, value = st["undo"].pop()
        setattr(module, name, value)


def parts():
    from fission180 import commands

    real = commands.tell
    commands.tell = lambda text: (st["told"].append(text), real(text))
    doc = App.newDocument("Safe")
    plate = doc.addObject("Part::Box", "Plate")
    plate.Length, plate.Width, plate.Height = 80, 60, 6
    block = doc.addObject("Part::Box", "Block")
    block.Length, block.Width, block.Height = 10, 30, 30
    block.Placement.Base = V(40, 15, 6)
    doc.recompute()
    h.view().viewTop()
    h.fit(iso=False)
    h.view_drawn()
    st["plain"] = shade(LIT)


def fault(name, words, breaks, effect="shadow", label="Object Shadow"):
    """[steps]: force the fault, choose the effect, see it given up, mend, choose it again."""

    def force():
        st["told"].clear()
        breaks()
        n.choose(DS, label)

    def given_up():
        for _i in range(2):
            h.view_drawn()
        h.check("%s: unticked" % name, n.entry_state(DS, label) == (True, False))
        h.check("%s: said once" % name, len(st["told"]) == 1, st["told"])
        h.check("%s: with the reason" % name, any(words in t for t in st["told"]), st["told"])
        h.check("%s: the plain picture" % name, shade(DARK) == shade(LIT) == st["plain"], (shade(DARK), st["plain"]))
        mend()
        n.choose(DS, label)

    def works():
        h.view_drawn()
        h.check("%s: mended, it is drawn when chosen again" % name, ui().effect_on(effect))
        if effect == "shadow":
            ratio = shade(DARK) / float(st["plain"])
            h.check("%s: as it should be" % name, abs(ratio - 0.55) < 0.05, ratio)
        ui().set_effect(effect, False)

    tag = name.split()[0].lower()
    for step in (force, given_up, works):
        step.__name__ = "%s_%s" % (tag, step.__name__)
    force.done = lambda: len(st["told"]) > 0 and not ui().effect_on(effect)
    force.done_what = "the effect to be given up"
    works.done = lambda: not ui().effect_on(effect)
    return [force, given_up, works]


def broken():
    swap(gl(), "SHADE", "void main() { this is no shader }")


def nonsense():
    swap(gl(), "LAY", "void main() { gl_FragColor = vec4(0.0, 0.0, 0.0, 1.0); }")


def missing():
    real = gl()._address
    swap(gl(), "_address", lambda c, name: 0 if name == "glBlitFramebuffer" else real(c, name))


def in_a_frame():
    ui().set_effect("samples", True)
    real = gl().Painter._shade

    def shade_(self, want, light):
        if self.gl.integer(gl().VIEWPORT, 4)[2] != gl().TRIAL:  # (the trial picture is fine)
            self.gl.glBindFramebuffer(gl().FRAMEBUFFER, 0)  # ... half way, another buffer bound
            raise gl().Unavailable("lost in the middle of a frame")
        return real(self, want, light)

    swap(gl().Painter, "_shade", shade_)


def smooth_stays():
    h.check("D: Anti-Aliasing went on", ui().effect_on("samples"))
    ui().set_effect("samples", False)


def slow():
    clock = {"t": 0.0}

    def tick():
        clock["t"] += 1.0
        return clock["t"]

    swap(gl(), "CLOCK", tick)
    st["looks"] = QtCore.QTimer()  # (someone looking on: the view is drawn again and again)
    st["looks"].timeout.connect(h.view().redraw)
    st["looks"].start(30)


def looked():
    st["looks"].stop()


# -- F ------------------------------------------------------------------------------------------
def crash():
    """As after a crash: the effect is on in the settings, and so is the mark."""
    from fission180 import view_effects

    st["told"].clear()
    ui().put("ObjectShadow", True)
    App.ParamGet(ui().PARAMS).SetString("EffectsTest", "shadow")
    view_effects._STATE["looked"] = False  # (a new session)
    ui().apply_all()


crash.done = lambda: not ui().effect_on("shadow") and len(st["told"]) == 1
crash.done_what = "the effect to be off at the next start, and said"


def after_crash():
    h.view_drawn()
    group = App.ParamGet(ui().PARAMS)
    h.check("F: the mark is gone, no start is spoilt twice", not group.GetString("EffectsTest", ""))
    h.check("F: the plain picture", shade(DARK) == st["plain"], (shade(DARK), st["plain"]))
    h.check("F: works were remembered", "shadow" in group.GetString("EffectsProved", ""))


# -- G ------------------------------------------------------------------------------------------
CARDS = {
    # (with shaders 1.10 Qt itself does not start: older than this FreeCAD cannot run on)
    "old": {"MESA_GL_VERSION_OVERRIDE": "2.0", "MESA_GLSL_VERSION_OVERRIDE": "120"},
    "nobuffers": {
        "MESA_GL_VERSION_OVERRIDE": "2.1",
        "MESA_GLSL_VERSION_OVERRIDE": "120",
        "MESA_EXTENSION_OVERRIDE": "-GL_ARB_framebuffer_object",
    },
    "crashed": {},
}
_jobs = {}
_waiting = []  # [(card, its job)] still to be started


def _freecad():
    """The FreeCAD (or Fission 180) program this one is."""
    folders = []
    if os.environ.get("PREFIX"):
        folders.append(os.path.join(os.environ["PREFIX"], "bin"))  # the AppImage's own
    folders.append(os.path.join(App.getHomePath(), "bin"))
    for folder in folders:
        for name in ("Fission180", "fission180", "FreeCAD", "freecad"):
            path = os.path.join(folder, name)
            if os.path.isfile(path) and os.access(path, os.X_OK):
                return path
    return None


def other_cards():
    out = os.environ.get("FISSION180_SMOKE_OUT") or tempfile.gettempdir()
    group = App.ParamGet(ui().PARAMS)
    for card, overrides in CARDS.items():
        for effect in ("ObjectShadow", "GroundReflection", "GroundPlane"):
            group.SetBool(effect, card == "crashed")
        if card == "crashed":
            group.SetString("EffectsTest", "shadow,mirror")
        App.saveParameter()
        profile = os.environ.get("FREECAD_USER_HOME") or App.getUserAppDataDir().rstrip("/")
        copy = tempfile.mkdtemp(prefix="display-safe-")
        shutil.copytree(profile, copy, dirs_exist_ok=True, symlinks=True)
        env = QtCore.QProcessEnvironment.systemEnvironment()
        env.insert("FREECAD_USER_HOME", copy)
        env.insert("FISSION180_SCENARIO", "display_safe_" + card)
        env.insert("FISSION180_SCENARIO_FILE", os.path.join(HERE, "display_safe_child.py"))
        env.insert("FISSION180_SAFE_CARD", card)
        for key, value in overrides.items():
            env.insert(key, value)
        job = QtCore.QProcess()
        job.setProcessEnvironment(env)
        job.setProcessChannelMode(QtCore.QProcess.MergedChannels)
        job.setStandardOutputFile(os.path.join(out, "scenario-display_safe_%s.log" % card))
        job.finished.connect(lambda *_args: _next_card())
        _waiting.append((card, job))
        _jobs[card] = (job, os.path.join(out, "display_safe_%s-result.json" % card), copy)
    group.RemString("EffectsTest")
    for effect in ("ObjectShadow", "GroundReflection", "GroundPlane"):
        group.SetBool(effect, False)
    _next_card()


def _next_card():
    """One at a time: they share one screen, and the window of one that started late covered the
    picture another was looking at."""
    if _waiting:
        _card, job = _waiting.pop(0)
        job.start(_freecad(), [os.path.join(HERE, "scenario_launcher.py")])


other_cards.done = lambda: len(_jobs) == 3 and not _waiting and all(
    j.state() == QtCore.QProcess.NotRunning for j, _r, _p in _jobs.values()
)
other_cards.done_what = "the three other FreeCADs to finish"
other_cards.timeout_s = 400


def results():
    for card, (_job, path, copy) in _jobs.items():
        found = []
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
            found = data["checks"] if isinstance(data, dict) else data
        except Exception as exc:
            h.check("G %s: it finished, no crash" % card, False, exc)
        bad = [(c["name"], c["detail"]) for c in found if not c["ok"]]
        h.check("G %s: every check passed there" % card, len(found) > 3 and not bad, bad or len(found))
        shutil.rmtree(copy, ignore_errors=True)


h.run(
    "display_effects_safe",
    [parts]
    + fault("A a shader that does not compile", "shader", broken)
    + fault("B a shader that draws nonsense", "trial picture came out wrong", nonsense)
    + fault("C a missing function", "glBlitFramebuffer", missing)
    + fault("D a mistake in a frame", "lost in the middle", in_a_frame)
    + [smooth_stays]
    + fault("E far too slow", "seconds for one picture", slow)
    + [looked, crash, after_crash, other_cards, results],
    paced_by="state",
)
