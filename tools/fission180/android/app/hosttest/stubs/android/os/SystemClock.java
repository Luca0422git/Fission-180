// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 (W4b): host-test stand-in for Android's class of the same name. NOW_MS >= 0: the
// clock the test drives (no waits in time-based tests); otherwise the JVM's monotonic clock.
package android.os;

public final class SystemClock
{
    public static volatile long NOW_MS = -1;

    public static long elapsedRealtime()
    {
        final long now = NOW_MS;
        return now >= 0 ? now : System.nanoTime() / 1000000L;
    }
}
