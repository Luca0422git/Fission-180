# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180 on the Quest, milestone APK "python-qt": what the APK's Python can do.

Run by main_python_qt.cpp after Python and the QApplication are up. Each check is timed and
recorded; required ones decide the result. Written to <F180_RESULTS_DIR>/results-python-qt.json
and .txt (F180_RESULTS_DIR = the app's external files folder, which `adb pull` can read), and every
line also goes to logcat (tag Fission180) through the built-in module _f180android.

Besides "does it import", the checks record facts only the headset can give (marked "headset fact"
in docs/fission180/quest-native/app-shell.md): screen density and pixel ratio of an immersive
QtActivity (qt-on-quest.md 4.6), whether a never-shown widget paints (4.3), which OpenGL contexts
EGL offers (5.1), fonts found (4.4), import times and memory on the Quest's CPU.
"""
import json
import os
import sys
import time
import traceback

try:
    import _f180android as _android
except ImportError:  # the Linux smoke test of the shell
    _android = None

RESULTS = {"checks": [], "facts": {}}


def log(text, error=False):
    line = str(text)
    if _android is not None:
        (_android.log_error if error else _android.log)(line)
    else:
        print("[Fission 180] " + line, file=sys.stderr)


def fact(name, value):
    RESULTS["facts"][name] = value
    log("fact %s = %s" % (name, value))


def check(name, required=True):
    """Decorator: runs the function now, records ok / error / time."""

    def run(func):
        start = time.perf_counter()
        entry = {"name": name, "required": required}
        try:
            detail = func()
            entry["ok"] = True
            if detail is not None:
                entry["detail"] = detail
        except Exception as exc:  # noqa: BLE001 - every failure is a result, never a crash
            entry["ok"] = False
            entry["error"] = "%s: %s" % (type(exc).__name__, exc)
            entry["traceback"] = traceback.format_exc(limit=6)
        entry["ms"] = round((time.perf_counter() - start) * 1000.0, 1)
        RESULTS["checks"].append(entry)
        state = "ok" if entry["ok"] else ("FAILED" if required else "failed (optional)")
        log("check %-34s %-18s %7.1f ms %s" % (name, state, entry["ms"],
                                             entry.get("error", entry.get("detail", ""))),
            error=not entry["ok"] and required)
        return func

    return run


def _memory():
    out = {}
    try:
        with open("/proc/self/status") as f:
            for line in f:
                key = line.split(":", 1)[0]
                if key in ("VmRSS", "RssAnon", "RssFile", "VmHWM", "Threads"):
                    out[key] = line.split(":", 1)[1].strip()
    except OSError as exc:
        out["error"] = str(exc)
    return out


def main():
    started = time.perf_counter()
    log("python-qt self-test: Python %s" % sys.version.replace("\n", " "))
    fact("python.version", sys.version.split()[0])
    fact("python.prefix", sys.prefix)
    fact("python.exec_prefix", sys.exec_prefix)
    fact("python.executable", sys.executable)
    fact("python.path", list(sys.path))
    fact("python.flags.optimize", sys.flags.optimize)
    fact("python.platform", sys.platform)
    fact("memory.at_start", _memory())

    @check("python: standard library from the zip")
    def _():
        import encodings
        import json as _json  # noqa: F401
        where = getattr(encodings, "__file__", "")
        if "python311.zip" not in where:
            raise RuntimeError("encodings came from %r, not the zip" % where)
        return where

    @check("python: native stdlib modules")
    def _():
        import bz2, ctypes, decimal, hashlib, lzma, select, socket, sqlite3, unicodedata, zlib  # noqa: F401,E401
        import xml.etree.ElementTree as ET
        assert zlib.decompress(zlib.compress(b"fission" * 100)) == b"fission" * 100
        assert hashlib.sha256(b"q").hexdigest().startswith("8e35c2cd")
        con = sqlite3.connect(":memory:")
        con.execute("create table t(x)")
        con.execute("insert into t values (42)")
        assert con.execute("select x from t").fetchone()[0] == 42
        assert ET.fromstring("<a><b/></a>").find("b") is not None
        assert ctypes.CDLL(None).getpid() == os.getpid()
        return "zlib sqlite3 ctypes lzma bz2 decimal unicodedata ok"

    @check("python: ssl uses the APK's CA bundle (Fission's AI connections)")
    def _():
        # No network needed: the default context must hold every certificate of the bundle the APK
        # ships (SSL_CERT_FILE, sitecustomize.py), for create_default_context() (Fission's AI
        # providers) and urllib's default; then a TLS client handshake is set up in memory and must
        # produce its first message (ClientHello) with that context.
        import ssl
        cafile = os.environ.get("SSL_CERT_FILE", "")
        fact("ssl.cert_file", cafile)
        if not os.path.isfile(cafile):
            raise RuntimeError("SSL_CERT_FILE %r is not a file" % cafile)
        with open(cafile, "rb") as f:
            in_bundle = f.read().count(b"-----BEGIN CERTIFICATE-----")
        ctx = ssl.create_default_context()
        loaded = len(ctx.get_ca_certs())
        urllib_default = len(ssl._create_default_https_context().get_ca_certs())
        incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
        tls = ctx.wrap_bio(incoming, outgoing, server_hostname="example.org")
        try:
            tls.do_handshake()
        except ssl.SSLWantReadError:
            pass  # the ClientHello is out; the answer would come from the network
        hello = outgoing.pending
        # Headset facts: where OpenSSL looks on its own, and whether it reads SSL_CERT_FILE here
        # (it does not when AT_SECURE is set: sitecustomize.py).
        paths = ssl.get_default_verify_paths()
        fact("ssl.verify_paths", {"cafile": paths.cafile, "capath": paths.capath,
                                  "openssl_cafile": paths.openssl_cafile, "openssl_capath": paths.openssl_capath})
        fact("ssl.android_cacerts", [d for d in ("/system/etc/security/cacerts",
                                                 "/apex/com.android.conscrypt/cacerts") if os.path.isdir(d)])
        fact("ssl.default_paths_set_by", getattr(ssl.SSLContext.set_default_verify_paths, "__module__", "ssl"))
        try:
            raw = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ssl._ssl._SSLContext.set_default_verify_paths(raw)  # OpenSSL's own lookup, unpatched
            fact("ssl.openssl_own_lookup_certificates", len(raw.get_ca_certs()))
        except Exception as exc:  # noqa: BLE001 - a fact, not the check
            fact("ssl.openssl_own_lookup_certificates", "%s: %s" % (type(exc).__name__, exc))
        try:
            import ctypes
            getauxval = ctypes.CDLL(None).getauxval
            getauxval.restype = ctypes.c_ulong
            getauxval.argtypes = [ctypes.c_ulong]
            fact("process.at_secure", int(getauxval(23)))  # AT_SECURE
        except Exception as exc:  # noqa: BLE001
            fact("process.at_secure", "%s: %s" % (type(exc).__name__, exc))
        if in_bundle < 100 or loaded != in_bundle:
            raise RuntimeError("create_default_context() loaded %d CA certificates, the bundle has %d"
                               % (loaded, in_bundle))
        if urllib_default != in_bundle:
            raise RuntimeError("urllib's default context loaded %d, the bundle has %d" % (urllib_default, in_bundle))
        if ctx.verify_mode != ssl.CERT_REQUIRED or not ctx.check_hostname:
            raise RuntimeError("the default context does not verify (%s, check_hostname %s)"
                               % (ctx.verify_mode, ctx.check_hostname))
        if hello <= 0:
            raise RuntimeError("no TLS ClientHello was produced")
        return "%s; %d CA certificates from %s (urllib's default too); ClientHello %d bytes" % (
            ssl.OPENSSL_VERSION, loaded, cafile, hello)

    @check("pyside: shiboken6")
    def _():
        import shiboken6
        return shiboken6.__version__

    times = {}

    def timed_import(name):
        t0 = time.perf_counter()
        module = __import__(name, fromlist=["*"])
        times[name] = round((time.perf_counter() - t0) * 1000.0, 1)
        return module

    @check("pyside: QtCore QtGui QtWidgets")
    def _():
        timed_import("PySide6.QtCore")
        timed_import("PySide6.QtGui")
        timed_import("PySide6.QtWidgets")
        return "import ms %s" % times

    for mod, req in (("QtSvg", True), ("QtOpenGL", True), ("QtOpenGLWidgets", True),
                     ("QtSvgWidgets", False), ("QtNetwork", False), ("QtXml", False),
                     ("QtConcurrent", False), ("QtPrintSupport", False), ("QtUiTools", False)):
        check("pyside: " + mod, required=req)(lambda m=mod: "%.1f ms" % (
            timed_import("PySide6." + m) and times["PySide6." + m]))

    @check("qt: the QApplication made in C++")
    def _():
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is None:
            raise RuntimeError("no QApplication instance")
        fact("qt.platform", app.platformName())
        app.setAutoSipEnabled(False)  # qt-on-quest.md 6: no phone keyboard in VR
        screen = app.primaryScreen()
        if screen is not None:
            fact("qt.screen.size", [screen.size().width(), screen.size().height()])
            fact("qt.screen.devicePixelRatio", screen.devicePixelRatio())
            fact("qt.screen.logicalDpi", screen.logicalDotsPerInch())
            fact("qt.screen.physicalDpi", screen.physicalDotsPerInch())
        fact("env.QT_ANDROID_THEME_DISPLAY_DPI", os.environ.get("QT_ANDROID_THEME_DISPLAY_DPI"))
        return "%s, autoSip %s" % (app.platformName(), app.autoSipEnabled())

    @check("qt: a never-shown widget paints and grabs (WA_DontShowOnScreen)")
    def _():
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QColor, QPalette
        from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget
        w = QWidget()
        w.setAttribute(Qt.WA_DontShowOnScreen, True)
        pal = w.palette()
        pal.setColor(QPalette.Window, QColor(200, 30, 40))
        w.setPalette(pal)
        w.setAutoFillBackground(True)
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("Fission 180"))
        w.resize(320, 200)
        w.show()
        QApplication.processEvents()
        visible = w.isVisible()
        pix = w.grab()
        img = pix.toImage()
        c = img.pixelColor(3, 3)
        fact("qt.grab.size", [img.width(), img.height()])
        fact("qt.grab.devicePixelRatio", pix.devicePixelRatio())
        w.hide()
        w.deleteLater()
        QApplication.processEvents()
        if not visible:
            raise RuntimeError("isVisible() is False after show()")
        if (c.red(), c.green(), c.blue()) != (200, 30, 40):
            raise RuntimeError("grabbed colour %s, expected (200, 30, 40)" % (c.getRgb(),))
        return "visible, grabbed %dx%d" % (img.width(), img.height())

    @check("qt: SVG renders (QtSvg)")
    def _():
        from PySide6.QtCore import QByteArray
        from PySide6.QtGui import QColor, QImage, QPainter
        from PySide6.QtSvg import QSvgRenderer
        svg = (b'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16">'
               b'<rect width="16" height="16" fill="#00ff00"/></svg>')
        r = QSvgRenderer(QByteArray(svg))
        img = QImage(16, 16, QImage.Format_ARGB32)
        img.fill(QColor(0, 0, 0, 0))
        p = QPainter(img)
        r.render(p)
        p.end()
        c = img.pixelColor(8, 8)
        if c.green() < 250 or c.red() > 5:
            raise RuntimeError("pixel %s" % (c.getRgb(),))
        return "ok"

    @check("qt: image and icon plugins (png, svg)")
    def _():
        from PySide6.QtGui import QImageReader
        fmts = sorted(bytes(f).decode() for f in QImageReader.supportedImageFormats())
        fact("qt.imageformats", fmts)
        missing = [f for f in ("png", "svg", "jpg") if f not in fmts]
        if missing:
            raise RuntimeError("missing image formats %s" % missing)
        return " ".join(fmts)

    @check("qt: fonts", required=False)
    def _():
        from PySide6.QtGui import QFontDatabase
        t0 = time.perf_counter()
        fams = QFontDatabase.families()
        fact("qt.fonts.families", len(fams))
        fact("qt.fonts.ms", round((time.perf_counter() - t0) * 1000.0, 1))
        return "%d families" % len(fams)

    def try_gl(fmt_maker, label):
        from PySide6.QtGui import QOffscreenSurface, QOpenGLContext
        fmt = fmt_maker()
        ctx = QOpenGLContext()
        ctx.setFormat(fmt)
        if not ctx.create():
            return "%s: create() failed" % label
        surf = QOffscreenSurface()
        surf.setFormat(ctx.format())
        surf.create()
        if not ctx.makeCurrent(surf):
            return "%s: makeCurrent failed" % label
        f = ctx.functions()
        GL_VENDOR, GL_RENDERER, GL_VERSION = 0x1F00, 0x1F01, 0x1F02
        info = "%s: %s | %s | %s (ES %s)" % (label, f.glGetString(GL_VENDOR), f.glGetString(GL_RENDERER),
                                           f.glGetString(GL_VERSION), ctx.isOpenGLES())
        ctx.doneCurrent()
        return info

    @check("gl: OpenGL ES 3.2 context (what the Quest offers)", required=False)
    def _():
        from PySide6.QtGui import QSurfaceFormat

        def es32():
            f = QSurfaceFormat()
            f.setRenderableType(QSurfaceFormat.OpenGLES)
            f.setVersion(3, 2)
            f.setDepthBufferSize(24)
            f.setStencilBufferSize(8)
            return f

        info = try_gl(es32, "ES 3.2")
        fact("gl.es32", info)
        if "failed" in info:
            raise RuntimeError(info)
        return info

    @check("gl: FreeCAD's desktop GL 2.0 request (expected to fail on Android)", required=False)
    def _():
        from PySide6.QtGui import QSurfaceFormat

        def desktop():  # src/Gui/Application.cpp: OpenGL, 2.0, CompatibilityProfile
            f = QSurfaceFormat()
            f.setRenderableType(QSurfaceFormat.OpenGL)
            f.setVersion(2, 0)
            f.setProfile(QSurfaceFormat.CompatibilityProfile)
            return f

        info = try_gl(desktop, "desktop GL 2.0")
        fact("gl.desktop20", info)
        return info

    @check("numpy")
    def _():
        t0 = time.perf_counter()
        import numpy as np
        fact("numpy.import_ms", round((time.perf_counter() - t0) * 1000.0, 1))
        a = np.arange(12, dtype=np.float64).reshape(3, 4)
        assert float(a.sum()) == 66.0
        m = np.array([[4.0, 1.0, 0.0], [1.0, 3.0, 1.0], [0.0, 1.0, 2.0]])
        x = np.linalg.solve(m, np.array([1.0, 2.0, 3.0]))
        assert np.allclose(m @ x, [1.0, 2.0, 3.0])
        v = np.random.default_rng(1).random(1000)
        assert 0.0 <= float(v.min()) and float(v.max()) <= 1.0
        return "numpy %s" % np.__version__

    @check("pivy.coin", required=False)
    def _():
        t0 = time.perf_counter()
        from pivy import coin
        fact("pivy.import_ms", round((time.perf_counter() - t0) * 1000.0, 1))
        coin.SoDB.init()
        root = coin.SoSeparator()
        root.addChild(coin.SoCube())
        return "Coin %s, %d children" % (coin.SoDB.getVersion(), root.getNumChildren())

    fact("pyside.import_ms", times)
    fact("memory.at_end", _memory())
    RESULTS["total_ms"] = round((time.perf_counter() - started) * 1000.0, 1)
    failed = [c["name"] for c in RESULTS["checks"] if c["required"] and not c["ok"]]
    RESULTS["result"] = "PASSED" if not failed else "FAILED"
    RESULTS["failed_required"] = failed

    out_dir = os.environ.get("F180_RESULTS_DIR") or os.environ.get("F180_HOME") or "."
    try:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "results-python-qt.json"), "w") as f:
            json.dump(RESULTS, f, indent=1, default=str)
        with open(os.path.join(out_dir, "results-python-qt.txt"), "w") as f:
            f.write("python-qt check: %s (%.0f ms)\n" % (RESULTS["result"], RESULTS["total_ms"]))
            for c in RESULTS["checks"]:
                f.write("%-8s %-62s %8.1f ms %s\n" % (
                    "ok" if c["ok"] else ("FAILED" if c["required"] else "optional"), c["name"],
                    c["ms"], c.get("error", c.get("detail", ""))))
            for k, v in sorted(RESULTS["facts"].items()):
                f.write("fact %s = %s\n" % (k, v))
        log("results written to %s" % out_dir)
    except OSError as exc:
        log("could not write the results: %s" % exc, error=True)
    log("python-qt self-test: %s%s" % (RESULTS["result"], "" if not failed else " (%s)" % ", ".join(failed)),
        error=bool(failed))
    return 0 if not failed else 1
