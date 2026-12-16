# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180 on the Quest (W4b, app shell): Python's ssl uses the APK's CA certificates.

Python's `site` module imports this at every start of the app's Python (FreeCAD's and the check's:
FreeCAD starts Python with PyConfig_InitIsolatedConfig, which keeps site_import = 1). It ships in
the APK only (stage.py puts it in site-packages); the PC's Fission never sees it.

Why: on the Quest, Python's ssl finds no CA certificates, so every https connection (Fission's AI
providers: ai/providers/_common.py ssl.create_default_context(); updates: urllib's default) would
fail to verify. OpenSSL looks in its build-time folder, which does not exist on Android, and it
ignores SSL_CERT_FILE there: it reads no environment variable when getauxval(AT_SECURE) is set
(OpenSSL 3.6.0 crypto/getenv.c ossl_safe_getenv -> crypto/uid.c OPENSSL_issetugid), which Chaquopy
reports is always the case for Android apps (chaquo/chaquopy product/runtime/src/main/python/java/
android/__init__.py initialize_ssl, which does what this file does).

What: ssl.SSLContext.set_default_verify_paths, which create_default_context() and urllib call,
loads <F180_HOME>/ssl/cacert.pem (certifi's bundle; the activity also points SSL_CERT_FILE at it).
It costs nothing at start: ssl is not imported here. A finder at the front of sys.meta_path waits
for the first `import ssl`, wraps that one module's loader so the change is made right after
ssl.py has run, and steps aside. Nothing here may raise: a failure is logged ("[Fission 180]").

Second job, Fission APK only (the install plan sets F180_LOAD_GROUP=libfission180_mods.so): the
first time Python is about to load one of FreeCAD's extension modules (<home>/lib/*.so, Mod/) or
pivy's, it first dlopen()s that library, which needs every FreeCAD module, Fission180XR and pivy, so
they all join ONE load group (app-shell.md section 6.3: Android's C++ runtime compares type_info by
address, and a module loaded by its own dlopen() would bind its own copy). Not earlier: some of
FreeCAD's GUI modules read FreeCAD's preferences in their static constructors
(Mod/Sketcher/Gui/EditModeCoinManagerParameters.cpp: Gui::ViewParams::instance()), which exist only
once FreeCAD's App has started; FreeCAD imports its modules only after that, as on the PC. The hook
wraps ExtensionFileLoader.create_module (the step that dlopen()s an extension) and acts once.
Its start and end are start-up milestones (_f180android.progress: native-progress.txt, which the
activity's start screen shows on a phone, as it does main()'s for group 1).
"""
import sys


def _log(text):
    try:
        import _f180android  # built into the app (native/f180_android.cpp): logcat

        _f180android.log(text)
    except Exception:  # noqa: BLE001 - the Linux smoke test has no logcat
        try:
            sys.stderr.write("[Fission 180] %s\n" % text)
        except Exception:  # noqa: BLE001
            pass


def _progress(step):
    """A start-up milestone: native-progress.txt and logcat (native/f180_android.cpp progress)."""
    try:
        import _f180android

        add = getattr(_f180android, "progress", None)
        if add is not None:
            add(step)
            return
    except Exception:  # noqa: BLE001 - the Linux smoke test's own Python has no _f180android
        pass
    _log("start: %s" % step)


def _cafile():
    import os

    for path in (os.environ.get("SSL_CERT_FILE", ""), os.path.join(sys.prefix, "ssl", "cacert.pem")):
        if path and os.path.isfile(path):
            return path
    return None


def _patch(ssl_module, cafile):
    def set_default_verify_paths(self):
        """Fission 180 (Quest): the APK's CA certificates (sitecustomize.py says why)."""
        self.load_verify_locations(cafile)

    ssl_module.SSLContext.set_default_verify_paths = set_default_verify_paths


class _PatchingLoader:
    """The real loader of ssl; after it has run ssl.py, the default CA certificates are set."""

    def __init__(self, inner, cafile):
        self._inner = inner
        self._cafile = cafile

    def create_module(self, spec):
        create = getattr(self._inner, "create_module", None)
        return create(spec) if create else None

    def exec_module(self, module):
        self._inner.exec_module(module)
        try:
            _patch(module, self._cafile)
        except Exception as exc:  # noqa: BLE001 - ssl still works, only without the bundle
            _log("ssl: could not set the CA certificates (%s: %s)" % (type(exc).__name__, exc))

    def __getattr__(self, name):  # get_source, get_code, is_package, ... of the real loader
        return getattr(self._inner, name)


class _SslFinder:
    """Finds nothing itself: for "ssl" it asks the other finders and wraps their loader."""

    def __init__(self, cafile):
        self._cafile = cafile

    def find_spec(self, name, path=None, target=None):
        if name != "ssl":
            return None
        try:
            sys.meta_path.remove(self)
        except ValueError:
            pass
        try:
            for finder in list(sys.meta_path):
                find = getattr(finder, "find_spec", None)
                spec = find(name, path, target) if find else None
                if spec is not None and spec.loader is not None:
                    spec.loader = _PatchingLoader(spec.loader, self._cafile)
                    return spec
        except Exception as exc:  # noqa: BLE001 - the normal import goes on without the bundle
            _log("ssl: CA certificate hook failed (%s: %s)" % (type(exc).__name__, exc))
        return None


def _install():
    cafile = _cafile()
    if cafile is None:
        _log("ssl: no CA bundle (SSL_CERT_FILE, <prefix>/ssl/cacert.pem): https will not verify")
        return
    if "ssl" in sys.modules:  # imported before site ran: patch it now
        _patch(sys.modules["ssl"], cafile)
        return
    sys.meta_path.insert(0, _SslFinder(cafile))


_GROUP = {"handle": None, "done": False}


def _load_group(name):
    """dlopen() the group library once (RTLD_NOW, local: its own load group)."""
    import os
    import time

    import _ctypes

    _progress("loading FreeCAD's modules (group 2)")
    t0 = time.perf_counter()
    try:
        _GROUP["handle"] = _ctypes.dlopen(name, os.RTLD_NOW)
        seconds = time.perf_counter() - t0
        _log("FreeCAD's modules loaded as one group (%s, %.0f ms)" % (name, seconds * 1000))
        _progress("FreeCAD's modules loaded (group 2, %d s)" % int(seconds))
    except Exception as exc:  # noqa: BLE001 - the import goes on (and reports its own error)
        _log("loading FreeCAD's modules as one group failed (%s: %s)" % (type(exc).__name__, exc))
        _progress("loading FreeCAD's modules (group 2) failed (logcat)")


def _install_group():
    import os

    name = os.environ.get("F180_LOAD_GROUP", "")
    if not name:
        return
    from importlib import machinery

    # (real paths on both sides: the activity names the app's folder /data/user/0/<package>/...,
    #  FreeCAD finds its modules under /data/data/<package>/... (the same folder on Android): with
    #  plain text the first FreeCAD module went unnoticed and loaded on its own, before the group,
    #  on Luca's phone: "library Part.so not found: needed by ...Sketcher.so", 2026-12-14)
    home = os.path.realpath(os.environ.get("F180_HOME") or sys.prefix)
    roots = (os.path.join(home, "lib") + os.sep, os.path.join(home, "Mod") + os.sep,
             os.path.join(home, "lib", "python3.11", "site-packages", "pivy") + os.sep)
    stdlib = os.path.join(home, "lib", "python3.11") + os.sep
    pivy = roots[2]
    original = machinery.ExtensionFileLoader.create_module

    def create_module(self, spec):
        if not _GROUP["done"]:
            origin = getattr(spec, "origin", None) or ""
            try:  # (the folder only: the module file itself is a link into Android's lib folder)
                origin = os.path.join(os.path.realpath(os.path.dirname(origin)), os.path.basename(origin)) if origin else ""
            except Exception:  # noqa: BLE001 - the plain text then
                pass
            if origin.startswith(roots) and (not origin.startswith(stdlib) or origin.startswith(pivy)):
                _GROUP["done"] = True
                _load_group(name)
        return original(self, spec)

    create_module.__doc__ = "Fission 180 (Quest): FreeCAD's modules as one load group (sitecustomize.py)."
    machinery.ExtensionFileLoader.create_module = create_module


try:
    _install()
except Exception as _exc:  # noqa: BLE001 - never stop Python's start
    _log("sitecustomize failed (%s: %s)" % (type(_exc).__name__, _exc))
try:
    _install_group()
except Exception as _exc:  # noqa: BLE001 - never stop Python's start
    _log("sitecustomize: the load group hook failed (%s: %s)" % (type(_exc).__name__, _exc))
