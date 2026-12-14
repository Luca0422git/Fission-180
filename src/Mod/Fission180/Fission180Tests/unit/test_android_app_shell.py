# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Quest app's shell (tools/fission180/android/app/) keeps a few files in step that only a
full APK build (hours) would otherwise show wrong:

- the app's icon: the manifest names @mipmap/ic_launcher, and android/res/mipmap-*/ holds it in
  every density, at Android's sizes, the same mark tools/fission180/make_app_icons.py draws;
  check_apk.sh checks the built APK for it;
- the Android side of Quest mode: the manifest asks for all-files access (designs in the shared
  Documents folder); the names the activity sets and Python reads, and the status screen's call
  (Python _f180android.show_status -> native showStatus -> FissionActivity.showStatus), agree in
  the three languages; the host test runs the status screen's scenarios;
- the start screen on a phone: main() and sitecustomize.py write their milestones to
  native-progress.txt in the format the activity's once-a-second refresh reads (f180::progress
  is compiled and run here, and sitecustomize's group 2 hook in a Python of its own);
- the signing key (signing_key.sh, sourced by build_apk.sh): a missing key is never replaced
  quietly by a new one (every APK must carry the kept key, or the headset refuses the update and
  only an uninstall, which deletes the app's data, gets past it). Run with bash and keytool in
  folders of their own (skipped without them); the real key is never touched.

They read the repository and are skipped in an installed copy of the module.
"""

import ast
import os
import re
import shutil
import struct
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
APP = os.path.join(REPO, "tools", "fission180", "android", "app")
MANIFEST = os.path.join(APP, "android", "AndroidManifest.xml")


def _read(*parts):
    with open(os.path.join(*parts), "r", encoding="utf-8") as handle:
        return handle.read()


def _png_size(path):
    with open(path, "rb") as handle:
        head = handle.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


@unittest.skipUnless(os.path.isfile(MANIFEST), "needs the repository (not an installed copy)")
class AppIconTest(unittest.TestCase):
    # Android's launcher icon sizes: 48 px at mdpi (160 dpi), scaled by the density.
    SIZES = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}

    def test_manifest_names_the_icon(self):
        manifest = _read(MANIFEST)
        application = re.search(r"<application\b[^>]*>", manifest, re.S)
        self.assertIsNotNone(application)
        self.assertIn('android:icon="@mipmap/ic_launcher"', application.group(0))

    def test_every_density_has_the_icon_at_its_size(self):
        for density, size in self.SIZES.items():
            path = os.path.join(APP, "android", "res", "mipmap-%s" % density, "ic_launcher.png")
            self.assertTrue(os.path.isfile(path), path)
            self.assertEqual(_png_size(path), (size, size), density)

    def test_the_generator_makes_them_from_the_mark(self):
        generator = _read(REPO, "tools", "fission180", "make_app_icons.py")
        match = re.search(r"ANDROID_LAUNCHER_SIZES = (\{[^}]*\})", generator)
        self.assertIsNotNone(match, "make_app_icons.py writes the Android icons")
        self.assertEqual(ast.literal_eval(match.group(1)), self.SIZES)
        self.assertIn('"android", "app", "android", "res"', generator)

    def test_check_apk_checks_the_icon(self):
        check = _read(APP, "check_apk.sh")
        self.assertIn("application-icon-", check)
        for dpi in ("160", "240", "320", "480", "640"):
            self.assertIn('"%s"' % dpi, check)


ACTIVITY = os.path.join(APP, "android", "src", "org", "fission180", "FissionActivity.java")
FISSION = os.path.join(REPO, "src", "Mod", "Fission180", "fission180")


@unittest.skipUnless(os.path.isfile(MANIFEST), "needs the repository (not an installed copy)")
class AndroidSideTest(unittest.TestCase):
    def test_manifest_asks_for_all_files_access_and_check_apk_checks_it(self):
        self.assertIn('<uses-permission android:name="android.permission.MANAGE_EXTERNAL_STORAGE" />', _read(MANIFEST))
        self.assertIn('"android.permission.MANAGE_EXTERNAL_STORAGE"', _read(APP, "check_apk.sh"))

    def test_the_activity_sets_what_python_reads(self):
        java = _read(ACTIVITY)
        core = _read(FISSION, "quest_android_core.py")
        for name in ("F180_VR_HEADSET", "F180_SHARED_DOCUMENTS", "F180_ALL_FILES_ACCESS", "F180_RESULTS_DIR"):
            self.assertIn('setEnv("%s"' % name, java, name)
            self.assertIn(name, core, name)
        self.assertIn('hasSystemFeature("android.hardware.vr.headtracking")', java)
        self.assertIn("Environment.isExternalStorageManager()", java)

    def test_python_native_and_java_agree_on_the_status_screen(self):
        cpp = _read(APP, "native", "f180_android.cpp")
        self.assertIn('{"show_status", pyShowStatus, METH_VARARGS, nullptr}', cpp)
        self.assertIn('"org/fission180/FissionActivity", "showStatus",', cpp)
        self.assertIn('"(Ljava/lang/String;)V"', cpp)
        java = _read(ACTIVITY)
        self.assertIn("public static void showStatus(String text)", java)
        self.assertIn("runOnUiThread(", java)
        glue = _read(FISSION, "quest_android.py")
        self.assertIn('getattr(_f180android, "show_status", None)', glue)

    def test_the_host_test_runs_the_status_screen_scenarios(self):
        script = _read(APP, "activity_hosttest.sh")
        test = _read(APP, "hosttest", "HostTest.java")
        for scenario in ("status", "phone", "devicefail", "nocontent", "refresh"):
            self.assertRegex(script, r"run \"\$\{W\}/\w\" %s \|\| rc=1" % scenario)
            self.assertIn('case "%s":' % scenario, test)


MILESTONES = ("app files ready", "loading FreeCAD's libraries (group 1)", "FreeCAD's libraries loaded (group 1,",
              "Python starting (FreeCAD's main)")


@unittest.skipUnless(os.path.isfile(MANIFEST), "needs the repository (not an installed copy)")
class StartMilestonesTest(unittest.TestCase):
    def test_main_writes_the_milestones_in_order(self):
        main = _read(APP, "native", "main_fission.cpp")
        where = [main.find('f180::progress("%s' % text) if text != MILESTONES[2] else main.find('"%s' % text)
                 for text in MILESTONES]
        self.assertTrue(all(i > 0 for i in where), dict(zip(MILESTONES, where)))
        self.assertEqual(where, sorted(where))
        self.assertLess(main.index("waitForAppFiles()"), where[0])
        self.assertLess(where[1], main.index('dlopen("libfission180_app.so"'))
        self.assertLess(where[3], main.index("appMain(static_cast<int>"))

    def test_native_java_and_python_agree_on_the_files(self):
        cpp = _read(APP, "native", "f180_android.cpp")
        java = _read(ACTIVITY)
        self.assertIn('"%s/native-progress.txt"', cpp)
        self.assertIn('"%s | %s s | %s\\n"', cpp)
        self.assertIn("CLOCK_BOOTTIME", cpp)
        self.assertIn('getenv("F180_START_MS")', cpp)
        self.assertIn('{"progress", pyProgress, METH_VARARGS, nullptr}', cpp)
        self.assertIn('NATIVE_PROGRESS = "native-progress.txt"', java)
        self.assertIn('setEnv("F180_START_MS", String.valueOf(s_startMs))', java)
        self.assertIn('line.split(" \\\\| ", 3)', java)
        core = _read(FISSION, "quest_mode_core.py")
        self.assertIn('PROGRESS_FILE = "start-progress.txt"', core)
        self.assertIn('PYTHON_PROGRESS = "start-progress.txt"', java)
        self.assertIn('time.strftime("%Y-%m-%d %H:%M:%S"', core)   # what pythonStep() takes apart

    def test_the_refresh_is_a_ui_thread_handler_that_stops(self):
        java = _read(ACTIVITY)
        self.assertIn("new Handler(Looper.getMainLooper())", java)
        self.assertIn("postDelayed(m_tick, TICK_MS)", java)
        self.assertIn("private static final long TICK_MS = 1000;", java)
        for method in ("protected void onStop()", "protected void onDestroy()"):
            body = java[java.index(method):]
            body = body[:body.index("\n    }\n")]
            self.assertIn("stopTicking();", body, method)
            self.assertIn("catch (Throwable e)", body, method)
        self.assertIn("return m_started && !s_headset && !s_pythonSpoke && s_activity == this;", java)

    @unittest.skipUnless(shutil.which("c++") and shutil.which("python3-config"), "needs c++ and python3-config")
    def test_progress_writes_the_line_the_activity_reads(self):
        work = tempfile.mkdtemp(prefix="f180-progress-")
        self.addCleanup(shutil.rmtree, work, True)

        def flags(*args):
            done = subprocess.run(["python3-config"] + list(args), capture_output=True, text=True, timeout=60)
            return done.stdout.split() if done.returncode == 0 else None

        includes, ldflags = flags("--includes"), flags("--embed", "--ldflags")
        if includes is None or ldflags is None:
            self.skipTest("python3-config gave no flags")
        driver = os.path.join(work, "driver.cpp")
        with open(driver, "w") as handle:
            handle.write('#include "f180_android.h"\nint main(int argc, char** argv) '
                         '{ for (int i = 1; i < argc; ++i) f180::progress(argv[i]); return 0; }\n')
        exe = os.path.join(work, "driver")
        done = subprocess.run(["c++", "-std=gnu++17"] + includes + ["-I", os.path.join(APP, "native"), driver,
                              os.path.join(APP, "native", "f180_android.cpp")] + ldflags + ["-o", exe],
                              capture_output=True, text=True, timeout=300)
        if done.returncode != 0:
            self.skipTest("cannot build with this machine's Python: %s" % done.stderr[-300:])
        results = os.path.join(work, "results")
        os.makedirs(results)
        start = int(time.clock_gettime(time.CLOCK_BOOTTIME) * 1000) - 12345
        env = dict(os.environ, F180_RESULTS_DIR=results, F180_START_MS=str(start))
        done = subprocess.run([exe, "app files ready", "loading FreeCAD's libraries (group 1)"], env=env,
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("[Fission 180] start: app files ready", done.stderr)
        env.pop("F180_START_MS")
        subprocess.run([exe, "Python starting (FreeCAD's main)"], env=env, timeout=60, check=True)
        lines = _read(results, "native-progress.txt").splitlines()
        self.assertEqual(len(lines), 3, lines)
        pattern = r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d \| (\d+)\.\d s \| (.*)$"
        first = re.match(pattern, lines[0])
        self.assertIsNotNone(first, lines[0])
        self.assertTrue(12 <= int(first.group(1)) <= 60, lines[0])
        self.assertEqual(first.group(2), "app files ready")
        self.assertRegex(lines[1], r"\| \d+\.\d s \| loading FreeCAD's libraries \(group 1\)$")
        self.assertRegex(lines[2], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d \| \? s \| Python starting")
        # No results folder that can be written: logged, nothing else.
        env["F180_RESULTS_DIR"] = os.path.join(work, "missing", "folder")
        done = subprocess.run([exe, "x", "y"], env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0)
        self.assertEqual(done.stderr.count("cannot write"), 1, done.stderr)

    def test_sitecustomize_reports_group_2(self):
        work = tempfile.mkdtemp(prefix="f180-site-")
        self.addCleanup(shutil.rmtree, work, True)
        with open(os.path.join(work, "_f180android.py"), "w") as handle:
            handle.write("STEPS = []\ndef log(text):\n    pass\ndef progress(step):\n    STEPS.append(step)\n")
        script = (
            "import importlib.util, sys, _f180android\n"
            "spec = importlib.util.spec_from_file_location('f180site', sys.argv[1])\n"
            "site = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(site)\n"
            "site._load_group('libf180-no-such-library.so')\n"
            "site._load_group('libc.so.6')\n"
            "print('\\n'.join(_f180android.STEPS))\n")
        env = dict(os.environ, PYTHONPATH=work)
        env.pop("F180_LOAD_GROUP", None)
        env.pop("SSL_CERT_FILE", None)
        done = subprocess.run(["python3", "-c", script, os.path.join(APP, "python", "sitecustomize.py")],
                              env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.splitlines(), [
            "loading FreeCAD's modules (group 2)", "loading FreeCAD's modules (group 2) failed (logcat)",
            "loading FreeCAD's modules (group 2)", "FreeCAD's modules loaded (group 2, 0 s)"])


SIGNING = os.path.join(APP, "signing_key.sh")


@unittest.skipUnless(os.path.isfile(SIGNING), "needs the repository (not an installed copy)")
@unittest.skipUnless(shutil.which("bash") and shutil.which("keytool"), "needs bash and keytool")
class SigningKeyTest(unittest.TestCase):
    def setUp(self):
        self.keys = tempfile.mkdtemp(prefix="f180-keys-")
        self.addCleanup(shutil.rmtree, self.keys, True)
        self.keystore = os.path.join(self.keys, "fission180-debug.keystore")
        self.keypass = os.path.join(self.keys, "fission180-debug.pass")

    def run_check(self, new_key=False, kept_sha=None):
        env = dict(os.environ)
        env.pop("F180_NEW_SIGNING_KEY", None)
        if new_key:
            env["F180_NEW_SIGNING_KEY"] = "1"
        script = 'source "$1"; %sf180_signing_key "$2" "$3"' % (
            'F180_SIGNING_CERT_SHA256="%s"; ' % kept_sha if kept_sha else "")
        done = subprocess.run(["bash", "-c", script, "bash", SIGNING, self.keystore, self.keypass],
                              env=env, capture_output=True, text=True, timeout=120)
        return done.returncode, done.stderr

    def sha(self):
        done = subprocess.run(["bash", "-c", 'source "$1"; f180_signing_cert_sha256 "$2" "$3"', "bash",
                               SIGNING, self.keystore, self.keypass], capture_output=True, text=True, timeout=60)
        return done.stdout.strip()

    def test_a_missing_key_stops_the_build_and_says_where_it_comes_from(self):
        code, said = self.run_check()
        self.assertEqual(code, 3)
        self.assertIn("STOP: the app's signing key is missing", said)
        self.assertIn("Luca's copy", said)
        self.assertIn("F180_NEW_SIGNING_KEY=1", said)
        self.assertTrue(all(line.startswith("[Fission 180]") for line in said.splitlines()), said)
        self.assertEqual(os.listdir(self.keys), [], "nothing is made")

    def test_half_a_key_stops_even_with_the_override(self):
        with open(self.keypass, "w") as handle:
            handle.write("x\n")
        code, said = self.run_check()
        self.assertEqual(code, 3)
        self.assertIn("fission180-debug.keystore", said)
        code, said = self.run_check(new_key=True)
        self.assertEqual(code, 3)
        self.assertIn("only one of", said)
        self.assertEqual(sorted(os.listdir(self.keys)), ["fission180-debug.pass"])

    def test_a_new_key_only_on_purpose_and_a_wrong_key_stops(self):
        code, said = self.run_check(new_key=True)
        self.assertEqual(code, 0, said)
        self.assertIn("making a NEW signing key", said)
        self.assertTrue(os.path.isfile(self.keystore) and os.path.isfile(self.keypass))
        self.assertEqual(os.stat(self.keystore).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(self.keypass).st_mode & 0o777, 0o600)
        sha = self.sha()
        self.assertRegex(sha, r"^[0-9a-f]{64}$")
        # Not the kept key's certificate: stopped, unless on purpose.
        code, said = self.run_check()
        self.assertEqual(code, 3)
        self.assertIn("is not Fission 180's kept signing key", said)
        self.assertIn(sha, said)
        code, said = self.run_check(new_key=True)
        self.assertEqual(code, 0)
        self.assertIn("NOT Fission 180's kept key", said)
        # The kept key (its certificate is the one recorded): signed, nothing said.
        code, said = self.run_check(kept_sha=sha)
        self.assertEqual((code, said), (0, ""))

    def test_build_apk_checks_the_key_before_building_and_never_makes_one_itself(self):
        build = _read(APP, "build_apk.sh")
        self.assertIn('source "${HERE}/signing_key.sh"', build)
        check = build.index('f180_signing_key "${KEYSTORE}" "${KEYPASS}"')
        self.assertLess(check, build.index("# 2. Stage"), "checked at step 1, before hours of building")
        self.assertNotIn("keytool -genkeypair", build)
        kept = re.search(r'F180_SIGNING_CERT_SHA256="([0-9a-f]{64})"', _read(SIGNING))
        self.assertIsNotNone(kept)
        self.assertIn(kept.group(1), _read(REPO, "docs", "fission180", "quest-native", "fission-apk.md"))
        self.assertIn(kept.group(1), _read(REPO, "docs", "fission180", "dev", "lessons.md"))


if __name__ == "__main__":
    unittest.main()
