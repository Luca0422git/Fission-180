# SPDX-License-Identifier: LGPL-2.1-or-later
"""The OpenGL half of the 3D view's effects (view_effects.py): smooth edges for a view made
without them, Object Shadow, Ambient Occlusion and Ground Reflection, as a few full-screen
steps on the picture Coin has just drawn. Raw OpenGL through ctypes (FreeCAD ships no
PyOpenGL); every function is asked from the view's own OpenGL context.

What happens in a frame (Painter.before / scene / after, called from inside Coin's drawing):

  before   Anti-Aliasing: a buffer with several samples per pixel takes the place of the
           view's own. The two pictures the effects need are drawn: the bodies as the light
           sees them (only when something changed), and the bodies upside down under the ground.
  scene    the solid things are drawn, the see-through ones not yet: their depth is copied,
           and from it alone every pixel's place, facing, openness (ambient occlusion) and
           whether the light reaches it are worked out; the picture is darkened there. Then the
           reflection is laid on the ground.
  after    Anti-Aliasing: the samples are averaged into the view's own buffer.

Nothing of the design's scene is changed: hover, selection and colours are drawn as always and
darkened with the face they lie on.
"""

import ctypes
import time

from . import effects_core, lighting_core
from .i18n import tr

CLOCK = time.perf_counter  # (tests drive their own)

# -- OpenGL's numbers ----------------------------------------------------------------------------
READ_FB, DRAW_FB, FRAMEBUFFER = 0x8CA8, 0x8CA9, 0x8D40
FB_BINDING, SAMPLES, MAX_SAMPLES, VIEWPORT = 0x8CA6, 0x80A9, 0x8D57, 0x0BA2
COLOR0, DEPTH_ATT, DEPTH_STENCIL_ATT, RENDERBUFFER = 0x8CE0, 0x8D00, 0x821A, 0x8D41
FB_COMPLETE, RGBA8, D24S8 = 0x8CD5, 0x8058, 0x88F0
TEXTURE_2D, TEXTURE0, RGBA, UBYTE = 0x0DE1, 0x84C0, 0x1908, 0x1401
DEPTH_STENCIL, UINT_24_8, DEPTH_COMPONENT, UINT = 0x84F9, 0x84FA, 0x1902, 0x1405
MIN_FILTER, MAG_FILTER, WRAP_S, WRAP_T = 0x2801, 0x2800, 0x2802, 0x2803
NEAREST, LINEAR, CLAMP_TO_EDGE = 0x2600, 0x2601, 0x812F
COLOR_BIT, DEPTH_BIT, STENCIL_BIT, ALL_ATTRIB = 0x4000, 0x100, 0x400, 0xFFFFFFFF
DEPTH_TEST, LIGHTING, BLEND, CULL_FACE, MULTISAMPLE = 0x0B71, 0x0B50, 0x0BE2, 0x0B44, 0x809D
ALPHA_TEST, SCISSOR_TEST, POLYGON_STIPPLE, FOG = 0x0BC0, 0x0C11, 0x0B42, 0x0B60
CLIP_PLANE0 = 0x3000
SRC_ALPHA, ONE_MINUS_SRC_ALPHA, ZERO, ONE = 0x0302, 0x0303, 0, 1
PROJECTION, MODELVIEW, PROJECTION_MATRIX, MODELVIEW_MATRIX = 0x1701, 0x1700, 0x0BA7, 0x0BA6
VERTEX_SHADER, FRAGMENT_SHADER, COMPILE_OK, LINK_OK = 0x8B31, 0x8B30, 0x8B81, 0x8B82
POLYGON_OFFSET_FILL = 0x8037
QUADS, FRONT_AND_BACK, FILL = 7, 0x0408, 0x1B02

_u, _i, _f, _d = ctypes.c_uint, ctypes.c_int, ctypes.c_float, ctypes.c_double
_p = ctypes.c_void_p
_FUNCTIONS = {
    "glGetIntegerv": (None, _u, _p),
    "glGetFloatv": (None, _u, _p),
    "glGetString": (ctypes.c_char_p, _u),
    "glReadPixels": (None, _i, _i, _i, _i, _u, _u, _p),
    "glScissor": (None, _i, _i, _i, _i),
    "glGetError": (_u,),
    "glFinish": (None,),
    "glEnable": (None, _u),
    "glDisable": (None, _u),
    "glPushAttrib": (None, _u),
    "glPopAttrib": (None,),
    "glMatrixMode": (None, _u),
    "glLoadMatrixf": (None, _p),
    "glViewport": (None, _i, _i, _i, _i),
    "glClearColor": (None, _f, _f, _f, _f),
    "glClearDepth": (None, _d),
    "glClear": (None, _u),
    "glColorMask": (None, ctypes.c_ubyte, ctypes.c_ubyte, ctypes.c_ubyte, ctypes.c_ubyte),
    "glDepthMask": (None, ctypes.c_ubyte),
    "glPolygonMode": (None, _u, _u),
    "glPolygonOffset": (None, _f, _f),
    "glBegin": (None, _u),
    "glEnd": (None,),
    "glVertex3f": (None, _f, _f, _f),
    "glGenTextures": (None, _i, _p),
    "glDeleteTextures": (None, _i, _p),
    "glBindTexture": (None, _u, _u),
    "glTexParameteri": (None, _u, _u, _i),
    "glTexImage2D": (None, _u, _i, _i, _i, _i, _i, _u, _u, _p),
    "glActiveTexture": (None, _u),
    "glBlendFuncSeparate": (None, _u, _u, _u, _u),
    "glGenFramebuffers": (None, _i, _p),
    "glDeleteFramebuffers": (None, _i, _p),
    "glBindFramebuffer": (None, _u, _u),
    "glFramebufferTexture2D": (None, _u, _u, _u, _u, _i),
    "glCheckFramebufferStatus": (_u, _u),
    "glBlitFramebuffer": (None, _i, _i, _i, _i, _i, _i, _i, _i, _u, _u),
    "glGenRenderbuffers": (None, _i, _p),
    "glDeleteRenderbuffers": (None, _i, _p),
    "glBindRenderbuffer": (None, _u, _u),
    "glRenderbufferStorageMultisample": (None, _u, _i, _u, _i, _i),
    "glFramebufferRenderbuffer": (None, _u, _u, _u, _u),
    "glCreateShader": (_u, _u),
    "glShaderSource": (None, _u, _i, _p, _p),
    "glCompileShader": (None, _u),
    "glGetShaderiv": (None, _u, _u, _p),
    "glGetShaderInfoLog": (None, _u, _i, _p, _p),
    "glCreateProgram": (_u,),
    "glAttachShader": (None, _u, _u),
    "glLinkProgram": (None, _u),
    "glGetProgramiv": (None, _u, _u, _p),
    "glUseProgram": (None, _u),
    "glDeleteProgram": (None, _u),
    "glDeleteShader": (None, _u),
    "glGetUniformLocation": (_i, _u, ctypes.c_char_p),
    "glUniform1i": (None, _i, _i),
    "glUniform1f": (None, _i, _f),
    "glUniform2f": (None, _i, _f, _f),
    "glUniform3f": (None, _i, _f, _f, _f),
    "glUniformMatrix4fv": (None, _i, _i, ctypes.c_ubyte, _p),
}


def _quietly(text):
    """The compiler's own words, for whoever looks into it: FreeCAD's log file, not the person."""
    try:
        import FreeCAD as App

        App.Console.PrintLog("[Fission 180] %s\n" % text.strip())
    except Exception:
        pass


class Unavailable(Exception):
    """This computer's OpenGL cannot draw an effect (the text says why)."""


def _address(context, name):
    address = context.getProcAddress(name.encode())
    return int(address) if address else 0


class GL:
    """The OpenGL functions of the current context, called by name: gl.glClear(...)."""

    def __init__(self, context):
        self.missing = []
        kind = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)
        for name, (result, *arguments) in _FUNCTIONS.items():
            address = _address(context, name)
            if address:
                setattr(self, name, kind(result, *arguments)(address))
            else:
                self.missing.append(name)

    def words(self, what):
        try:
            return (self.glGetString(what) or b"").decode("latin-1")
        except AttributeError:
            return ""

    def errors(self):
        """OpenGL's own list of mistakes since the last call, emptied."""
        found = []
        while len(found) < 20:  # (a lost context answers for ever)
            code = self.glGetError()
            if not code:
                break
            found.append(code)
        return found

    def integer(self, what, count=1):
        box = (_i * max(4, count))()
        self.glGetIntegerv(what, box)
        return box[0] if count == 1 else list(box[:count])

    def matrix(self, what):
        """A 4 x 4 matrix as rows (OpenGL gives columns)."""
        box = (_f * 16)()
        self.glGetFloatv(what, box)
        return [[box[c * 4 + r] for c in range(4)] for r in range(4)]

    def one(self, maker):
        box = (_u * 1)()
        getattr(self, maker)(1, box)
        return box[0]

    def drop(self, killer, number):
        if number:
            getattr(self, killer)(1, (_u * 1)(number))


def inverse(m):
    """The inverse of a 4 x 4 matrix (rows); Unavailable for a flat one."""
    a = [list(row) + [1.0 if i == j else 0.0 for j in range(4)] for i, row in enumerate(m)]
    for col in range(4):
        pivot = max(range(col, 4), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-30:
            raise Unavailable(tr("the camera's matrix has no inverse"))
        a[col], a[pivot] = a[pivot], a[col]
        k = a[col][col]
        a[col] = [v / k for v in a[col]]
        for r in range(4):
            if r != col and a[r][col]:
                k = a[r][col]
                a[r] = [v - k * w for v, w in zip(a[r], a[col])]
    return [row[4:] for row in a]


def product(a, b):
    return [[sum(a[r][k] * b[k][c] for k in range(4)) for c in range(4)] for r in range(4)]


# -- the shaders ---------------------------------------------------------------------------------
SCREEN = "void main() { gl_Position = gl_Vertex; }"

# red: how much of the surroundings a point sees; green: how much of the key light is lost
SHADE = """
uniform sampler2D depthTex;
uniform sampler2D shadowTex;
uniform mat4 fromClip;
uniform mat4 toLight;
uniform vec2 pixel;
uniform vec3 toKey;
uniform float radius;
uniform float perPixel;
uniform float occlusion;
uniform float shadow;
uniform float lift;
uniform float shadowPixel;
uniform float grain;

vec3 at(vec2 uv, float depth)
{
    vec4 h = fromClip * vec4(vec3(uv, depth) * 2.0 - 1.0, 1.0);
    return h.xyz / h.w;
}

vec3 place(vec2 uv) { return at(uv, texture2D(depthTex, uv).r); }

vec3 nearer(vec3 a, vec3 b) { return dot(a, a) < dot(b, b) ? a : b; }

void main()
{
    vec2 uv = gl_FragCoord.xy * pixel;
    float depth = texture2D(depthTex, uv).r;
    if (depth >= 1.0) { gl_FragColor = vec4(1.0, 0.0, 0.0, 1.0); return; }
    vec3 p = at(uv, depth);
    float unsure = 4.0 * length(at(uv, depth - grain) - p);  // one step of the depth numbers
    vec3 dx = nearer(place(uv + vec2(pixel.x, 0.0)) - p, p - place(uv - vec2(pixel.x, 0.0)));
    vec3 dy = nearer(place(uv + vec2(0.0, pixel.y)) - p, p - place(uv - vec2(0.0, pixel.y)));
    vec3 n = normalize(cross(dx, dy));
    float open = 1.0;
    if (occlusion > 0.0) {
        float size = radius / max(perPixel * (gl_ProjectionMatrix[3][3] > 0.5 ? 1.0 : -p.z), 1e-9);
        size = clamp(size, 3.0, 64.0);
        vec2 cell = mod(floor(gl_FragCoord.xy), 4.0);
        float turn = (cell.x * 4.0 + mod(cell.y * 7.0 + cell.x * 3.0, 4.0)) * 0.3926991;
        float sum = 0.0;
        for (int i = 0; i < 10; ++i) {
            float k = (float(i) + 0.5) / 10.0;
            float a = turn + float(i) * 2.3999632;
            vec3 v = place(uv + vec2(cos(a), sin(a)) * k * size * pixel) - p;
            float vv = dot(v, v);
            float near = max(0.0, 1.0 - vv / (radius * radius));
            sum += near * max(0.0, (dot(v, n) - unsure) / sqrt(vv + 1e-12) - 0.12);
        }
        open = clamp(1.0 - occlusion * sum / 10.0, 0.0, 1.0);
    }
    float lost = 0.0;
    float facing = dot(n, toKey);
    if (shadow > 0.0 && facing > 0.0) {
        vec4 s = toLight * vec4(p + n * (lift + unsure), 1.0);
        for (int x = -1; x <= 1; ++x)
            for (int y = -1; y <= 1; ++y)
                if (texture2D(shadowTex, s.xy + vec2(float(x), float(y)) * shadowPixel).r < s.z)
                    lost += 1.0 / 9.0;
        lost *= shadow * min(1.0, facing * 1.6);
    }
    gl_FragColor = vec4(open, lost, 0.0, 1.0);
}
"""

# the 4 x 4 pattern of SHADE averaged out (over pixels at the same depth), as darkness
LAY = """
uniform sampler2D depthTex;
uniform sampler2D shadeTex;
uniform vec2 pixel;
uniform float depthStep;
void main()
{
    vec2 uv = gl_FragCoord.xy * pixel;
    float d = texture2D(depthTex, uv).r;
    if (d >= 1.0) discard;
    vec2 sum = vec2(0.0);
    float weight = 0.0;
    for (int x = -2; x < 2; ++x)
        for (int y = -2; y < 2; ++y) {
            vec2 at = uv + (vec2(float(x), float(y)) + 0.5) * pixel;
            float w = max(0.02, 1.0 - abs(texture2D(depthTex, at).r - d) * depthStep);
            sum += texture2D(shadeTex, at).rg * w;
            weight += w;
        }
    sum /= weight;
    gl_FragColor = vec4(0.0, 0.0, 0.02, 1.0 - sum.x * (1.0 - sum.y));
}
"""

GROUND = """
varying vec3 at;
void main() { at = gl_Vertex.xyz; gl_ClipVertex = gl_ModelViewMatrix * gl_Vertex; gl_Position = ftransform(); }
"""

MIRROR = """
uniform sampler2D mirrorTex;
uniform vec2 pixel;
uniform vec3 middle;
uniform float reach;
uniform float strength;
varying vec3 at;
void main()
{
    vec2 uv = gl_FragCoord.xy * pixel;
    vec4 c = vec4(0.0);
    for (int x = -1; x <= 1; ++x)
        for (int y = -1; y <= 1; ++y) c += texture2D(mirrorTex, uv + vec2(float(x), float(y)) * pixel);
    if (c.a < 0.01) discard;
    float fade = clamp(1.0 - length(at.xy - middle.xy) / reach, 0.0, 1.0);
    gl_FragColor = vec4(c.rgb / c.a, c.a / 9.0 * strength * fade);
}
"""


class Program:
    def __init__(self, gl, name, vertex, fragment):
        self.gl = gl
        self.where = {}
        self.number = gl.glCreateProgram()
        for kind, text in ((VERTEX_SHADER, vertex), (FRAGMENT_SHADER, fragment)):
            shader = gl.glCreateShader(kind)
            source = ctypes.c_char_p(("#version 120\n" + text).encode())
            gl.glShaderSource(shader, 1, ctypes.byref(source), None)
            gl.glCompileShader(shader)
            ok = (_i * 1)()
            gl.glGetShaderiv(shader, COMPILE_OK, ok)
            if not ok[0]:
                text = ctypes.create_string_buffer(1000)
                gl.glGetShaderInfoLog(shader, 999, None, text)
                _quietly("effects: the %s shader: %s" % (name, text.value.decode("utf-8", "replace")))  # no-tr
                raise Unavailable(tr("the graphics driver does not take its shader"))
            gl.glAttachShader(self.number, shader)
            gl.glDeleteShader(shader)  # (goes with the program)
        gl.glLinkProgram(self.number)
        ok = (_i * 1)()
        gl.glGetProgramiv(self.number, LINK_OK, ok)
        if not ok[0]:
            raise Unavailable(tr("the graphics driver cannot put its shader together ({name})", name=name))

    def use(self, **values):
        gl = self.gl
        gl.glUseProgram(self.number)
        for name, value in values.items():
            if name not in self.where:
                self.where[name] = gl.glGetUniformLocation(self.number, name.encode())
            at = self.where[name]
            if isinstance(value, int):
                gl.glUniform1i(at, value)
            elif isinstance(value, float):
                gl.glUniform1f(at, value)
            elif len(value) == 2:
                gl.glUniform2f(at, *value)
            elif len(value) == 3:
                gl.glUniform3f(at, *value)
            else:
                flat = (_f * 16)(*[value[r][c] for c in range(4) for r in range(4)])
                gl.glUniformMatrix4fv(at, 1, 0, flat)


# the kinds of depth buffer a view (or a picture being saved) can have; a copy needs the same
DEPTHS = [
    (D24S8, DEPTH_STENCIL, UINT_24_8, DEPTH_STENCIL_ATT),
    (0x81A6, DEPTH_COMPONENT, UINT, DEPTH_ATT),  # 24 bits
    (0x81A7, DEPTH_COMPONENT, UINT, DEPTH_ATT),  # 32 bits
    (0x81A5, DEPTH_COMPONENT, UINT, DEPTH_ATT),  # 16 bits
    (0x8CAC, DEPTH_COMPONENT, 0x1406, DEPTH_ATT),  # 32 bits, floating point
]


class Target:
    """A picture to draw into: colour and depth textures, or (samples > 0) multisampled
    buffers that are only copied out of."""

    def __init__(self, gl, width, height, samples=0, depth=None):
        self.gl, self.size, self.samples = gl, (width, height), samples
        self.depth_form = depth or DEPTHS[0]
        self.colour = self.depth = 0
        held = gl.integer(FB_BINDING)
        self.number = gl.one("glGenFramebuffers")
        gl.glBindFramebuffer(FRAMEBUFFER, self.number)
        try:
            if samples:
                self.colour = self._buffer(RGBA8, COLOR0)
                self.depth = self._buffer(D24S8, DEPTH_STENCIL_ATT)
            else:
                self.colour = self._texture(RGBA8, RGBA, UBYTE, COLOR0, LINEAR)
                self.depth = self._texture(*self.depth_form, NEAREST)
            status = gl.glCheckFramebufferStatus(FRAMEBUFFER)
            if status != FB_COMPLETE:
                raise Unavailable(tr("the graphics card refuses a {width} x {height} buffer (0x{code})", width="%d" % (width,), height="%d" % (height,), code="%x" % (status,)))
        finally:
            gl.glBindFramebuffer(FRAMEBUFFER, held)

    def _buffer(self, form, where):
        gl = self.gl
        number = gl.one("glGenRenderbuffers")
        gl.glBindRenderbuffer(RENDERBUFFER, number)
        gl.glRenderbufferStorageMultisample(RENDERBUFFER, self.samples, form, *self.size)
        gl.glFramebufferRenderbuffer(FRAMEBUFFER, where, RENDERBUFFER, number)
        gl.glBindRenderbuffer(RENDERBUFFER, 0)
        return number

    def _texture(self, form, layout, kind, where, smooth):
        gl = self.gl
        number = gl.one("glGenTextures")
        gl.glBindTexture(TEXTURE_2D, number)
        for what, value in (
            (MIN_FILTER, smooth),
            (MAG_FILTER, smooth),
            (WRAP_S, CLAMP_TO_EDGE),
            (WRAP_T, CLAMP_TO_EDGE),
        ):
            gl.glTexParameteri(TEXTURE_2D, what, value)
        gl.glTexImage2D(TEXTURE_2D, 0, form, *self.size, 0, layout, kind, None)
        gl.glFramebufferTexture2D(FRAMEBUFFER, where, TEXTURE_2D, number, 0)
        gl.glBindTexture(TEXTURE_2D, 0)
        return number

    def free(self):
        killer = "glDeleteRenderbuffers" if self.samples else "glDeleteTextures"
        self.gl.drop(killer, self.colour)
        self.gl.drop(killer, self.depth)
        self.gl.drop("glDeleteFramebuffers", self.number)
        self.colour = self.depth = self.number = 0


SHADOW_SIZE = 2048
TRIAL = 32  # pixels of a trial picture


LEFT = []  # [("texture" or "program", number)] of closed views


class Painter:
    """The effects of one 3D view, in its OpenGL context. `want`: a dict the caller keeps up
    to date before each frame:
      samples     Anti-Aliasing: samples per pixel (0: off)
      occlusion   Ambient Occlusion on
      shadow      Object Shadow on
      mirror      Ground Reflection on
      key         the way the key light shines (world)
      ball        (centre, radius) round the bodies
      ground      the ground's height
      stamp       changes when the bodies do
      draw_light(size), draw_mirror(size)   draw the bodies into the bound picture"""

    def __init__(self, context, shared=False):
        """shared: whether the context shares its textures with the other views'."""
        self.gl = GL(context)
        self.shared = shared
        self.targets = {}
        self.programs = {}
        self.shadow_stamp = None
        self.held = None  # the view's own buffer while the samples stand in for it
        self.mirrored = False
        self.effects = True
        self.depth_form = None  # the view buffer's kind of depth, once found
        self.failed = {}  # effect -> why; it is left out from then on, the frame goes on
        self.tried = set()  # effects whose trial picture came out right
        self.measuring = False
        self.costs = {}  # effect -> ms of this frame, while measuring
        self.frames = 0
        self._ask()
        self.shadows_drawn = 0  # (tests: only drawn again when something changed)

    # -- what this card can do ------------------------------------------------------------------
    def _ask(self):
        gl = self.gl
        self.card = " | ".join(gl.words(w) for w in (0x1F00, 0x1F01, 0x1F02))
        self.most_samples = self.most_texture = 0
        extensions = ()
        if "glGetIntegerv" not in gl.missing and "glGetError" not in gl.missing:
            self.most_texture = gl.integer(0x0D33)
            self.most_samples = gl.integer(MAX_SAMPLES)  # (unknown to an old driver: 0)
            extensions = gl.words(0x1F03).split()
            gl.errors()
        self.shadow_size = min(SHADOW_SIZE, self.most_texture)
        self.cannot = effects_core.what_card_can(
            gl.words(0x1F02),
            gl.words(0x8B8C),
            extensions,
            gl.missing,
            self.most_texture,
            self.most_samples,
        )

    def ready(self, want, effect):
        """Whether `effect` is asked for and works here. The first time it draws a small trial
        picture off screen with the effect's own code and looks at the result: a shader that
        does not compile, a buffer the card refuses or a wrong picture shows there, not in the
        design."""
        if not want[effect] or effect in self.failed:
            return False
        if effect in self.cannot:
            self.failed[effect] = self.cannot[effect]
            return False
        if effect not in self.tried:
            try:
                self._aside(lambda: getattr(self, "_trial_" + effect)(want))
                self.tried.add(effect)
            except Exception as exc:
                self.failed[effect] = str(exc)
                return False
        return True

    def _attempt(self, effects, run):
        """run() for these effects in a frame; False (and they are given up) when it fails.
        OpenGL is asked for mistakes in the first frames."""
        checking = self.frames < 3
        if checking:
            self.gl.errors()
        try:
            if self.measuring:
                self.gl.glFinish()
                began = CLOCK()
            run()
            if self.measuring:
                self.gl.glFinish()
                took = (CLOCK() - began) * 1000.0
                self.costs[effects[-1]] = self.costs.get(effects[-1], 0.0) + took
            wrong = self.gl.errors() if checking else []
            if wrong:
                raise Unavailable(tr("the graphics driver reports error 0x{code}", code="%x" % (wrong[0]),))
            return True
        except Exception as exc:
            for effect in effects:
                self.failed[effect] = str(exc)
            return False

    def _aside(self, run):
        """run() and then every buffer, camera and setting as it was."""
        gl = self.gl
        view = gl.integer(FB_BINDING)
        x, y, w, h = gl.integer(VIEWPORT, 4)
        try:
            self._nested(lambda _size: run(), None)
        finally:
            gl.glUseProgram(0)
            gl.glBindFramebuffer(FRAMEBUFFER, view)
            gl.glViewport(x, y, w, h)
            self._drop("stage", "depth", "shade", "mirror", "samples")
            self.depth_form = None
            self.shadow_stamp = None

    def _stage(self, half):
        """A small white picture to try on: nothing in its left half, a flat face (half: 0.5
        deep) in its right one."""
        gl = self.gl
        stage = self._target("stage", TRIAL, TRIAL)
        gl.glBindFramebuffer(FRAMEBUFFER, stage.number)
        gl.glViewport(0, 0, TRIAL, TRIAL)
        plain = (_f * 16)(*[1.0 if i % 5 == 0 else 0.0 for i in range(16)])
        for which in (PROJECTION, MODELVIEW):
            gl.glMatrixMode(which)
            gl.glLoadMatrixf(plain)
        for what in (SCISSOR_TEST, LIGHTING, CULL_FACE, ALPHA_TEST, BLEND, POLYGON_STIPPLE, FOG):
            gl.glDisable(what)
        gl.glPolygonMode(FRONT_AND_BACK, FILL)
        self._clear((1.0, 1.0, 1.0), 1.0)
        if half:
            gl.glEnable(SCISSOR_TEST)
            gl.glScissor(TRIAL // 2, 0, TRIAL // 2, TRIAL)
            gl.glClearDepth(0.5)
            gl.glClear(DEPTH_BIT)
            gl.glDisable(SCISSOR_TEST)
        gl.glDepthMask(0)
        return stage

    def _clear(self, colour, depth):
        gl = self.gl
        gl.glColorMask(1, 1, 1, 1)
        gl.glDepthMask(1)
        gl.glClearColor(*colour, 1.0)
        gl.glClearDepth(depth)
        gl.glClear(COLOR_BIT | DEPTH_BIT)

    def _seen(self, x, y):
        """(r, g, b) 0..1 of the bound picture's pixel."""
        box = (ctypes.c_ubyte * 4)()
        self.gl.glReadPixels(x, y, 1, 1, RGBA, UBYTE, box)
        return tuple(c / 255.0 for c in box[:3])

    def _expect(self, what, x, y, colour):
        seen = self._seen(x, y)
        wrong = self.gl.errors()
        if wrong:
            raise Unavailable(tr("the graphics driver reports error 0x{code} in a trial picture", code="%x" % (wrong[0]),))
        if max(abs(a - b) for a, b in zip(seen, colour)) > 0.08:
            raise Unavailable(
                tr(
                    "a trial picture came out wrong ({place}: {seen}, not {expected})",
                    place=what,
                    seen="%.2f %.2f %.2f" % seen,
                    expected="%.2f %.2f %.2f" % colour,
                )
            )

    def _trial_shade(self, shadow):
        gl = self.gl
        gl.errors()
        light = None
        if shadow:  # something nearer the light than everything: all in shadow
            light = self._target("light", self.shadow_size, self.shadow_size)
            gl.glBindFramebuffer(FRAMEBUFFER, light.number)
            gl.glDisable(SCISSOR_TEST)
            self._clear((0.0, 0.0, 0.0), 0.0)
        stage = self._stage(half=True)
        want = {"shadow": shadow, "occlusion": not shadow}
        self._shade(dict(want, key=(0.0, 0.0, -1.0), ball=((0.0, 0.0, 0.0), 1.0)), light)
        gl.glBindFramebuffer(FRAMEBUFFER, stage.number)
        left = 1.0 - (SHADOW if shadow else 0.0)
        self._expect(tr("the background"), TRIAL // 4, TRIAL // 2, (1.0, 1.0, 1.0))
        self._expect(tr("a face"), TRIAL * 3 // 4, TRIAL // 2, (left, left, left))

    def _trial_shadow(self, _want):
        self._trial_shade(True)

    def _trial_occlusion(self, _want):
        self._trial_shade(False)

    def _trial_mirror(self, _want):
        gl = self.gl
        gl.errors()
        target = self._target("mirror", TRIAL, TRIAL)
        gl.glBindFramebuffer(FRAMEBUFFER, target.number)
        gl.glDisable(SCISSOR_TEST)
        self._clear((1.0, 0.0, 0.0), 1.0)
        self._stage(half=False)
        self._mirror({"ball": ((0.0, 0.0, 0.0), 1.0), "ground": 0.0})
        rest = 1.0 - REFLECTION
        self._expect(tr("the ground"), TRIAL // 2, TRIAL // 2, (1.0, rest, rest))

    def _trial_samples(self, want):
        gl = self.gl
        gl.errors()
        if gl.integer(SAMPLES) > 1:
            return  # (the view has samples of its own)
        stage = self._stage(half=False)
        many = self._target("samples", TRIAL, TRIAL, min(want["samples"], self.most_samples))
        gl.glBindFramebuffer(READ_FB, stage.number)
        gl.glBindFramebuffer(DRAW_FB, many.number)
        self._whole(TRIAL, TRIAL, COLOR_BIT)
        gl.glBindFramebuffer(READ_FB, stage.number)
        gl.glBindFramebuffer(DRAW_FB, stage.number)
        self._clear((1.0, 0.0, 0.0), 1.0)
        gl.glBindFramebuffer(READ_FB, many.number)
        self._whole(TRIAL, TRIAL, COLOR_BIT)
        gl.glBindFramebuffer(FRAMEBUFFER, stage.number)
        self._expect("smoothed", TRIAL // 2, TRIAL // 2, (1.0, 1.0, 1.0))  # (white came back)

    # -- keeping pictures -----------------------------------------------------------------------
    def _target(self, name, width, height, samples=0, depth=None):
        have = self.targets.get(name)
        if have is not None and (have.size, have.samples) == ((width, height), samples):
            return have
        if have is not None:
            have.free()
            del self.targets[name]
        self.targets[name] = Target(self.gl, width, height, samples, depth)
        return self.targets[name]

    def _drop(self, *names):
        for name in names:
            target = self.targets.pop(name, None)
            if target is not None:
                target.free()

    def _program(self, name, vertex, fragment):
        if name not in self.programs:
            self.programs[name] = Program(self.gl, name, vertex, fragment)
        return self.programs[name]

    def free(self):
        self._drop(*list(self.targets))
        for program in self.programs.values():
            self.gl.glDeleteProgram(program.number)
        self.programs = {}
        self.shadow_stamp = None

    def abandon(self):
        """The view is gone, and its OpenGL context with it: its textures are shared with the
        other views' contexts and live on, so the next frame drawn anywhere deletes them."""
        if self.shared:
            for target in self.targets.values():
                if not target.samples:
                    LEFT.extend(("texture", n) for n in (target.colour, target.depth) if n)
            LEFT.extend(("program", p.number) for p in self.programs.values())
        self.targets, self.programs = {}, {}

    def _sweep(self):
        while LEFT and self.shared:
            kind, number = LEFT.pop()
            if kind == "texture":
                self.gl.drop("glDeleteTextures", number)
            else:
                self.gl.glDeleteProgram(number)

    # -- a frame ----------------------------------------------------------------------------------
    def before(self, want, effects=True):
        """effects False: this frame does without them (Budget), their pictures are kept."""
        gl = self.gl
        self.effects = effects
        self.costs = {}
        self.held = None
        self.shaded = self.mirrored = False
        self._sweep()
        view = gl.integer(FB_BINDING)
        x, y, w, h = gl.integer(VIEWPORT, 4)
        if effects:
            for effect, run in (("shadow", self._light_picture), ("mirror", self._mirror_picture)):
                if self.ready(want, effect):
                    self._attempt([effect], lambda: self._aside_view(run, want, w, h, view, x, y))
            occlusion, shadow = self.ready(want, "occlusion"), self.ready(want, "shadow")
            self.shaded = occlusion or shadow
            self.mirrored = self.ready(want, "mirror")
            for name, used in (
                ("light", shadow),
                ("mirror", self.mirrored),
                ("depth", self.shaded),
                ("shade", self.shaded),
            ):
                if not used:
                    self._drop(name)
        if gl.integer(SAMPLES) > 1:  # (a view made with Anti-Aliasing on has its own samples)
            (gl.glEnable if want["samples"] else gl.glDisable)(MULTISAMPLE)
        elif not want["samples"]:
            self._drop("samples")
        elif effects and self.ready(want, "samples"):
            if not self._attempt(["samples"], lambda: self._begin_samples(want, view, x + w, y + h)):
                self.held = None
                gl.glBindFramebuffer(FRAMEBUFFER, view)
        self.began = CLOCK()

    def _aside_view(self, run, want, w, h, view, x, y):
        gl = self.gl
        try:
            run(want, w, h)
        finally:
            gl.glBindFramebuffer(FRAMEBUFFER, view)
            gl.glViewport(x, y, w, h)

    def _begin_samples(self, want, view, w, h):
        gl = self.gl
        # (a card may have fewer samples than asked for: it takes what it has)
        target = self._target("samples", w, h, min(want["samples"], self.most_samples))
        gl.glBindFramebuffer(READ_FB, view)
        gl.glBindFramebuffer(DRAW_FB, target.number)
        self._whole(w, h, COLOR_BIT)
        gl.glBindFramebuffer(FRAMEBUFFER, target.number)
        gl.glPushAttrib(ALL_ATTRIB)  # (see-through things drawn last leave depth unwritable)
        gl.glDepthMask(1)
        gl.glClearDepth(1.0)
        gl.glClear(DEPTH_BIT)
        gl.glPopAttrib()
        gl.glEnable(MULTISAMPLE)
        self.held = view

    def _whole(self, w, h, bits):
        self.gl.glBlitFramebuffer(0, 0, w, h, 0, 0, w, h, bits, NEAREST)

    def after(self):
        view, self.held = self.held, None
        target = self.targets.get("samples")
        if view is not None and target is not None:
            if not self._attempt(["samples"], lambda: self._end_samples(view, target)):
                self.gl.glBindFramebuffer(FRAMEBUFFER, view)
        self.frames += 1

    def _end_samples(self, view, target):
        gl = self.gl
        gl.glBindFramebuffer(READ_FB, target.number)
        gl.glBindFramebuffer(DRAW_FB, view)
        self._whole(*target.size, COLOR_BIT)
        gl.glBindFramebuffer(FRAMEBUFFER, view)

    def _light_picture(self, want, _w, _h):
        size = self.shadow_size
        target = self._target("light", size, size)
        if self.shadow_stamp != want["stamp"]:
            self.gl.glBindFramebuffer(FRAMEBUFFER, target.number)
            self._blank(size, size)
            self._nested(want["draw_light"], size)
            self.shadow_stamp = want["stamp"]
            self.shadows_drawn += 1

    def _mirror_picture(self, want, w, h):
        target = self._target("mirror", w, h)
        self.gl.glBindFramebuffer(FRAMEBUFFER, target.number)
        self._blank(w, h)
        self._nested(want["draw_mirror"], (w, h))

    def _nested(self, draw, size):
        """Coin draws the bodies in the middle of drawing something else: OpenGL's settings,
        lamps, which way round a face runs, and the camera are put back afterwards (Coin
        remembers what it set, not what is set)."""
        gl = self.gl
        held = []
        for what in (PROJECTION_MATRIX, MODELVIEW_MATRIX):
            box = (_f * 16)()
            gl.glGetFloatv(what, box)
            held.append(box)
        gl.glPushAttrib(ALL_ATTRIB)
        try:
            draw(size)
        finally:
            for which, box in zip((PROJECTION, MODELVIEW), held):
                gl.glMatrixMode(which)
                gl.glLoadMatrixf(box)
            gl.glPopAttrib()

    def _blank(self, w, h):
        gl = self.gl
        gl.glPushAttrib(ALL_ATTRIB)
        gl.glViewport(0, 0, w, h)
        gl.glDisable(SCISSOR_TEST)
        gl.glColorMask(1, 1, 1, 1)
        gl.glDepthMask(1)
        gl.glClearColor(0.0, 0.0, 0.0, 0.0)
        gl.glClearDepth(1.0)
        gl.glClear(COLOR_BIT | DEPTH_BIT)
        gl.glPopAttrib()

    def scene(self, want):
        gl = self.gl
        if self.measuring and self.held is not None:
            gl.glFinish()  # drawing the bodies with several samples a pixel: about half is theirs
            self.costs["samples"] = self.costs.get("samples", 0.0) + (CLOCK() - self.began) * 500.0
        if not (self.shaded or self.mirrored):
            return
        view = gl.integer(FB_BINDING)
        x, y, w, h = gl.integer(VIEWPORT, 4)
        gl.glPushAttrib(ALL_ATTRIB)
        try:
            for what in (LIGHTING, CULL_FACE, ALPHA_TEST, SCISSOR_TEST, POLYGON_STIPPLE, FOG):
                gl.glDisable(what)
            for plane in range(6):
                gl.glDisable(CLIP_PLANE0 + plane)
            gl.glPolygonMode(FRONT_AND_BACK, FILL)
            gl.glDepthMask(0)
            if self.shaded:
                on = {e: bool(want[e]) and e not in self.failed for e in ("shadow", "occlusion")}
                light = self.targets.get("light") if on["shadow"] else None
                self._attempt([e for e in on if on[e]], lambda: self._shade(dict(want, **on), light))
            if self.mirrored:
                gl.glBindFramebuffer(FRAMEBUFFER, view)
                gl.glViewport(x, y, w, h)
                self._attempt(["mirror"], lambda: self._mirror(want))
        finally:
            gl.glBindFramebuffer(FRAMEBUFFER, view)  # (whatever went wrong: the view goes on)
            gl.glUseProgram(0)
            for unit in (1, 0):
                gl.glActiveTexture(TEXTURE0 + unit)
                gl.glBindTexture(TEXTURE_2D, 0)
            gl.glPopAttrib()

    def _texture(self, unit, number):
        self.gl.glActiveTexture(TEXTURE0 + unit)
        self.gl.glBindTexture(TEXTURE_2D, number)

    def _cover(self):
        gl = self.gl
        gl.glBegin(QUADS)
        for x, y in ((-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)):
            gl.glVertex3f(x, y, 0.0)
        gl.glEnd()

    def _shade(self, want, light):
        gl = self.gl
        view = gl.integer(FB_BINDING)
        x, y, w, h = gl.integer(VIEWPORT, 4)
        eye = gl.matrix(MODELVIEW_MATRIX)
        clip = gl.matrix(PROJECTION_MATRIX)
        depth = self._copy_depth(view, x, y, w, h)
        shade = self._target("shade", w, h)
        gl.glBindFramebuffer(FRAMEBUFFER, shade.number)
        gl.glViewport(0, 0, w, h)
        gl.glDisable(DEPTH_TEST)
        gl.glDisable(BLEND)
        centre, ball = want["ball"]
        rows = lighting_core.shadow_matrix(want["key"], centre, ball)
        key = [-sum(eye[r][c] * want["key"][c] for c in range(3)) for r in range(3)]
        self._texture(1, light.depth if light is not None else 0)
        self._texture(0, depth.depth)
        self._program("shade", SCREEN, SHADE).use(
            depthTex=0,
            shadowTex=1,
            fromClip=inverse(clip),
            toLight=product(rows, inverse(eye)),
            pixel=(1.0 / w, 1.0 / h),
            toKey=tuple(key),
            radius=ball * 0.12,
            perPixel=2.0 / (h * clip[1][1]),
            occlusion=OCCLUSION if want["occlusion"] else 0.0,
            shadow=SHADOW if light is not None else 0.0,
            lift=ball * 0.004,
            shadowPixel=1.0 / self.shadow_size,
            grain=1.0 / 65536.0 if self.depth_form[0] == 0x81A5 else 1.0 / 16777216.0,
        )
        self._cover()
        gl.glBindFramebuffer(FRAMEBUFFER, view)
        gl.glViewport(x, y, w, h)
        gl.glEnable(BLEND)
        gl.glBlendFuncSeparate(SRC_ALPHA, ONE_MINUS_SRC_ALPHA, ZERO, ONE)
        self._texture(1, shade.colour)
        self._texture(0, depth.depth)
        self._program("lay", SCREEN, LAY).use(
            depthTex=0, shadeTex=1, pixel=(1.0 / w, 1.0 / h), depthStep=400.0
        )
        self._cover()

    def _copy_depth(self, view, x, y, w, h):
        """The depth of what is drawn so far, as a texture."""
        gl = self.gl
        for form in [self.depth_form] if self.depth_form else DEPTHS:
            if self.depth_form is None:
                self._drop("depth")
                self.targets["depth"] = Target(gl, w, h, depth=form)
            target = self._target("depth", w, h, depth=form)
            gl.errors()  # (from before: not ours)
            gl.glBindFramebuffer(READ_FB, view)
            gl.glBindFramebuffer(DRAW_FB, target.number)
            gl.glBlitFramebuffer(x, y, x + w, y + h, 0, 0, w, h, DEPTH_BIT, NEAREST)
            if self.depth_form or not gl.glGetError():
                self.depth_form = form
                return target
        raise Unavailable(tr("the view's depth cannot be read"))

    def _mirror(self, want):
        gl = self.gl
        _x, _y, w, h = gl.integer(VIEWPORT, 4)
        target = self.targets["mirror"]
        centre, ball = want["ball"]
        z = want["ground"]
        gl.glEnable(DEPTH_TEST)
        gl.glEnable(BLEND)
        gl.glBlendFuncSeparate(SRC_ALPHA, ONE_MINUS_SRC_ALPHA, ZERO, ONE)
        self._texture(0, target.colour)
        gl.glEnable(POLYGON_OFFSET_FILL)
        gl.glPolygonOffset(1.0, 2.0)  # (as the ground plane itself: under the grid's lines)
        reach = ball * 2.4
        self._program("mirror", GROUND, MIRROR).use(
            mirrorTex=0,
            pixel=(1.0 / w, 1.0 / h),
            middle=(centre[0], centre[1], z),
            reach=reach,
            strength=REFLECTION,
        )
        gl.glBegin(QUADS)
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            gl.glVertex3f(centre[0] + sx * reach, centre[1] + sy * reach, z)
        gl.glEnd()


OCCLUSION = 1.9  # how dark a closed corner gets
SHADOW = 0.45  # how dark a shadow is on a face straight to the light
REFLECTION = 0.45  # how clear the reflection is (1: a mirror)

