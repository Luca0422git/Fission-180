// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 on the Quest (W4b, app shell): the Android activity.
//
// Qt's own QtActivity does everything Qt needs (loads the libraries, starts main() on its
// qtMainLoopThread, forwards the lifecycle). Before that, this class only:
//   1. sets the environment main() reads (F180_HOME, F180_RESULTS_DIR and the folders below),
//      results folder first, so that whatever happens next leaves a file `adb pull` can read
//      (F180_RESULTS_DIR/install-status.txt);
//   2. puts the app's files where Python and FreeCAD read them: on the first start and after every
//      update it unpacks the zips listed in assets/f180/install.txt into <files>/f180 and links each
//      native Python module to the library Android installed (Python needs real files and paths;
//      Android only installs lib*.so files from the APK). A version stamp (the build's id plus the
//      folder Android put the libraries in, which changes with every update) makes this happen
//      once per install, not at every start.
//      The unpack runs on its own thread ("f180-unpack"), never on Android's UI thread: the Fission
//      APK's zips hold thousands of files, and a UI thread blocked that long makes Android report
//      the app as not responding. Qt starts as usual meanwhile; main() (on Qt's own thread) calls
//      waitForFiles() through JNI before it touches the files (native/f180_android.cpp).
//   3. tells Python what this device is and may do, in the environment too: F180_VR_HEADSET (1 on
//      a VR headset, 0 on a phone or tablet), F180_SHARED_DOCUMENTS (the shared Documents folder)
//      F180_ALL_FILES_ACCESS (1 when the person gave Fission 180 all-files access, else 0) and
//      F180_SCREEN_DP (the screen's shorter side in dp: a phone's interface size, interface_scale.py):
//      fission180/quest_android.py picks where designs go and what the status screen says;
//   4. the status screen: a plain Android text over Qt's (empty) view, for when VR cannot start
//      (a phone has no VR runtime; on the Quest, a VR start that keeps failing). Fission's Python
//      fills it through showStatus() (native/f180_android.cpp: _f180android.show_status) and
//      hides it when VR starts; on a device that is not a VR headset the activity shows how far
//      the start got by itself until Python takes over: refreshed every second while it can be
//      seen (onStart..onStop), with the seconds since the activity started and the last
//      milestone of native-progress.txt (main() and sitecustomize.py: FreeCAD's libraries, Python,
//      FreeCAD's modules) and of start-progress.txt (Quest mode), so a slow start can be told from
//      a stuck one without adb. On the Quest with VR running it never appears. Views are only
//      touched on Android's UI thread (runOnUiThread, a Handler on the main looper).
// Nothing else: no logic. Every failure is logged ("[Fission 180]", tag Fission180), written to
// install-status.txt and handed to main() (waitForFiles' answer, or F180_INSTALL_ERROR); no
// exception leaves onCreate, the unpack thread, showStatus or the status screen's UI work.
package org.fission180;

import android.content.res.AssetManager;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.system.Os;
import android.system.OsConstants;
import android.util.Log;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.qtproject.qt.android.bindings.QtActivity;

import java.io.BufferedOutputStream;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.io.PrintWriter;
import java.io.RandomAccessFile;
import java.io.StringWriter;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

public class FissionActivity extends QtActivity
{
    private static final String TAG = "Fission180";
    private static final String PLAN = "f180/install.txt";
    private static final String STAMP = ".f180-stamp";
    /** In F180_RESULTS_DIR (the app's external files folder): what the last start did with the files. */
    static final String STATUS = "install-status.txt";
    /** In F180_RESULTS_DIR: main()'s and sitecustomize.py's milestones (native/f180_android.cpp progress). */
    static final String NATIVE_PROGRESS = "native-progress.txt";
    /** In F180_RESULTS_DIR: Quest mode's milestones (fission180/quest_mode.py _progress). */
    static final String PYTHON_PROGRESS = "start-progress.txt";
    /** In F180_RESULTS_DIR: flat mode's "flat: window up (why)" once Fission's window is on the screen
     *  (fission180/flat_mode.py STATE_FILE): the start screen then steps aside by itself, even when
     *  Python's showStatus("") never arrives. */
    static final String DISPLAY_STATE = "display-state.txt";
    /** In F180_RESULTS_DIR: every "[Fission 180]" line of this start (fission180/__init__.py _to_files). */
    static final String FISSION_LOG = "fission-log.txt";
    private static final long TICK_MS = 1000;   // the start screen's refresh

    // One preparation per process: Qt restarts the whole process when the activity is created again
    // while Qt runs (QtActivityBase.onCreate -> restartApplication), so a second onCreate here only
    // happens after a clean finish and finds the files ready.
    private static final Object s_lock = new Object();
    private static CountDownLatch s_ready;               // counted down once the files are ready or failed
    private static volatile String s_error = "";        // "" = ready
    private static volatile String s_progress = "not started";
    private static volatile File s_status;                // install-status.txt, once the folder is known

    // The status screen (4. above). Statics: Python calls showStatus() without an activity at hand.
    private static volatile FissionActivity s_activity;   // the activity Qt runs in
    private static volatile String s_statusText = "";     // what the screen shows; "" = hidden
    private static volatile boolean s_pythonSpoke;        // Python has filled the screen (the activity stops)
    private static volatile boolean s_headset = true;     // a VR headset (the activity then shows nothing itself)
    private static volatile String s_buildId = "";
    private static volatile String s_resultsDir = "";
    private static final Object s_screenLock = new Object();   // s_pythonSpoke + s_statusText together
    private static volatile long s_startMs = -1;          // SystemClock.elapsedRealtime() at the first onCreate
    private static volatile long s_startWallMs;           // System.currentTimeMillis() then
    private ScrollView m_statusView;                      // UI thread only
    private TextView m_statusTextView;
    private Handler m_ticker;                             // UI thread only: the start screen's refresh
    private boolean m_ticking;                            // a refresh is posted
    private boolean m_started;                            // between onStart and onStop (can be seen)
    private final Runnable m_tick = new Runnable() {
        @Override
        public void run()
        {
            tick();
        }
    };

    @Override
    public void onCreate(Bundle savedInstanceState)
    {
        if (s_startMs < 0) {   // once per process, on the UI thread before Qt's threads exist
            s_startMs = SystemClock.elapsedRealtime();
            s_startWallMs = System.currentTimeMillis();
            setEnv("F180_START_MS", String.valueOf(s_startMs));   // (native progress: CLOCK_BOOTTIME)
        }
        prepareFiles();   // never throws; returns at once when an unpack is needed (it runs on its thread)
        super.onCreate(savedInstanceState);   // (Qt sets its own view here: the status screen goes above it)
        s_activity = this;
        try {
            if (!s_statusText.isEmpty()) {
                postStatus(this);             // asked for before this activity existed
            } else if (!s_headset) {
                showStartStatus();            // a phone or tablet: how far the start got, at once
            }
        } catch (Throwable e) {
            Log.e(TAG, "[Fission 180] the status screen could not be shown", e);
        }
    }

    @Override
    protected void onStart()
    {
        super.onStart();
        try {
            m_started = true;
            if (!s_headset && !s_pythonSpoke) {
                showStartStatus();   // (UI thread: applied at once) then every second
                startTicking();
            }
        } catch (Throwable e) {
            Log.e(TAG, "[Fission 180] the start screen's refresh could not start", e);
        }
    }

    @Override
    protected void onStop()
    {
        try {
            m_started = false;   // not seen: no refresh until onStart
            stopTicking();
        } catch (Throwable e) {
            Log.e(TAG, "[Fission 180] the start screen's refresh could not stop", e);
        }
        super.onStop();
    }

    @Override
    protected void onDestroy()
    {
        try {
            m_started = false;
            stopTicking();
        } catch (Throwable e) {
            Log.e(TAG, "[Fission 180] the start screen's refresh could not stop", e);
        }
        if (s_activity == this) {
            s_activity = null;
        }
        super.onDestroy();
    }

    // The start screen's refresh (UI thread only): while this activity can be seen, the device is
    // not a VR headset and Python has not spoken.
    private boolean wantTicks()
    {
        return m_started && !s_headset && !s_pythonSpoke && s_activity == this;
    }

    private void startTicking()
    {
        try {
            if (m_ticking || !wantTicks()) {
                return;
            }
            if (m_ticker == null) {
                m_ticker = new Handler(Looper.getMainLooper());
            }
            m_ticking = m_ticker.postDelayed(m_tick, TICK_MS);
        } catch (Throwable e) {
            m_ticking = false;
            Log.e(TAG, "[Fission 180] the start screen's refresh could not be scheduled", e);
        }
    }

    private void stopTicking()
    {
        m_ticking = false;
        if (m_ticker != null) {
            m_ticker.removeCallbacks(m_tick);
        }
    }

    private void tick()
    {
        try {
            m_ticking = false;
            if (!wantTicks()) {
                return;   // (Python spoke, hidden, or another activity): no more refreshes
            }
            showStartStatus();   // (UI thread: applied at once)
            startTicking();
        } catch (Throwable e) {
            Log.e(TAG, "[Fission 180] the start screen's refresh failed", e);
        }
    }

    /**
     * Fission's status screen: TEXT shown over Qt's view, plain Android text that scrolls; "" (or
     * null) hides it. Any thread (Python calls it on Qt's main thread through JNI); the views change
     * on Android's UI thread. Never throws, never waits.
     */
    public static void showStatus(String text)
    {
        setStatus(text, true);
    }

    /** What the status screen shows now ("" = hidden): for tests and diagnostics. */
    public static String statusText()
    {
        return s_statusText;
    }

    // PYTHON: Python's text (from then on the activity's own start text never replaces it, even
    // when composed before Python spoke: the check and the change are one step under the lock).
    private static void setStatus(String text, boolean python)
    {
        try {
            synchronized (s_screenLock) {
                if (python) {
                    s_pythonSpoke = true;
                } else if (s_pythonSpoke) {
                    return;
                }
                s_statusText = text == null ? "" : text;
            }
            final FissionActivity activity = s_activity;
            if (activity != null) {
                postStatus(activity);
            }
        } catch (Throwable e) {
            Log.e(TAG, "[Fission 180] the status screen could not be updated", e);
        }
    }

    private static void postStatus(final FissionActivity activity)
    {
        activity.runOnUiThread(new Runnable() {
            @Override
            public void run()
            {
                activity.applyStatus();
            }
        });
    }

    // Until Fission's Python takes over: on a device that is not a VR headset, how far the start got.
    // Any thread (the unpack thread, the UI thread's refresh); never throws.
    private static void showStartStatus()
    {
        try {
            if (s_headset || s_pythonSpoke) {
                return;
            }
            if (flatWindowUp()) {
                // Fission's own window is on the screen (flat mode): the start screen goes, as if
                // Python had hidden it (its refresh stops: Python counts as having spoken)
                Log.i(TAG, "[Fission 180] flat mode's window is up: the start screen steps aside");
                setStatus("", true);
                return;
            }
            setStatus(startText(), false);
        } catch (Throwable e) {
            Log.e(TAG, "[Fission 180] the start screen could not be updated", e);
        }
    }

    /** True when flat mode wrote "flat: window up" in this start (the file is deleted at each start). */
    static boolean flatWindowUp()
    {
        try {
            final String line = lastLine(DISPLAY_STATE);
            return line != null && line.startsWith("flat: window up");
        } catch (Throwable e) {
            return false;
        }
    }

    /** The activity's own start screen: how long, how far, what comes. */
    static String startText()
    {
        final StringBuilder b = new StringBuilder();
        b.append("Fission 180 is starting (build ").append(s_buildId).append(").\n\n");
        if (s_startMs >= 0) {
            b.append("Elapsed: ").append(Math.max(0, SystemClock.elapsedRealtime() - s_startMs) / 1000)
             .append(" s\n");
        }
        b.append("App files: ").append(s_progress).append('\n');
        final String step = nativeStep(lastLine(NATIVE_PROGRESS));
        if (!step.isEmpty()) {
            b.append("Last step: ").append(step).append('\n');
        }
        final String fission = pythonStep(lastLine(PYTHON_PROGRESS));
        if (!fission.isEmpty()) {
            b.append("Fission's last step: ").append(fission).append('\n');
        }
        final String said = lastLine(FISSION_LOG);   // (fission180's own log lines: __init__._to_files)
        if (!said.isEmpty()) {
            b.append("Fission's last message: ").append(said).append('\n');
        }
        b.append("Steps: app files, FreeCAD's libraries (group 1), Python, FreeCAD's modules (group 2), "
                 + "Fission, Quest mode, then VR. On a slow phone one step can take several minutes; "
                 + "the last step changes each time a step starts or ends.\n\n");
        b.append("This device is not a VR headset: Fission 180 opens its own window when the "
                 + "start is done (flat mode). A long press here hides this screen.\n\n"
                 + "Logs: adb logcat -b all (Fission 180's lines have the tag Fission180)\n"
                 + "Files: adb pull ").append(s_resultsDir).append('\n');
        return b.toString();
    }

    // The last line of NAME in the results folder (its last 4 KB), "" when there is none or the
    // file is from an earlier start. Never throws.
    private static String lastLine(String name)
    {
        try {
            if (s_resultsDir.isEmpty()) {
                return "";
            }
            final File file = new File(s_resultsDir, name);
            if (!file.isFile() || file.lastModified() < s_startWallMs - 2000) {   // (2 s: coarse file times)
                return "";
            }
            try (RandomAccessFile in = new RandomAccessFile(file, "r")) {
                final long length = in.length();
                final int n = (int) Math.min(length, 4096);
                final byte[] data = new byte[n];
                in.seek(length - n);
                in.readFully(data);
                final String[] lines = new String(data, StandardCharsets.UTF_8).split("\n");
                for (int i = lines.length - 1; i >= 0; i--) {
                    final String line = lines[i].trim();
                    if (!line.isEmpty()) {
                        return line.length() > 300 ? line.substring(0, 300) + "..." : line;
                    }
                }
            }
        } catch (Throwable e) {
            // (being written, or gone: the next refresh tries again)
        }
        return "";
    }

    // "<local time> | <seconds since the activity started> s | STEP" (native progress) -> "STEP at 12 s"
    // (or "at 10:31:02" without the seconds); any other line as it is.
    static String nativeStep(String line)
    {
        final String[] parts = line.split(" \\| ", 3);
        if (parts.length != 3) {
            return line;
        }
        final String since = parts[1].trim();
        if (since.endsWith(" s")) {
            try {
                return parts[2].trim() + " at "
                        + (long) Double.parseDouble(since.substring(0, since.length() - 2)) + " s";
            } catch (NumberFormatException e) {
                // ("?": the activity's start time was not known)
            }
        }
        final String when = parts[0].trim();
        return parts[2].trim() + (when.isEmpty() ? "" : " at " + when.substring(when.lastIndexOf(' ') + 1));
    }

    // "YYYY-MM-DD HH:MM:SS TEXT" (quest_mode_core.progress_line) -> "TEXT at HH:MM:SS"; any other line as it is.
    static String pythonStep(String line)
    {
        if (line.length() > 20 && line.charAt(4) == '-' && line.charAt(10) == ' ' && line.charAt(13) == ':'
                && line.charAt(19) == ' ') {
            return line.substring(20).trim() + " at " + line.substring(11, 19);
        }
        return line;
    }

    // UI thread: the screen made once, put over Qt's view, its text set; hidden for "".
    private void applyStatus()
    {
        try {
            if (s_pythonSpoke) {
                stopTicking();   // Python's text from now on: the activity's refresh ends
            }
            final String text = s_statusText;
            if (text.isEmpty()) {
                if (m_statusView != null) {
                    m_statusView.setVisibility(View.GONE);
                }
                return;
            }
            if (m_statusView == null) {
                m_statusTextView = new TextView(this);
                m_statusTextView.setTextColor(0xFFFFFFFF);
                m_statusTextView.setTextSize(18f);   // (sp)
                m_statusTextView.setPadding(48, 48, 48, 48);
                m_statusView = new ScrollView(this);
                m_statusView.setBackgroundColor(0xFF101418);
                m_statusView.addView(m_statusTextView);
                // a long press hides the screen for this start (Fission's window may be up behind it)
                final View.OnLongClickListener hide = new View.OnLongClickListener() {
                    @Override
                    public boolean onLongClick(View v)
                    {
                        try {
                            Log.i(TAG, "[Fission 180] the start screen was hidden by a long press");
                            setStatus("", true);
                        } catch (Throwable e) {
                            Log.e(TAG, "[Fission 180] hiding the start screen failed", e);
                        }
                        return true;
                    }
                };
                m_statusView.setOnLongClickListener(hide);
                m_statusTextView.setOnLongClickListener(hide);
            }
            if (m_statusView.getParent() == null) {
                final ViewGroup content = findViewById(android.R.id.content);
                if (content == null) {
                    Log.e(TAG, "[Fission 180] the status screen has nowhere to go (no content view)");
                    return;
                }
                content.addView(m_statusView, new FrameLayout.LayoutParams(
                        FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
            }
            m_statusTextView.setText(text);
            m_statusView.setVisibility(View.VISIBLE);
            m_statusView.bringToFront();
        } catch (Throwable e) {
            Log.e(TAG, "[Fission 180] the status screen could not be shown", e);
        }
    }

    /**
     * Called by main() (Qt's main thread, through JNI: f180::waitForAppFiles) before it reads the
     * app's files. Blocks until the unpack thread is done; returns "" when the files are ready,
     * otherwise what went wrong. Never Android's UI thread, which stays free meanwhile.
     */
    public static String waitForFiles()
    {
        try {
            final CountDownLatch ready;
            synchronized (s_lock) {
                ready = s_ready;
            }
            if (ready == null) {
                return "FissionActivity did not prepare the app's files in this process";
            }
            boolean interrupted = false;
            for (;;) {
                try {
                    ready.await();
                    break;
                } catch (InterruptedException e) {
                    interrupted = true;
                }
            }
            if (interrupted) {
                Thread.currentThread().interrupt();
            }
            return s_error;
        } catch (Throwable e) {
            Log.e(TAG, "[Fission 180] waiting for the app's files failed", e);
            return "waiting for the app's files failed: " + e;
        }
    }

    /** What the unpack is doing now ("ready", "unpacking: 40% ...", "FAILED: ..."), for main() or a UI. */
    public static String progress()
    {
        return s_progress;
    }

    private void prepareFiles()
    {
        final CountDownLatch ready;
        synchronized (s_lock) {
            if (s_ready != null) {
                Log.i(TAG, "[Fission 180] the app's files were already prepared in this process");
                return;
            }
            ready = s_ready = new CountDownLatch(1);
        }
        boolean handedToThread = false;
        try {
            handedToThread = startPreparing(ready);
        } catch (Throwable e) {
            s_error = "preparing the app's files failed: " + e;
            s_progress = "FAILED: " + e;
            Log.e(TAG, "[Fission 180] preparing the app's files failed", e);
            setEnv("F180_INSTALL_ERROR", String.valueOf(e));   // UI thread, before Qt's threads exist
            if (s_status != null) {
                writeStatus(s_status, "FAILED: preparing the app's files: " + e + "\n" + stackTrace(e));
            }
        } finally {
            if (!handedToThread) {
                ready.countDown();
            }
        }
    }

    /** UI thread. Returns true when the unpack thread was started (it counts READY down). */
    private boolean startPreparing(final CountDownLatch ready) throws IOException
    {
        final File files = getFilesDir();
        final File home = new File(files, "f180");
        final String nativeLibs = getApplicationInfo().nativeLibraryDir;

        // 1. The results folder before anything else: an unpack that fails or never finishes
        //    still leaves install-status.txt there for `adb pull`.
        File results = getExternalFilesDir(null);   // /sdcard/Android/data/<package>/files; may be null
        if (results == null) {
            results = new File(files, "results");
        }
        results.mkdirs();
        setEnv("F180_RESULTS_DIR", results.getAbsolutePath());
        s_resultsDir = results.getAbsolutePath();
        new File(results, NATIVE_PROGRESS).delete();   // an earlier start's milestones (main() appends)
        new File(results, DISPLAY_STATE).delete();     // an earlier start's "flat: window up"
        final File status = new File(results, STATUS);
        s_status = status;
        describeDevice();

        // 2. The rest of the environment: every value is known before the unpack.
        final List<String[]> plan = readPlan();
        String id = "";
        for (String[] op : plan) {
            if (op[0].equals("stamp")) {
                id = op[1];
            }
        }
        final File user = new File(files, "user");   // kept across updates: settings, designs
        user.mkdirs();
        setEnv("F180_HOME", home.getAbsolutePath());
        setEnv("F180_FILES", files.getAbsolutePath());
        setEnv("F180_USER", user.getAbsolutePath());
        setEnv("F180_CACHE", getCacheDir().getAbsolutePath());
        setEnv("F180_NATIVE_LIBS", nativeLibs);
        setEnv("F180_APK", getApplicationInfo().sourceDir);
        setEnv("F180_BUILD_ID", id);
        s_buildId = id;
        for (String[] op : plan) {
            if (op[0].equals("env") && op.length == 3) {
                setEnv(op[1], op[2].replace("${F180_HOME}", home.getAbsolutePath())
                                     .replace("${F180_USER}", user.getAbsolutePath())
                                     .replace("${F180_NATIVE_LIBS}", nativeLibs));
            }
        }

        // 3. Files already in place for this build: nothing to do (every start but the first).
        final String stamp = id + "\n" + nativeLibs + "\n";
        if (stamp.equals(readText(new File(home, STAMP)))) {
            s_progress = "ready";
            Log.i(TAG, "[Fission 180] files for build " + id + " already in place");
            writeStatus(status, "ready: files for build " + id + " already in place (start " + new Date() + ")\n");
            return false;
        }

        // 4. Unpack on its own thread. The early-failure file comes first: if the next line it
        //    gets is not "ready", the unpack failed or was cut short (logcat, tag Fission180).
        final String buildId = id;
        s_progress = "unpacking: starting";
        writeStatus(status, "unpacking: files for build " + id + " (started " + new Date() + ")\n"
                + "If this stays the last line, the unpack failed or was cut short: adb logcat -s Fission180\n");
        Log.i(TAG, "[Fission 180] preparing Fission: unpacking the files for build " + id
                + " (first start after an install or update)");
        final Thread worker = new Thread(new Runnable() {
            @Override
            public void run()
            {
                final long t0 = SystemClock.elapsedRealtime();
                try {
                    final String summary = install(files, home, nativeLibs, plan, stamp, status, buildId);
                    final long ms = SystemClock.elapsedRealtime() - t0;
                    s_progress = "ready";
                    showStartStatus();
                    Log.i(TAG, "[Fission 180] files for build " + buildId + " ready in " + ms + " ms");
                    writeStatus(status, "ready: files for build " + buildId + " unpacked in " + ms + " ms ("
                            + summary + ")\n");
                } catch (Throwable e) {
                    s_error = "unpacking the app's files failed: " + e;
                    s_progress = "FAILED: " + e;
                    showStartStatus();
                    Log.e(TAG, "[Fission 180] unpacking the app's files failed", e);
                    writeStatus(status, "FAILED: unpacking the files for build " + buildId + " after "
                            + (SystemClock.elapsedRealtime() - t0) + " ms: " + e + "\n" + stackTrace(e));
                } finally {
                    ready.countDown();
                }
            }
        }, "f180-unpack");
        worker.start();
        return true;
    }

    // Unpacks into <files>/f180.new, then swaps it in, so a half-finished unpack (battery, crash)
    // is never taken for a finished one: the stamp is written last. Runs on the unpack thread.
    private String install(File files, File home, String nativeLibs, List<String[]> plan, String stamp,
                           File status, String id) throws IOException
    {
        final File fresh = new File(files, "f180.new");
        final File old = new File(files, "f180.old");
        deleteTree(fresh);
        deleteTree(old);
        if (!fresh.mkdirs()) {
            throw new IOException("cannot create " + fresh);
        }
        // Progress: the plan's zip lines carry each zip's file count (stage.py).
        long totalFiles = 0;
        for (String[] op : plan) {
            if (op[0].equals("zip") && op.length >= 4) {
                try {
                    totalFiles += Long.parseLong(op[3]);
                } catch (NumberFormatException e) {
                    totalFiles = 0;
                    break;
                }
            }
        }
        final Progress progress = new Progress(totalFiles, status, id);
        final AssetManager assets = getAssets();
        int zips = 0, links = 0;
        long bytes = 0;
        for (String[] op : plan) {
            switch (op[0]) {
            case "zip": {   // zip ASSET DEST [FILES BYTES]: unpack an asset zip into DEST (relative to home)
                final File dest = inside(fresh, op[2]);
                try (InputStream in = assets.open(op[1])) {
                    bytes += unzip(in, dest, progress);
                }
                zips++;
                break;
            }
            case "link": {  // link PATH LIBNAME: PATH -> <native libs>/LIBNAME
                final File link = inside(fresh, op[1]);
                link.getParentFile().mkdirs();
                try {
                    Os.symlink(nativeLibs + "/" + op[2], link.getAbsolutePath());
                } catch (android.system.ErrnoException e) {
                    throw new IOException("symlink " + op[1] + ": " + e.getMessage(), e);
                }
                links++;
                break;
            }
            case "touch": { // touch PATH: an empty file (FreeCAD's argv[0] must exist)
                final File f = inside(fresh, op[1]);
                f.getParentFile().mkdirs();
                new FileOutputStream(f).close();
                break;
            }
            default:
                break;
            }
        }
        writeText(new File(fresh, STAMP), stamp);
        if (home.exists() && !home.renameTo(old)) {
            deleteTree(home);
        }
        if (!fresh.renameTo(home)) {
            throw new IOException("cannot move " + fresh + " to " + home);
        }
        deleteTree(old);
        final String summary = zips + " zips, " + progress.files + " files, " + bytes + " bytes, "
                + links + " native module links";
        Log.i(TAG, "[Fission 180] unpacked " + summary);
        return summary;
    }

    /** Counts unpacked files; logs and records at 10 %, 20 %, ... (every 500 files without a total). */
    private static final class Progress
    {
        final long total;
        final File status;
        final String id;
        long files;
        int tenths;          // reports made
        long nextReport;

        Progress(long total, File status, String id)
        {
            this.total = total;
            this.status = status;
            this.id = id;
            this.nextReport = total > 0 ? threshold(1) : 500;
        }

        private long threshold(int tenth)
        {
            return Math.max(1, (total * tenth + 9) / 10);   // the file count at TENTH x 10 %
        }

        void fileDone()
        {
            files++;
            if (files < nextReport) {
                return;
            }
            final String text;
            if (total > 0) {
                while (tenths < 10 && files >= threshold(tenths + 1)) {
                    tenths++;
                }
                text = "unpacking: " + (tenths * 10) + "% (" + files + " of " + total + " files)";
                nextReport = tenths < 10 ? threshold(tenths + 1) : Long.MAX_VALUE;
            } else {
                text = "unpacking: " + files + " files";
                nextReport += 500;
            }
            s_progress = text;
            showStartStatus();   // (a phone or tablet only, until Python takes over)
            Log.i(TAG, "[Fission 180] preparing Fission: " + text);
            writeStatus(status, text + " for build " + id + "\n"
                    + "If this stays the last line, the unpack failed or was cut short: adb logcat -s Fission180\n");
        }
    }

    // UI thread, before Qt starts (3. above). Each answer on its own: one that fails is logged and
    // leaves its variable as the safe answer (a headset, no all-files access).
    private void describeDevice()
    {
        boolean headset = true;
        try {
            // (every Quest declares it; the manifest requires it; phones and tablets do not have it)
            headset = getPackageManager().hasSystemFeature("android.hardware.vr.headtracking");
        } catch (Throwable e) {
            Log.e(TAG, "[Fission 180] cannot tell whether this device is a VR headset", e);
        }
        s_headset = headset;
        setEnv("F180_VR_HEADSET", headset ? "1" : "0");
        int screenDp = 0;
        try {
            // (the screen's shorter side in dp, which are Qt's pixels at 100 %: on a phone or
            // tablet Fission picks its interface size from it before Qt starts, unless the person
            // chose one: fission180/interface_scale.py phone_size)
            screenDp = getResources().getConfiguration().smallestScreenWidthDp;
            if (screenDp > 0) {
                setEnv("F180_SCREEN_DP", String.valueOf(screenDp));
            }
        } catch (Throwable e) {
            Log.e(TAG, "[Fission 180] cannot read the screen's size", e);
        }
        try {
            final File documents = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOCUMENTS);
            if (documents != null) {
                setEnv("F180_SHARED_DOCUMENTS", documents.getAbsolutePath());
            }
        } catch (Throwable e) {
            Log.e(TAG, "[Fission 180] cannot find the shared Documents folder", e);
        }
        String access = "0";
        try {
            // (MANAGE_EXTERNAL_STORAGE, granted by the person: Settings > Apps > Fission 180 >
            // All files access, or adb shell appops set --uid <package> MANAGE_EXTERNAL_STORAGE allow)
            access = Environment.isExternalStorageManager() ? "1" : "0";
        } catch (Throwable e) {
            Log.e(TAG, "[Fission 180] cannot tell whether Fission 180 has all-files access", e);
        }
        setEnv("F180_ALL_FILES_ACCESS", access);
        Log.i(TAG, "[Fission 180] this device: " + (headset ? "a VR headset" : "not a VR headset (no VR)")
                + "; all-files access " + ("1".equals(access) ? "given" : "not given")
                + "; screen's shorter side " + (screenDp > 0 ? screenDp + " dp" : "not known"));
    }

    private List<String[]> readPlan() throws IOException
    {
        final List<String[]> plan = new ArrayList<>();
        try (BufferedReader r = new BufferedReader(
                new InputStreamReader(getAssets().open(PLAN), StandardCharsets.UTF_8))) {
            String line;
            while ((line = r.readLine()) != null) {
                line = line.trim();
                if (!line.isEmpty() && !line.startsWith("#")) {
                    plan.add(line.split("\t"));
                }
            }
        }
        return plan;
    }

    // A path from the plan or a zip, kept inside ROOT (no "..", no absolute paths).
    private static File inside(File root, String relative) throws IOException
    {
        final File f = new File(root, relative);
        final String rootPath = root.getCanonicalPath() + File.separator;
        if (!(f.getCanonicalPath() + File.separator).startsWith(rootPath)
                && !f.getCanonicalPath().equals(root.getCanonicalPath())) {
            throw new IOException("path outside the app folder: " + relative);
        }
        return f;
    }

    private static long unzip(InputStream in, File dest, Progress progress) throws IOException
    {
        long total = 0;
        final byte[] buffer = new byte[1 << 16];
        try (ZipInputStream zip = new ZipInputStream(new java.io.BufferedInputStream(in, 1 << 16))) {
            ZipEntry e;
            while ((e = zip.getNextEntry()) != null) {
                final File f = inside(dest, e.getName());
                if (e.isDirectory()) {
                    f.mkdirs();
                    continue;
                }
                f.getParentFile().mkdirs();
                try (OutputStream out = new BufferedOutputStream(new FileOutputStream(f), 1 << 16)) {
                    int n;
                    while ((n = zip.read(buffer)) > 0) {
                        out.write(buffer, 0, n);
                        total += n;
                    }
                }
                progress.fileDone();
            }
        }
        return total;
    }

    private static void deleteTree(File f)
    {
        if (f == null || (!f.exists() && !isSymlink(f))) {
            return;
        }
        if (f.isDirectory() && !isSymlink(f)) {
            final File[] children = f.listFiles();
            if (children != null) {
                for (File c : children) {
                    deleteTree(c);
                }
            }
        }
        f.delete();
    }

    private static boolean isSymlink(File f)
    {
        try {
            return OsConstants.S_ISLNK(Os.lstat(f.getAbsolutePath()).st_mode);
        } catch (Exception e) {
            return false;
        }
    }

    private static String readText(File f)
    {
        try (FileInputStream in = new FileInputStream(f)) {
            final byte[] data = new byte[(int) Math.min(f.length(), 1 << 16)];
            final int n = in.read(data);
            return n > 0 ? new String(data, 0, n, StandardCharsets.UTF_8) : "";
        } catch (IOException e) {
            return "";
        }
    }

    private static void writeText(File f, String text) throws IOException
    {
        try (FileOutputStream out = new FileOutputStream(f)) {
            out.write(text.getBytes(StandardCharsets.UTF_8));
        }
    }

    private static String stackTrace(Throwable e)
    {
        final StringWriter trace = new StringWriter();
        e.printStackTrace(new PrintWriter(trace));
        return trace.toString();
    }

    // install-status.txt, replaced whole (written next to it, then renamed); a failure is logged only.
    private static void writeStatus(File status, String text)
    {
        try {
            final File tmp = new File(status.getPath() + ".tmp");
            writeText(tmp, "[Fission 180] " + text);
            if (!tmp.renameTo(status)) {
                writeText(status, "[Fission 180] " + text);
            }
        } catch (Throwable e) {
            Log.e(TAG, "[Fission 180] cannot write " + status, e);
        }
    }

    private static void setEnv(String name, String value)
    {
        try {
            Os.setenv(name, value, true);
        } catch (Exception e) {
            Log.e(TAG, "[Fission 180] cannot set " + name, e);
        }
    }
}
