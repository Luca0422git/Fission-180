# SPDX-License-Identifier: LGPL-2.1-or-later
"""The actions of the RENDER workspace's AI tools (track F; the catalogue is
fission180/ai/catalog/render_tools.py): scene_settings and render_picture, with the same code as
the workspace's dialogs (fission180/render.py)."""

import base64
import os
import shutil
import tempfile

from .. import bridge_core
from ..executor import UserError
from . import action

LOOK_AT = 768  # pixels: the longer side of the small copy the answer carries


def _render():
    from ... import render

    return render


def _ending(path):
    try:
        return _render().with_ending(path)
    except _render().RenderError as exc:
        raise UserError("Not done: %s" % exc)


def _said(settings):
    """The settings in the tool's own words (aspect, color as #rrggbb)."""
    out = {}
    for key, value in settings.items():
        if key == "lamps":
            value = [_said(made) for made in value]
        elif key == "picture":
            value = value.get("name", "")
        elif key == "shape":
            key = "aspect"
        elif key == "color":
            value = "#" + "".join("%02x" % int(round(c * 255)) for c in value)
        elif isinstance(value, float):
            value = round(value, 4)
        out[key] = value
    return out


@action("scene_settings")
def scene_settings(ctx, args):
    render = _render()
    doc = ctx.need_doc()
    changes = {k: v for k, v in args.items() if k != "reset"}
    if "aspect" in changes:
        changes["shape"] = changes.pop("aspect")
    if args.get("reset"):
        changes = render.core.settings()
        for kept in ("lamps", "picture"):  # (render_lamp's; a picture stays in the design, not used)
            changes.pop(kept)
    before = render.scene_settings(doc)
    folder, picture = None, None
    try:
        if "picture" in changes:
            folder = tempfile.mkdtemp(prefix="fission180-surroundings-")
            picture, changes["picture"] = render.read_picture(ctx.full_path(changes["picture"]), folder)
            changes.setdefault("environment", render.core.OWN_PICTURE)
        after = render.change_scene(doc, changes, ctx.title, picture=picture) if changes else before
    except render.RenderError as exc:
        raise UserError("Not done: %s" % exc)
    finally:
        if folder is not None:
            shutil.rmtree(folder, ignore_errors=True)
    changed = [k for k in _said(after) if _said(after)[k] != _said(before)[k]]
    text = (
        "Done: %s changed." % ", ".join(changed)
        if changed
        else ("Nothing changed." if changes else "The design's scene settings.")
    )
    reason = render.problem()
    if reason:
        text += " (No picture can be rendered here: %s)" % reason
    return bridge_core.result("%s\n%s" % (text, bridge_core.compact_json(_said(after))))


@action("render_lamp")
def render_lamp(ctx, args):
    render = _render()
    from ... import render_light as light

    doc = ctx.need_doc()
    lamps = render.scene_settings(doc)["lamps"]
    what = args.get("action", "list")
    names = [made["name"] for made in lamps]
    changes = {k: v for k, v in args.items() if k not in ("action", "name", "rename")}
    text = "The design's lamps."
    try:
        if what == "add":
            box = render.box_of(render.visible(doc))
            if box is None:
                raise UserError("Not done: there is nothing to light: no body of the design is visible.")
            made = light.fitting(changes.get("kind", "box"), box, len(lamps))
            made = light.lamp(changes, made)
            made["name"] = light.free_name(args.get("name") or light.KINDS[made["kind"]], set(names))
            lamps.append(made)
            text = "Added %s." % made["name"]
        elif what in ("change", "remove"):
            name = args.get("name") or (names[0] if len(names) == 1 else None)
            if name not in names:
                raise UserError(
                    "Not done: name says which lamp: %s." % (", ".join(names) or "there is none, add one first")
                )
            index = names.index(name)
            if what == "remove":
                del lamps[index]
                text = "Removed %s." % name
            else:
                lamps[index] = light.lamp(changes, lamps[index])
                if args.get("rename"):
                    lamps[index]["name"] = args["rename"]
                text = "Changed %s." % name
        if what != "list":
            lamps = render.change_scene(doc, {"lamps": lamps}, ctx.title)["lamps"]
    except render.RenderError as exc:
        raise UserError("Not done: %s" % exc)
    return bridge_core.result("%s\n%s" % (text, bridge_core.compact_json({"lamps": [_said(m) for m in lamps]})))


def _camera(ctx, doc, args, found, size):
    """(camera, fit): fit is how many times closer than what fills the picture, None for the
    window's own view (it stays as the person turned it)."""
    render = _render()
    import FreeCAD as App

    view = ctx.host.view(doc) if ctx.host.gui else None
    asked = args.get("view")
    zoom = float(args.get("zoom", 1.0))
    if asked == "window" and view is None:
        raise UserError("Not done: view window needs the design's 3D view; give iso, front, ...")
    if asked == "window" or (asked is None and "direction" not in args and view is not None):
        camera = render.camera_of_view(view)
        if zoom != 1.0:
            middle = App.Vector(*[(a + b) / 2.0 for a, b in zip(*render.box_of(found))])
            camera = camera.zoomed(zoom, tuple(middle))
        return camera, None
    where = asked or "iso"
    if "direction" in args:
        up = args.get("up") or ([0, 1, 0] if _upright(args["direction"]) else [0, 0, 1])
        where = (args["direction"], up)
    elif "up" in args:
        from .. import render_core as views

        where = (views.VIEWS[where][0], args["up"])
    return render.standard_camera(*render.box_of(found), view=where, shape=size), zoom


def _upright(direction):
    x, y, z = (abs(float(c)) for c in direction)
    return z > 1e-9 and max(x, y) < 1e-6 * z


@action("render_picture")
def render_picture(ctx, args):
    render = _render()
    from .document_actions import _check_overwrite

    doc = ctx.need_doc()
    reason = render.problem()
    if reason:
        raise UserError("Not done: %s" % reason)
    path = ctx.full_path(args["path"])
    path = _ending(path)
    if not os.path.isdir(os.path.dirname(path)):
        raise UserError(
            "The folder %s does not exist: make it first, or give another path." % os.path.dirname(path)
        )
    rows = _rows(doc, args) if "configurations" in args else None
    if rows:
        from ... import render_configurations

        old = render_configurations.replaced(doc, rows, path)
        if old:
            _check_overwrite(ctx, old)
    else:
        _check_overwrite(ctx, path)
    found = render.visible(doc)
    if not found or render.box_of(found) is None:
        raise UserError("Not done: there is nothing to render: no body of the design is visible.")
    settings = render.scene_settings(doc)
    width = int(args.get("width", 1280))
    view = ctx.host.view(doc) if ctx.host.gui else None
    seen = (16, 9)
    if view is not None:
        try:
            seen = view.getSize()
        except Exception:
            pass
    height = int(args.get("height") or render.core.height_for(width, settings["shape"], seen))
    camera, fit = _camera(ctx, doc, args, found, (width, height))
    options = {
        "path": path,
        "width": width,
        "height": height,
        "quality": args.get("quality", "standard"),
        "transparent": args.get("transparent", False),
        "camera": camera,
        "fit": fit,
    }
    if rows:
        return _each_configuration(doc, args, rows, options, settings)
    try:
        job = render.Job(doc, options)
    except render.RenderError as exc:
        raise UserError("Not done: %s" % exc)
    state = _wait(job, float(args.get("timeout", 900)))
    if state != "done":
        raise UserError("Not done (after %d s): %s" % (job.elapsed, job.message))
    data = {
        "file": job.path,
        "width": job.size[0],
        "height": job.size[1],
        "quality": job.quality,
        "seconds": round(job.elapsed, 1),
        "bodies": [b.Label for b in found][:40],
        "triangles": job.triangles,
        "scene": _said(settings),
    }
    return bridge_core.result(
        "Rendered %s: %d x %d pixels in %.1f s.%s\n%s"
        % (
            job.path, job.size[0], job.size[1], job.elapsed,
            " " + job.note if job.note else "", bridge_core.compact_json(data),
        ),
        _small_copy(job.pixels),
    )


def _rows(doc, args):
    """The ids of the configurations asked for, by name or id; all of them for ["all"]."""
    from ... import configurations as conf
    from .configuration_actions import _row

    try:
        table = conf.need(doc)
    except conf.Error as exc:
        raise UserError("Not done: %s" % exc)
    names = args["configurations"]
    if [str(n).lower() for n in names] == ["all"] and "all" not in [r["name"].lower() for r in table["rows"]]:
        return [r["id"] for r in table["rows"]]
    found = [_row(doc, name) for name in names]
    return list(dict.fromkeys(found))  # (one named twice: one picture)


def _each_configuration(doc, args, rows, options, settings):
    render = _render()
    from ... import render_configurations as each

    scale = args.get("scale", each.SAME)
    if scale != each.VIEW:  # (the window's view is moved too: its zoom would be lost)
        options["fit"] = float(args.get("zoom", 1.0))
    try:
        run = each.Run(doc, options, rows, scale)
    except (render.RenderError, ValueError) as exc:
        raise UserError("Not done: %s" % exc)
    state = _wait(run, float(args.get("timeout", 900)))
    if state != "done":
        raise UserError("Not done (after %d s): %s" % (run.elapsed, run.message))
    data = {
        "files": [{"configuration": name, "file": path} for name, path in run.files],
        "not_done": [{"configuration": name, "reason": why} for name, why in run.failed],
        "width": run.size[0],
        "height": run.size[1],
        "quality": run.quality,
        "scale": scale,
        "seconds": round(run.elapsed, 1),
        "scene": _said(settings),
    }
    small = render.images.side_by_side([picture for _name, picture in run.pictures], LOOK_AT)
    return bridge_core.result(
        "Rendered %d of %d configurations, %d x %d pixels each, in %.1f s. The small copy shows "
        "them side by side, in the order of files.\n%s"
        % (len(run.files), run.count, run.size[0], run.size[1], run.elapsed, bridge_core.compact_json(data)),
        _small_copy(small),
    )


def _small_copy(pixels):
    """The picture no bigger than LOOK_AT, as base64 PNG, for the AI to look at."""
    images = _render().images
    return base64.b64encode(images.png_bytes(images.shrunk(pixels, LOOK_AT))).decode("ascii")


@action("render_turntable")
def render_turntable(ctx, args):
    render = _render()
    from ... import render_turntable as tables
    from .document_actions import _check_overwrite

    doc = ctx.need_doc()
    reason = render.problem()
    if reason:
        raise UserError("Not done: %s" % reason)
    found = render.visible(doc)
    if not found or render.box_of(found) is None:
        raise UserError("Not done: there is nothing to render: no body of the design is visible.")
    kind, only_time = args.get("kind", "pictures"), args.get("only_time", False)
    settings = render.scene_settings(doc)
    fps = int(args.get("fps", 12))
    count = int(args.get("count") or (6 * fps if kind == "video" else 36))
    width = int(args.get("width", 1280))
    height = int(args.get("height") or render.core.height_for(width, settings["shape"], (16, 9)))
    camera, fit = _camera(ctx, doc, args, found, (width, height))
    options = {
        "kind": kind, "count": count, "fps": fps, "width": width, "height": height, "camera": camera,
        "quality": args.get("quality", "standard"), "transparent": args.get("transparent", False),
    }  # fmt: skip
    try:
        if fit is not None:  # (a standard view: what the turning design covers fills the picture)
            box = render.box_of(found)
            camera = camera.fitted(tables.geometry.swept(box), (width, height))
            if fit != 1.0:
                camera = camera.zoomed(fit, [(a + b) / 2.0 for a, b in zip(*box)])
            options["camera"] = camera
        if not only_time:
            if not args.get("path"):
                raise UserError("Not done: path says where it goes: a folder for pictures, an .mp4 file for a video.")
            path = tables.checked_path(ctx.full_path(args["path"]), kind)
            _check_overwrite(ctx, path)
            options["path"] = path
        timing = tables.Timing(doc, options)
        if _wait(timing, 300.0) != "done":
            raise UserError("Not done: %s" % timing.message)
        if only_time:
            data = {"pictures": count, "seconds": round(timing.seconds, 1), "seconds_each": round(timing.each, 2)}
            return bridge_core.result(
                "It would take about %s.\n%s" % (tables.geometry.in_words(timing.seconds), bridge_core.compact_json(data))
            )
        timeout = float(args.get("timeout", 1800))
        if timing.seconds > timeout:
            raise UserError(
                "Not done: it would take about %s, longer than timeout allows. Give a longer timeout, fewer "
                "pictures, a smaller size or quality draft." % tables.geometry.in_words(timing.seconds)
            )
        job = tables.Turntable(doc, options)
    except render.RenderError as exc:
        raise UserError("Not done: %s" % exc)
    if _wait(job, timeout) != "done":
        raise UserError("Not done (after %d s): %s" % (job.elapsed, job.message))
    data = {"path": job.target, "kind": kind, "pictures": job.count, "width": job.size[0], "height": job.size[1],
            "seconds": round(job.elapsed, 1), "said_before": round(timing.seconds, 1)}  # fmt: skip
    if kind == "video":
        data["length"] = round(job.count / float(job.fps), 2)
    return bridge_core.result(
        "Rendered %s: %d pictures in %s.\n%s"
        % (job.target, job.count, tables.geometry.in_words(job.elapsed), bridge_core.compact_json(data)),
        _small_copy(_four_of(job.frames)),
    )


def _four_of(frames):
    """Up to four of a turntable's pictures side by side, for the AI to look at."""
    import numpy as np

    step = max(1, len(frames) // 4)
    return np.concatenate(frames[::step][:4], axis=1)


@action("canvas_render")
def canvas_render(ctx, args):
    """The picture in the 3D view (render_canvas.py): the same as the ribbon's command and the
    bar's buttons, and a wait until it is fine enough."""
    import time

    from .. import workspaces_core as wc

    render = _render()
    doc = ctx.need_doc()
    reason = render.problem()
    if reason:
        raise UserError("Not done: %s" % reason)
    if not ctx.host.gui:
        raise UserError("Not done: canvas_render shows the picture in the window's 3D view, and there "
                        "is no window here. render_picture makes a file without one.")
    from ... import render_canvas, render_ui

    what = args.get("action", "start")
    now = render_canvas.canvas(doc)
    if what == "stop":
        render_canvas.stop("the AI's call")
        return bridge_core.result("Done: the 3D view shows the design as usual." if now else
                                  "It was not running.")
    if what == "start":
        if not render_ui.in_workspace(doc) and not render_ui.enter_workspace():
            raise UserError("Not done: Fission 180 could not show RENDER (a dialog is open?).")
        try:
            now = render_canvas.start(doc)
        except render.RenderError as exc:
            raise UserError("Not done: %s" % exc)
        now.live.pause(False)
    elif now is None:
        raise UserError("Not done: there is no picture in the 3D view: start it first.")
    if what in ("pause", "resume"):
        now.live.pause(what == "pause")
    wanted = args.get("light_paths", 32 if what in ("start", "save") else 0)
    path = None
    if what == "save":
        from .document_actions import _check_overwrite

        if not args.get("path"):
            raise UserError("Not done: save needs path, the picture file to write.")
        path = ctx.full_path(args["path"])
        path = _ending(path)
        _check_overwrite(ctx, path)
    end = time.monotonic() + float(args.get("timeout", 120))
    while wanted and not (now.current and (now.live.paths >= min(wanted, now.live.limit))):
        if render_canvas.canvas(doc) is not now:
            raise UserError("Not done: the picture in the 3D view was stopped.")
        if now.live.state == "failed":
            raise UserError("Not done: %s" % now.live.message)
        if now.waits or now.live.paused or time.monotonic() > end:
            break
        now.tick()
        wc.safe_point("rendering in the 3D view", now.live.paths, wanted)
        time.sleep(0.02)
    live = now.live
    if path is not None:
        try:
            path = now.save(path)
        except render.RenderError as exc:
            raise UserError("Not done: %s" % exc)
    data = {
        "state": "waiting" if now.waits else live.state,
        "light_paths": live.paths,
        "of": live.limit,
        "fineness": render.core.fineness(live.paths),
        "seconds": round(live.seconds, 1),
        "scene": _said(render.scene_settings(doc)),
    }
    if now.waits:
        data["waits_for"] = now.waits
    if path is not None:
        data["file"] = path
    picture = _small_copy(live.pixels) if now.current else None
    text = "%s\n%s" % (now.words(), bridge_core.compact_json(data))
    return bridge_core.result(text, picture) if picture else bridge_core.result(text)


def _wait(job, timeout):
    """The job to its end. Between its turns the call's safe point: the working line says how
    far it is, and Stop ends the job (its program and its files go with it)."""
    from .. import workspaces_core as wc

    def tick(job):
        wc.safe_point("rendering (%s)" % job.message.lower(), int(job.progress * 100), 100)

    try:
        return job.wait(timeout, tick=tick)
    except BaseException:  # (Stopped by the person)
        job.cancel()
        job.wait(10.0)
        raise
