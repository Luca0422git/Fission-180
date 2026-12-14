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


try:
    _install()
except Exception as _exc:  # noqa: BLE001 - never stop Python's start
    _log("sitecustomize failed (%s: %s)" % (type(_exc).__name__, _exc))
