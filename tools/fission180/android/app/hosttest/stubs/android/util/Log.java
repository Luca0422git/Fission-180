// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 (W4b): host-test stand-in for Android's class of the same name: prints like logcat
// ("I/Fission180: ..."), with the thread's name so the test sees which thread did what.
package android.util;

public final class Log
{
    private static synchronized int print(String level, String tag, String msg, Throwable tr)
    {
        System.out.println(level + "/" + tag + " [" + Thread.currentThread().getName() + "]: " + msg
                + (tr != null ? " (" + tr + ")" : ""));
        return 0;
    }

    public static int i(String tag, String msg) { return print("I", tag, msg, null); }
    public static int w(String tag, String msg) { return print("W", tag, msg, null); }
    public static int e(String tag, String msg) { return print("E", tag, msg, null); }
    public static int e(String tag, String msg, Throwable tr) { return print("E", tag, msg, tr); }
}
