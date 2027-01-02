# SPDX-License-Identifier: LGPL-2.1-or-later
"""When an effect of Display Settings may be drawn (view_effects.py), decided without FreeCAD, Qt
or OpenGL: unit tested (test_effects_core.py).

- what_card_can: from what the graphics driver says about itself, which effects it cannot draw.
- Budget: what the effects cost; left out while the view moves on a slow card; one that is far
  too slow is given up.
- The settings' memory of a crash (MARK) and of what was seen to work (PROVED).
"""

import re
from .i18n import tjoin, tr

# effect -> what the menu calls it
NAMES = {
    "shadow": tr("Object Shadow"),
    "occlusion": tr("Ambient Occlusion"),
    "mirror": tr("Ground Reflection"),
    "samples": tr("Anti-Aliasing"),
}
EFFECTS = tuple(NAMES)
DRAWN = ("shadow", "occlusion", "mirror")  # with shaders

SLOW_MS = 12.0  # effects dearer than this together rest while the view moves
REST_MS = 180  # ... and are drawn this long after it stopped
TOO_SLOW_MS = 300.0  # one effect dearer than this, at rest, is given up
STRIKES = 3  # ... when it was so this many measured pictures in a row
LEAST_TEXTURE = 1024


def version(text):
    """(major, minor) at the start of an OpenGL or GLSL version text; (0, 0) for none."""
    found = re.match(r"\s*(?:OpenGL ES[-A-Z ]*)?(\d+)\.(\d+)", text or "")
    return (int(found.group(1)), int(found.group(2))) if found else (0, 0)


def what_card_can(gl, glsl, extensions, missing, texture, samples):
    """{effect: why it cannot be drawn} for a driver that says: OpenGL version `gl`, shader
    language `glsl`, `extensions` (names), functions it does not have (`missing`), the
    largest texture and the most samples per pixel. {}: everything can be tried."""
    out = {}
    number, words = version(gl), version(glsl)
    have = set(extensions)
    if number == (0, 0) or "ES" in (gl or "").split(" ")[:2]:
        return {e: tr("the 3D view does not draw with desktop OpenGL") for e in EFFECTS}
    buffers = number >= (3, 0) or "GL_ARB_framebuffer_object" in have
    lost = sorted(missing)
    for effect in EFFECTS:
        if not buffers:
            out[effect] = tr("the graphics driver (OpenGL {version}) cannot draw off screen", version="%d.%d" % number)
        elif lost:
            out[effect] = tr("the graphics driver has no {function}", function=lost[0])
        elif effect == "samples":
            if samples < 2:
                out[effect] = tr("the graphics card has one sample per pixel only")
        elif number < (2, 1) or words < (1, 20):
            out[effect] = tr(
                "the graphics driver is too old for it (OpenGL {version}; it needs 2.1)", version="%d.%d" % number
            )
        elif texture < LEAST_TEXTURE:
            out[effect] = tr("the graphics card takes pictures of {size} pixels at most", size=texture)
    return out


def sentence(effects, why):
    """What the person reads when effects were switched off."""
    names = [NAMES[e] for e in EFFECTS if e in effects]
    said = tjoin(", ", names[:-1] or names)
    if len(names) > 1:
        said = tr("{names} and {last}", names=said, last=names[-1])
    return tr("{effects} switched off: {why}. The rest of the picture is as before. To try again, choose it " \
        "in Display Settings > Effects.", effects=said, why=why)


# -- what the settings remember -------------------------------------------------------------------
def names_in(text):
    """The effects in a stored list ("shadow,mirror"); unknown words are left out."""
    if text == "testing":  # (written by the first version of this, for all at once)
        return list(EFFECTS)
    return [e for e in EFFECTS if e in (text or "").split(",")]


def proved(stored, card, effects):
    """Which of `effects` still have to be tried with a mark in the settings: those not seen
    to work on this very card and driver."""
    known, _sep, names = (stored or "").rpartition("|")
    good = names_in(names) if known == card else []
    return [e for e in EFFECTS if e in effects and e not in good]


def prove(stored, card, effects):
    """The stored text with `effects` seen to work on this card."""
    known, _sep, names = (stored or "").rpartition("|")
    good = names_in(names) if known == card else []
    return "%s|%s" % (card, ",".join(e for e in EFFECTS if e in good or e in effects))


# -- what they cost ----------------------------------------------------------------------------------
class Budget:
    """Whether the effects are drawn in this frame. Their cost is measured (the first frames,
    then every 30th); once it is above SLOW_MS they are left out while the view moves and come
    back when it rests, so turning a big design stays as quick as without them."""

    def __init__(self):
        self.cost = None  # of all, ms
        self.costs = {}  # effect -> ms
        self.frames = 0
        self.last_view = None
        self.strikes = {}

    def measure_now(self):
        return self.frames < 3 or self.frames % 30 == 0 or bool(self.strikes)

    def spent(self, costs):
        """What each effect took in this frame ({effect: ms})."""
        first = self.cost is None or self.frames <= 3
        for effect, ms in costs.items():
            known = self.costs.get(effect)
            if known is None:
                self.costs[effect] = ms
            else:  # the first frame also compiles the shaders: the lowest of the first counts
                self.costs[effect] = min(known, ms) if first else 0.5 * known + 0.5 * ms
            if self.frames > 1 and ms > TOO_SLOW_MS:
                many = STRIKES if ms > 10 * TOO_SLOW_MS else 1  # (seconds: once is enough)
                self.strikes[effect] = self.strikes.get(effect, 0) + many
            else:
                self.strikes.pop(effect, None)
        self.cost = sum(self.costs.values())

    def hopeless(self):
        """[(effect, ms)] that were far too slow several times in a row."""
        return [(e, self.costs[e]) for e, n in self.strikes.items() if n >= STRIKES]

    def slow(self):
        return self.cost is not None and self.frames >= 2 and self.cost > SLOW_MS

    def wants(self, view_key):
        """True: draw them now. view_key: the camera (any comparable value)."""
        moved = self.last_view is not None and view_key != self.last_view
        self.last_view = view_key
        return not (moved and self.slow())
