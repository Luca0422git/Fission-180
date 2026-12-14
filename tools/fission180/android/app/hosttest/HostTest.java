// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 on the Quest (W4b, app shell): runs the real FissionActivity.java on the PC's JVM
// with the stand-ins in hosttest/stubs (activity_hosttest.sh compiles and runs it).
//
//   java -Df180.root=DIR -Df180.assets=ASSETS -Df180.nativeLibs=LIBS HostTest SCENARIO
//
// Scenarios:
//   fresh        first start, zips held by a closed gate (slow storage made deterministic): onCreate
//                must return and Qt must start while the unpack waits; install-status.txt must
//                exist before any zip byte is read; then the gate opens and main()'s wait returns ""
//   again        second start on the same folder: no unpack thread, "already in place"
//   broken       a zip that is not a zip: main()'s wait returns the error; install-status.txt FAILED;
//                no half-unpacked folder taken for a finished one (no stamp)
//   noexternal   no external files folder (getExternalFilesDir null): results go to files/results
//   noplan       no install plan in the APK: onCreate still returns and Qt starts; main() gets the
//                error, install-status.txt says FAILED, F180_INSTALL_ERROR is set
//   time N       N first starts without a gate (fresh folders): prints the unpack times
//   status       (a VR headset, files in place) the status screen: never shown by the activity
//                itself; showStatus from Qt's main thread touches no view there and posts to the
//                UI thread, where the text goes over Qt's view, on top; "" hides it; shown again it
//                is the same one view; the device is described in the environment (headset 1,
//                shared Documents, all-files access as given)
//   phone        (not a VR headset, first start) the activity shows how far the start got at
//                once and while unpacking (UI thread only), then Python's text replaces it and the
//                unpack's progress no longer overwrites it; F180_VR_HEADSET=0
//   devicefail   every question about the device throws: the safe answers (a headset, no
//                all-files access), Qt still starts, the files are still ready
//   nocontent    no content view to put the screen in: logged, nothing thrown, nothing shown
// Prints "[Fission 180] hosttest: PASS <scenario>" or a FAIL line and exits 1.
import android.content.res.AssetManager;
import android.os.Bundle;
import android.system.Os;
import android.view.View;
import android.widget.ScrollView;
import android.widget.TextView;

import org.fission180.FissionActivity;
import org.qtproject.qt.android.bindings.QtActivity;

import java.io.File;
import java.lang.reflect.Field;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

public class HostTest
{
    private static final List<String> failures = new ArrayList<>();

    private static void check(boolean ok, String what)
    {
        System.out.println("[Fission 180] hosttest: " + (ok ? "ok      " : "FAILED  ") + what);
        if (!ok) {
            failures.add(what);
        }
    }

    private static String read(File f)
    {
        try {
            return new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8);
        } catch (Exception e) {
            return "";
        }
    }

    private static int planCount(String kind) throws Exception
    {
        int n = 0;
        for (String line : Files.readAllLines(new File(System.getProperty("f180.assets"), "f180/install.txt").toPath())) {
            if (line.startsWith(kind + "\t")) {
                n++;
            }
        }
        return n;
    }

    private static boolean unpackThreadAlive()
    {
        for (Thread t : Thread.getAllStackTraces().keySet()) {
            if (t.getName().equals("f180-unpack") && t.isAlive()) {
                return true;
            }
        }
        return false;
    }

    // Statics are per process, as on Android (Qt restarts the process when the activity comes back).
    private static void resetProcess() throws Exception
    {
        for (String name : new String[] {"s_ready"}) {
            final Field f = FissionActivity.class.getDeclaredField(name);
            f.setAccessible(true);
            f.set(null, null);
        }
        final Field err = FissionActivity.class.getDeclaredField("s_error");
        err.setAccessible(true);
        err.set(null, "");
        Os.ENV.clear();
        Os.ENV_THREADS.clear();
        QtActivity.mainWaitResult = null;
        QtActivity.superOnCreateThread = null;
    }

    private static String envThreads()
    {
        final StringBuilder b = new StringBuilder();
        for (Map.Entry<String, String> e : Os.ENV_THREADS.entrySet()) {
            if (!e.getValue().equals("main")) {
                b.append(e.getKey()).append(" by ").append(e.getValue()).append(' ');
            }
        }
        return b.toString();
    }

    // The status screen: the view over Qt's layout in the activity's content, or null.
    private static ScrollView statusView()
    {
        final android.widget.FrameLayout content = QtActivity.content;
        if (content == null) {
            return null;
        }
        for (int i = 0; i < content.getChildCount(); i++) {
            if (content.getChildAt(i) instanceof ScrollView) {
                return (ScrollView) content.getChildAt(i);
            }
        }
        return null;
    }

    private static String statusShown()
    {
        final ScrollView view = statusView();
        if (view == null || view.getVisibility() != View.VISIBLE || view.getChildCount() != 1) {
            return null;
        }
        return String.valueOf(((TextView) view.getChildAt(0)).getText());
    }

    private static boolean onTop(View view)
    {
        final android.widget.FrameLayout content = QtActivity.content;
        return content != null && content.getChildCount() > 0
               && content.getChildAt(content.getChildCount() - 1) == view;
    }

    // Calls showStatus on a thread named like Qt's main thread (Python runs there) and waits for it.
    private static void showFromQt(final String text) throws Exception
    {
        final Thread t = new Thread(() -> FissionActivity.showStatus(text), "QtMainThread-python");
        t.start();
        t.join(TimeUnit.MINUTES.toMillis(1));
    }

    private static int statusViews()
    {
        int n = 0;
        final android.widget.FrameLayout content = QtActivity.content;
        for (int i = 0; content != null && i < content.getChildCount(); i++) {
            n += content.getChildAt(i) instanceof ScrollView ? 1 : 0;
        }
        return n;
    }

    public static void main(String[] args) throws Exception
    {
        final String scenario = args[0];
        Thread.currentThread().setName("main");   // Android's UI thread is called "main" too
        final File root = new File(System.getProperty("f180.root"));
        final File files = new File(root, "files");
        final File home = new File(files, "f180");
        final boolean noExternal = System.getProperty("f180.noExternal") != null;
        final File results = noExternal ? new File(files, "results") : new File(root, "external");
        final File status = new File(results, "install-status.txt");

        switch (scenario) {
        case "fresh": {
            final CountDownLatch gate = new CountDownLatch(1);
            AssetManager.GATE = gate;
            final long t0 = System.nanoTime();
            new FissionActivity().onCreate(new Bundle());
            final long onCreateMs = (System.nanoTime() - t0) / 1000000L;
            // Checked while the gate is still closed: the unpack cannot have read a single zip byte.
            check("main".equals(QtActivity.superOnCreateThread),
                  "Qt's onCreate ran on the UI thread while the unpack waits (onCreate took " + onCreateMs + " ms)");
            check(unpackThreadAlive(), "the unpack runs on its own thread f180-unpack");
            check(QtActivity.mainWaitResult == null, "main() is still waiting for the files");
            check(results.getPath().equals(Os.ENV.get("F180_RESULTS_DIR")), "F180_RESULTS_DIR set before the unpack: "
                  + Os.ENV.get("F180_RESULTS_DIR"));
            final String early = read(status);
            check(early.startsWith("[Fission 180] unpacking: files for build "),
                  "install-status.txt written before the unpack: " + early.split("\n")[0]);
            check(!new File(home, ".f180-stamp").exists(), "no stamp yet");
            gate.countDown();
            QtActivity.qtMainThread.join(TimeUnit.MINUTES.toMillis(5));
            check("".equals(QtActivity.mainWaitResult), "main()'s wait returned \"\" (files ready) after "
                  + QtActivity.mainWaitedMs + " ms");
            check(read(status).startsWith("[Fission 180] ready: files for build "),
                  "install-status.txt: " + read(status).trim());
            check(new File(home, ".f180-stamp").isFile(), "stamp written");
            check(new File(home, "lib/python311.zip").isFile(), "lib/python311.zip unpacked");
            int links = 0;
            final List<File> stack = new ArrayList<>();
            stack.add(home);
            while (!stack.isEmpty()) {
                final File d = stack.remove(stack.size() - 1);
                final File[] children = d.listFiles();
                if (children == null) {
                    continue;
                }
                for (File c : children) {
                    if (Files.isSymbolicLink(c.toPath())) {
                        links++;
                    } else if (c.isDirectory()) {
                        stack.add(c);
                    }
                }
            }
            check(links == planCount("link"), links + " native module links (plan: " + planCount("link") + ")");
            check(new File(home, "bin/Fission180").isFile(), "bin/Fission180 (argv[0]) exists");
            check(envThreads().isEmpty(), "the environment is set on the UI thread only " + envThreads());
            check(Os.ENV.containsKey("F180_BUILD_ID") && !Os.ENV.containsKey("F180_BUILD"),
                  "F180_BUILD_ID = " + Os.ENV.get("F180_BUILD_ID") + " (no F180_BUILD)");
            check(Os.ENV.get("F180_HOME") != null && Os.ENV.get("F180_HOME").equals(home.getPath()), "F180_HOME");
            final String cert = Os.ENV.get("SSL_CERT_FILE");
            check(cert != null && cert.equals(home.getPath() + "/ssl/cacert.pem") && new File(cert).isFile(),
                  "SSL_CERT_FILE = " + cert + " (the CA bundle, unpacked)");
            check(FissionActivity.progress().equals("ready"), "progress(): " + FissionActivity.progress());
            check(!new File(files, "f180.new").exists() && !new File(files, "f180.old").exists(),
                  "no f180.new / f180.old left");
            break;
        }
        case "again": {
            new FissionActivity().onCreate(new Bundle());
            check(!unpackThreadAlive(), "no unpack thread at the second start");
            QtActivity.qtMainThread.join(TimeUnit.MINUTES.toMillis(1));
            check("".equals(QtActivity.mainWaitResult), "main()'s wait returned \"\" at once ("
                  + QtActivity.mainWaitedMs + " ms)");
            check(read(status).contains("already in place"), "install-status.txt: " + read(status).trim());
            // A second onCreate in the same process prepares nothing again.
            QtActivity.mainWaitResult = null;
            new FissionActivity().onCreate(new Bundle());
            QtActivity.qtMainThread.join(TimeUnit.MINUTES.toMillis(1));
            check("".equals(QtActivity.mainWaitResult), "a second onCreate in the same process: ready");
            break;
        }
        case "broken": {
            new FissionActivity().onCreate(new Bundle());
            QtActivity.qtMainThread.join(TimeUnit.MINUTES.toMillis(1));
            final String r = QtActivity.mainWaitResult;
            check(r != null && r.startsWith("unpacking the app's files failed"), "main()'s wait returned: " + r);
            check(read(status).startsWith("[Fission 180] FAILED: unpacking the files for build "),
                  "install-status.txt: " + read(status).split("\n")[0]);
            check(!new File(home, ".f180-stamp").exists(), "no stamp: the next start tries again");
            check(FissionActivity.progress().startsWith("FAILED"), "progress(): " + FissionActivity.progress());
            break;
        }
        case "noexternal": {
            new FissionActivity().onCreate(new Bundle());
            QtActivity.qtMainThread.join(TimeUnit.MINUTES.toMillis(5));
            check("".equals(QtActivity.mainWaitResult), "files ready");
            check(results.getPath().equals(Os.ENV.get("F180_RESULTS_DIR")), "F180_RESULTS_DIR = "
                  + Os.ENV.get("F180_RESULTS_DIR"));
            check(read(status).startsWith("[Fission 180] ready"), "install-status.txt in files/results");
            break;
        }
        case "noplan": {
            new FissionActivity().onCreate(new Bundle());
            check("main".equals(QtActivity.superOnCreateThread), "Qt's onCreate still ran");
            QtActivity.qtMainThread.join(TimeUnit.MINUTES.toMillis(1));
            final String r = QtActivity.mainWaitResult;
            check(r != null && r.startsWith("preparing the app's files failed"), "main()'s wait returned: " + r);
            check(read(status).startsWith("[Fission 180] FAILED: preparing the app's files"),
                  "install-status.txt: " + read(status).split("\n")[0]);
            check(Os.ENV.containsKey("F180_INSTALL_ERROR"), "F180_INSTALL_ERROR = " + Os.ENV.get("F180_INSTALL_ERROR"));
            break;
        }
        case "status": {
            new FissionActivity().onCreate(new Bundle());
            QtActivity.qtMainThread.join(TimeUnit.MINUTES.toMillis(1));
            QtActivity.runUiQueue();
            check("".equals(QtActivity.mainWaitResult), "files ready");
            check("1".equals(Os.ENV.get("F180_VR_HEADSET")), "F180_VR_HEADSET = " + Os.ENV.get("F180_VR_HEADSET"));
            check(new File(new File(root, "shared"), "Documents").getPath().equals(Os.ENV.get("F180_SHARED_DOCUMENTS")),
                  "F180_SHARED_DOCUMENTS = " + Os.ENV.get("F180_SHARED_DOCUMENTS"));
            check("1".equals(Os.ENV.get("F180_ALL_FILES_ACCESS")), "F180_ALL_FILES_ACCESS = "
                  + Os.ENV.get("F180_ALL_FILES_ACCESS") + " (given)");
            check(statusView() == null && FissionActivity.statusText().isEmpty(),
                  "a VR headset: the activity shows no status screen by itself");
            check(QtActivity.content.getChildCount() == 1 && QtActivity.content.getChildAt(0) == QtActivity.qtLayout,
                  "only Qt's view in the activity's content");
            View.THREADS.clear();
            showFromQt("VR could not start on this device: test");
            check(View.THREADS.isEmpty(), "showStatus from Qt's main thread touched no view there " + View.THREADS);
            check(QtActivity.UI_QUEUE.size() == 1, "... it posted the change to the UI thread ("
                  + QtActivity.UI_QUEUE.size() + ")");
            check(statusView() == null, "... nothing shown before the UI thread ran it");
            QtActivity.runUiQueue();
            check("VR could not start on this device: test".equals(statusShown()), "shown: " + statusShown());
            check(onTop(statusView()), "over Qt's view (on top)");
            check(View.THREADS.size() == 1 && View.THREADS.contains("main"), "views touched on the UI thread only "
                  + View.THREADS);
            final ScrollView first = statusView();
            check(((TextView) first.getChildAt(0)).color == 0xFFFFFFFF && first.background == 0xFF101418,
                  "white text on a dark background");
            showFromQt("");
            QtActivity.runUiQueue();
            check(statusShown() == null && first.getVisibility() == View.GONE, "\"\" hides it");
            check("".equals(FissionActivity.statusText()), "statusText() \"\" while hidden");
            showFromQt("again");
            QtActivity.runUiQueue();
            check("again".equals(statusShown()) && statusView() == first && statusViews() == 1,
                  "shown again: the same view, once in the content (" + statusViews() + ")");
            showFromQt(null);
            QtActivity.runUiQueue();
            check(statusShown() == null, "null hides it too");
            final java.lang.reflect.Method destroy = FissionActivity.class.getDeclaredMethod("onDestroy");
            destroy.setAccessible(true);
            destroy.invoke(new FissionActivity());   // (another instance: the running one stays)
            showFromQt("still there");
            QtActivity.runUiQueue();
            check("still there".equals(statusShown()), "another activity's onDestroy leaves the screen working");
            break;
        }
        case "phone": {
            final CountDownLatch gate = new CountDownLatch(1);
            AssetManager.GATE = gate;
            View.THREADS.clear();
            new FissionActivity().onCreate(new Bundle());
            check("0".equals(Os.ENV.get("F180_VR_HEADSET")), "F180_VR_HEADSET = " + Os.ENV.get("F180_VR_HEADSET"));
            check("0".equals(Os.ENV.get("F180_ALL_FILES_ACCESS")), "F180_ALL_FILES_ACCESS = "
                  + Os.ENV.get("F180_ALL_FILES_ACCESS") + " (not given)");
            final String early = statusShown();
            check(early != null && early.startsWith("Fission 180 is starting (build ")
                  && early.contains("App files: unpacking") && early.contains("not a VR headset")
                  && early.contains("adb pull " + results.getPath()),
                  "not a VR headset: the start shown at once, while the unpack waits:\n" + early);
            check(onTop(statusView()), "over Qt's view");
            gate.countDown();
            QtActivity.qtMainThread.join(TimeUnit.MINUTES.toMillis(5));
            QtActivity.runUiQueue();
            check("".equals(QtActivity.mainWaitResult), "files ready");
            final String ready = statusShown();
            check(ready != null && ready.contains("App files: ready"), "the unpack's end shown: "
                  + (ready == null ? null : ready.split("\n")[2]));
            check(View.THREADS.size() == 1 && View.THREADS.contains("main"),
                  "views touched on the UI thread only (the unpack thread posted) " + View.THREADS);
            showFromQt("Fission 180 test started.");
            QtActivity.runUiQueue();
            check("Fission 180 test started.".equals(statusShown()), "Python's text replaces the activity's");
            // (the unpack's progress, were it still running, no longer overwrites Python's text)
            final java.lang.reflect.Method start = FissionActivity.class.getDeclaredMethod("showStartStatus");
            start.setAccessible(true);
            start.invoke(null);
            QtActivity.runUiQueue();
            check("Fission 180 test started.".equals(statusShown()), "... and the activity no longer overwrites it");
            break;
        }
        case "devicefail": {
            new FissionActivity().onCreate(new Bundle());
            QtActivity.qtMainThread.join(TimeUnit.MINUTES.toMillis(1));
            QtActivity.runUiQueue();
            check("main".equals(QtActivity.superOnCreateThread), "Qt's onCreate still ran");
            check("".equals(QtActivity.mainWaitResult), "files ready");
            check("1".equals(Os.ENV.get("F180_VR_HEADSET")) && "0".equals(Os.ENV.get("F180_ALL_FILES_ACCESS"))
                  && !Os.ENV.containsKey("F180_SHARED_DOCUMENTS"),
                  "the safe answers: a headset, no all-files access, no shared folder ("
                  + Os.ENV.get("F180_VR_HEADSET") + ", " + Os.ENV.get("F180_ALL_FILES_ACCESS") + ", "
                  + Os.ENV.get("F180_SHARED_DOCUMENTS") + ")");
            check(statusView() == null, "nothing shown by itself (taken for a headset)");
            break;
        }
        case "nocontent": {
            new FissionActivity().onCreate(new Bundle());
            QtActivity.qtMainThread.join(TimeUnit.MINUTES.toMillis(1));
            showFromQt("nowhere to go");
            QtActivity.runUiQueue();   // (would throw out of the UI thread's runnable if not caught)
            check(statusView() == null, "no content view: nothing shown, nothing thrown");
            check("nowhere to go".equals(FissionActivity.statusText()), "the text is kept");
            break;
        }
        case "time": {
            final int n = Integer.parseInt(args[1]);
            final List<Long> ms = new ArrayList<>();
            for (int i = 0; i < n; i++) {
                resetProcess();
                deleteTree(files);
                files.mkdirs();
                final long t0 = System.nanoTime();
                new FissionActivity().onCreate(new Bundle());
                final long ui = (System.nanoTime() - t0) / 1000000L;
                QtActivity.qtMainThread.join(TimeUnit.MINUTES.toMillis(10));
                final long total = (System.nanoTime() - t0) / 1000000L;
                check("".equals(QtActivity.mainWaitResult), "run " + (i + 1) + ": onCreate (UI thread) " + ui
                      + " ms, files ready after " + total + " ms");
                ms.add(total);
            }
            System.out.println("[Fission 180] hosttest: unpack ms " + ms);
            break;
        }
        default:
            throw new IllegalArgumentException(scenario);
        }
        if (failures.isEmpty()) {
            System.out.println("[Fission 180] hosttest: PASS " + scenario);
        } else {
            System.out.println("[Fission 180] hosttest: FAIL " + scenario + ": " + failures);
            System.exit(1);
        }
        System.exit(0);
    }

    private static void deleteTree(File f)
    {
        if (f.isDirectory() && !Files.isSymbolicLink(f.toPath())) {
            final File[] children = f.listFiles();
            if (children != null) {
                for (File c : children) {
                    deleteTree(c);
                }
            }
        }
        f.delete();
    }
}
