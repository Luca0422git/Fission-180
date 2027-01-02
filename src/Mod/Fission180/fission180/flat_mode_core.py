# SPDX-License-Identifier: LGPL-2.1-or-later
"""The pure logic of Fission's flat mode (fission180/flat_mode.py): the same Android app that is
VR-only on a Meta Quest opens FLAT on a phone or tablet (no VR runtime there): Fission's normal
window on the screen, used by touch. Unit tested in Fission180Tests/unit/test_flat_mode_core.py;
nothing here imports FreeCAD or Qt.

- The choice, made once at window start and never again (two OpenGL contexts drawing through
  gl4es would break its single state: docs/fission180/quest-native/gl-audit.md risk 2):
  override() (F180_DISPLAY=flat|vr, or a one-word file display.txt in the app's folders, so a
  person can force either), headset_maker() (Android's ro.product.manufacturer / brand: a Meta
  Quest is never asked anything new, it starts VR exactly as before), no_runtime() (the VR
  module's probe() said there is no OpenXR runtime: a phone), decide().
- BackKey: what Android's Back key does (Esc: a pop-up, then a dialog, then the running command;
  with nothing open, a first press says how to quit and a second one within QUIT_WINDOW_S asks
  to quit the normal way, unsaved designs included). A clock the caller gives (tests drive it).
- screen_kind(): a phone or a tablet, from the window's size in Qt's device-independent pixels.
- render_choice(): how the flat screen draws on Android, "direct" (default) or the "fbo" fallback
  (F180_FLAT_RENDER, or a one-word file flat-render.txt next to display.txt); FboSize.
- flat_words() / flat_sentence(): what Quest mode says about a picture it does not take, in a
  phone's words; FLAT_PLAIN: the plain sentences a person reads (Capture Image...).
"""

from .i18n import tr

FLAT = "flat"
VR = "vr"

DISPLAY_ENV = "F180_DISPLAY"  # flat | vr | auto (unset: auto)
SETTINGS_NAME = "display.txt"  # one word (flat | vr | auto), '#' starts a comment
# folders (environment variables the app shell sets: FissionActivity) looked in for display.txt,
# in order: the results folder can be reached over USB (Android/data/<package>/files)
SETTINGS_DIRS = ("F180_RESULTS_DIR", "F180_FILES", "F180_USER")
TEST_PHONE_ENV = "FISSION180_TEST_PHONE"  # a PC test pretends to be a phone (no VR runtime)
PRETEND_PHONE = "no VR runtime on this device (XrResult -51: a pretend phone)"  # no-tr

FLAT_WORDS = ("flat", "phone", "tablet", "screen", "2d", "off")
VR_WORDS = ("vr", "xr", "quest", "headset", "on")
AUTO_WORDS = ("auto", "")

# Android's ro.product.manufacturer / ro.product.brand of a Meta Quest (Quest 2, 3, 3S, Pro)
HEADSET_MAKERS = ("oculus", "meta", "meta platforms", "meta platforms, inc.")  # no-tr

# What Fission180XR's probe() / start() say when no OpenXR runtime is there at all (xr_view.cpp:
# the Khronos loader finds no runtime broker and no runtime file; XR_ERROR_RUNTIME_UNAVAILABLE
# is -51, XR_ERROR_RUNTIME_FAILURE -2 from older loaders), in lower case
NO_RUNTIME_WORDS = (
    "no vr runtime",  # no-tr
    "xr_error_runtime_unavailable",
    "xrresult -51",
    "runtime did not answer",  # no-tr
    "xr_error_runtime_failure",
    "openxr loader would not start",  # no-tr
    "has no xrinitializeloaderkhr",  # no-tr
)

QUIT_WINDOW_S = 2.5  # a second Back within this asks to quit


def parse_choice(text):
    """FLAT, VR or None (auto / nothing / not understood) from a setting's text: its first word
    outside '#' comments."""
    for line in str(text or "").splitlines():
        word = line.split("#", 1)[0].strip().lower()
        if not word:
            continue
        word = word.split()[0]
        if word in FLAT_WORDS:
            return FLAT
        if word in VR_WORDS:
            return VR
        return None
    return None


def settings_paths(environ):
    """[path] of display.txt in the app's folders (those the environment names), in order."""
    import os

    out = []
    for name in SETTINGS_DIRS:
        folder = str(environ.get(name, "") or "").strip()
        if folder:
            path = os.path.join(folder, SETTINGS_NAME)
            if path not in out:
                out.append(path)
    return out


def override(environ, files=()):
    """(FLAT | VR | None, where): the person's choice. The environment variable first, then
    each file [(path, text or None: not there)] in order; 'auto' or nothing: (None, "")."""
    value = str(environ.get(DISPLAY_ENV, "") or "")
    choice = parse_choice(value)
    if choice is not None:
        return choice, "%s=%s" % (DISPLAY_ENV, value.strip())
    for path, text in files:
        if text is None:
            continue
        choice = parse_choice(text)
        if choice is not None:
            return choice, path
    return None, ""


def headset_maker(manufacturer, brand=""):
    """True: Android says this is a Meta Quest; False: it names another maker (a phone, a
    tablet); None: it says nothing."""
    names = [str(n or "").strip().lower() for n in (manufacturer, brand)]
    names = [n for n in names if n]
    if not names:
        return None
    return any(n in HEADSET_MAKERS for n in names)


def no_runtime(message):
    """True when a VR start / probe message says there is no OpenXR runtime on this device."""
    text = str(message or "").lower()
    return any(word in text for word in NO_RUNTIME_WORDS)


def needs_probe(choice, headset):
    """Ask the VR module (its probe(): no OpenGL context needed)? Only when nobody chose and the
    device is not known to be a Quest (a Quest starts VR exactly as before: nothing new asked)."""
    return choice is None and headset is not True


def decide(choice, headset, probe, where=""):
    """(FLAT | VR, reason). choice: override()'s; headset: headset_maker()'s; probe: None (not
    asked, or no VR module in this build) or (ok, message) of the VR module's probe()."""
    if choice == FLAT:
        return FLAT, "flat was chosen (%s)" % (where or "override")  # no-tr
    if choice == VR:
        return VR, "VR was chosen (%s)" % (where or "override")  # no-tr
    if headset is True:
        return VR, "a Meta Quest: VR is the only screen"  # no-tr
    if probe is None:
        return FLAT, "this build cannot start VR here (no VR module): flat"  # no-tr
    ok, message = bool(probe[0]), str(probe[1] or "")
    if ok:
        return VR, "a VR runtime answered (%s)" % message  # no-tr
    if headset is False:
        return FLAT, "not a VR headset and VR cannot start (%s): flat" % message  # no-tr
    if no_runtime(message):
        return FLAT, "no VR runtime on this device (%s): flat" % message  # no-tr
    return VR, "VR did not answer yet (%s): VR, as on the Quest" % message  # no-tr


def describe(display, reason):
    """The start-up line."""
    if display == FLAT:
        return ("Flat mode: %s. Fission's window is on the screen (touch); VR is never started in "  # no-tr
                "this run (one OpenGL context: the 3D view's)" % reason)
    return "Flat mode: not used (%s)" % reason  # no-tr


# -- Android's Back key -----------------------------------------------------------------------------
CLOSE_POPUP = "close_popup"
CLOSE_DIALOG = "close_dialog"
ESCAPE = "escape"
HINT_QUIT = "hint_quit"
QUIT = "quit"

HINT_TEXT = tr("Press Back again to quit Fission 180")


class BackKey:
    """What Back does, as Esc on a PC, never a quit without asking. press(now, popup, dialog,
    busy): popup: a menu or drop-down list is open; dialog: a dialog (a window of its own) is
    open; busy: a command runs (its task panel, a sketch in edit). The first that holds wins:
    CLOSE_POPUP, CLOSE_DIALOG, ESCAPE. With nothing open: HINT_QUIT, then QUIT when pressed
    again within QUIT_WINDOW_S (FreeCAD's own close then asks about unsaved designs)."""

    def __init__(self, window_s=QUIT_WINDOW_S):
        self.window_s = float(window_s)
        self.hinted_at = None
        self.presses = []  # the actions, in order (the last 50)

    def press(self, now, popup=False, dialog=False, busy=False):
        now = float(now)
        if popup:
            action = CLOSE_POPUP
        elif dialog:
            action = CLOSE_DIALOG
        elif busy:
            action = ESCAPE
        elif self.hinted_at is not None and now - self.hinted_at <= self.window_s:
            action = QUIT
        else:
            action = HINT_QUIT
        self.hinted_at = now if action == HINT_QUIT else None
        self.presses.append(action)
        del self.presses[:-50]
        return action


# -- how the flat screen draws on Android (flat-render.txt) -------------------------------------------
# "direct" (the default): Coin draws through gl4es straight into Qt's framebuffer of the flat screen,
# which Qt bound with the real OpenGL ES behind gl4es' back (gl4es believes framebuffer 0 is bound).
# "fbo" (a fallback for a black 3D area): Coin draws into a framebuffer gl4es made and knows, whose
# picture is copied into Qt's with the real glBlitFramebuffer after gl4es sent what it held:
# docs/fission180/quest-native/flat-mode.md. Read once, when the flat screen starts gl4es.
RENDER_ENV = "F180_FLAT_RENDER"  # direct | fbo (tests; the file is for a person)
RENDER_NAME = "flat-render.txt"  # one word, '#' starts a comment; looked for where display.txt is
RENDER_DIRECT = "direct"
RENDER_FBO = "fbo"
RENDER_FBO_WORDS = ("fbo", "framebuffer", "blit", "fallback", "copy")
RENDER_DIRECT_WORDS = ("direct", "default", "auto", "normal", "off")


def parse_render(text):
    """RENDER_DIRECT, RENDER_FBO or None (nothing / not understood) from a setting's text: its first
    word outside '#' comments."""
    for line in str(text or "").splitlines():
        word = line.split("#", 1)[0].strip().lower()
        if not word:
            continue
        word = word.split()[0]
        if word in RENDER_FBO_WORDS:
            return RENDER_FBO
        if word in RENDER_DIRECT_WORDS:
            return RENDER_DIRECT
        return None
    return None


def render_paths(environ):
    """[path] of flat-render.txt in the app's folders (those the environment names), in order."""
    import os

    out = []
    for name in SETTINGS_DIRS:
        folder = str(environ.get(name, "") or "").strip()
        if folder:
            path = os.path.join(folder, RENDER_NAME)
            if path not in out:
                out.append(path)
    return out


def render_choice(environ, files=()):
    """(RENDER_DIRECT | RENDER_FBO, where): the environment variable first, then each file
    [(path, text or None: not there)] in order; nothing understood: (RENDER_DIRECT, "default")."""
    value = str(environ.get(RENDER_ENV, "") or "")
    choice = parse_render(value)
    if choice is not None:
        return choice, "%s=%s" % (RENDER_ENV, value.strip())
    for path, text in files:
        if text is None:
            continue
        choice = parse_render(text)
        if choice is not None:
            return choice, path
    return RENDER_DIRECT, "default"


class FboSize:
    """The fallback's framebuffer size bookkeeping: made again only when Qt's framebuffer (the flat
    screen's size in pixels) changes; a size under 1 pixel is never made."""

    def __init__(self):
        self.size = None

    @staticmethod
    def usable(width, height):
        try:
            return int(width) > 0 and int(height) > 0
        except Exception:
            return False

    def needs(self, width, height):
        """True when the framebuffer must be (re)made for width x height."""
        return self.usable(width, height) and self.size != (int(width), int(height))

    def made(self, width, height):
        self.size = (int(width), int(height))

    def forget(self):
        self.size = None


# -- small screens ----------------------------------------------------------------------------------
PHONE_SHORT_DP = 600  # Android's own line: a smallest width under 600 dp is a phone


def screen_kind(width, height):
    """'phone' or 'tablet' from the screen's size in Qt's device-independent pixels (Android's
    dp: Qt's high-DPI scaling makes them so)."""
    short = min(int(width or 0), int(height or 0))
    return "phone" if short < PHONE_SHORT_DP else "tablet"


# -- words: what Quest mode says, on a phone or tablet ------------------------------------------------
# no-tr: begin (exchanged in the English; what a person reads is FLAT_PLAIN)
FLAT_WORDS_FOR = (
    ("on the Quest only VR may draw the design (one OpenGL context: VR's)",
     "on a phone or tablet one OpenGL context draws the design: the 3D view's"),
    ("which never draws there", "which is drawn another way there"),
    ("the Quest's (not read here", "this device's (not read here"),
    ("on the Quest", "on a phone or tablet"),
)
# no-tr: end


def flat_words(text):
    """Quest mode's sentence for something turned off (quest_mode_core.no_pictures) in a phone or
    tablet's words."""
    text = str(text or "")
    for quest, flat in FLAT_WORDS_FOR:
        text = text.replace(quest, flat)
    return text


# What a PERSON reads on a phone or tablet when something that draws the design into a file is
# turned off: what cannot be done here and what to do instead, in plain words. (flat_words keeps
# the reason, "one OpenGL context draws the design": right for the log and the AI, not for a
# beginner; a phone-size test pass found it in Capture Image's message.)
FLAT_PLAIN = {
    "capture": tr("Capture Image does not work on a phone or tablet: here the 3D view can only draw on the "
                  "screen, not into a picture file. To "
                  "keep a picture of your design, take a screenshot (on most phones and tablets: hold "
                  "the power and volume-down buttons together), or open the design on a computer and "
                  "use Capture Image there."),
    "video": tr("Publishing a video does not work on a phone or tablet: here the 3D view can only draw on the "
                "screen, not into a video file. To "
                "make the video, open the design on a computer and publish it there."),
    "sim_animation": tr("Saving a simulation's animation does not work on a phone or tablet: here the 3D view can "
                        "only draw on the screen, not "
                        "into an animation file. To save it, open the design on a computer and save "
                        "the animation there."),
}


def flat_sentence(what, text):
    """The words for `what` turned off on a phone or tablet: FLAT_PLAIN's plain sentence when a
    person reads it, else Quest mode's `text` in a phone's words (flat_words)."""
    return FLAT_PLAIN.get(what) or flat_words(text)
