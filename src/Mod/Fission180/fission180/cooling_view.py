# SPDX-License-Identifier: LGPL-2.1-or-later
"""What an Electronics Cooling study draws in the 3D view: the arrows and outlines of its fans, vents
and heat sources while it is set up (simulation_glyphs.py asks), and over the results the air: a cut
coloured by speed or temperature, arrows on it, and lines along the way the air takes.

The first half only computes (numpy, no window), so it is tested headless. Everything drawn is Coin
nodes in the view: nothing of it lands in the design or its undo history.
"""

import math

import FreeCAD as App

from . import cooling, log, warn

ARROW = 2.2  # sizes: how long simulation_glyphs' big arrow is
LAYERS = {}  # (design, study) -> AirLayer
CUTS = ("nothing", "speed", "temperature")


def _np():
    import numpy

    return numpy


# -- pictures of the air (in the solver's frame, mm) ----------------------------------------------------
class Air:
    """A solved airflow, ready to be drawn. result: the solver's; done: the summary's "cooling"."""

    def __init__(self, result, done):
        np = _np()
        self.result, self.done = result, done
        self.turn = done.get("turn") or [list(r) for r in cooling.IDENTITY]
        lo, hi = np.asarray(done["box"][0], float), np.asarray(done["box"][1], float)
        g = result.grid
        first = np.array([g.x[0], g.y[0], g.z[0]])
        last = np.array([g.x[-1], g.y[-1], g.z[-1]])
        # a little air around the case, more above it (where the warm air goes)
        size = hi - lo
        room = 0.12 * float(size.max())
        down = np.asarray(self.turn, float) @ np.asarray(done.get("down") or (0.0, 0.0, -1.0), float)
        self.box = (lo, hi)
        self.lo, self.hi = np.maximum(lo - room, first), np.minimum(hi + room, last)
        for n in range(3):
            if down[n] < -0.7:
                self.hi[n] = min(hi[n] + 2.5 * room, last[n])
            elif down[n] > 0.7:
                self.lo[n] = max(lo[n] - 2.5 * room, first[n])
        x, y, z = g.centers()
        inside = np.ix_(*[
            (c >= a) & (c <= b) for c, a, b in zip((x, y, z), self.lo, self.hi)
        ])
        speed = np.sqrt((result.velocity[inside] ** 2).sum(-1))
        air = result.solid[inside] < 0
        self.fastest = float(speed[air].max()) if air.any() else 0.0
        self.room = float(done.get("room") or 0.0)
        warm = result.temperature[inside]
        self.hottest = float(warm.max()) if warm.size else self.room

    def middle(self, axis):
        """Where a cut across `axis` starts: through the hottest part."""
        g = self.result.grid
        solid = self.result.solid >= 0
        if solid.any():
            np = _np()
            warm = np.where(solid, self.result.temperature, -np.inf)
            spot = np.unravel_index(int(np.argmax(warm)), warm.shape)
            return float(g.centers()[axis][spot[axis]])
        return float((self.box[0][axis] + self.box[1][axis]) / 2.0)

    def span(self, axis):
        return float(self.lo[axis]), float(self.hi[axis])

    def _on(self, axis, at, nu, nv):
        """(points (nv, nu, 3) of a raster on the cut, the two axes in it)."""
        np = _np()
        u, v = [n for n in range(3) if n != axis]
        a = self.lo[u] + (np.arange(nu) + 0.5) / nu * (self.hi[u] - self.lo[u])
        b = self.lo[v] + (np.arange(nv) + 0.5) / nv * (self.hi[v] - self.lo[v])
        points = np.empty((nv, nu, 3))
        points[..., axis] = at
        points[..., u] = a[None, :]
        points[..., v] = b[:, None]
        return points, u, v

    def _solid(self, points):
        g = self.result.grid
        i, j, k = g.find(points.reshape(-1, 3))
        return (self.result.solid[i, j, k] >= 0).reshape(points.shape[:-1])

    def values(self, what, points):
        r = self.result
        flat = points.reshape(-1, 3)
        if what == "speed":
            out = _np().sqrt((r.velocity_at(flat) ** 2).sum(-1))
        else:
            out = r.temperature_at(flat)
        return out.reshape(points.shape[:-1])

    def cut(self, axis, at, what, scale, nu=512, nv=256):
        """A cut through the air: ((nv, nu, 4) bytes, its corners (4, 3)); see-through where a body
        is (for the temperature the bodies are coloured too)."""
        np = _np()
        points, u, v = self._on(axis, at, nu, nv)
        values = self.values(what, points)
        lo, hi = scale
        t = np.clip((values - lo) / max(hi - lo, 1e-9), 0.0, 1.0)
        table = colours()
        out = np.empty((nv, nu, 4), dtype=np.uint8)
        out[..., :3] = table[(t * (len(table) - 1)).astype(int)]
        out[..., 3] = 255
        if what == "speed":
            out[self._solid(points)] = (0, 0, 0, 0)
        corners = np.empty((4, 3))
        corners[:, axis] = at
        corners[:, u] = [self.lo[u], self.hi[u], self.hi[u], self.lo[u]]
        corners[:, v] = [self.lo[v], self.lo[v], self.hi[v], self.hi[v]]
        return out, corners

    def arrows(self, axis, at, across=30):
        """Arrows on a cut, longer where the air is faster: (segments (s, 2, 3), how many arrows)."""
        np = _np()
        u, v = [n for n in range(3) if n != axis]
        wide, high = self.hi[u] - self.lo[u], self.hi[v] - self.lo[v]
        step = max(wide, high) / across
        nu, nv = max(2, int(round(wide / step))), max(2, int(round(high / step)))
        points, u, v = self._on(axis, at, nu, nv)
        air = ~self._solid(points)
        points = points[air]
        flow = self.result.velocity_at(points)
        flow[:, axis] = 0.0  # (what goes through the cut has no arrow on it)
        size = np.sqrt((flow**2).sum(-1))
        keep = size > 0.01 * max(self.fastest, 1e-12)
        points, flow, size = points[keep], flow[keep], size[keep]
        if not len(points):
            return np.zeros((0, 2, 3)), 0
        way = flow / size[:, None]
        # (the root: slow air is seen too, and faster is still longer)
        long = step * 0.95 * np.sqrt(np.minimum(size / self.fastest, 1.0))
        side = np.zeros_like(way)
        side[:, u], side[:, v] = -way[:, v], way[:, u]
        tail, tip = points - way * long[:, None] / 2, points + way * long[:, None] / 2
        head = 0.32 * long[:, None]
        left, right = tip - way * head + side * head * 0.5, tip - way * head - side * head * 0.5
        lines = np.stack([np.stack([tail, tip], 1), np.stack([tip, left], 1), np.stack([tip, right], 1)], 1)
        # a hair in front of the cut on both sides, or the picture hides them
        lift = 0.002 * float((self.hi - self.lo).max())
        both = np.concatenate([lines, lines])
        both[: len(lines), ..., axis] += lift
        both[len(lines):, ..., axis] -= lift
        return both.reshape(-1, 2, 3), len(points)

    def starts(self, most=48):
        """Where the lines of the air start: spread over the fans and vents, and close around the hot
        parts (what cools them)."""
        np = _np()
        out = []
        openings = [o for o in self.done.get("openings") or []]
        for row in openings:
            middle, a, b = (np.asarray(row[k], float) for k in ("middle", "a", "b"))
            for i in (-0.6, 0.0, 0.6):
                for j in (-0.6, 0.0, 0.6):
                    out.append(middle + a * i + b * j)
        g, r = self.result.grid, self.result
        centers = g.centers()
        hot = sorted((p for p in self.done.get("parts") or [] if p.get("power")), key=lambda p: -p["highest"])
        names = [s.name for s in r.solids]
        for part in hot[:6]:
            if part["label"] not in names:
                continue
            i, j, k = np.nonzero(r.solid == names.index(part["label"]))
            if not len(i):
                continue
            lo = np.array([centers[0][i.min()], centers[1][j.min()], centers[2][k.min()]])
            hi = np.array([centers[0][i.max()], centers[1][j.max()], centers[2][k.max()]])
            gap = 0.12 * float((hi - lo).max()) + 1.0
            for x in np.linspace(lo[0], hi[0], 3):
                for y in np.linspace(lo[1], hi[1], 3):
                    out += [np.array([x, y, hi[2] + gap])]
            for y in np.linspace(lo[1], hi[1], 3):
                out += [np.array([lo[0] - gap, y, (lo[2] + hi[2]) / 2]), np.array([hi[0] + gap, y, (lo[2] + hi[2]) / 2])]
        if not out:
            return np.zeros((0, 3))
        out = np.array(out)
        out = out[(out > self.lo).all(1) & (out < self.hi).all(1)]
        out = out[~self._solid(out)] if len(out) else out
        if len(out) > most:
            out = out[np.linspace(0, len(out) - 1, most).astype(int)]
        return out

    def lines(self, most=48):
        """[(points (m, 3), speed (m,), temperature (m,))] along the way the air takes."""
        np = _np()
        starts = self.starts(most)
        if not len(starts):
            return []
        out = []
        for points, speed in self.result.airflow_lines(starts):
            points, speed = np.asarray(points, float), np.asarray(speed, float)
            inside = (points >= self.lo - 1e-6).all(1) & (points <= self.hi + 1e-6).all(1)
            # (only the run around the start that stays in the picture)
            cut = np.flatnonzero(~inside)
            pieces = np.split(np.arange(len(points)), cut) if len(cut) else [np.arange(len(points))]
            for piece in pieces:
                piece = piece[inside[piece]] if len(piece) else piece
                if len(piece) > 2:
                    out.append((points[piece], speed[piece], self.result.temperature_at(points[piece])))
        return out


_TABLE = {"colours": None}


def colours():
    """The results' colour map as (256, 3) bytes: blue low, red high."""
    if _TABLE["colours"] is None:
        from . import simulation_results_core as rcore

        np = _np()
        _TABLE["colours"] = np.array(
            [[round(255 * c) for c in rcore.map_colour(i / 255.0)[:3]] for i in range(256)], dtype=np.uint8
        )
    return _TABLE["colours"]


# -- the air over the results ----------------------------------------------------------------------------
class AirLayer:
    """The air drawn over one study's results: what is shown and its Coin nodes."""

    def __init__(self, study, session, air):
        self.study_name, self.session, self.air = study.Name, session, air
        self.what, self.axis, self.arrows, self.lines = "nothing", 1, False, False
        self.at = [air.middle(n) for n in range(3)]
        self.root = None
        self.counts = {"cut": 0, "arrows": 0, "lines": 0}
        self._lines = None

    def scale(self, what=None):
        """(low, high) of the colours: the temperatures as the legend has them, so that a colour means
        the same on a part and in the air."""
        if (what or self.what) == "temperature":
            try:
                lo, hi, _reverse = self.session.scale()
                if hi > lo:
                    return float(lo), float(hi)
            except Exception:
                pass
            return self.air.room, max(self.air.hottest, self.air.room + 1.0)
        return 0.0, max(self.air.fastest, 1e-6)

    def shows(self):
        return self.what != "nothing" or self.lines

    def set(self, **new):
        for key, value in new.items():
            setattr(self, key, value)
        self.draw()

    def move(self, at):
        self.at[self.axis] = float(at)
        self.draw()

    def draw(self):
        from pivy import coin

        view = getattr(self.session, "view", None)
        if view is None:
            return
        if self.root is None:
            self.root = coin.SoSeparator()
            self.root.setName("Fission180SimAir")
            view.getSceneGraph().addChild(self.root)
        root = self.root
        root.removeAllChildren()
        self.counts = {"cut": 0, "arrows": 0, "lines": 0}
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        root.addChild(pick)
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        root.addChild(light)
        t = self.air.turn
        turn = coin.SoMatrixTransform()
        turn.matrix.setValue(coin.SbMatrix(*[float(t[i][j]) if i < 3 and j < 3 else float(i == j)
                                             for i in range(4) for j in range(4)]))
        root.addChild(turn)
        if self.what != "nothing":
            root.addChild(self._cut(coin))
            if self.arrows:
                segments, count = self.air.arrows(self.axis, self.at[self.axis])
                self.counts["arrows"] = count
                if count:
                    root.addChild(_segments(coin, segments, (0.05, 0.06, 0.08), 1.5))
        if self.lines:
            root.addChild(self._streams(coin))
        self.session.air_shown = self.shows()
        try:
            self.session.display.set_see_through(self.session.see_through())
        except Exception as exc:
            log("cooling: %s" % exc)

    def _cut(self, coin):
        from .simulation_results_view import _floats

        pixels, corners = self.air.cut(self.axis, self.at[self.axis], self.what, self.scale())
        self.counts["cut"] = int((pixels[..., 3] > 0).sum())
        sep = coin.SoSeparator()
        texture = coin.SoTexture2()
        texture.wrapS = texture.wrapT = coin.SoTexture2.CLAMP
        texture.model = coin.SoTexture2.REPLACE
        high, wide = pixels.shape[:2]
        texture.image.setValue(coin.SbVec2s(wide, high), 4, pixels.tobytes())
        sep.addChild(texture)
        both = coin.SoShapeHints()  # (seen from both sides)
        both.vertexOrdering = coin.SoShapeHints.UNKNOWN_ORDERING
        both.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE
        sep.addChild(both)
        places = coin.SoTextureCoordinate2()
        _floats(places.point, [(0, 0), (1, 0), (1, 1), (0, 1)], 2)
        sep.addChild(places)
        coords = coin.SoCoordinate3()
        _floats(coords.point, corners, 3)
        sep.addChild(coords)
        face = coin.SoFaceSet()
        face.numVertices.setValue(4)
        sep.addChild(face)
        return sep

    def _streams(self, coin):
        from .simulation_results_view import _floats

        np = _np()
        if self._lines is None:
            self._lines = self.air.lines()
        what = "temperature" if self.what == "temperature" else "speed"
        lo, hi = self.scale(what)
        sep = coin.SoSeparator()
        found = self._lines
        self.counts["lines"] = len(found)
        if not found:
            return sep
        table = colours() / 255.0
        points = np.concatenate([p for p, _s, _t in found])
        values = np.concatenate([t if what == "temperature" else s for _p, s, t in found])
        shade = table[(np.clip((values - lo) / max(hi - lo, 1e-9), 0, 1) * 255).astype(int)]
        bind = coin.SoMaterialBinding()
        bind.value = coin.SoMaterialBinding.PER_VERTEX
        sep.addChild(bind)
        material = coin.SoMaterial()
        _floats(material.diffuseColor, shade, 3)
        sep.addChild(material)
        style = coin.SoDrawStyle()
        style.lineWidth.setValue(2.5)
        sep.addChild(style)
        coords = coin.SoCoordinate3()
        _floats(coords.point, points, 3)
        sep.addChild(coords)
        strips = coin.SoLineSet()
        strips.numVertices.setNum(len(found))
        strips.numVertices.setValues(0, len(found), [len(p) for p, _s, _t in found])
        sep.addChild(strips)
        return sep

    def remove(self):
        view, root, self.root = getattr(self.session, "view", None), self.root, None
        self.session.air_shown = False
        if root is None or view is None:
            return
        try:
            view.getSceneGraph().removeChild(root)
        except Exception:
            pass  # (the view went with its design)


def _segments(coin, segments, colour, width):
    from .simulation_results_view import _floats

    sep = coin.SoSeparator()
    base = coin.SoBaseColor()
    base.rgb.setValue(*colour)
    sep.addChild(base)
    style = coin.SoDrawStyle()
    style.lineWidth.setValue(width)
    sep.addChild(style)
    coords = coin.SoCoordinate3()
    _floats(coords.point, segments.reshape(-1, 3), 3)
    sep.addChild(coords)
    lines = coin.SoLineSet()
    lines.numVertices.setNum(len(segments))
    lines.numVertices.setValues(0, len(segments), [2] * len(segments))
    sep.addChild(lines)
    return sep


def layer(session):
    """The AirLayer of the results shown (made when first asked for), or None: the air was not kept."""
    study = session.study
    if study is None:
        return None
    key = (study.Document.Name, study.Name)
    found = LAYERS.get(key)
    if found is not None and found.session is session:
        return found
    result, done = cooling.air_result(study), cooling.cooling_of(study)
    if result is None or not done.get("box"):
        return None
    LAYERS[key] = made = AirLayer(study, session, Air(result, done))
    return made


def shown(study, session):
    """The study's results came on the screen: colours from the room temperature up (a part at room
    temperature is blue, in every study), and the Cooling window beside them."""
    done = cooling.cooling_of(study)
    try:
        lo, hi = float(done["room"]), max(p["highest"] for p in done["parts"] if p["highest"] is not None)
        if hi > lo + 0.5 and session.result == "temperature" and not session.ranges:
            session.set_range((lo, hi))
    except Exception as exc:
        log("cooling: %s" % exc)
    from . import cooling_ui

    cooling_ui.results_shown(session)


def hidden(study, session):
    for key, found in list(LAYERS.items()):
        if found.session is session:
            found.remove()
            del LAYERS[key]
    from . import cooling_ui

    cooling_ui.results_hidden(session)


# -- the set-up's glyphs -----------------------------------------------------------------------------------
AIR = (0.15, 0.62, 0.95)
COPPER = (0.80, 0.50, 0.20)


def _outline(opening):
    """The rim of an opening as a closed line."""
    a, b = (v * h for v, h in zip(opening.across, opening.half))
    if opening.round:
        turns = [2 * math.pi * k / 48 for k in range(49)]
        return [opening.middle + a * math.cos(t) + b * math.sin(t) for t in turns]
    return [opening.middle + a * i + b * j for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1))]


def glyphs(sep, doc, kind, opts, refs, color=None, transparency=0.0):
    """(sep, how many) with the signs of one item: simulation_glyphs.glyphs_for asks."""
    from . import bodies, simulation
    from . import simulation_glyphs as signs

    picks = list(simulation._picks(refs))
    count = 0
    if kind in ("fan", "vent"):
        look = color or AIR
        sep.addChild(signs._material(look, transparency))
        study = None
        for obj, _sub in picks[:1]:
            study = _study_with(doc, bodies.body_of(obj) or obj)
        size = signs.size() or 5.0
        for opening in cooling.openings_at(picks, kind.title(), kind=kind):
            for depth in opening.depth:
                rim = [p + opening.along * depth for p in _outline(opening)]
                sep.addChild(signs._polyline([tuple(p) for p in rim], look, 3.0))
            middle = opening.middle + opening.along * (sum(opening.depth) / 2.0)
            if kind == "fan":
                way = cooling.fan_way(study, opening, opts["flip"]) if study is not None else opening.along
                thick = abs(opening.depth[1] - opening.depth[0])
                # its tip is where one sees it: at the hole when it blows in, outside when it blows out
                tip = -thick / 2.0 if not opts["flip"] else thick / 2.0 + size * ARROW
                sep.addChild(signs._place(middle + way * tip, way, signs._model("big_arrow")))
            else:  # (air goes both ways)
                for way in (opening.along, opening.along * -1.0):
                    sep.addChild(signs._place(middle + way * (size * 0.85), way, signs._model("short_arrow")))
            count += 1
        return sep, count
    looks = {"part_heat": signs.HEAT, "circuit_board": COPPER, "temperature_limit": signs.COOL, "surface_finish": signs.GLOW}
    look = color or looks[kind]
    sep.addChild(signs._material(look, transparency))
    for obj, _sub in picks:
        shape = bodies.global_shape(obj, copy=False)
        faces = sorted(shape.Faces, key=lambda f: -f.Area)[:6]
        for face in faces:
            for point, normal in signs._face_samples(face, 1e9, 1):
                if kind == "surface_finish" and normal is not None:
                    sep.addChild(signs._push(point, normal, normal, "short_arrow", 0.55))
                else:
                    sep.addChild(signs._place(point, App.Vector(0, 0, -1), signs._model("dot")))
                count += 1
        if kind == "circuit_board":  # (its outline, as copper)
            for edge in max(shape.Faces, key=lambda f: f.Area).OuterWire.Edges:
                sep.addChild(signs._polyline([tuple(p) for p in edge.discretize(12)], look, 3.0))
    return sep, count


def _study_with(doc, body):
    """The active study when `body` is in it, or the first cooling study that has it."""
    from . import simulation, simulation_ui

    found = [simulation_ui.active_study(doc)] + list(simulation.studies(doc))
    for study in found:
        if study is not None and body in simulation.study_bodies(study):
            return study
    return None


def preview_down(doc, way):
    """Airflow Settings: the arrow that shows which way is down (None: no arrow)."""
    from . import simulation_glyphs as signs

    try:
        signs.clear_preview()
        if way is None:
            return 0
        root = signs._ensure_root(doc)
        if root is None:
            return 0
        signs._set_size(doc)
        holder = signs._coin().SoSeparator()
        holder.setName("Fission180SimPreview")
        count = signs._gravity(holder, doc, way)
        root.addChild(holder)
        signs.STATE["preview"], signs.STATE["preview_count"] = holder, count
        return count
    except Exception as exc:
        warn("Airflow Settings: %s" % exc)
        return 0
