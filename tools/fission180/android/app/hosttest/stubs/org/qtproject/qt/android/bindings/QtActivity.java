// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 (W4b): host-test stand-in for Qt's QtActivity (and the android.app.Activity /
// Context methods FissionActivity calls). onCreate plays Qt's part: it records that it ran and on
// which thread, then starts "QtMainThread", which does what our main() does first: ask
// FissionActivity.waitForFiles() (native/f180_android.cpp waitForAppFiles).
package org.qtproject.qt.android.bindings;

import android.content.pm.ApplicationInfo;
import android.content.res.AssetManager;
import android.os.Bundle;

import java.io.File;
import java.lang.reflect.Method;

public class QtActivity
{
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

    public void onCreate(Bundle savedInstanceState)
    {
        superOnCreateThread = Thread.currentThread().getName();
        superOnCreateAtMs = System.nanoTime() / 1000000L;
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
