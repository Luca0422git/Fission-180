# SPDX-License-Identifier: LGPL-2.1-or-later
"""FreeCAD's CAM engine (Mod/CAM: Path.Main.Job, Path.Op.*, Path.Dressup.*, Path.Post.*) run
for Fission 180's MANUFACTURE workspace.

It never touches a design: manufacture.py writes a job folder (the model and the stock as
BREP files, already in the setup's coordinates, and job.json with the tools and, for every
operation, the FreeCAD operations to make: module, properties, picked elements, dress-ups:
manufacture_core.engine_plan), this file builds a FreeCAD CAM job from it in a document of
its own, runs it, and writes result.json (each operation's toolpath as G-code in FreeCAD's
own units, mm and mm/s, or why it failed; the posted program when one was asked for).

With the window open it runs in a command-line FreeCAD of its own (freecadcmd started with
this file; FISSION180_CAM_JOB names the folder): FreeCAD's CAM code switches the active
document, opens its own dialogs and prints its errors to the Report view when it runs inside
the window. Without a window (scripts, tests, the AI tools' builder) run(folder) is called
directly.

This file imports nothing of Fission 180 (the child FreeCAD runs it as a plain script).
"""

import json
import os
import sys
import time
import traceback

import FreeCAD as App

try:
    from .i18n import tr
except Exception:  # (a program of its own: English; manufacture.py knows the translations)

    def tr(text, /, about="", **values):
        for name, value in values.items():
            text = text.replace("{%s}" % name, str(value))
        return text


VERSION = 2


def _log(text):
    """A line of the engine's own log (the child's output, kept with the job's files)."""
    try:
        sys.stderr.write("[Fission 180] manufacture engine: %s\n" % text)  # no-tr
    except Exception:
        pass


class _Capture:
    """What FreeCAD's CAM prints while an operation computes (its errors and warnings go to
    the console): kept as text for the operation, not shown as errors of Fission 180."""

    NAMES = ("PrintError", "PrintWarning", "PrintMessage", "PrintLog", "PrintNotification")

    def __init__(self):
        self.errors = []
        self.warnings = []
        self._saved = {}

    def __enter__(self):
        console = App.Console
        for name in self.NAMES:
            if hasattr(console, name):
                self._saved[name] = getattr(console, name)
        try:
            console.PrintError = lambda msg, *a: self.errors.append(str(msg).strip())
            console.PrintWarning = lambda msg, *a: self.warnings.append(str(msg).strip())
            for name in ("PrintMessage", "PrintLog", "PrintNotification"):
                if name in self._saved:
                    setattr(console, name, lambda msg, *a: None)
        except Exception:
            pass
        return self

    def __exit__(self, *exc):
        for name, fn in self._saved.items():
            try:
                setattr(App.Console, name, fn)
            except Exception:
                pass
        return False

    def text(self):
        lines = []
        for line in self.errors:
            for part in str(line).splitlines():
                part = part.strip()
                if not part or part.startswith(("Traceback", "File ", "^")):
                    continue
                if part.startswith("<class"):
                    part = part.split(":", 1)[-1].strip()
                if part and part not in lines:
                    lines.append(part)
        return lines


class _Chooser:
    """FreeCAD asks the person which tool controller a new operation uses (a dialog, or an
    error without a window): the one the job file names."""

    def __init__(self):
        self.controller = None

    def selectedToolController(self):
        return self.controller

    def chooseToolController(self, controllers):
        return self.controller


def _set(obj, name, value):
    """Set a property, first taking away the formula FreeCAD's setup sheet put on it (the
    formula would win at the next recompute)."""
    if name not in obj.PropertiesList:
        return False
    try:
        obj.setExpression(name, None)
    except Exception:
        pass
    kind = obj.getTypeIdOfProperty(name)
    if kind == "App::PropertyPercent":
        value = int(round(float(value)))
    elif kind == "App::PropertyInteger":
        value = int(value)
    elif kind == "App::PropertyBool":
        value = bool(value)
    setattr(obj, name, value)
    return True


def _helix_middle(module):
    """FreeCAD's Helix with an Extra Offset (Bore, Circular with Stock to Leave) makes the hole
    smaller by it and leaves a pin of that radius standing in the middle: the innermost circle
    is put back where it is without an offset."""
    generator = module.helix
    if getattr(generator, "_fission180", False):
        return
    real = generator.generate

    class _Helix:
        _fission180 = True

        @staticmethod
        def generate(**args):
            args["inner_radius"] = 0.0
            return real(**args)

    module.helix = _Helix


def _pocket_over_its_floor(module):
    """FreeCAD's 3D Pocket looks for the material over the picked faces up to 1 mm above them only:
    with a Bottom Height higher than that it found none and failed ("shape is not planar")."""
    real = module._identifyRemovalSolids
    if getattr(real, "_fission180", False):
        return

    def solids_over(shape, over):
        low = shape.BoundBox.ZMin
        higher = [
            s.translated(App.Vector(0.0, 0.0, low - s.BoundBox.ZMin))
            for s in over
            if low > s.BoundBox.ZMin + 1e-6
        ]
        return real(shape, list(over) + higher)

    solids_over._fission180 = True
    module._identifyRemovalSolids = solids_over


class _FittingAdaptive:
    """FreeCAD's adaptive clearing (libarea's Adaptive2d) of the areas inside something: where the
    helix down does not fit (a ring round a boss, a narrow pocket) it left the whole area out
    without a word. Those are tried again with a narrower helix."""

    def __init__(self, area):
        self.__dict__.update(area=area, given={})

    def __setattr__(self, name, value):
        self.given[name] = value

    def _run(self, stock, paths, progress, helix):
        real = self.area.Adaptive2d()
        for name, value in dict(self.given, helixRampDiameter=helix).items():
            setattr(real, name, value)
        return real.Execute(stock, paths, progress)

    def _places(self, paths):
        """How many separate places the tool's middle can be in."""
        import Part

        d = float(self.given["toolDiameter"])
        wires = []
        for path in paths:
            points = [App.Vector(p[0], p[1], 0) for p in path]
            points = [
                p for i, p in enumerate(points) if i == 0 or (p - points[i - 1]).Length > 1e-6
            ]
            if (points[0] - points[-1]).Length > 1e-6:
                points.append(points[0])
            if len(points) > 3:
                wires.append(Part.makePolygon(points))
        area = Part.makeFace(wires, "Part::FaceMakerBullseye")
        count = 0
        for face in area.Faces:
            try:
                room = face.makeOffset2D(-(d / 2.0 + float(self.given.get("stockToLeave") or 0.0)))
                count += sum(1 for f in room.Faces if f.Area > (0.05 * d) ** 2)
            except Exception:
                pass  # (nothing of it is left)
        return count

    def Execute(self, stock, paths, progress):
        d = float(self.given["toolDiameter"])
        helix = float(self.given.get("helixRampDiameter") or 0.0)
        found = self._run(stock, paths, progress, helix)
        if self.given.get("opType") != self.area.AdaptiveOperationType.ClearingInside:
            return found
        try:
            places = self._places(paths)
        except Exception:
            places = max(1, len(found))
        for size in (0.5 * d, 0.25 * d):
            if len(found) >= places:
                break
            if helix and size >= helix:
                continue
            more = self._run(stock, paths, progress, size)
            if len(more) > len(found):
                found = more
        return found


def _fitting_helix(module):
    """Adaptive clearing finds a way down in narrow areas too (_FittingAdaptive)."""
    real = module.area
    if getattr(real, "_fission180", False):
        return

    class _Area:
        _fission180 = True

        def __getattr__(self, name):
            return getattr(real, name)

        def Adaptive2d(self):
            return _FittingAdaptive(real)

    module.area = _Area()


def _rounds_of(commands):
    """The level rounds of a toolpath (Path.Command): [{"from", "to": its commands, "start": the
    quick move to its beginning (index) or None, "points", "z", "feed"}], closed ones only."""
    out, at, here = [], None, {}
    quick = None  # the last command that went anywhere sideways, when it was a quick one

    def close(end):
        if at is not None and len(at["points"]) > 3:
            a, b = at["points"][0], at["points"][-1]
            if abs(a[0] - b[0]) + abs(a[1] - b[1]) < 1e-4 and at["start"] is not None:
                out.append(dict(at, to=end))

    for i, command in enumerate(commands):
        words = command.Parameters
        before = dict(here)
        here.update({k: words[k] for k in "XYZ" if k in words})
        sideways = any(k in words and abs(words[k] - before.get(k, 1e9)) > 1e-9 for k in "XY")
        level = "Z" not in words or abs(words["Z"] - before.get("Z", 1e9)) < 1e-6
        if command.Name in ("G1", "G01") and sideways and level and len(before) == 3:
            if at is None:
                at = {"from": i, "start": quick, "z": before["Z"], "feed": words.get("F")}
                at["points"] = [(before["X"], before["Y"])]
            at["points"].append((here["X"], here["Y"]))
            at["feed"] = at["feed"] or words.get("F")
            quick = None
            continue
        close(i)
        at = None
        if sideways:
            quick = i if command.Name in ("G0", "G00") else None
    close(len(commands))
    return out


def _onto_the_part(rounds, heights, reach, near):
    """The rounds' points moved square to them to where the tool just clears the part (within
    `near`): heights([(x, y)]) is how low its tip may go at each place, `reach` how far off the
    wall they may be."""
    places, square, whose = [], [], []
    for k, item in enumerate(rounds):
        points = item["points"]
        n = len(points) - 1
        for i in range(n):
            a, b = points[i - 1 if i else n - 1], points[i + 1]
            size = max(1e-9, ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5)
            places.append((points[i][0], points[i][1], item["z"]))
            square.append(((b[1] - a[1]) / size, (a[0] - b[0]) / size))
            whose.append(k)

    def free(offsets):
        """Which places, moved by these {number: how far}, are clear of the part."""
        if not offsets:
            return {}
        found = heights(
            [
                (places[i][0] + square[i][0] * o, places[i][1] + square[i][1] * o)
                for i, o in offsets.items()
            ]
        )
        return {i: h <= places[i][2] + 1e-6 for i, h in zip(offsets, found)}

    # the side the part is on: asked at some places of each round
    counts = {}
    some = {}
    for i, k in enumerate(whose):
        counts[k] = counts.get(k, 0) + 1
    seen = {}
    for i, k in enumerate(whose):
        seen[k] = seen.get(k, 0) + 1
        if seen[k] % max(1, counts[k] // 12) == 0:
            some[i] = reach
    side = dict.fromkeys(counts, 0)
    for way in (1.0, -1.0):
        for i, clear in free({i: way * o for i, o in some.items()}).items():
            side[whose[i]] += 0 if clear else way
    far = {i: reach * (1.0 if side[k] > 0 else -1.0) for i, k in enumerate(whose) if side[k]}
    good = [0.0] * len(places)  # how far it goes for sure
    bad = {i: far[i] for i, clear in free(far).items() if not clear}  # and where it is too far
    step = reach
    while step > near and bad:
        step /= 2.0
        middle = {i: (good[i] + o) / 2.0 for i, o in bad.items()}
        for i, clear in free(middle).items():
            if clear:
                good[i] = middle[i]
            else:
                bad[i] = middle[i]
    out, k = [], 0
    for item in rounds:
        n = len(item["points"]) - 1
        made = [
            (places[j][0] + square[j][0] * good[j], places[j][1] + square[j][1] * good[j])
            for j in range(k, k + n)
        ]
        out.append(made + made[:1])
        k += n
    return out


def _straightened(points, off):
    """A round without the points a straight line passes within `off` of."""
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    if len(points) > 4:  # (closed: from its beginning to the place farthest away, and back)
        far = max(
            range(len(points)),
            key=lambda i: (points[i][0] - points[0][0]) ** 2 + (points[i][1] - points[0][1]) ** 2,
        )
        keep[far] = True
        todo = [(0, far), (far, len(points) - 1)]
    else:
        return list(points)
    while todo:
        first, last = todo.pop()
        a, b = points[first], points[last]
        dx, dy = b[0] - a[0], b[1] - a[1]
        size = (dx * dx + dy * dy) ** 0.5
        worst, at = off, None
        for i in range(first + 1, last):
            x, y = points[i][0] - a[0], points[i][1] - a[1]
            away = abs(x * dy - y * dx) / size if size > 1e-9 else (x * x + y * y) ** 0.5
            if away > worst:
                worst, at = away, i
        if at is not None:
            keep[at] = True
            todo += [(first, at), (at, last)]
    return [p for p, k in zip(points, keep) if k]


def _has_cut(path):
    for command in path.Commands:
        if command.Name in (
            "G1",
            "G01",
            "G2",
            "G02",
            "G3",
            "G03",
            "G73",
            "G81",
            "G82",
            "G83",
            "G85",
            "G84",
            "G74",
        ):
            return True
    return False


class Engine:
    def __init__(self, folder):
        self.folder = folder
        with open(os.path.join(folder, "job.json"), "r", encoding="utf-8") as handle:
            self.job_data = json.load(handle)
        self.doc = None
        self.job = None
        self.models = []
        self.controllers = {}
        self.areas = {}  # file -> its feature (areas made for the toolpaths)
        self.notes = []  # what an operation has to say about its toolpath
        self.chooser = _Chooser()

    # -- the FreeCAD job -----------------------------------------------------------------
    def build(self):
        import Part
        import Path.Main.Job as PathJob
        import Path.Main.Stock as PathStock
        import PathScripts.PathUtils as PathUtils

        data = self.job_data
        name = "Fission180Cam%d" % (int(time.time() * 1000) % 100000000)
        try:
            self.doc = App.newDocument(name, hidden=True)
        except TypeError:
            self.doc = App.newDocument(name)
        App.setActiveDocument(self.doc.Name)
        for index, file_name in enumerate(data.get("models") or []):
            shape = Part.Shape()
            shape.importBrep(os.path.join(self.folder, file_name))
            feature = self.doc.addObject("Part::Feature", "Model%d" % index)
            feature.Shape = shape
            self.models.append(feature)
        self.doc.recompute()
        self._saved_input = PathUtils.UserInput
        PathUtils.UserInput = self.chooser
        self.job = PathJob.Create("Job", self.models, None)
        self.doc.recompute()
        self.clones = list(self.job.Model.Group)
        for controller in list(self.job.Tools.Group):  # FreeCAD's default 5 mm end mill
            try:
                tool = controller.Tool
                self.job.Tools.removeObject(controller)
                self.doc.removeObject(controller.Name)
                if tool is not None:
                    self.doc.removeObject(tool.Name)
            except Exception:
                pass
        stock = data.get("stock") or {}
        old = self.job.Stock
        new = None
        if stock.get("file"):
            shape = Part.Shape()
            shape.importBrep(os.path.join(self.folder, stock["file"]))
            solid = self.doc.addObject("Part::Feature", "StockSolid")
            solid.Shape = shape
            self.doc.recompute()
            try:
                new = PathStock.CreateFromExisting(self.job, solid)
            except Exception:
                new = None
        if new is None and stock.get("box"):
            b = [float(v) for v in stock["box"]]
            new = PathStock.CreateBox(
                self.job,
                App.Vector(b[3] - b[0], b[4] - b[1], b[5] - b[2]),
                App.Placement(App.Vector(b[0], b[1], b[2]), App.Rotation()),
            )
        if new is not None:
            self.job.Stock = new
            try:
                self.doc.removeObject(old.Name)
            except Exception:
                pass
        self.doc.recompute()

    def close(self):
        try:
            import PathScripts.PathUtils as PathUtils

            PathUtils.UserInput = getattr(self, "_saved_input", None)
        except Exception:
            pass
        if self.doc is not None:
            try:
                App.closeDocument(self.doc.Name)
            except Exception:
                pass
            self.doc = None

    def controller(self, key):
        """The tool controller for tools[key] of the job file (made once)."""
        if key in self.controllers:
            return self.controllers[key]
        import Path.Tool.Controller as PathToolController
        from Path.Tool.toolbit import ToolBit

        spec = self.job_data["tools"][key]
        bit = ToolBit.from_dict(spec["fctb"])
        tool = bit.attach_to_doc(doc=self.doc)
        obj = self.doc.addObject("Path::FeaturePython", "TC%d" % (len(self.controllers) + 1))
        obj.Label = "T%s %s" % (spec.get("number", 1), spec["fctb"].get("name", "Tool"))
        obj.Proxy = PathToolController.ToolController(obj, False)
        obj.Proxy.ensureToolBit(obj)
        obj.Tool = tool
        obj.ToolNumber = int(spec.get("number", 1))
        obj.SpindleSpeed = float(spec.get("spindle", 10000.0))
        obj.SpindleDir = spec.get("spindle_dir") or "Forward"
        obj.HorizFeed = "%.6f mm/min" % float(spec.get("hfeed", 600.0))  # no-tr
        obj.VertFeed = "%.6f mm/min" % float(spec.get("vfeed", 200.0))  # no-tr
        obj.HorizRapid = "%.6f mm/min" % float(spec.get("rapid", 5000.0))  # no-tr
        obj.VertRapid = "%.6f mm/min" % float(spec.get("rapid", 5000.0))  # no-tr
        self.job.Proxy.addToolController(obj)
        self.controllers[key] = obj
        return obj

    # -- one operation -------------------------------------------------------------------
    def _base(self, part):
        import Part

        base = []
        for index, subs in part.get("base") or []:
            clone = self.clones[int(index)]
            count = {"Face": len(clone.Shape.Faces), "Edge": len(clone.Shape.Edges)}
            for sub in subs:
                for prefix, n in count.items():
                    if sub.startswith(prefix) and int(sub[len(prefix) :]) > n:
                        raise ValueError(tr("{pick} is not on the model any more", pick=sub))
            base.append((clone, tuple(subs)))
        for name in part.get("areas") or []:
            # (a flat area or curves Fission 180 made for this toolpath: manufacture_regions)
            feature = self.areas.get(name)
            if feature is None:
                shape = Part.Shape()
                shape.importBrep(os.path.join(self.folder, name))
                feature = self.doc.addObject("Part::Feature", "Area%d" % len(self.areas))
                feature.Shape = shape
                self.areas[name] = feature
            kind, count = "Face", len(feature.Shape.Faces)
            if not count:
                kind, count = "Edge", len(feature.Shape.Edges)
            base.append((feature, tuple("%s%d" % (kind, i + 1) for i in range(count))))
        return base

    def _dressup(self, spec, base_op):
        module = spec["module"]
        if module == "Tags":
            import Path.Dressup.Tags as Tags

            obj = Tags.Create(base_op, "DressupTag")
            for name, value in (spec.get("props") or {}).items():
                _set(obj, name, value)
            tabs = spec.get("tabs") or {}
            self.doc.recompute()
            if tabs.get("positioning") == "points":
                self._tabs_at(obj, tabs)
                return obj
            count = int(tabs.get("count") or 4)
            if tabs.get("positioning") == "distance":
                try:
                    length = obj.Proxy.pathData.baseWire.Length
                    count = max(
                        2, int(round(length / max(float(tabs.get("distance") or 100.0), 1.0)))
                    )
                except Exception:
                    count = 4
            try:
                obj.Proxy.generateTags(obj, count)
            except Exception as exc:
                raise ValueError(
                    tr("the tabs could not be placed on this contour ({error})", error=exc)
                )
            return obj
        if module == "LeadInOut":
            import Path.Dressup.Gui.LeadInOut as Mod
        else:
            raise ValueError("unknown dress-up %s" % module)  # no-tr
        obj = self.doc.addObject("Path::FeaturePython", "Dressup" + module)
        proxy = Mod.ObjectDressup(obj)
        obj.Base = base_op
        self.job.Proxy.addOperation(obj, base_op)
        try:
            proxy.setup(obj)
        except Exception:
            pass
        for name, value in (spec.get("props") or {}).items():
            _set(obj, name, value)
        return obj

    def _tabs_at(self, obj, tabs):
        """Tabs at clicked points: each point (x, y in the job's coordinates, clicked on the
        model's edge) is moved onto the nearest place of the toolpath's contour, where
        FreeCAD's tabs must sit."""
        import Part

        data = obj.Proxy.pathData
        positions = []
        reach = float(tabs.get("reach") or 4.0)
        for number, (x, y) in enumerate(tabs.get("points") or [], 1):
            vertex = Part.Vertex(App.Vector(float(x), float(y), data.minZ))
            best = None
            for edge in data.bottomEdges:
                distance, pairs, _info = edge.distToShape(vertex)
                if best is None or distance < best[0]:
                    best = (distance, pairs[0][0])
            if best is None or best[0] > reach:
                raise ValueError(
                    tr(
                        "tab position {number} is not on this contour (it is {distance} mm from the toolpath): "
                        "click on the contour's edge",
                        number=number,
                        distance="%.1f" % (best[0] if best else 0.0),
                    )
                )
            positions.append(App.Vector(best[1].x, best[1].y, data.minZ))
        if not positions:
            raise ValueError(tr("no tab position was given"))
        obj.Positions = positions
        obj.Disabled = []
        self.doc.recompute()
        if len(obj.Disabled):
            raise ValueError(
                tr(
                    "{count} of the tabs overlap another tab or the start of the cut: put them "
                    "further apart",
                    count=len(obj.Disabled),
                )
            )

    def _vcarve(self, part):
        """Engrave's V-carve: Fission 180's own toolpath (manufacture_vcarve.py, loaded from its
        file: this process may know nothing of the rest of Fission 180)."""
        import importlib.util

        import Path

        spec = part["vcarve"]
        loader = importlib.util.spec_from_file_location("fission180_vcarve", spec["code"])
        module = importlib.util.module_from_spec(loader)
        loader.loader.exec_module(module)
        faces = []
        for feature, subs in self._base(part):
            faces += [feature.Shape.getElement(s) for s in subs]
        text, wide = module.gcode(faces, spec)
        if wide:
            self.notes.append("wide")
        return Path.Path(text)

    def _surface(self, part):
        """Scallop, Pencil, Spiral, Radial: Fission 180's own (manufacture_surface.py)."""
        import Path

        spec = part["surface"]
        module = _own(spec["code"])
        points, triangles = [], []
        for model in self.models:
            some, facets = model.Shape.tessellate(max(0.001, 0.4 * float(spec["tolerance"])))
            triangles += [tuple(i + len(points) for i in facet) for facet in facets]
            points += [(p.x, p.y, p.z) for p in some]
        return Path.Path(module.path(points, triangles, spec))

    def _part(self, part, controller, label):
        import importlib

        if part.get("gcode"):  # (made beside a curve: manufacture_side)
            import Path

            return Path.Path(part["gcode"]), None
        if part.get("vcarve"):
            return self._vcarve(part), None
        if part.get("surface"):
            return self._surface(part), None
        module = importlib.import_module("Path.Op.%s" % part["module"])
        self.chooser.controller = controller
        self._tolerance(part.get("tolerance") or 0.01)
        op = module.Create(label, parentJob=self.job)
        op.ToolController = controller
        # always: FreeCAD fills a new drilling operation with every hole it finds itself
        op.Base = self._base(part)
        if part.get("locations") and "Locations" in op.PropertiesList:
            op.Locations = [App.Vector(float(x), float(y), 0.0) for x, y in part["locations"]]
        for name, value in (part.get("props") or {}).items():
            _set(op, name, value)
        if part["module"] == "Helix":
            _helix_middle(module)
        if part["module"] == "Adaptive":
            _fitting_helix(module)
        if part["module"] == "Pocket":
            _pocket_over_its_floor(module)
        put_back = self._wide_scan(op, controller, part.get("scan_margin"), part["module"])
        try:
            self.doc.recompute()
            final = op
            before_leads = None
            for spec in part.get("dressups") or []:
                if spec.get("lead_feed") is not None:
                    before_leads = final.Path.toGCode()  # (to tell the lead-ins from the contour)
                final = self._dressup(spec, final)
                self.doc.recompute()
            state = list(getattr(final, "State", []))
            if "Invalid" in state or "Invalid" in list(getattr(op, "State", [])):
                raise ValueError(tr("FreeCAD's CAM could not compute it"))
            path = final.Path
        finally:
            if put_back is not None:
                self._put_back(put_back)
        if part["module"] == "Waterline":
            try:
                path = self._exact_rounds(module, op, path)
            except Exception as exc:
                print("[Fission 180] 3D contour: the rounds stay on the engine's grid: %s" % exc)
        return path, before_leads

    def _exact_rounds(self, module, op, path):
        """FreeCAD's Waterline follows a grid: its rounds stand up to a grid step off the wall
        (0.11 mm on a dome with a 6 mm tool), whatever the Tolerance. Every point is moved
        square to the round to where the tool just touches the part, and the points a straight
        line runs through within the Tolerance are left out."""
        import Path

        ocl, support = module.ocl, module.PathSurfaceSupport
        tolerance = max(0.001, float(op.LinearDeflection.Value))
        cutter = support.OCL_Tool(ocl, op).getOclTool()
        surface = ocl.STLSurf()
        low = 0.0
        for model in self.models:
            points, facets = model.Shape.tessellate(tolerance)
            low = min([low] + [p.z for p in points])
            for facet in facets:
                surface.addTriangle(
                    ocl.Triangle(*[ocl.Point(*points[i]) for i in facet])  # (x, y, z)
                )

        def heights(places):
            drop = ocl.BatchDropCutter()
            drop.setSTL(surface)
            drop.setCutter(cutter)
            for x, y in places:
                drop.appendPoint(ocl.CLPoint(x, y, low - 1.0))
            drop.run()
            return [p.z for p in drop.getCLPoints()]

        commands = list(path.Commands)
        rounds = _rounds_of(commands)
        reach = 2.0 * float(op.SampleInterval.Value)
        moved = _onto_the_part(rounds, heights, reach, tolerance / 2.0)
        for item, points in zip(rounds, moved):  # (the ways to its beginning and from its end)
            old, new = item["points"][0], points[0]
            for i in list(range(item["start"], item["from"])) + list(
                range(item["to"], len(commands))
            ):
                words = commands[i].Parameters
                if "X" not in words and "Y" not in words:
                    continue
                if (
                    abs(words.get("X", old[0]) - old[0]) + abs(words.get("Y", old[1]) - old[1])
                    > 1e-6
                ):
                    break  # (away from it)
                commands[i] = Path.Command(commands[i].Name, dict(words, X=new[0], Y=new[1]))
        out, done = [], 0
        for item, points in zip(rounds, moved):
            out += commands[done : item["from"]]
            for x, y in _straightened(points, tolerance / 2.0)[1:]:
                words = {"X": x, "Y": y, "Z": item["z"]}
                if item["feed"]:
                    words["F"] = item["feed"]
                out.append(Path.Command("G1", words))
            done = item["to"]
        return Path.Path(out + commands[done:])

    def _wide_scan(self, op, controller, margin, module=""):
        """3D Contour (FreeCAD's Waterline with OpenCAMLib) looks for the part's walls only
        inside the stock's outline, and finds none unless the tool can stand clear of the
        part all round: a block with 2 mm of stock at its sides gave no toolpath at all
        (manufacture_core.waterline_margin). For its computing only, the job's stock is a box
        `margin` wider than the part where the real one is narrower (the same heights); the
        real one is put back (_put_back) before anything else is computed. The passes still
        follow the walls: a wider outline only lets the scan see round them. Returns what
        _put_back needs, or None when nothing was changed.
        3D Adaptive Clearing (module Adaptive) likewise gave no toolpath at all, even for a
        pocket inside the part, while the stock was less than about a sixth of the tool wider
        than the part (a part whose sides an earlier setup finished, under Stock From
        preceding setup): it gets the same wider box (it then believes there is more
        material, never less)."""
        if not margin:
            return None
        if module != "Adaptive":
            if getattr(op, "Algorithm", "") != "OCL Dropcutter":
                return None
            if getattr(op, "BoundBox", "") != "Stock":
                return None
        if self.job.Stock is None:
            return None
        import Path.Main.Stock as PathStock

        stock = self.job.Stock
        box = stock.Shape.BoundBox
        part = None
        for clone in self.job.Model.Group:
            if part is None:
                part = App.BoundBox(clone.Shape.BoundBox)
            else:
                part.add(clone.Shape.BoundBox)
        if part is None or not part.isValid():
            return None
        margin = float(margin)
        lo = (min(box.XMin, part.XMin - margin), min(box.YMin, part.YMin - margin))
        hi = (max(box.XMax, part.XMax + margin), max(box.YMax, part.YMax + margin))
        if lo == (box.XMin, box.YMin) and hi == (box.XMax, box.YMax):
            return None
        wide = PathStock.CreateBox(
            self.job,
            App.Vector(hi[0] - lo[0], hi[1] - lo[1], box.ZLength),
            App.Placement(App.Vector(lo[0], lo[1], box.ZMin), App.Rotation()),
        )
        self.job.Stock = wide
        _log(
            "%s: scanned %.1f mm round the part (the stock is narrower there)"
            % ("3D Adaptive" if module == "Adaptive" else "3D Contour", margin)
        )
        return stock, wide

    def _put_back(self, swapped):
        stock, wide = swapped
        self.job.Stock = stock
        try:
            self.doc.removeObject(wide.Name)
        except Exception:
            pass

    def _tolerance(self, value):
        """The operation's Tolerance: the accuracy of the curves Path.Area makes (its
        default is what FreeCAD's CAM preferences set once) and the job's geometry tolerance
        (profiles, the 3D operations). Path.Area uses its accuracy more than once (cutting
        a curve into points, offsetting, fitting arcs again): measured on a contour around
        an ellipse the toolpath is up to 2.35 times the accuracy away from the true path,
        whatever the accuracy. A third of the Tolerance keeps the toolpath within it."""
        import Path

        try:
            Path.Area.setDefaultParams(Accuracy=float(value) / 3.0, Deflection=float(value) / 3.0)
        except Exception:
            pass
        try:
            self.job.GeometryTolerance = float(value)
        except Exception:
            pass

    def operation(self, spec):
        started = time.time()
        out = {"gcode": "", "error": None, "messages": [], "seconds": 0.0, "parts": []}
        capture = _Capture()
        self.notes = []
        try:
            with capture:
                controller = self.controller(spec["tool"])
                chunks = []
                for index, part in enumerate(spec.get("parts") or []):
                    label = "Op%s_%d" % (spec.get("id", ""), index)
                    path, before_leads = self._part(part, controller, label)
                    if _has_cut(path) and path.toGCode().strip():
                        chunks.append(path.toGCode())
                        # (what manufacture_core.with_feeds needs to write the Lead-In and
                        # Ramp Feedrates onto this part's moves)
                        out["parts"].append(
                            {
                                "index": index,
                                "gcode": path.toGCode().strip("\n"),
                                "before_leads": before_leads,
                            }
                        )
                out["gcode"] = "\n".join(c.strip("\n") for c in chunks if c.strip())
                if not out["gcode"]:
                    raise ValueError(tr("no toolpath came out for this selection"))
        except Exception as exc:
            text = str(exc).strip() or exc.__class__.__name__
            out["error"] = text
            out["trace"] = traceback.format_exc()[-1500:]
        out["messages"] = capture.text()[:8]
        out["warnings"] = [w for w in capture.warnings if w][:8]
        out["notes"] = sorted(set(self.notes))
        out["seconds"] = round(time.time() - started, 3)
        return out

    # -- post processing -----------------------------------------------------------------
    def post(self, spec):
        """The posted program of spec["operations"] ([{"label", "tool", "gcode"}]: toolpaths
        made before, in FreeCAD's units) with FreeCAD's post processor spec["post"]."""
        import Path.Op.Custom as Custom
        from Path.Post.Processor import PostProcessorFactory

        out = {"gcode": "", "error": None, "messages": []}
        capture = _Capture()
        try:
            with capture:
                for index, item in enumerate(spec.get("operations") or []):
                    controller = self.controller(item["tool"])
                    self.chooser.controller = controller
                    op = Custom.Create("Post%d" % index, parentJob=self.job)
                    op.Label = str(item.get("label") or "Operation %d" % (index + 1))
                    op.ToolController = controller
                    op.Gcode = [ln for ln in str(item["gcode"]).splitlines() if ln.strip()]
                self.doc.recompute()
                job = self.job
                job.PostProcessor = spec["post"]
                job.PostProcessorArgs = spec.get("args") or "--no-show-editor"
                if spec.get("fixture") and "Fixtures" in job.PropertiesList:
                    job.Fixtures = [spec["fixture"]]  # the setup's WCS Offset (G54...G59)
                try:
                    job.OrderOutputBy = "Operation"
                    job.SplitOutput = False
                except Exception:
                    pass
                target = os.path.join(self.folder, "posted.nc")
                job.PostProcessorOutputFile = target
                _fresh_fixtures()
                processor = PostProcessorFactory.get_post_processor(job, spec["post"])
                if processor is None:
                    raise ValueError(
                        tr("FreeCAD has no post processor named {post}", post=spec["post"])
                    )
                sections = processor.export()
                text = ""
                for _name, gcode in sections or []:
                    if gcode:
                        text += gcode if gcode.endswith("\n") else gcode + "\n"
                if not text.strip() and os.path.isfile(target):
                    with open(target, "r", encoding="utf-8", errors="replace") as handle:
                        text = handle.read()
                if not text.strip():
                    raise ValueError(tr("the post processor wrote nothing"))
                out["gcode"] = text
        except SystemExit:
            # (a post that does not take one of its arguments stops with argparse's usage
            # message and SystemExit: run in Fission 180's own process that ended the program)
            out["error"] = tr(
                "FreeCAD's {post} post processor refused its options ({options}).",
                post=spec.get("post"),
                options=spec.get("args") or "",
            )
            out["trace"] = traceback.format_exc()[-1500:]
        except Exception as exc:
            out["error"] = str(exc).strip() or exc.__class__.__name__
            out["trace"] = traceback.format_exc()[-1500:]
        out["messages"] = capture.text()[:8]
        return out


def _fresh_fixtures():
    """FreeCAD 1.1.4's post processing makes each fixture (G54...) a Path.Post.Processor
    _TempObject and appends the job to its InList, which is a list of the class itself: one
    list for every post ever run in this FreeCAD. The second program posted in the same
    FreeCAD then finds the first, closed job there first, and the Fanuc post (it asks
    PathUtils.findParentJob for the job's name) failed with "Cannot access attribute 'Proxy'
    of deleted object". A list of its own for this post."""
    try:
        from Path.Post import Processor

        Processor._TempObject.InList = []
    except Exception as exc:
        _log("could not reset the post's fixtures: %s" % exc)


def engine_info():
    """What this FreeCAD's CAM can do: {"ocl": OpenCAMLib is there (3D Parallel / Contour),
    "posts": the post processors found}."""
    info = {"ocl": False, "posts": []}
    try:
        try:
            import ocl  # noqa: F401
        except ImportError:
            import opencamlib  # noqa: F401
        info["ocl"] = True
    except Exception:
        info["ocl"] = False
    try:
        import Path.Post.scripts as scripts

        folder = os.path.dirname(scripts.__file__)
        info["posts"] = sorted(
            name[: -len("_post.py")] for name in os.listdir(folder) if name.endswith("_post.py")
        )
    except Exception:
        pass
    return info


def _own(path):
    """A module of Fission 180 that needs no FreeCAD, with the ones it needs itself, from their files (this process may
    know nothing of the rest of Fission 180)."""
    import importlib
    import types

    folder, name = os.path.split(path)
    package = "fission180_own"
    if package not in sys.modules:
        sys.modules[package] = types.ModuleType(package)
    sys.modules[package].__path__ = [folder]
    return importlib.import_module("%s.%s" % (package, os.path.splitext(name)[0]))


def _window_module():
    """FreeCAD's CAM imports FreeCADGui at the top of some modules without a window to use it for (its Custom operation,
    ShopBot's post). The Quest app's program has no such module: an empty one takes its place there."""
    try:
        import FreeCADGui  # noqa: F401
    except ImportError:
        import types

        sys.modules["FreeCADGui"] = types.ModuleType("FreeCADGui")


class _Windowless:
    """FreeCAD as a module of its own sees it that is to believe there is no window."""

    GuiUp = 0

    def __getattr__(self, name):
        return getattr(App, name)


def _draw_nothing():
    """FreeCAD's adaptive clearing draws how far it is into the 3D view in front, and lets the window work on meanwhile.
    With no 3D view in front (an AI's 2D Adaptive while Home was shown) it failed: "'NoneType' object has no attribute
    'getSceneGraph'". Fission 180 shows the toolpath itself. Returns what puts it back."""
    try:
        import Path.Op.Adaptive as adaptive

        if not adaptive.FreeCAD.GuiUp:
            return lambda: None
        before, adaptive.FreeCAD = adaptive.FreeCAD, _Windowless()
        return lambda: setattr(adaptive, "FreeCAD", before)
    except Exception as exc:
        _log("the adaptive clearing draws its progress: %s" % exc)
        return lambda: None


def run(folder):
    """Run the job in `folder`; returns (and writes to result.json) {"ok", "error",
    "operations": {id: {"gcode", "error", "messages", "seconds"}}, "post": {...},
    "info": engine_info()}. The active document is the same after as before."""
    result = {"ok": False, "error": None, "operations": {}, "post": None, "version": VERSION}
    before = App.ActiveDocument.Name if App.ActiveDocument is not None else None
    engine, drawing_again = None, lambda: None
    try:
        _window_module()
        drawing_again = _draw_nothing()
        engine = Engine(folder)
        if engine.job_data.get("drop_cutter") and _own(engine.job_data["drop_cutter"]).install():
            _log("3D: OpenCAMLib is not here, Fission 180's own drop cutter is used")
        result["info"] = engine_info()
        _progress(folder, 0, len(engine.job_data.get("operations") or []))  # (it runs: manufacture.Run.poll)
        capture = _Capture()
        with capture:
            engine.build()
        for spec in engine.job_data.get("operations") or []:
            result["operations"][spec["id"]] = engine.operation(spec)
            _progress(folder, len(result["operations"]), len(engine.job_data["operations"]))
        if engine.job_data.get("post"):
            result["post"] = engine.post(engine.job_data["post"])
        result["ok"] = True
    except Exception as exc:
        result["error"] = "%s" % (str(exc).strip() or exc.__class__.__name__)
        result["trace"] = traceback.format_exc()[-2000:]
    finally:
        drawing_again()
        if engine is not None:
            engine.close()
        if before is not None:
            try:
                App.setActiveDocument(before)
            except Exception:
                pass
    try:
        temp = os.path.join(folder, "result.json.tmp")
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(result, handle)
        os.replace(temp, os.path.join(folder, "result.json"))
    except Exception:
        pass
    return result


def _progress(folder, done, total):
    try:
        with open(os.path.join(folder, "progress.txt"), "w", encoding="utf-8") as handle:
            handle.write("%d %d" % (done, total))
    except Exception:
        pass


def main():
    folder = os.environ.get("FISSION180_CAM_JOB")
    if not folder or not os.path.isdir(folder):
        sys.stderr.write("[Fission 180] manufacture engine: no job folder\n")  # no-tr
        os._exit(2)
    code = 0
    try:
        run(folder)
    except Exception:
        traceback.print_exc()
        code = 1
    try:
        sys.stdout.flush()
        sys.stderr.flush()
    except Exception:
        pass
    os._exit(code)  # (no Qt shutdown: a FreeCAD without window crashed there with a job open)


if os.environ.get("FISSION180_CAM_JOB") and __name__ != "fission180.manufacture_engine":
    main()
