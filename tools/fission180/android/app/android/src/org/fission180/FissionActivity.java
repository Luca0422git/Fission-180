// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 on the Quest (W4b, app shell): the Android activity.
//
// Qt's own QtActivity does everything Qt needs (loads the libraries, starts main() on its
// qtMainLoopThread, forwards the lifecycle). Before that, this class only:
//   1. puts the app's files where Python and FreeCAD read them: on the first start and after every
//      update it unpacks the zips listed in assets/f180/install.txt into <files>/f180 and links each
//      native Python module to the library Android installed (Python needs real files and paths;
//      Android only installs lib*.so files from the APK). A version stamp (the build's id plus the
//      folder Android put the libraries in, which changes with every update) makes this happen
//      once per install, not at every start;
//   2. sets the environment main() reads (F180_HOME and the folders below).
// Nothing else: no UI, no logic. Every failure is logged ("[Fission 180]", tag Fission180) and
// handed to main() in F180_INSTALL_ERROR; no exception leaves onCreate.
package org.fission180;

import android.content.res.AssetManager;
import android.os.Bundle;
import android.os.SystemClock;
import android.system.Os;
import android.util.Log;

import org.qtproject.qt.android.bindings.QtActivity;

import java.io.BufferedReader;
import java.io.BufferedOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

public class FissionActivity extends QtActivity
{
    private static final String TAG = "Fission180";
    private static final String PLAN = "f180/install.txt";
    private static final String STAMP = ".f180-stamp";

    @Override
    public void onCreate(Bundle savedInstanceState)
    {
        try {
            prepare();
        } catch (Throwable e) {
            Log.e(TAG, "[Fission 180] preparing the app's files failed", e);
            setEnv("F180_INSTALL_ERROR", String.valueOf(e));
        }
        super.onCreate(savedInstanceState);
    }

    private void prepare() throws IOException
    {
        final File files = getFilesDir();
        final File home = new File(files, "f180");
        final String nativeLibs = getApplicationInfo().nativeLibraryDir;
        final File external = getExternalFilesDir(null);   // adb can read it; may be null
        final List<String[]> plan = readPlan();

        String id = "";
        for (String[] op : plan) {
            if (op[0].equals("stamp")) {
                id = op[1];
            }
        }
        final String stamp = id + "\n" + nativeLibs + "\n";
        final File stampFile = new File(home, STAMP);
        if (!stamp.equals(readText(stampFile))) {
            final long t0 = SystemClock.elapsedRealtime();
            install(files, home, nativeLibs, plan, stamp);
            Log.i(TAG, "[Fission 180] files for build " + id + " ready in "
                    + (SystemClock.elapsedRealtime() - t0) + " ms");
        } else {
            Log.i(TAG, "[Fission 180] files for build " + id + " already in place");
        }

        final File user = new File(files, "user");   // kept across updates: settings, designs
        user.mkdirs();
        setEnv("F180_HOME", home.getAbsolutePath());
        setEnv("F180_FILES", files.getAbsolutePath());
        setEnv("F180_USER", user.getAbsolutePath());
        setEnv("F180_CACHE", getCacheDir().getAbsolutePath());
        setEnv("F180_NATIVE_LIBS", nativeLibs);
        setEnv("F180_APK", getApplicationInfo().sourceDir);
        setEnv("F180_BUILD", id);
        if (external != null) {
            external.mkdirs();
            setEnv("F180_RESULTS_DIR", external.getAbsolutePath());
        }
        for (String[] op : plan) {
            if (op[0].equals("env") && op.length == 3) {
                setEnv(op[1], op[2].replace("${F180_HOME}", home.getAbsolutePath())
                                     .replace("${F180_USER}", user.getAbsolutePath())
                                     .replace("${F180_NATIVE_LIBS}", nativeLibs));
            }
        }
    }

    // Unpacks into <files>/f180.new, then swaps it in, so a half-finished unpack (battery, crash)
    // is never taken for a finished one: the stamp is written last.
    private void install(File files, File home, String nativeLibs, List<String[]> plan, String stamp)
            throws IOException
    {
        final File fresh = new File(files, "f180.new");
        final File old = new File(files, "f180.old");
        deleteTree(fresh);
        deleteTree(old);
        if (!fresh.mkdirs()) {
            throw new IOException("cannot create " + fresh);
        }
        final AssetManager assets = getAssets();
        int zips = 0, links = 0;
        long bytes = 0;
        for (String[] op : plan) {
            switch (op[0]) {
            case "zip": {   // zip ASSET DEST: unpack an asset zip into DEST (relative to home)
                final File dest = inside(fresh, op[2]);
                try (InputStream in = assets.open(op[1])) {
                    bytes += unzip(in, dest);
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
        Log.i(TAG, "[Fission 180] unpacked " + zips + " zips (" + bytes + " bytes), "
                + links + " native module links");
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

    private static long unzip(InputStream in, File dest) throws IOException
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
            }
        }
        return total;
    }

    private static void deleteTree(File f)
    {
        if (f == null || !f.exists() && !isSymlink(f)) {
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
            return android.system.Os.lstat(f.getAbsolutePath()).st_mode
                    == (android.system.Os.lstat(f.getAbsolutePath()).st_mode & ~0170000 | 0120000);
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

    private static void setEnv(String name, String value)
    {
        try {
            Os.setenv(name, value, true);
        } catch (Exception e) {
            Log.e(TAG, "[Fission 180] cannot set " + name, e);
        }
    }
}
