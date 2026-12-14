// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 (W4b): host-test stand-in for Qt's QtActivity (and the android.app.Activity /
// Context methods FissionActivity calls). onCreate plays Qt's part: it records that it ran and on
// which thread, then starts "QtMainThread", which does what our main() does first: ask
// FissionActivity.waitForFiles() (native/f180_android.cpp waitForAppFiles). Like Qt, onCreate
// sets the activity's content: a FrameLayout (android.R.id.content) holding Qt's own layout.
// runOnUiThread runs at once on the UI thread ("main") and otherwise queues for it (UI_QUEUE;
// the test runs the queue on "main", as Android's looper would). -Df180.noContent=1: no content
// view to be found (the status screen must cope).
package org.qtproject.qt.android.bindings;

import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.res.AssetManager;
import android.content.res.Resources;
import android.os.Bundle;
import android.view.View;
import android.widget.FrameLayout;

import java.io.File;
import java.lang.reflect.Method;
import java.util.concurrent.ConcurrentLinkedQueue;

public class QtActivity extends Context
{
    public static final ConcurrentLinkedQueue<Runnable> UI_QUEUE = new ConcurrentLinkedQueue<>();
    public static volatile FrameLayout content;   // the activity's content view (Qt's layout in it)
    public static volatile View qtLayout;
    public static volatile int destroyed;

    public static volatile String superOnCreateThread;
    public static volatile long superOnCreateAtMs = -1;
    public static volatile String mainWaitResult;
    public static volatile long mainWaitedMs = -1;
    public static volatile Thread qtMainThread;

    private final File files, cache, external, assets;
    private final ApplicationInfo info = new ApplicationInfo();

    protected QtActivity()
    {
        final File root = new File(System.getProperty("f180.root"));
        files = new File(root, "files");
        cache = new File(root, "cache");
        external = System.getProperty("f180.noExternal") != null ? null : new File(root, "external");
        assets = new File(System.getProperty("f180.assets"));
        info.nativeLibraryDir = System.getProperty("f180.nativeLibs");
        info.sourceDir = new File(root, "base.apk").getPath();
        files.mkdirs();
        cache.mkdirs();
    }

    public File getFilesDir() { return files; }
    public File getCacheDir() { return cache; }
    public File getExternalFilesDir(String type) { if (external != null) external.mkdirs(); return external; }
    public ApplicationInfo getApplicationInfo() { return info; }
    public AssetManager getAssets() { return new AssetManager(assets); }
    public PackageManager getPackageManager() { return new PackageManager(); }
    public Resources getResources() { return new Resources(); }

    public void runOnUiThread(Runnable action)
    {
        if ("main".equals(Thread.currentThread().getName())) {
            action.run();
        } else {
            UI_QUEUE.add(action);
        }
    }

    /** The test, on "main": runs what was posted to the UI thread; how many ran. */
    public static int runUiQueue()
    {
        int n = 0;
        Runnable r;
        while ((r = UI_QUEUE.poll()) != null) {
            r.run();
            n++;
        }
        return n;
    }

    @SuppressWarnings("unchecked")
    public <T extends View> T findViewById(int id)
    {
        if (id != android.R.id.content || System.getProperty("f180.noContent") != null) {
            return null;
        }
        return (T) content;
    }

    public static volatile int started, stopped;

    protected void onStart()
    {
        started++;
    }

    protected void onStop()
    {
        stopped++;
    }

    protected void onDestroy()
    {
        destroyed++;
    }

    public void onCreate(Bundle savedInstanceState)
    {
        superOnCreateThread = Thread.currentThread().getName();
        superOnCreateAtMs = System.nanoTime() / 1000000L;
        content = new FrameLayout(this);   // (Qt: setContentView(QtRootLayout) inside onCreate)
        qtLayout = new FrameLayout(this);
        content.addView(qtLayout);
        final Class<?> self = getClass();
        qtMainThread = new Thread(() -> {
            try {
                final long t0 = System.nanoTime();
                final Method wait = self.getMethod("waitForFiles");
                mainWaitResult = (String) wait.invoke(null);
                mainWaitedMs = (System.nanoTime() - t0) / 1000000L;
            } catch (Exception e) {
                mainWaitResult = "JNI-equivalent call failed: " + e;
            }
        }, "QtMainThread");
        qtMainThread.start();
    }
}
